"""The price-change applier against an in-memory site, no network: the figures, the price written from its day, the
store's yes held for head office below the floor, on a price list another store sells from, or beyond the limit, and the
tills counted.

    python3 -m unittest discover -s samples/s14_approvals_stores/tests -p 'test_*.py'
"""

import contextlib
import functools
import itertools
import json
import os
import sys
import threading
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "applier"))
import applier as A  # noqa: E402

TODAY, YESTERDAY = "2026-12-10", "2026-12-09"
APR, APS = A.Shape("IVENDNEXT APR", False), A.Shape("IVENDNEXT APS", True)


TILL = {"company": "Co", "taxes_and_charges": "VAT", "disabled": 0}          # what every store of the retailer carries
APP_USER = "ivendnext_aps@integration.invalid"


NO_COST = "No buying price in KES is in force for this item, so it has no margin."


class Doc:
    """A record as a workflow condition reads it (``doc.field``; a field the record lacks reads as None)."""

    def __init__(self, row):
        self.__dict__.update(row)

    def __getattr__(self, name):
        return None


LISTED_13 = "not (doc.service_note or '').startswith('Waiting for head office')"   # ivendnext_aps 1.3.0's condition


class FakeDoor:
    """Records by record type in memory; sales as rows the sums read. The service writes as ``APP_USER``. For the store
    app, a move from Store Approved to Price set is checked as the site checks it: the step's condition read on the
    request as it was before the save (``SET_FROM_STORE`` from 1.4.0; ``listed=True`` is a site still on 1.3.0, whose
    request has no ``checked_move`` field and whose step carries 1.3.0's condition). ``taxed`` holds the sales the tax is
    read from (none: the store's sales carry no tax), ``item_taxes`` the site's pick for an item."""

    def __init__(self, shape, listed=False):
        self.shape, self.n, self.writes, self.sales, self.listed, self.lose_next_step = shape, 0, [], [], listed, False
        self.taxed, self.item_taxes, self.asked = [], {}, []
        self.left = []                                   # every answer that left the site
        self.data = {"Item": {"MILK": {"name": "MILK", "stock_uom": "Nos", "item_group": "Milk"}},
                     "Item Group": {g: {"name": g, "parent_item_group": p} for g, p in
                                    (("Milk", "Dairy"), ("Dairy", "Food"), ("Food", ""))},
                     "Price List": {"SELL": {"name": "SELL", "currency": "KES"}, "BUY": {"name": "BUY", "currency": "KES"}},
                     "Item Price": {}, shape.request: {}, shape.floor: {}, shape.rule: {},
                     "Retail Device Trust": {},
                     "POS Profile": {"Store A": {**TILL, "name": "Store A", "selling_price_list": "SELL", "warehouse": "WA"}}}
        self.sale([])                                   # the store's sales carry no tax, until a test says otherwise

    @staticmethod
    def _ok(row, filters):
        for f in filters:
            field, op, value = f[-3:]
            v = row.get(field)
            if op not in ("=", ">=", "<", "is", "in", "not in"):
                raise AssertionError(f"the stand-in does not answer {op}")
            if op in ("in", "not in") and ((v or "") in value) != (op == "in"):      # a blank is in no list, as on a site
                return False
            if op == "is" and bool(v) != (value == "set"):
                return False
            if op == "=" and not (str(v if v is not None else "") == str(value)):
                return False
            if op == ">=" and not (str(v or "") >= str(value)):
                return False
            if op == "<" and not (str(v or "") < str(value)):
                return False
        return True

    def doc(self, dt, name):
        """The whole record, as the site answers it by name: every field it holds."""
        r = self.data.get(dt, {}).get(name)
        self.left.append(dict(r) if r else None)
        return dict(r) if r else None

    def item_tax(self, item, rate, company, warehouse, category):
        self.asked.append((item, str(rate), company, warehouse, category))
        got = self.item_taxes.get(item, {})
        got = got(rate) if callable(got) else got
        if isinstance(got, Exception):
            raise got
        return dict(got)

    def _tax_sales(self, dt, fields, filters, limit):
        """The sales' tax rows or lines, newest first, one answer row each, as the site joins them."""
        assert not any(w in str(fields) for w in ("customer", "amount")), fields
        head = [f[-3:] for f in filters if len(f) == 3]
        for f in head:
            assert f[0] != "taxes_and_charges" or f[1] in ("=", "is")
        out = []
        for s in reversed(self.taxed):
            if s["doctype"] != dt or not all(
                    (not s.get(a)) if op == "is" else (s.get(a) in v) if op == "in" else str(s.get(a, "")) == str(v)
                    for a, op, v in head):
                continue
            if "taxes.rate" in fields:            # a left join: a sale with no tax rows answers one row of blanks
                kept = [t for t in s["taxes"] or [{}] if all(t.get(f[1]) if f[2] == "is" else t.get(f[1]) != f[3]
                                                             for f in filters if f[0] == "Sales Taxes and Charges")]
                out += [{"name": s["name"], "company": s["company"], "tax_category": s.get("tax_category"),
                         "set_warehouse": s.get("set_warehouse"), **t} for t in kept]
            elif "items.item_tax_rate" in fields:
                out += [{"name": s["name"], "pos_profile": s["pos_profile"], "item_tax_rate": s["lines"][f[3]]} for f in filters if len(f) == 4 and f[3] in s["lines"]]
            else:
                out.append({k: s.get(k) for k in fields})
        return out[:limit or None]

    def rows(self, dt, fields, filters, order=None, limit=0):
        got = self._rows(dt, fields, filters, order, limit)
        self.left.append(got)
        return got

    def _rows(self, dt, fields, filters, order, limit):
        if dt == "POS Invoice" and ["transaction_mode", "=", "Order"] in filters:      # an order's lines, or its own fields
            line = "items.stock_qty" in fields
            assert line == any(len(f) == 4 and f[0] == "POS Invoice Item" for f in filters) and not limit
            assert not any("customer" in f for f in fields)
            got = [s for s in self.sales if s["doctype"] == dt and self._ok(s, [f[-3:] for f in filters])]
            got = [{f.split(".")[-1]: s.get(f.split(".")[-1]) for f in fields} for s in got]
            return got if line else [dict(x) for x in {tuple(g.items()): g for g in got}.values()]
        if dt in ("POS Invoice", "Sales Invoice") and not fields[0].startswith("sum("):
            assert order == "creation desc"
            return self._tax_sales(dt, fields, filters, limit)
        if fields and fields[0].startswith("sum("):
            child = f"{dt} Item"
            flat = [[f[1], f[2], f[3]] if len(f) == 4 else f for f in filters]
            got = [s for s in self.sales if s["doctype"] == dt and self._ok(s, flat)]
            assert all(len(f) == 3 or f[0] == child for f in filters)
            return [{"qty": sum(s["stock_qty"] for s in got) if got else None}]
        if self.listed and dt == self.shape.rule and "user_name" in fields:   # 1.3.0's rule has no such field: the site
            raise RuntimeError("417 Field not permitted in query: user_name")  # answers 417, as for any field it lacks
        got = [dict(r) for r in self.data.get(dt, {}).values() if self._ok(r, filters)]
        assert all(f.startswith("uoms.") for f in fields if "." in f), fields       # a real site would send another table's values
        if any(f.startswith("uoms.") for f in fields):    # a left join: one answer row a unit, one of blanks for an item with none
            return [{f.split(".")[-1]: (u if f.startswith("uoms.") else r).get(f.split(".")[-1]) for f in fields}
                    for r in got for u in r.get("uoms") or [{}]]
        return got if fields == ["*"] else [{k: r.get(k) for k in fields} for r in got]

    def insert(self, dt, body):
        self.n += 1
        name = f"{dt[:2]}{self.n:03d}"
        self.data[dt][name] = dict(body, name=name, modified=f"{TODAY} 10:00:{self.n:02d}", modified_by=APP_USER)
        self.writes.append(("insert", dt, name))
        return dict(self.data[dt][name])

    def update(self, dt, name, body):
        row = self.data[dt][name]
        if dt == self.shape.request and self.listed:
            body = {k: v for k, v in body.items() if k != "checked_move"}       # the field 1.3.0's record type lacks
        if (dt == self.shape.request and self.shape.stores and body.get("workflow_state") == self.shape.applied
                and row.get("workflow_state") == f"{self.shape.prefix} Store Approved"):
            if self.lose_next_step:
                self.lose_next_step = False
                raise RuntimeError("the answer was lost")
            if not eval(LISTED_13 if self.listed else A.SET_FROM_STORE, {}, {"doc": Doc(row)}):  # noqa: S307
                raise RuntimeError("WorkflowTransitionError: Not a valid Workflow Action")
        row.update(body, modified_by=APP_USER)
        self.writes.append(("update", dt, name, tuple(sorted(body))))
        return dict(self.data[dt][name])

    # the test's own hands
    def sold(self, name, qty, on, mode="Sale", store="Store A", doctype="POS Invoice", item="MILK", **k):
        """One line of a booked document: a till's sale, order or hand-over (``mode``), or a Desk invoice."""
        self.sales.append({"doctype": doctype, "name": name, "item_code": item, "stock_qty": qty, "docstatus": 1, "posting_date": on,
                           "is_return": int(qty < 0), "selling_price_list": "SELL",
                           **({"transaction_mode": mode, "pos_profile": store} if doctype == "POS Invoice" else {"is_consolidated": 0}), **k})
        return name

    def price(self, plist, rate, frm="2026-01-01", upto=None, uom="Nos", **k):
        self.n += 1
        name = f"p{self.n:03d}"
        self.data["Item Price"][name] = {"name": name, "item_code": "MILK", "price_list": plist, "price_list_rate": rate,
                                         "uom": uom, "valid_from": frm, "valid_upto": upto, "currency": "KES",
                                         "buying": int(plist == "BUY"), "selling": int(plist != "BUY"), **k}
        return name

    def request(self, state, rate, by="manager@x", **k):
        self.n += 1
        name = f"r{self.n:03d}"
        self.data[self.shape.request][name] = {"name": name, "item": "MILK", "price_list": "SELL", "new_rate": rate,
                                               "workflow_state": f"{self.shape.prefix} {state}", "store": "Store A",
                                               "modified": f"{TODAY} 09:00:00", "modified_by": by, **k}
        return name

    def sale(self, taxes, store="Store A", lines=None, doctype="POS Invoice", category=None, header="VAT", company="Co", **k):
        """A booked sale with its tax rows ``(account, rate, in the price, from an item's template)`` and each line's rates."""
        self.taxed.append({"doctype": doctype, "name": f"S{len(self.taxed):03d}", "docstatus": 1, "is_return": 0, "company": company,
                           "pos_profile": store, "selling_price_list": "SELL", "taxes_and_charges": header, "tax_category": category,
                           "lines": {i: json.dumps(v) for i, v in (lines or {}).items()},
                           "taxes": [{"charge_type": kind, "account_head": a, "rate": pc,
                                      "included_in_print_rate": held, "set_by_item_tax_template": seeded}
                                     for a, pc, held, seeded, *kind_ in taxes for kind in (kind_ or ["On Net Total"])], **k})

    def req(self, name):
        return self.data[self.shape.request][name]

    def rows_of(self, plist):
        return sorted((r for r in self.data["Item Price"].values() if r["price_list"] == plist),
                      key=lambda r: (r.get("valid_from") or "", r["name"]))


class Base(unittest.TestCase):
    shape = APR

    def setUp(self):
        self.door = FakeDoor(self.shape)
        self.app = A.Applier(self.door, self.shape, APP_USER)
        self.door.price("SELL", 100.0)
        self.door.price("BUY", 70.0)
        for d, q in (("2026-11-20", 30), ("2026-12-01", 15), ("2026-11-01", 999)):     # the last is outside four weeks
            self.door.sales.append({"doctype": "POS Invoice", "item_code": "MILK", "stock_qty": q, "docstatus": 1,
                                    "posting_date": d, "pos_profile": "Store A", "selling_price_list": "SELL"})


class Figures(Base):
    def test_the_figures_of_a_raised_request(self):
        r = self.door.request("Requested", 110.0)
        self.assertEqual(self.app.handle(r), "worked out")
        got = {k: self.door.req(r).get(k) for k in A.FIGURES}
        self.assertEqual(got, {"price_now": "100.00", "cost": "70.00", "margin_pct": "36.36", "units_4w": "45.000",
                               "margin_change": "450.00"})
        self.assertEqual(self.app.handle(r), "unchanged")          # nothing changed: nothing written again

    def test_a_desk_invoice_counts_but_a_days_close_does_not(self):
        for consolidated, q in ((0, 5), (1, 45)):
            self.door.sales.append({"doctype": "Sales Invoice", "item_code": "MILK", "stock_qty": q, "docstatus": 1,
                                    "posting_date": "2026-12-05", "is_consolidated": consolidated, "selling_price_list": "SELL"})
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["units_4w"], "50.000")

    def test_a_cost_by_the_case_is_counted_per_unit(self):
        del self.door.data["Item Price"]["p002"]
        self.door.data["Item"]["MILK"]["uoms"] = [{"uom": "Nos", "conversion_factor": 1}, {"uom": "Case", "conversion_factor": 12}]
        self.door.price("BUY", 840.0, uom="Case")                          # 70 a unit
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual((self.door.req(r)["cost"], self.door.req(r)["margin_pct"]), ("70.00", "36.36"))

    def test_no_cost_leaves_the_margin_blank(self):
        del self.door.data["Item Price"]["p002"]
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual((self.door.req(r).get("cost"), self.door.req(r).get("margin_pct")), (None, None))


class CountedOnce:
    """What one item sold in four weeks, one kind of sale at a time. ``WANT``: (the store app, the company app)."""
    D1, D2, D3 = "2026-12-01", "2026-12-03", "2026-12-05"
    WANT = {"sold": (2, 2), "sold, one returned": (1, 1), "sold before the till wrote modes": (2, 2), "quoted": (0, 0), "waiting": (2, 0),
            "handed over": (2, 2), "handed over, all returned": (0, 0), "handed over in two visits": (5, 5),
            "billed by the back office": (2, 2), "changed, waiting": (3, 0), "changed twice, handed over": (4, 4),
            "changed to another item": (0, 0), "made from a quotation": (2, 0), "cancelled whole": (0, 0),
            "cancelled in part": (3, 0), "paid now, collected later": (2, 2)}

    def case(self, c):
        s, d1, d2, d3 = self.door.sold, self.D1, self.D2, self.D3
        prev, inv = "custom_pos_recall_reference", dict(doctype="Sales Invoice")
        self.door.sales.clear()
        if c.startswith("sold"):
            s("P1", 2, d1, mode=None if "modes" in c else "Sale")
            if "returned" in c:
                s("P2", -1, d2, mode="Sale Return")
            s("ROLL", 2, d1, **inv, is_consolidated=1)
        elif c == "paid now, collected later":
            s("P1", 2, d1), s("D1", 2, d2, "Delivery")
        else:
            if c in ("quoted", "made from a quotation"):
                s("Q1", 2, d1, "Quotation")
            if c != "quoted":
                s("O1", {"cancelled in part": 5, "handed over in two visits": 5}.get(c, 2), d1, "Order",
                  **({prev: "Q1"} if "quotation" in c else {}))
            if c.startswith("handed over"):
                for i, q in enumerate((2, 3) if "visits" in c else (2,)):          # a hand-over names the order too
                    s(f"D{i}", q, d2, "Delivery", **{prev: "O1"}), s(f"I{i}", q, d2, **inv)
                if "returned" in c:
                    s("R1", -2, d3, "Sale Return", **{prev: "O1"})
            if c == "billed by the back office":
                s("I1", 2, d2, **inv)
            if c.startswith("changed"):
                s("O2", 3, d2, "Order", **{prev: "O1"}, item="CREAM" if "another" in c else "MILK")
            if "twice" in c:
                s("O3", 4, d3, "Order", **{prev: "O2"}), s("D1", 4, d3, "Delivery"), s("I1", 4, d3, **inv)
            if c.startswith("cancelled"):
                s("C1", -2, d2, "Order", return_against="O1")

    def test_each_kind_of_sale_counts_once(self):
        for c, want in self.WANT.items():
            with self.subTest(c):
                self.case(c)
                self.assertEqual(self.app.units({"item": "MILK", "price_list": "SELL", "store": "Store A"}, TODAY), want[self.shape is APR])


class CompanyUnits(CountedOnce, Base):
    def test_another_lists_sales_are_not_counted(self):
        self.door.sales.clear()
        self.door.sold("P1", 2, self.D1)
        self.door.sold("P2", 7, self.D1, selling_price_list="OTHER"), self.door.sold("I2", 7, self.D1, doctype="Sales Invoice", selling_price_list="OTHER")
        self.assertEqual(self.app.units({"item": "MILK", "price_list": "SELL"}, TODAY), 2)


class StoreUnits(CountedOnce, Base):
    shape = APS
    REQ = {"item": "MILK", "price_list": "SELL", "store": "Store A"}
    PREV = "custom_pos_recall_reference"

    def units(self):
        return self.app.units(self.REQ, TODAY)

    def test_an_order_counts_on_the_day_it_was_first_placed(self):
        self.door.sales.clear()
        s = self.door.sold
        s("O1", 2, "2026-12-08", "Order"), s("O2", 3, TODAY, "Order", **{self.PREV: "O1"})      # changed today: as it stands now
        self.assertEqual(self.units(), 3)
        s("X1", 50, "2026-11-01", "Order"), s("X2", 60, "2026-12-01", "Order", **{self.PREV: "X1"}), s("X3", 70, "2026-12-02", "Order", **{self.PREV: "X2"})
        self.assertEqual(self.units(), 3)                          # placed before the four weeks, changed twice within them
        s("N1", 9, TODAY, "Order")
        self.assertEqual(self.units(), 3)                          # placed today: tomorrow's

    def test_a_cancel_comes_off_its_own_order_only(self):
        self.door.sales.clear()
        s = self.door.sold
        s("O1", 5, "2026-12-08", "Order"), s("C1", -3, TODAY, "Order", return_against="O1")
        s("C3", -2, TODAY, "Order", store="Store A, counter 2", return_against="O1", **{self.PREV: "O1"})      # the store's other counter
        s("O2", 4, "2026-12-08", "Order"), s("C4", -1, TODAY, "Order", return_against="O2", **{self.PREV: "O2"})     # in part: it replaces nothing
        s("X1", 40, "2026-11-01", "Order"), s("C2", -40, "2026-12-01", "Order", return_against="X1")   # its order was never counted
        self.assertEqual(self.units(), 3)

    def test_an_order_with_the_item_on_two_lines_counts_both(self):
        self.door.sales.clear()
        self.door.sold("O1", 2, "2026-12-01", "Order"), self.door.sold("O1", 3, "2026-12-01", "Order")
        self.assertEqual(self.units(), 5)

    def test_another_stores_orders_are_its_own(self):
        self.door.sales.clear()
        self.door.sold("O1", 2, "2026-12-01", "Order", store="Store B")
        self.assertEqual(self.units(), 0)

    def test_hundreds_of_orders_fit_in_an_address(self):
        self.door.sales.clear()
        for i in range(400):
            self.door.sold(f"ACC-PSINV-2026-{i:05d}", 1, "2026-12-01", "Order")
        for i in range(0, 400, 2):
            self.door.sold(f"ACC-PSINV-2026-{i + 1000:05d}", 2, "2026-12-02", "Order", **{self.PREV: f"ACC-PSINV-2026-{i:05d}"})
        longest, rows = [], self.door.rows

        def measured(dt, fields, filters, *a, **k):
            longest.append(len(urllib.parse.urlencode({"fields": json.dumps(fields), "filters": json.dumps(filters)})))
            return rows(dt, fields, filters, *a, **k)
        self.door.rows = measured
        self.assertEqual(self.units(), 200 + 400)
        self.assertLess(max(longest), 3500)


class ByThePack(Base):
    """A price by the pack (*Packing Unit* 10: it counts for 10, 20 or 30 units) is not the price of one, and never written over."""

    def note(self, r):
        return self.door.req(r)["service_note"]

    def test_the_price_now_is_the_price_of_one(self):
        self.door.price("SELL", 80.0, frm="2026-11-01", packing_unit=10)                    # newer than the price of one
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual((self.door.req(r)["price_now"], self.door.req(r)["margin_change"]), ("100.00", "450.00"))
        self.assertEqual(self.note(r), "A change of 10.00% from 100.00. SELL also prices by quantity: 80.00 each in 10s (Packing Unit). From the "
                                       "day the new price starts those quantities sell at the new price. To bring one back, add a new Item Price with its "
                                       "Packing Unit and a Valid From after that day.")

    def test_the_cost_is_the_cost_of_one_unless_the_pack_s_is_the_only_one(self):
        self.door.price("BUY", 40.0, frm="2026-11-01", packing_unit=100)
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual((self.door.req(r)["cost"], self.door.req(r)["margin_pct"]), ("70.00", "36.36"))
        del self.door.data["Item Price"]["p002"]
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["cost"], "40.00")

    def test_an_item_sold_by_the_pack_alone_has_no_price_now(self):
        self.door.data["Item Price"]["p001"]["packing_unit"] = 10
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertIsNone(self.door.req(r).get("price_now"))

    def test_the_pack_s_price_is_neither_written_over_nor_ended(self):
        early = self.door.price("SELL", 80.0, frm="2026-11-01", packing_unit=10)
        same = self.door.price("SELL", 85.0, frm="2026-12-14", packing_unit=20)             # starts on the new price's own day
        theirs = {n: dict(self.door.data["Item Price"][n]) for n in (early, same)}
        r = self.door.request("Head Office Approved" if self.shape.stores else "Approved", 110.0, effective_from="2026-12-14")
        self.assertEqual(self.app.handle(r), "set")
        self.assertEqual({n: self.door.data["Item Price"][n] for n in theirs}, theirs)
        ones = [(x["price_list_rate"], x["valid_from"], x.get("valid_upto")) for x in self.door.rows_of("SELL") if not x.get("packing_unit")]
        self.assertEqual(ones, [(100.0, "2026-01-01", "2026-12-13"), ("110.00", "2026-12-14", None)])
        self.assertIn("SELL also prices by quantity: 80.00 each in 10s, 85.00 each in 20s (Packing Unit). From 2026-12-14 those quantities sell at the "
                      "new price. To bring one back, add a new Item Price with its Packing Unit and a Valid From after 2026-12-14. The price in 20s also "
                      "starts on 2026-12-14, and the till may take either: move its Valid From to a later day.", self.note(r))

    def test_a_pack_s_price_that_ended_or_starts_later_or_is_for_a_case_is_not_named(self):
        self.door.price("SELL", 80.0, frm="2026-02-01", upto="2026-03-01", packing_unit=10)
        self.door.price("SELL", 80.0, frm="2027-01-01", packing_unit=10)
        self.door.price("SELL", 800.0, frm="2026-02-01", uom="Case", packing_unit=5)
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual(self.note(r), "A change of 10.00% from 100.00.")


class PackAtTheFloor(ByThePack):
    shape = APS

    def test_a_quantity_cost_never_passes_the_floor_for_the_store(self):
        self.door.data[APS.floor]["Milk"] = {"name": "Milk", "item_group": "Milk", "min_margin_pct": 50}
        self.door.price("BUY", 40.0, frm="2026-11-01", packing_unit=100)                    # 63.64% by it, 36.36% by the cost of one
        self.door.price("SELL", 80.0, frm="2026-11-01", packing_unit=10)
        r = self.door.request("Store Approved", 110.0)
        self.assertEqual(self.app.handle(r), "held")
        self.assertIn("the margin 36.36% is below the 50% floor", self.note(r))
        self.assertIn("80.00 each in 10s", self.note(r))                                     # head office reads it on a held request too


    def test_an_item_sold_by_the_pack_alone_is_not_a_first_price_to_the_limit(self):
        self.door.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 10}
        self.door.data["Item Price"]["p001"]["packing_unit"] = 10
        r = self.door.request("Store Approved", 4.0)
        self.assertEqual(self.app.handle(r), "held")
        self.assertIn("the item has a price for packs only, so the change in percent is not known", self.note(r))
        del self.door.data["Item Price"]["p001"]                                             # no price at all: a first price, as listed
        r = self.door.request("Store Approved", 110.0)
        self.assertEqual(self.app.handle(r), "set")


class LeftBlank(Base):
    def test_figures_the_site_keeps_as_0_are_not_written_again(self):
        del self.door.data["Item Price"]["p002"]                    # no cost: the site keeps 0 where nothing is written
        r = self.door.request("Requested", 110.0, cost=0, margin_pct=0, price_now=0, units_4w=0, margin_change=0)
        self.assertEqual(self.app.handle(r), "worked out")
        self.assertEqual((self.door.req(r)["cost"], self.door.req(r)["margin_pct"]), (0, 0))
        n = len(self.door.writes)
        self.assertEqual((self.app.handle(r), len(self.door.writes)), ("unchanged", n))

    def test_a_cost_taken_away_blanks_the_margin_it_gave(self):
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["margin_pct"], "36.36")
        del self.door.data["Item Price"]["p002"]
        self.assertEqual(self.app.handle(r), "worked out")
        self.assertIsNone(self.door.req(r)["margin_pct"])

    def test_a_margin_that_cannot_be_worked_out_is_marked_and_a_true_0_is_not(self):
        flags = {"no_margin": 0, "no_margin_change": 0}
        read = lambda r: tuple(self.door.req(r).get(k) for k in ("no_margin", "no_margin_change"))      # noqa: E731
        for why, spoil, want in (("all known", lambda: None, (0, 0)), ("sold at cost", lambda: self.door.price("BUY", 110.0, frm="2026-06-01"), (0, 0)),
                                 ("no price yet", lambda: self.door.data["Item Price"].pop("p001"), (0, 1)),
                                 ("no cost either", lambda: [self.door.data["Item Price"].pop(k) for k in list(self.door.data["Item Price"])], (1, 1)),
                                 ("the tax unread", lambda: self.door.taxed.clear(), (1, 1))):
            with self.subTest(why):
                self.setUp()
                spoil()
                r = self.door.request("Requested", 110.0, **flags)
                self.app.handle(r)
                self.assertEqual(read(r), want)
                self.assertEqual(self.app.handle(r), "unchanged")
                r = self.door.request("Approved", 110.0, **flags)          # and it stays so once the price is set
                self.assertEqual((self.app.handle(r), read(r)[0]), ("set", want[0]))

    def test_a_request_on_an_earlier_version_is_sent_no_mark(self):
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertFalse(set(A.NOT_KNOWN) & set(self.door.req(r)))
        self.assertEqual(self.app.handle(r), "unchanged")


class Applying(Base):
    def test_an_approved_price_is_written_from_its_day_and_the_request_set(self):
        r = self.door.request("Approved", 110.0, effective_from="2026-12-14")
        self.assertEqual(self.app.handle(r), "set")
        old, new = self.door.rows_of("SELL")
        self.assertEqual((old["price_list_rate"], old["valid_upto"]), (100.0, "2026-12-13"))
        self.assertEqual((new["price_list_rate"], new["valid_from"], new["note"]),
                         ("110.00", "2026-12-14", f"IVENDNEXT APR {r}, approved {TODAY} 09:00:00"))
        req = self.door.req(r)
        self.assertEqual((req["workflow_state"], req["price_set_on"]), ("IVENDNEXT APR Applied", new["modified"]))
        self.assertIn("from 2026-12-14", req["service_note"])
        self.assertEqual(self.app.handle(r), "nothing")            # once set, never again

    def test_no_day_or_a_past_day_means_the_day_it_is_approved(self):
        r = self.door.request("Approved", 110.0, effective_from="2026-12-01")
        self.app.handle(r)
        self.assertEqual(self.door.rows_of("SELL")[-1]["valid_from"], TODAY)

    def test_a_row_already_dated_that_day_is_updated_not_doubled(self):
        self.door.price("SELL", 105.0, frm="2026-12-14")
        r = self.door.request("Approved", 110.0, effective_from="2026-12-14")
        self.app.handle(r)
        self.assertEqual([(x["price_list_rate"], x["valid_from"]) for x in self.door.rows_of("SELL")],
                         [(100.0, "2026-01-01"), ("110.00", "2026-12-14")])

    def test_a_dated_offer_written_over_does_not_end_the_new_price(self):
        self.door.price("SELL", 80.0, frm="2026-12-14", upto="2026-12-21")                      # a week's offer
        r = self.door.request("Approved", 110.0, effective_from="2026-12-14")
        self.app.handle(r)
        self.assertEqual([(str(x["price_list_rate"]), x["valid_from"], x.get("valid_upto")) for x in self.door.rows_of("SELL")],
                         [("100.0", "2026-01-01", "2026-12-13"), ("110.00", "2026-12-14", None)])       # after the 21st too

    def test_a_price_in_three_decimals_is_written_as_typed(self):
        for typed, want in ((0.375, "0.375"), (0.38, "0.38"), (11, "11.00"), (12.5, "12.50")):
            with self.subTest(typed):
                self.setUp()
                r = self.door.request("Approved", typed)
                self.app.handle(r)
                self.assertEqual(self.door.rows_of("SELL")[-1]["price_list_rate"], want)
                self.assertIn(f"Price {want} written", self.door.req(r)["service_note"])
        self.setUp()
        self.door.data["Item Price"]["p001"]["price_list_rate"] = 8.333333333                    # a price a formula made
        r = self.door.request("Requested", 9)
        self.app.handle(r)
        self.assertEqual((self.door.req(r)["price_now"], self.door.req(r)["service_note"]), ("8.333", "A change of 8.00% from 8.333."))

    def test_a_persons_row_for_one_customer_is_never_touched(self):
        p = self.door.price("SELL", 90.0, customer="C1")
        r = self.door.request("Approved", 110.0)
        self.app.handle(r)
        self.assertEqual(self.door.data["Item Price"][p].get("valid_upto"), None)

    def test_a_case_price_on_the_list_is_never_the_one_written(self):
        self.door.price("SELL", 1100.0, frm="2026-06-01", uom="Case")       # newer than the unit's row, another unit
        r = self.door.request("Approved", 110.0)
        self.app.handle(r)
        rows = {(x["uom"], str(x["price_list_rate"]), x.get("valid_upto")) for x in self.door.rows_of("SELL")}
        self.assertEqual(rows, {("Nos", "100.0", "2026-12-09"), ("Case", "1100.0", None), ("Nos", "110.00", None)})
        self.assertEqual(self.door.req(r)["price_now"], "100.00")       # the unit's price, as written


class Stores(Base):
    shape = APS

    def floor(self, group, pct):
        self.door.data[APS.floor][group] = {"name": group, "item_group": group, "min_margin_pct": pct}

    def test_below_the_floor_goes_to_head_office(self):
        self.floor("Dairy", 40)                  # the item is in Milk, under Dairy: the nearest floor counts
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["service_note"], "Goes to head office: the margin 36.36% is below the 40% floor for "
                                                           "Dairy. Head office approves it. A change of 10.00% from 100.00.")
        self.door.req(r).update(workflow_state="IVENDNEXT APS Store Approved", modified_by="manager@x")
        self.assertEqual(self.app.handle(r), "held")
        self.assertTrue(self.door.req(r)["service_note"].startswith(A.WAIT))
        self.assertEqual(len(self.door.rows_of("SELL")), 1)               # no price written
        self.assertEqual(self.app.handle(r), "waiting")
        self.door.req(r).update(workflow_state="IVENDNEXT APS Head Office Approved", modified_by="ho@x")
        self.assertEqual(self.app.handle(r), "set")
        self.assertEqual(self.door.rows_of("SELL")[-1]["price_list_rate"], "110.00")

    def test_at_or_above_the_floor_the_stores_yes_sets_it(self):
        self.floor("Milk", 30)
        r = self.door.request("Store Approved", 110.0)
        self.assertEqual(self.app.handle(r), "set")

    def test_no_floor_and_no_limit_is_the_listed_route(self):
        r = self.door.request("Store Approved", 60.0)                      # below cost, and no floor set: as listed
        self.assertEqual(self.app.handle(r), "set")

    def test_the_store_apps_units_are_its_store_s_with_returns_netted(self):
        for store, q in (("Store B", 50), ("Store A", -5)):
            self.door.sales.append({"doctype": "POS Invoice", "item_code": "MILK", "stock_qty": q, "docstatus": 1,
                                    "posting_date": "2026-12-05", "pos_profile": store, "selling_price_list": "SELL"})
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["units_4w"], "40.000")         # 30 + 15 - 5 at Store A; Store B's 50 not counted

    def test_beyond_the_store_managers_limit_waits(self):
        self.door.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 5}
        r = self.door.request("Store Approved", 110.0)
        self.assertEqual(self.app.handle(r), "held")
        self.assertIn("a change of 10.00% is above manager@x's limit of 5%", self.door.req(r)["service_note"])

    def test_every_till_selling_from_the_list_is_counted_not_only_the_stores(self):
        self.door.data["POS Profile"] = {"Store A": {**TILL, "name": "Store A", "selling_price_list": "SELL", "warehouse": "WA"},
                                         "Store B": {**TILL, "name": "Store B", "selling_price_list": "OTHER", "warehouse": "WB"},
                                         "Store A2": {**TILL, "name": "Store A2", "selling_price_list": "SELL", "warehouse": "WA"}}
        for n, c, store in (("t1", f"{TODAY} 10:05:00", "Store A"), ("t2", f"{TODAY} 08:00:00", "Store A2"),
                            ("t3", f"{TODAY} 11:00:00", "Store B")):
            self.door.data["Retail Device Trust"][n] = {"name": n, "device_label": f"Till {n[1]}", "status": "Enrolled",
                                                        "outlet_profile": store, "last_contact": c}
        r = self.door.request("Store Approved", 110.0)
        self.app.handle(r)
        self.assertEqual(self.app.rollout("2026-11-01"), {"requests": 1, "written": 1})
        req = self.door.req(r)
        self.assertEqual((req["rollout_done"], req["rollout_waiting"], req["rollout_detail"]), (1, 1, "Store A2: Till 2"))
        self.assertEqual(self.app.rollout("2026-11-01"), {"requests": 1, "written": 0})


    # item 16h (the walk of 19 Dec on a box whose stores all sell from one list): a store's yes is that store's price only
    def shared(self):
        self.door.data["POS Profile"] = {
            "Store A": {**TILL, "name": "Store A", "selling_price_list": "SELL", "warehouse": "WA"},
            "Store A fresh": {**TILL, "name": "Store A fresh", "selling_price_list": "SELL", "warehouse": "WA"},  # the same store
            "Store B": {**TILL, "name": "Store B", "selling_price_list": "SELL", "warehouse": "WB"},
            "Store C": {**TILL, "name": "Store C", "selling_price_list": "SELL", "warehouse": "WC"},
            "Store C fresh": {**TILL, "name": "Store C fresh", "selling_price_list": "SELL", "warehouse": "WC"},  # one store, two tills
            "Store D": {**TILL, "name": "Store D", "selling_price_list": "SELL", "warehouse": "WD", "disabled": 1},
            "Store E": {**TILL, "name": "Store E", "selling_price_list": "OWN-E", "warehouse": "WE"}}

    def test_a_list_another_store_sells_from_goes_to_head_office_naming_them(self):
        self.shared()
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["service_note"], "Goes to head office: SELL is also the price at 2 other stores "
                                                           "(WB, WC). Head office approves it. A change of 10.00% "
                                                           "from 100.00.")

    def test_a_list_the_store_does_not_sell_from_goes_to_head_office(self):
        self.door.data["Price List"]["WEB"] = {"name": "WEB", "currency": "KES"}       # no till sells from it
        self.door.price("WEB", 100.0)
        r = self.door.request("Requested", 110.0, price_list="WEB")
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["service_note"], "Goes to head office: Store A does not sell from WEB. Head office "
                                                           "approves it. A change of 10.00% from 100.00.")
        r2 = self.door.request("Store Approved", 110.0, price_list="WEB")
        self.assertEqual(self.app.handle(r2), "held")
        self.assertEqual(len(self.door.rows_of("WEB")), 1)

    def test_a_held_request_whose_price_is_changed_shows_the_new_figures(self):
        self.door.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 5}
        r = self.door.request("Store Approved", 110.0)
        self.assertEqual(self.app.handle(r), "held")
        self.door.req(r).update(new_rate=104.0, modified_by="manager@x")          # the manager corrects the price
        self.assertEqual(self.app.handle(r), "waiting")
        self.assertEqual((self.door.req(r)["margin_pct"], self.door.req(r)["service_note"][:23]), ("32.69", A.WAIT))
        self.assertEqual(len(self.door.rows_of("SELL")), 1)

    def test_a_list_only_this_store_sells_from_stays_the_stores_to_approve(self):
        self.shared()
        for n in ("Store B", "Store C", "Store C fresh"):
            self.door.data["POS Profile"][n]["selling_price_list"] = "OTHER"
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["service_note"], "A change of 10.00% from 100.00.")   # another counter, a closed store
        self.door.req(r).update(workflow_state="IVENDNEXT APS Store Approved", modified_by="manager@x")
        self.assertEqual(self.app.handle(r), "set")

    def test_a_stores_yes_on_a_shared_list_before_the_pass_is_held(self):
        self.shared()
        r = self.door.request("Store Approved", 110.0)
        self.assertEqual(self.app.handle(r), "held")
        self.assertEqual(self.door.req(r)["service_note"], "Waiting for head office: SELL is also the price at 2 other stores "
                                                           "(WB, WC). Head office approves it. A change of 10.00% from 100.00.")
        self.assertEqual(len(self.door.rows_of("SELL")), 1)               # no price written

    def test_a_held_request_saved_again_by_anyone_still_waits(self):
        self.door.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 5}
        r = self.door.request("Store Approved", 110.0)
        self.assertEqual(self.app.handle(r), "held")
        self.door.req(r).update(modified_by="other.manager@x")             # a manager with no limit, or the Administrator
        self.assertEqual(self.app.handle(r), "waiting")
        self.assertEqual(len(self.door.rows_of("SELL")), 1)
        self.door.req(r).update(workflow_state="IVENDNEXT APS Head Office Approved", modified_by="ho@x")
        self.assertEqual(self.app.handle(r), "set")

    def test_percents_read_as_a_person_writes_them(self):
        self.floor("Dairy", 40.0)
        self.door.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 5.0}
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertIn("below the 40% floor", self.door.req(r)["service_note"])
        self.floor("Dairy", 30)
        self.app._floors = None                                            # a new pass reads the floors again
        r2 = self.door.request("Store Approved", 110.0)
        self.app.handle(r2)
        self.assertIn("manager@x's limit of 5%.", self.door.req(r2)["service_note"])
        self.assertEqual(A.pct(A.D("12.50")), "12.5")
        self.assertEqual(A.pct(A.D("10")), "10")


    # item 16k: in the minute before the first pass a store's yes had no note, so Mark price set was offered and closed
    # the request unchecked. Both Store Approved -> Price set steps now need the service's own mark, written first.
    def mine(self, r):
        return [w for w in self.door.writes if w[:3] == ("update", APS.request, r)]

    def test_from_store_approved_the_price_then_the_mark_then_the_step(self):
        r = self.door.request("Store Approved", 104.0)
        self.assertEqual(self.app.handle(r), "set")
        (_ins, *_), (mark, step) = [w for w in self.door.writes if w[0] == "insert"], self.mine(r)
        self.assertIn("checked_move", mark[3])
        self.assertIn("price_set_on", mark[3])
        self.assertNotIn("workflow_state", mark[3])
        self.assertEqual(step[3], ("checked_move", "workflow_state"))
        req = self.door.req(r)
        self.assertEqual((req["workflow_state"], req["checked_move"]), ("IVENDNEXT APS Applied", None))
        self.assertEqual(self.door.rows_of("SELL")[-1]["price_list_rate"], "104.00")

    def test_no_person_meets_the_steps_condition(self):
        cond = lambda **row: eval(A.SET_FROM_STORE, {}, {"doc": Doc(row)})  # noqa: E731, S307
        self.assertFalse(cond(modified_by="manager@x"))                          # the store's yes, before any pass
        self.assertFalse(cond(modified_by=APP_USER, service_note="A change of 4.00% from 100.00."))   # worked out only
        self.assertFalse(cond(checked_move="Price set", modified_by="Administrator"))   # a person saved it after the mark
        self.assertFalse(cond(checked_move="Price set", modified_by="ivendnext_aps@example.com"))
        self.assertTrue(cond(checked_move="Price set", modified_by=APP_USER))
        self.assertTrue(cond(checked_move="Price set", modified_by="IVENDNEXT_APS@integration.example"))
        r = self.door.request("Store Approved", 104.0)
        with self.assertRaises(RuntimeError):                                    # the person's step, on the site's terms
            self.door.update(APS.request, r, {"workflow_state": "IVENDNEXT APS Applied"})
        self.door.req(r).update(checked_move="Price set", modified_by="applier@x")
        with self.assertRaises(RuntimeError):
            self.door.update(APS.request, r, {"workflow_state": "IVENDNEXT APS Applied"})

    def test_a_lost_step_is_taken_by_the_next_pass_with_one_price(self):
        r = self.door.request("Store Approved", 104.0)
        self.door.lose_next_step = True
        with self.assertRaises(RuntimeError):
            self.app.handle(r)
        self.assertEqual((self.door.req(r)["workflow_state"], self.door.req(r)["checked_move"]),
                         ("IVENDNEXT APS Store Approved", "Price set"))         # a true mark: the price is written
        self.door.req(r)["modified_by"] = "applier@x"                         # and a person saved it meanwhile
        self.assertEqual(self.app.handle(r), "set")
        self.assertEqual([(x["price_list_rate"], x["valid_from"]) for x in self.door.rows_of("SELL")],
                         [(100.0, "2026-01-01"), ("104.00", TODAY)])           # the row dated today updated, not doubled
        self.assertIsNone(self.door.req(r)["checked_move"])

    def test_a_mark_left_behind_is_cleared_when_the_request_is_held(self):
        self.door.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 5}
        r = self.door.request("Store Approved", 110.0, checked_move="Price set")     # a lost step, then the manager's edit
        self.assertEqual(self.app.handle(r), "held")
        self.assertEqual(self.door.req(r)["checked_move"], None)
        self.assertEqual(self.app.handle(r), "waiting")                      # still held, the next pass too
        self.assertFalse(eval(A.SET_FROM_STORE, {}, {"doc": Doc(self.door.req(r))}))  # noqa: S307

    def test_head_office_approved_is_one_write_and_clears_a_mark(self):
        r = self.door.request("Head Office Approved", 110.0, checked_move="Price set", by="ho@x")
        self.assertEqual(self.app.handle(r), "set")
        (w,) = self.mine(r)
        self.assertIn("workflow_state", w[3])
        self.assertIsNone(self.door.req(r)["checked_move"])

    def test_a_site_still_on_1_3_0_is_set_through_its_own_condition(self):
        self.door = FakeDoor(APS, listed=True)
        self.app = A.Applier(self.door, APS, APP_USER)
        self.door.price("SELL", 100.0)
        self.door.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 5}
        r = self.door.request("Store Approved", 104.0)
        self.assertEqual(self.app.handle(r), "set")                       # the rule read with "*": no 417 on 1.3.0
        self.assertNotIn("checked_move", self.door.req(r))
        r2 = self.door.request("Store Approved", 110.0)
        self.assertEqual(self.app.handle(r2), "held")
        self.assertIn("above manager@x's limit", self.door.req(r2)["service_note"])   # no name on 1.3.0: the login
        self.assertEqual(self.door.rows_of("SELL")[-1]["price_list_rate"], "104.00")

    def test_the_approver_is_named_by_their_name(self):
        self.door.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 5,
                                                 "user_name": "Dennis Kamau"}
        r = self.door.request("Store Approved", 110.0)
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["service_note"], "Waiting for head office: a change of 10.00% is above Dennis "
                                                           "Kamau's limit of 5%. Head office approves it.")


class WhileAnOfferRuns(Base):
    """An offer is a dated price that ends while an older one runs on. The change is measured from the shelf price on the day
    the new price starts, never from the offer's, and the request says which offer it ends."""
    shape = APS
    AFTER = "2026-12-21"

    def setUp(self):
        super().setUp()
        self.offer = self.door.price("SELL", 80.0, frm="2026-12-05", upto="2026-12-20")
        self.door.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 5}

    def asked(self, rate, **k):
        r = self.door.request("Requested", rate, **k)
        self.app.handle(r)
        return self.door.req(r)["service_note"]

    def yes(self, rate, **k):
        r = self.door.request("Store Approved", rate, **k)
        return self.app.handle(r), self.door.req(r).get("service_note")

    def test_a_deep_cut_for_the_day_after_waits(self):
        self.assertEqual(self.yes(84.0, effective_from=self.AFTER), (
            "held", f"Waiting for head office: a change of 16.00% from 100.00, the price on {self.AFTER}, is above manager@x's limit of 5%. Head office approves it."))

    def test_a_small_change_for_the_day_after_is_set_and_the_offer_runs_to_its_end(self):
        self.assertEqual(self.asked(96.0, effective_from=self.AFTER), f"A change of 4.00% from 100.00, the price on {self.AFTER}.")
        self.assertEqual(self.yes(96.0, effective_from=self.AFTER)[0], "set")
        self.assertEqual(self.door.data["Item Price"][self.offer]["valid_upto"], "2026-12-20")

    def test_a_price_that_ends_the_offer_says_so_before_the_yes(self):
        ends = "It ends the offer of 80.00 (until 2026-12-20). To let it finish, do not approve this yet: ask for Takes effect on to be 2026-12-21."
        self.assertEqual(self.asked(96.0), f"A change of 4.00% from 100.00, the price without the offer. {ends}")
        self.assertEqual(self.asked(96.0, effective_from="2026-12-15"), f"A change of 4.00% from 100.00, the price without the offer. {ends}")
        self.assertEqual(self.yes(96.0)[0], "set")

    def test_the_waiting_words_name_the_offer_for_head_office_too(self):
        what, note = self.yes(84.0)
        self.assertEqual((what, note), ("held", "Waiting for head office: a change of 16.00% from 100.00, the price without the offer, is above manager@x's limit "
                                                "of 5%. Head office approves it. It ends the offer of 80.00 (until 2026-12-20). To let it finish, do not approve "
                                                "this yet: ask for Takes effect on to be 2026-12-21."))

    def test_an_offer_inside_an_offer(self):
        self.door.price("SELL", 70.0, frm="2026-12-08", upto="2026-12-12")
        self.assertIn("A change of 4.00% from 100.00, the price without the offer. It ends the offer of 70.00 (until 2026-12-12) and of 80.00 "
                      "(until 2026-12-20). To let them finish, do not approve this yet: ask for Takes effect on to be 2026-12-21.", self.asked(96.0))

    def test_a_price_dated_for_that_day_is_the_one_it_replaces(self):
        self.door.data["Item Price"].pop(self.offer)
        self.door.price("SELL", 120.0, frm="2026-12-15")
        for rate, what in ((104.0, "held"), (118.0, "set")):
            got = self.yes(rate, effective_from="2026-12-15")
            self.assertEqual(got[0], what, got)
        self.assertIn("A change of 4.00% from 100.00.", self.asked(104.0, effective_from="2026-12-14"))      # the day before, 100.00 still holds

    def test_the_shelf_price_with_an_end_day_of_its_own_is_no_offer(self):
        for r in self.door.rows_of("SELL"):
            del self.door.data["Item Price"][r["name"]]
        self.door.price("SELL", 60.0, frm="2025-01-01", upto="2026-12-15")
        self.door.price("SELL", 100.0, frm="2026-12-01", upto="2026-12-31")
        self.assertEqual(self.asked(104.0), "A change of 4.00% from 100.00.")

    def test_where_nothing_is_in_force_that_day_the_last_price_counts(self):
        for r in self.door.rows_of("SELL"):
            del self.door.data["Item Price"][r["name"]]
        self.door.price("SELL", 100.0, upto="2026-12-20")
        self.assertEqual(self.yes(60.0, effective_from=self.AFTER)[0], "held")
        self.assertEqual(self.yes(104.0, effective_from=self.AFTER)[0], "set")

    def test_a_price_set_for_after_the_offer_leaves_the_offer_an_offer(self):
        """Setting a price for a later day ends the shelf price the day before too: on the offer's own last day, in the middle of
        the offer, or before the last day of an offer added afterwards."""
        for eff, upto in ((self.AFTER, "2026-12-20"), ("2026-12-15", "2026-12-20"), (self.AFTER, "2026-12-26")):
            self.setUp()
            if upto != "2026-12-20":
                del self.door.data["Item Price"][self.offer]
            self.assertEqual(self.app.handle(self.door.request("Head Office Approved", 104.0, effective_from=eff)), "set")
            if upto != "2026-12-20":
                self.door.price("SELL", 80.0, frm="2026-12-05", upto=upto)
            what, note = self.yes(84.0)
            self.assertEqual(what, "held", (eff, upto))
            self.assertIn("a change of 16.00% from 100.00, the price without the offer, is above", note)
            self.assertIn("It ends the offer of 80.00", note)
            self.assertEqual(self.yes(96.0)[0], "set", (eff, upto))

    def test_a_lowered_price_whose_old_one_nobody_ended_is_no_offer(self):
        for r in self.door.rows_of("SELL"):
            del self.door.data["Item Price"][r["name"]]
        old, now = self.door.price("SELL", 120.0, frm="2025-01-01"), self.door.price("SELL", 100.0, frm="2026-06-01")
        self.assertEqual(self.asked(96.0), "A change of 4.00% from 100.00.")
        self.app.handle(self.door.request("Head Office Approved", 110.0, effective_from="2026-12-15"))
        got = self.door.data["Item Price"]
        self.assertEqual((got[old]["valid_upto"], got[now]["valid_upto"]), ("2026-05-31", "2026-12-14"))
        self.assertEqual((self.asked(96.0), self.yes(114.0)[0]), ("A change of 4.00% from 100.00.", "held"))

    def test_a_last_day_years_away_is_no_end(self):
        for first, then in ((100.0, 110.0), (120.0, 110.0)):
            for end in ("2099-12-31", "9999-12-31"):
                for r in self.door.rows_of("SELL"):
                    del self.door.data["Item Price"][r["name"]]
                self.door.price("SELL", first, frm="2025-01-01", upto=None if first == 100.0 else end)
                self.door.price("SELL", then, frm="2026-06-01", upto=end)
                self.assertEqual(self.asked(121.0), "A change of 10.00% from 110.00.", (first, end))

    def test_which_price_is_the_shelf_price(self):
        def rows(*r):
            return [{"name": str(i), "price_list_rate": rate, "valid_from": frm, "valid_upto": upto} for i, (rate, frm, upto) in enumerate(r)]
        NEXT = (130.0, "2026-12-21", None)                                              # the next price: whatever ran then ends on the 20th
        for want, offers, why, *r in (
                (100.0, [80.0], "an offer over a price with no end", (100.0, "2026-01-01", None), (80.0, "2026-12-05", "2026-12-20")),
                (100.0, [80.0], "both end where the next price starts", (100.0, "2026-01-01", "2026-12-20"), (80.0, "2026-12-05", "2026-12-20"), NEXT),
                (110.0, [], "a raised price, its old one never ended", (100.0, "2026-01-01", "2026-12-20"), (110.0, "2026-06-01", "2026-12-20"), NEXT),
                (100.0, [80.0], "a sale to the end of a dated list", (100.0, "2026-01-01", "2026-12-31"), (80.0, "2026-12-05", "2026-12-31")),
                (110.0, [], "a dated list, its price raised in June", (100.0, "2026-01-01", "2026-12-31"), (110.0, "2026-06-01", "2026-12-31")),
                (110.0, [], "one season runs into the next", (120.0, "2026-01-01", "2026-12-15"), (110.0, "2026-12-01", "2027-03-31")),
                (100.0, [], "a price with no end is no offer", (120.0, "2026-01-01", "2026-12-20"), (100.0, "2026-12-01", None), NEXT),
                (100.0, [70.0, 80.0], "two offers", (100.0, "2026-01-01", None), (80.0, "2026-12-05", "2026-12-20"), (70.0, "2026-12-08", "2026-12-12"))):
            base, over = A.shelf(rows(*r), TODAY)
            self.assertEqual((base["price_list_rate"], [x["price_list_rate"] for x in over]), (want, offers), why)
        self.assertEqual(A.shelf([], TODAY), ({}, []))

    def test_a_price_that_has_run_out_still_counts(self):
        for r in self.door.rows_of("SELL"):
            del self.door.data["Item Price"][r["name"]]
        self.door.price("SELL", 90.0, frm="2026-01-01", upto="2026-06-30")
        self.door.price("SELL", 100.0, frm="2026-07-01", upto="2026-12-09")
        self.door.price("SELL", 70.0, frm="2026-12-20", upto="2026-12-25")                  # an offer still to come
        what, note = self.yes(60.0)
        self.assertEqual(what, "held")
        self.assertIn("a change of 40.00% from 100.00, the price until 2026-12-09, is above", note)

    def test_the_margin_change_is_measured_from_the_same_price(self):
        self.asked(96.0)
        (r,) = self.door.data[APS.request].values()
        self.assertEqual((r["price_now"], r["margin_change"]), ("80.00", "-180.00"))       # 45 units at 4.00 less, never 16.00 more

    def test_a_price_for_a_later_day_whose_last_save_was_lost_keeps_its_margin_change(self):
        r = self.door.request("Requested", 96.0, effective_from=self.AFTER)
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["margin_change"], "-180.00")
        self.door.req(r).update(workflow_state="IVENDNEXT APS Head Office Approved", modified_by="ho@x")
        real = self.door.update
        with mock.patch.object(self.door, "update", side_effect=lambda dt, *a: real(dt, *a) if dt == "Item Price" else (_ for _ in ()).throw(RuntimeError("lost"))):
            with self.assertRaises(RuntimeError):
                self.app.handle(r)
        self.assertEqual((self.app.handle(r), self.door.req(r)["margin_change"], self.door.req(r)["price_now"]), ("set", "-180.00", "80.00"))

    def test_the_offer_it_ended_stays_on_the_request(self):
        for rate, eff, more in ((96.0, None, " It ended the offer of 80.00 (until 2026-12-20)."), (96.0, self.AFTER, "")):
            self.setUp()
            note = self.yes(rate, effective_from=eff)[1]
            self.assertTrue(note.startswith("Price 96.00 written on SELL from ") and note.endswith(")." + more), note)

    def test_a_waiting_request_saved_again_still_names_the_offer(self):
        self.door.price("SELL", 90.0, frm="2026-01-01", packing_unit=10)
        self.yes(84.0)
        (r,) = self.door.data[APS.request]
        held = self.door.req(r)["service_note"]
        self.assertTrue("It ends the offer of 80.00" in held and "also prices by quantity" in held)
        self.door.req(r).update(modified_by="other@x")
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["service_note"], held)
        self.door.req(r).update(effective_from=self.AFTER, modified_by="other@x")          # as the note asks: the offer runs on
        self.app.handle(r)
        self.assertNotIn("It ends", self.door.req(r)["service_note"])

    def test_the_company_app_says_the_same(self):
        door = FakeDoor(APR)
        door.price("SELL", 100.0), door.price("BUY", 70.0), door.price("SELL", 80.0, frm="2026-12-05", upto="2026-12-20")
        r = door.request("Requested", 110.0)
        A.Applier(door, APR, APP_USER).handle(r)
        self.assertEqual(door.req(r)["service_note"], "A change of 10.00% from 100.00, the price without the offer. It ends the offer of 80.00 (until "
                                                      "2026-12-20). To let it finish, do not approve this yet: ask for Takes effect on to be 2026-12-21.")


class TheApproversRule(Base):
    """What one manager may approve: the rule's store, and what its limit of 0 means."""
    shape = APS

    def yes(self, rate=101.0, **rule):
        self.door.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "user_name": "Ana Ruiz", **{"level": "Store", **rule}}
        r = self.door.request("Store Approved", rate)
        return self.app.handle(r), self.door.req(r).get("service_note") or ""

    def test_a_limit_of_0_is_what_the_rule_says_it_is(self):
        self.assertEqual(self.yes(limit_pct=0.0, zero_limit="Nothing"), ("held", "Waiting for head office: Ana Ruiz's approval rule allows no price change. "
                                                                                 "Head office approves it. A change of 1.00% from 100.00."))
        self.assertEqual(self.yes(limit_pct=0.0, zero_limit="Any change", rate=60.0)[0], "set")

    def test_a_rule_saved_before_it_asked_has_no_limit_as_it_had(self):
        for rule in ({}, {"limit_pct": 0.0}, {"limit_pct": 0.0, "zero_limit": None}, {"limit_pct": 0.0, "zero_limit": ""}):
            self.setUp()
            self.assertEqual(self.yes(rate=60.0, **rule)[0], "set", rule)

    def test_a_limit_above_0_counts_whatever_was_answered_once(self):
        self.assertEqual(self.yes(rate=105.0, limit_pct=5.0, zero_limit="Nothing")[0], "set")          # at the limit is within it
        self.assertEqual(self.yes(rate=150.0, limit_pct=5.0, zero_limit="Any change")[0], "held")

    def test_the_rules_store_is_the_one_store(self):
        self.door.data["POS Profile"] = {n: {**TILL, "name": n, "selling_price_list": pl, "warehouse": w} for n, pl, w in (
            ("Store A", "SELL", "WA"), ("Store A fresh", "SELL", "WA"), ("Store B", "OTHER", "WB"))}
        self.assertEqual(self.yes(limit_pct=0.0)[0], "set")          # a rule with no store: as it was
        rule = lambda at: self.door.data[APS.rule]["manager@x"].update(store=at)                       # noqa: E731
        for at, what in (("Store A", "set"), ("Store A fresh", "set"), ("Store B", "held"), ("Gone", "held")):
            rule(at)
            r = self.door.request("Store Approved", 102.0)
            self.assertEqual(self.app.handle(r), what, at)
        self.assertEqual(self.door.req(r)["service_note"], "Waiting for head office: Ana Ruiz approves for Gone, not for Store A. Head office approves it. A change of 0.00% from 102.00.")

    def test_a_head_office_row_limits_no_store(self):
        self.assertEqual(self.yes(level="Head Office", limit_pct=0.0, zero_limit="Nothing", rate=60.0)[0], "set")

    def test_a_price_by_the_box_alone_is_no_first_price(self):
        del self.door.data["Item Price"]["p001"]
        self.assertEqual(self.yes(limit_pct=5.0)[0], "set")                                            # a true first price
        self.setUp()
        del self.door.data["Item Price"]["p001"]
        self.door.price("SELL", 1200.0, uom="Box")
        self.assertEqual(self.yes(limit_pct=5.0), ("held", "Waiting for head office: the item has a price by the Box only, so the change in percent is not known. "
                                                           "Head office approves it."))
        self.setUp()
        del self.door.data["Item Price"]["p001"]
        self.door.price("SELL", 1200.0, uom="Box", upto="2026-11-30")                                  # the box's own is over
        self.assertEqual(self.yes(limit_pct=5.0)[0], "set")
        self.setUp()
        self.door.price("SELL", 1200.0, uom="Box")                                                     # beside a price of one it changes nothing
        self.assertEqual(self.yes(rate=104.0, limit_pct=5.0)[0], "set")

    def test_a_price_of_0_is_nothing_to_compare_with(self):
        self.door.data["Item Price"]["p001"]["price_list_rate"] = 0.0
        self.door.price("SELL", 1200.0, uom="Box")
        self.assertEqual(self.yes(limit_pct=5.0)[0], "set")

    def test_a_waiting_request_gives_the_change_as_it_is_now(self):
        self.yes(rate=120.0, limit_pct=5.0)
        (r,) = self.door.data[APS.request]
        held = "Waiting for head office: a change of 20.00% is above Ana Ruiz's limit of 5%. Head office approves it."
        self.assertEqual(self.door.req(r)["service_note"], held)
        for rate, more in ((130.0, " As it stands now: a change of 30.00% from 100.00."), (125.0, " As it stands now: a change of 25.00% from 100.00."), (120.0, "")):
            self.door.req(r).update(new_rate=rate, modified_by="manager@x")
            self.assertEqual((self.app.handle(r), self.door.req(r)["service_note"]), ("waiting", held + more))
            n = len(self.door.writes)
            self.app.handle(r)
            self.assertEqual(len(self.door.writes), n)                                                 # said once
        self.assertEqual(len(self.door.rows_of("SELL")), 1)

    def test_a_waiting_request_below_the_floor_gives_the_margin_as_it_is_now(self):
        self.door.data[APS.floor]["Milk"] = {"name": "Milk", "item_group": "Milk", "min_margin_pct": 40}
        r = self.door.request("Store Approved", 110.0)
        self.app.handle(r)
        self.door.req(r).update(new_rate=140.0, modified_by="manager@x")
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["service_note"], "Waiting for head office: the margin 36.36% is below the 40% floor for Milk. Head office approves it. "
                                                           "As it stands now: the margin 50.00%. A change of 40.00% from 100.00.")


class AStyle(Base):
    """An item with variants: the site refuses it a price, so the request says so and nothing is tried again and again."""

    def test_it_is_said_before_the_yes_and_after_it_and_no_price_is_tried(self):
        for shape, states in ((APR, ("Requested", "Approved")), (APS, ("Requested", "Store Approved", "Head Office Approved"))):
            door = FakeDoor(shape)
            door.data["Item"]["MILK"]["has_variants"] = 1
            app = A.Applier(door, shape, APP_USER)
            r = door.request("Requested", 110.0)
            for state in states:
                door.req(r).update(workflow_state=f"{shape.prefix} {state}", modified_by="x@x")
                app.handle(r)
                self.assertEqual(door.req(r)["service_note"], "No price can be set for MILK: it comes in variants, and iVendNext keeps a price for each variant. "
                                                              "Reject this request and raise one for each.", state)
                self.assertEqual((door.rows_of("SELL"), door.req(r)["workflow_state"]), ([], f"{shape.prefix} {state}"))
                self.assertEqual(app.handle(r), "unchanged")


class CompanyRollout(Base):
    def test_the_company_app_sends_nothing_to_head_office_for_a_shared_list(self):
        self.door.data["POS Profile"] = {"Store A": {**TILL, "name": "Store A", "selling_price_list": "SELL", "warehouse": "WA"},
                                         "Store B": {**TILL, "name": "Store B", "selling_price_list": "SELL", "warehouse": "WB"}}
        r = self.door.request("Requested", 110.0)
        self.app.handle(r)
        self.assertEqual(self.door.req(r)["service_note"], "A change of 10.00% from 100.00.")
        self.door.req(r).update(workflow_state="IVENDNEXT APR Approved", modified_by="ho@x")
        self.assertEqual(self.app.handle(r), "set")
        self.assertFalse(any("checked_move" in (w[3] if len(w) > 3 else ()) for w in self.door.writes))   # one write, no mark

    def test_every_till_selling_from_the_list_is_counted(self):
        self.door.data["POS Profile"] = {"Store A": {**TILL, "name": "Store A", "selling_price_list": "SELL"},
                                         "Store B": {**TILL, "name": "Store B", "selling_price_list": "OTHER"}}
        for n, store in (("t1", "Store A"), ("t2", "Store B")):
            self.door.data["Retail Device Trust"][n] = {"name": n, "device_label": n, "status": "Enrolled",
                                                        "outlet_profile": store, "last_contact": f"{TODAY} 07:00:00"}
        r = self.door.request("Approved", 110.0)
        self.app.handle(r)
        self.app.rollout("2026-11-01")
        self.assertEqual((self.door.req(r)["rollout_done"], self.door.req(r)["rollout_waiting"]), (0, 1))

    def test_waiting_tills_are_named_by_store_with_repeats_counted(self):          # the demo-1 walk: 13 "Mac (BYOD)"
        self.assertEqual(A.names([("Store 1", "Mac (BYOD)")] * 3 + [("Store 1", "Till 2"), ("Store 2", "Mac (BYOD)")]),
                         "Store 1: Mac (BYOD) ×3, Till 2; Store 2: Mac (BYOD)")
        self.assertTrue(A.names([(f"S{i:02d}", "T") for i in range(23)]).endswith("S19: T; and 3 more stores"))


class Minutes(FakeDoor):
    """A site with a clock: each save stamps its record, people act between the passes, and a request's saves can be lost
    (they never arrived), land with their answer lost, or be lost on the request alone, its price written."""

    def __init__(self, shape):
        super().__init__(shape)
        self.now, self.waiting, self.cut = f"{TODAY} 09:00:00", [], {}
        self.price("SELL", 100.0), self.price("BUY", 70.0)

    def at(self, clock, on=TODAY):
        self.now = f"{on} {clock}"

    def _save(self, real, dt, key, body, *a):
        kept = {"creation": self.now} if key is None else {}
        whose = (body.get("note") or "").split(",")[0].split(" ")[-1] if dt == "Item Price" else a[0]
        way, left = self.cut.get(whose, ("", 0))
        left = 0 if way == "request" and dt == "Item Price" else left
        if left:
            self.cut[whose] = (way, left - 1)
        if left and way != "landed":
            raise RuntimeError("the save never arrived")
        got = real(dt, *a, body)
        self.data[dt][got["name"]].update(kept, modified=self.now)
        got["modified"] = self.now
        if left:
            raise RuntimeError("the answer was lost")
        return got

    def insert(self, dt, body):
        return self._save(super().insert, dt, None, body)

    def update(self, dt, name, body):
        return self._save(super().update, dt, name, body, name)

    @staticmethod
    def away():
        raise RuntimeError("the save never arrived")

    # -- the people
    def approve(self, rate, clock, on=TODAY, state=None, **k):
        self.at(clock, on)
        r = self.request(state or {APR: "Approved", APS: "Head Office Approved"}[self.shape], rate, price_now="100.00", **k)
        self.data[self.shape.request][r]["modified"] = self.now
        self.waiting.append(r)
        return r

    def by_hand(self, rate, clock, on=TODAY, frm=None):
        """A person's price in Desk: the row in force changed, or a new one from a day."""
        self.at(clock, on)
        n = self.price("SELL", rate, frm=frm, creation=self.now) if frm else A.in_force(self.rows_of("SELL"), on)[0]["name"]
        self.data["Item Price"][n].update(price_list_rate=rate, modified=self.now, modified_by="pricing@x")

    def passes(self, *clocks, on=TODAY):
        """The service's pass at each time: the oldest event first, one that fails left for the next pass."""
        for c in clocks:
            self.at(c, on)
            app, left = A.Applier(self, self.shape, APP_USER), []
            for r in self.waiting:
                try:
                    app.handle(r)
                except RuntimeError:
                    left.append(r)
            self.waiting = left
            app.rollout("2026-11-10")

    def charges(self, on=TODAY):
        """What one unit sells at on a day, as the product picks it."""
        return float(A.in_force([r for r in self.rows_of("SELL") if not A.packed(r)], on)[0]["price_list_rate"])

    def states(self, *names):
        return [self.req(n)["workflow_state"].replace(f"{self.shape.prefix} ", "") for n in names]


class TheNewestApprovedPriceStands(unittest.TestCase):
    """Two approved requests for one item on one day. When only the older one's save failed, its retry put the
    older price back over the newer."""

    LATE = ("09:03:00", "09:04:00", "09:05:00", "09:06:00", "09:07:00", "09:08:00")

    def test_the_older_ones_retry_leaves_the_newer_price(self):
        for shape, by in ((APR, "head office"), (APS, "head office")):
            for way in ("lost", "landed"):
                with self.subTest(shape=shape.prefix, way=way):
                    d = Minutes(shape)
                    old, new = d.approve(110.0, "09:00:10"), d.approve(120.0, "09:00:20")
                    d.cut[old] = (way, 1)
                    d.passes("09:01:00", "09:02:00", "09:03:00")
                    self.assertEqual((d.charges(), d.states(old, new), d.waiting), (120.0, ["Applied", "Applied"], []))
                    self.assertEqual(d.req(old)["service_note"], f"A newer price took its place: 120.00 on SELL, set by request {new}, approved later "
                                                                 f"({TODAY} 09:00). The 110.00 asked for here is not the price: raise a new request if you still want it.")
                    self.assertIn("Price 120.00 written on SELL", d.req(new)["service_note"])
                    self.assertFalse(d.req(old).get("price_set_on"))                  # its price is not on the list: no tills to count

    def test_every_order_of_approvals_passes_and_lost_saves(self):
        """Two and three requests, approved in one minute or a minute apart, each one's saves failing in turn, one to three of
        them: never arrived, landed without an answer, or the request's own alone once its price was written. The price at the end is the last approved one's, everything is finished."""
        seen = 0
        for shape, state in ((APR, "Approved"), (APS, "Head Office Approved"), (APS, "Store Approved")):
            for many in (2, 3):
                for apart in (False, True):
                    for whose in itertools.product(range(4), repeat=many):
                        for way in ("lost", "landed", "request"):
                            d, reqs = Minutes(shape), []
                            for i in range(many):
                                reqs.append(d.approve(110.0 + 10 * i, f"09:0{i if apart else 0}:{10 * (i + 1)}", state=state))
                                d.cut[reqs[-1]] = (way, whose[i])
                                if apart:
                                    d.passes(f"09:0{i}:45")
                            d.passes(*self.LATE, *(f"09:1{i}:00" for i in range(6)))
                            with self.subTest(shape=shape.prefix, state=state, apart=apart, whose=whose, way=way):
                                self.assertEqual((d.charges(), set(d.states(*reqs)), d.waiting), (100.0 + 10 * many, {"Applied"}, []))
                                self.assertEqual([(str(r["valid_from"]), r.get("valid_upto")) for r in d.rows_of("SELL")],
                                                 [("2026-01-01", YESTERDAY), (TODAY, None)])
                            seen += 1
        self.assertEqual(seen, 3 * 2 * 3 * (4 ** 2 + 4 ** 3))

    def test_a_lost_last_step_never_writes_the_older_price_again(self):
        """Both of the store's yeses in one pass: the older one's price and mark are written, its step is lost, and the newer
        one is set a moment later. The step is taken next, and the price stays."""
        d = Minutes(APS)
        old, new = d.approve(101.0, "09:00:10", state="Store Approved"), d.approve(102.0, "09:00:20", state="Store Approved")
        d.lose_next_step = True
        d.passes("09:01:00")
        self.assertEqual((d.states(old, new), d.charges()), (["Store Approved", "Applied"], 102.0))
        d.passes("09:02:00")
        self.assertEqual((d.states(old, new), d.charges(), d.waiting, d.req(old)["checked_move"]), (["Applied", "Applied"], 102.0, [], None))

    def test_a_site_with_both_apps_keeps_the_price_approved_last(self):
        """The other app set its price a moment before this pass, for a request approved before this one, then after it."""
        for theirs, stands in ((f"{TODAY} 09:00:10", 120.0), (f"{TODAY} 09:00:50", 110.0)):
            with self.subTest(stands=stands):
                d = Minutes(APR)
                r = d.approve(120.0, "09:00:30")
                d.price("SELL", 110.0, frm=TODAY, note=f"IVENDNEXT APS r9, approved {theirs}", modified=f"{TODAY} 09:01:00", modified_by="ivendnext_aps@integration.example")
                d.passes("09:01:05")
                self.assertEqual((d.charges(), d.states(r)), (stands, ["Applied"]))

    def test_the_same_on_a_site_still_on_1_3_0_which_keeps_no_mark(self):
        for way in ("lost", "request"):
            with self.subTest(way):
                d = Minutes(APS)
                d.listed = True
                old, new = d.approve(101.0, "09:00:10", state="Store Approved"), d.approve(102.0, "09:00:20", state="Store Approved")
                d.lose_next_step, d.cut[old] = way == "request", ("lost", int(way == "lost"))
                d.passes("09:01:00", "09:02:00", "09:03:00")
                self.assertEqual((d.states(old, new), d.charges(), d.waiting), (["Applied", "Applied"], 102.0, []))

    def test_a_price_corrected_after_a_lost_last_step_is_written(self):
        """The step is lost, the manager corrects the price, and the next save is lost too: the step alone is not taken."""
        d = Minutes(APS)
        r = d.approve(104.0, "09:00:10", state="Store Approved")
        d.lose_next_step = True
        d.passes("09:01:00")
        d.at("09:01:30")
        d.req(r).update(new_rate=106.0, modified=d.now, modified_by="manager@x")
        d.cut[r] = ("lost", 1)
        d.data["Retail Device Trust"]["T1"] = {"name": "T1", "status": "Enrolled", "outlet_profile": "Store A", "last_contact": d.now}   # a count that changes
        d.passes("09:02:00", "09:03:00")
        self.assertEqual((d.charges(), d.states(r), d.waiting), (106.0, ["Applied"], []))

    def test_two_requests_for_the_same_price(self):
        d = Minutes(APR)
        old, new = d.approve(110.0, "09:00:10"), d.approve(110.0, "09:00:20")
        d.cut[old] = ("lost", 1)
        d.passes("09:01:00", "09:02:00")
        self.assertEqual((d.charges(), d.states(old, new)), (110.0, ["Applied", "Applied"]))
        self.assertEqual(d.req(old)["service_note"], f"A newer price took its place: 110.00 on SELL, set by request {new}, approved later ({TODAY} 09:00).")

    def test_a_price_with_four_decimals_saved_again_is_no_change(self):
        d = Minutes(APR)
        d.by_hand(8.3333, "08:00:00")
        r = d.approve(9.0, "09:00:10")
        d.req(r)["price_now"] = "8.333"                                  # as the service writes it: three decimals
        d.by_hand(8.3333, "09:00:30")
        d.passes("09:01:00")
        self.assertEqual((d.charges(), d.states(r)), (9.0, ["Applied"]))

    def test_a_newer_requests_price_changed_by_hand_since_says_both(self):
        d = Minutes(APR)
        old, new = d.approve(110.0, "09:00:10"), d.approve(120.0, "09:00:20")
        d.cut[old] = ("lost", 1)
        d.passes("09:01:00")
        d.by_hand(118.0, "09:01:30")
        d.passes("09:02:00")
        self.assertEqual(d.charges(), 118.0)
        self.assertIn(f"118.00 on SELL, set by request {new}, approved later ({TODAY} 09:00), and saved in Item Price on {TODAY} 09:01.", d.req(old)["service_note"])

    def test_a_request_approved_before_its_figures_were_worked_out(self):
        """Raised and approved while the service was away, so it has no price now: an import that saves the row as it is does not
        close it, and a first price a person added since stands."""
        for added in (False, True):
            with self.subTest(added=added):
                d = Minutes(APR)
                if added:
                    d.data["Item Price"].pop(d.rows_of("SELL")[0]["name"])
                r = d.approve(110.0, "09:00:10")
                d.req(r)["price_now"] = 0
                d.by_hand(105.0 if added else 100.0, "09:30:00", frm=TODAY if added else None)
                d.passes("09:31:00")
                self.assertEqual((d.charges(), d.states(r)), (105.0 if added else 110.0, ["Applied"]))

    def test_a_later_start_day_is_another_price(self):
        for late_first in (True, False):
            with self.subTest(late_first=late_first):
                d = Minutes(APR)
                a = d.approve(110.0, "09:00:10", **({"effective_from": "2026-12-14"} if late_first else {}))
                b = d.approve(120.0, "09:00:20", **({} if late_first else {"effective_from": "2026-12-14"}))
                d.cut[a] = ("lost", 2)
                d.passes("09:01:00", *self.LATE)
                today, then = (120.0, 110.0) if late_first else (110.0, 120.0)
                self.assertEqual((d.charges(), d.charges("2026-12-13"), d.charges("2026-12-14"), d.states(a, b)), (today, today, then, ["Applied", "Applied"]))

    def test_an_approval_the_day_after_is_its_own_day(self):
        d = Minutes(APR)
        a = d.approve(110.0, "23:59:10", on=YESTERDAY)
        d.cut[a] = ("lost", 2)
        d.passes("23:59:30", on=YESTERDAY)
        b = d.approve(120.0, "00:00:10")
        d.passes("00:01:00", "00:02:00", "00:03:00")
        self.assertEqual((d.charges(YESTERDAY), d.charges(), d.states(a, b)), (110.0, 120.0, ["Applied", "Applied"]))

    def test_the_packs_price_is_left_and_two_stores_keep_their_own(self):
        d = Minutes(APS)
        pack = d.price("SELL", 90.0, frm=TODAY, packing_unit=10, modified=f"{TODAY} 09:00:30", modified_by="pricing@x")
        d.price("SELL B", 100.0)
        d.data["Price List"]["SELL B"] = {"name": "SELL B", "currency": "KES"}
        d.data["POS Profile"]["Store B"] = {**TILL, "name": "Store B", "selling_price_list": "SELL B", "warehouse": "WB"}
        old, other, new = d.approve(110.0, "09:00:10"), d.approve(115.0, "09:00:15", store="Store B", price_list="SELL B"), d.approve(120.0, "09:00:20")
        d.cut[old] = d.cut[other] = ("lost", 1)
        d.passes("09:01:00", *self.LATE)
        self.assertEqual((d.charges(), float(d.rows_of("SELL B")[-1]["price_list_rate"]), d.states(old, other, new)), (120.0, 115.0, ["Applied"] * 3))
        self.assertEqual((d.data["Item Price"][pack]["price_list_rate"], d.data["Item Price"][pack]["valid_upto"]), (90.0, None))
        self.assertIn("written on SELL B", d.req(other)["service_note"])

    def test_a_price_a_person_set_since_is_never_written_over(self):
        for shape in (APR, APS):
            for what, frm in (("the row in force changed", None), ("a row of its own from today", TODAY)):
                with self.subTest(shape=shape.prefix, what=what):
                    d = Minutes(shape)
                    r = d.approve(110.0, "09:00:10")
                    d.cut[r] = ("lost", 1)
                    d.passes("09:01:00")
                    d.by_hand(105.0, "09:01:30", frm=frm)
                    rows = d.rows_of("SELL")
                    d.passes("09:02:00", "09:03:00")
                    self.assertEqual((d.charges(), d.rows_of("SELL"), d.states(r), d.waiting), (105.0, rows, ["Applied"], []))
                    self.assertEqual(d.req(r)["service_note"], f"A newer price took its place: 105.00 on SELL, changed in Item Price on {TODAY} 09:01, "
                                                               f"after this request was approved. The 110.00 asked for here is not the price: raise a new request if you still want it.")
                    newer = d.approve(120.0, "09:05:00")                              # approved after the person's: it is the newest
                    d.passes("09:06:00")
                    self.assertEqual((d.charges(), d.states(newer)), (120.0, ["Applied"]))

    def test_the_old_price_put_back_by_hand_is_not_written_over(self):
        """The approved price was written and the request's own save lost; a person sees the price and puts the old one back."""
        for shape in (APR, APS):
            with self.subTest(shape=shape.prefix):
                d = Minutes(shape)
                r, update = d.approve(120.0, "09:00:10"), d.update
                d.update = lambda dt, name, body: d.away() if dt == shape.request else update(dt, name, body)
                d.passes("09:01:00")
                self.assertEqual((d.charges(), d.waiting), (120.0, [r]))
                d.by_hand(100.0, "09:01:30")
                d.update = update
                d.passes("09:02:00", "09:03:00")
                self.assertEqual((d.charges(), d.states(r)), (100.0, ["Applied"]))
                self.assertTrue(d.req(r)["service_note"].startswith("A newer price took its place: 100.00 on SELL, changed in Item Price"))

    def test_a_request_whose_own_save_was_lost_keeps_the_figures_its_approver_read(self):
        d = Minutes(APR)
        r = d.approve(120.0, "09:00:10", margin_change="900.00")
        d.cut[r] = ("landed", 1)
        d.passes("09:01:00", "09:02:00")
        self.assertEqual((d.charges(), d.states(r), d.req(r)["price_now"], d.req(r)["margin_change"]), (120.0, ["Applied"], "100.00", "900.00"))

    def test_a_person_s_price_that_stands_in_no_ones_way(self):
        cases = {"set before the approval": ("08:59:00", TODAY, None, 105.0, 110.0), "the same price as asked for": ("09:01:30", TODAY, None, 110.0, 110.0),
                 "every row saved as it is, by an import": ("09:01:30", TODAY, None, 100.0, 110.0), "before the request's own day": ("09:01:30", TODAY, "2026-12-14", 105.0, 110.0)}
        for what, (clock, on, frm, rate, then) in cases.items():
            with self.subTest(what):
                d = Minutes(APR)
                if clock < "09":
                    d.by_hand(rate, clock)
                r = d.approve(110.0, "09:00:10", effective_from=frm)
                d.cut[r] = ("lost", 1)
                d.passes("09:01:00")
                if clock > "09":
                    d.by_hand(rate, clock, on)
                d.passes("09:02:00")
                self.assertEqual((d.charges(frm or TODAY), d.states(r)), (then, ["Applied"]))
                self.assertIn("Price 110.00 written on SELL", d.req(r)["service_note"])

    def test_an_older_one_withdrawn_after_the_newer_was_set_and_a_newer_one_withdrawn_before(self):
        d = Minutes(APR)
        old, new = d.approve(110.0, "09:00:10"), d.approve(120.0, "09:00:20")
        d.cut[old] = ("lost", 1)
        d.passes("09:01:00")
        d.req(old)["workflow_state"] = "IVENDNEXT APR Rejected"
        d.passes("09:02:00")
        self.assertEqual((d.charges(), d.states(old, new), d.waiting), (120.0, ["Rejected", "Applied"], []))
        d = Minutes(APR)
        old, new = d.approve(110.0, "09:00:10"), d.approve(120.0, "09:00:20")
        d.cut[old] = d.cut[new] = ("lost", 1)
        d.passes("09:01:00")
        d.req(new)["workflow_state"] = "IVENDNEXT APR Rejected"
        d.passes("09:02:00")
        self.assertEqual((d.charges(), d.states(old, new), d.waiting), (110.0, ["Applied", "Rejected"], []))

    def test_an_older_store_yes_is_finished_not_sent_to_head_office_on_the_newer_price(self):
        """Its change was within the manager's limit; against the newer price it would read far over it, and wait for ever."""
        d = Minutes(APS)
        d.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 5}
        old, new = d.approve(104.0, "09:00:10", state="Store Approved"), d.approve(150.0, "09:00:20")
        d.cut[old] = ("lost", 1)
        d.passes("09:01:00", "09:02:00")
        self.assertEqual((d.charges(), d.states(old, new)), (150.0, ["Applied", "Applied"]))
        self.assertTrue(d.req(old)["service_note"].startswith("A newer price took its place: 150.00"))

    def test_one_that_waits_for_head_office_still_waits(self):
        d = Minutes(APS)
        d.data[APS.rule]["manager@x"] = {"name": "manager@x", "user": "manager@x", "level": "Store", "limit_pct": 5}
        old = d.approve(110.0, "09:00:10", state="Store Approved")
        d.passes("09:01:00")
        new = d.approve(120.0, "09:02:00")
        d.waiting.append(old)
        d.passes("09:03:00")
        self.assertEqual((d.charges(), d.states(old, new)), (120.0, ["Store Approved", "Applied"]))
        d.at("09:04:00")                                     # head office says yes to it now: that is the newest approval
        d.req(old).update(workflow_state="IVENDNEXT APS Head Office Approved", modified=d.now, modified_by="ho@x")
        d.waiting.append(old)
        d.passes("09:05:00")
        self.assertEqual((d.charges(), d.states(old)), (110.0, ["Applied"]))

    def test_a_row_the_service_itself_ended_since_is_no_newer_price(self):
        """The price went from 100 to 105 after the request was raised; the pass that lost its save set another one for Monday,
        which ended the row of 105."""
        d = Minutes(APR)
        d.by_hand(105.0, "08:59:00")
        old, later = d.approve(110.0, "09:00:10"), d.approve(120.0, "09:00:20", effective_from="2026-12-14")
        d.cut[old] = ("lost", 1)
        d.passes("09:01:00", "09:02:00")
        self.assertEqual((d.charges(), d.charges("2026-12-14"), d.states(old, later)), (110.0, 120.0, ["Applied", "Applied"]))

    def test_a_price_the_service_wrote_before_this_version_is_written_over_as_before(self):
        d = Minutes(APR)
        d.price("SELL", 105.0, frm=TODAY, note="IVENDNEXT APR r9", modified=f"{TODAY} 09:30:00", modified_by=APP_USER)
        r = d.approve(110.0, "09:31:00")
        d.passes("09:32:00")
        self.assertEqual((d.charges(), d.states(r)), (110.0, ["Applied"]))


class ReplacedTills(Base):
    def till(self, name, seen, store="Store A"):
        self.door.data["Retail Device Trust"][name] = {"name": name, "device_label": name, "status": "Enrolled", "outlet_profile": store, "last_contact": seen}

    def counted(self, r):
        self.app.rollout("2026-11-09")                                   # as ``app.Service.one`` asks on 10 December
        return tuple(self.door.req(r)[k] for k in ("rollout_done", "rollout_waiting", "rollout_detail"))

    def test_a_till_not_in_touch_for_thirty_days_is_left_out_and_said(self):
        r = self.door.request("Approved", 110.0)
        self.app.handle(r)
        self.till("Till 1", f"{TODAY} 23:00:00"), self.till("Till 2", "2026-11-20 08:00:00")
        for n in range(3):
            self.till(f"Old {n}", "2026-06-01 08:00:00")
        self.assertEqual(self.counted(r), (1, 1, "Store A: Till 2; 3 tills at Store A not in touch for 30 days are not counted"))
        self.till("Till 2", f"{TODAY} 23:10:00")
        self.assertEqual(self.counted(r), (2, 0, "3 tills at Store A not in touch for 30 days are not counted"))
        self.till("Old 0", f"{TODAY} 23:20:00")                          # out of its drawer: counted again
        self.assertEqual(self.counted(r), (3, 0, "2 tills at Store A not in touch for 30 days are not counted"))
        self.till("Old 1", None), self.door.data["Retail Device Trust"].pop("Old 2")
        self.assertEqual(self.counted(r), (3, 0, "1 till at Store A not in touch for 30 days is not counted"))
        self.door.data["Retail Device Trust"].pop("Old 1")
        self.assertEqual(self.counted(r), (3, 0, ""))
        for n in "BCDE":
            self.door.data["POS Profile"][f"Store {n}"] = {**TILL, "name": f"Store {n}", "selling_price_list": "SELL"}
            self.till(f"Old {n}", "2026-06-01 08:00:00", store=f"Store {n}")
        self.assertEqual(self.counted(r), (3, 0, "4 tills at Store B, Store C, Store D and 1 more not in touch for 30 days are not counted"))


class TaxInThePrice(Base):
    """The margin is worked out on the price without its tax: the cost has none. R26.90 on R17.93 (the South African demo
    chain, 20 December) read 33.35%; without the 15% in the price it is 23.35%."""

    def setUp(self):
        super().setUp()
        self.door.data["Item Price"].clear()
        self.door.price("SELL", 24.90)
        self.door.price("BUY", 17.93)
        self.door.taxed.clear()

    def raised(self, rate=26.90, state="Requested"):
        r = self.door.request(state, rate)
        self.app = A.Applier(self.door, self.shape, APP_USER)      # a pass of its own, as each minute's is
        self.app.handle(r)
        row = self.door.req(r)
        return row.get("margin_pct"), row.get("margin_change"), row.get("service_note")

    def test_the_stores_tax_in_the_price_is_taken_out(self):
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.assertEqual(self.raised(), ("23.35", "78.26", "A change of 8.03% from 24.90. The margin is without the 15% tax "
                                                           "in the price."))     # (26.90 - 24.90) / 1.15 x 45

    def test_a_zero_rated_item_on_the_same_list_keeps_its_whole_price(self):
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.door.item_taxes["MILK"] = {"VAT": 0.0}
        self.assertEqual(self.raised(), ("33.35", "90.00", "A change of 8.03% from 24.90."))

    def test_the_items_own_rate_wins_over_the_stores(self):
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.door.item_taxes["MILK"] = {"VAT": 5}
        self.assertEqual(self.raised()[:2], ("30.01", "85.71"))

    def test_a_list_without_tax_in_it_reads_as_before(self):
        self.door.sale([("VAT", 15.0, 0, 0)])
        self.assertEqual(self.raised(), ("33.35", "90.00", "A change of 8.03% from 24.90."))
        self.assertEqual(self.door.asked, [])                    # nothing more to ask

    def test_a_store_that_charges_no_tax_reads_as_before(self):
        self.door.sale([], header=None)
        self.door.data["POS Profile"]["Store A"]["taxes_and_charges"] = None
        self.assertEqual(self.raised()[:2], ("33.35", "90.00"))

    def test_an_item_with_no_tax_set_where_only_items_name_taxes(self):
        # the store has no tax rows of its own; another item's template put 15% on the sale
        self.door.sale([("VAT", 15.0, 1, 1)], lines={"MILK": {}, "SOAP": {"VAT": 15}})
        self.assertEqual(self.raised()[:2], ("33.35", "90.00"))

    def test_the_stores_fallback_tax_is_read_from_the_items_last_sale(self):
        self.door.sale([("VAT", 15.0, 1, 1)], lines={"MILK": {"VAT": 15}})
        self.assertEqual(self.raised()[:2], ("23.35", "78.26"))
        self.door.sale([("VAT", 15.0, 1, 1)], lines={"MILK": {}}, category="Exempt")     # an exempt customer's is not it
        self.assertEqual(self.raised()[:2], ("23.35", "78.26"))

    def test_a_sale_of_untaxed_items_alone_says_nothing_of_the_tax(self):
        # a store with no tax rows of its own: a bag sold alone carries none, and the tax is still in the other prices
        self.door.data["POS Profile"]["Store A"]["taxes_and_charges"] = None
        self.door.item_taxes["MILK"] = {"VAT": 15}
        self.door.sale([("VAT", 15.0, 1, 1)], header=None)
        self.door.sale([], header=None)
        self.assertEqual(self.raised()[:2], ("23.35", "78.26"))
        self.door.taxed.pop(0)                                   # and before any taxed sale, the tax is not read as none
        self.assertIn("no sale yet shows whether these prices include tax", self.raised()[2])
        self.assertIsNone(self.raised()[0])

    def test_two_taxes_in_the_price_both_come_out(self):
        self.door.sale([("CGST", 9.0, 1, 1), ("SGST", 9.0, 1, 1)])
        self.door.item_taxes["MILK"] = {"CGST": 9, "SGST": 9, "IGST": "N/A"}
        self.assertEqual(self.raised()[0], "21.35")              # 26.90 / 1.18 = 22.80

    def test_a_tax_that_goes_by_the_price_is_read_at_each_price(self):
        self.door.sale([("GST", 18.0, 1, 1)])
        self.door.item_taxes["MILK"] = lambda rate: {"GST": 18 if rate > 25 else 5}
        self.assertEqual(self.raised()[:2], ("21.35", "-41.30"))     # 22.80 at 18% against 23.71 at 5%, 45 units

    def test_a_tax_that_cannot_be_read_is_said_never_guessed(self):
        unread = "The margin could not be worked out without tax: "
        self.assertEqual(self.raised(), (None, None, "A change of 8.03% from 24.90. " + unread +
                                         "no sale yet shows whether these prices include tax. Check it by hand before you approve."))
        self.door.sale([("VAT", 15.0, 1, 1)])
        self.assertIn(unread + "the item names no tax and has not been sold yet.", self.raised()[2])
        self.door.item_taxes["MILK"] = RuntimeError("417 ValidationError on ivendnext_mpos.api.v1.get_item_details")
        self.assertIn(unread + "iVendNext did not give the item's tax.", self.raised()[2])
        self.door.sale([("LEVY", 5.0, 1, 0), ("VAT", 15.0, 1, 0, "On Previous Row Total")])
        self.assertIn(unread + "a tax in the price is worked out on another tax.", self.raised()[2])
        self.door.sale([("VAT", 15.0, 1, 0), ("CITY", 2.0, 0, 0)])
        self.door.item_taxes["MILK"] = {"OTHER": 15}
        self.assertIn(unread + "some of the store's taxes are in the price and some are added to it.", self.raised()[2])

    def test_an_item_with_no_cost_says_it_has_no_margin(self):
        self.door.data["Item Price"] = {k: r for k, r in self.door.data["Item Price"].items() if r["price_list"] != "BUY"}
        self.assertEqual(self.raised(), (None, None, "A change of 8.03% from 24.90. " + NO_COST))
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.assertEqual(self.raised(), (None, "78.26", "A change of 8.03% from 24.90. " + NO_COST))

    def test_a_tax_read_at_one_price_only_shows_no_margin(self):
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.door.item_taxes["MILK"] = lambda rate: {"VAT": 15} if rate > 25 else RuntimeError("417 ValidationError")
        self.assertEqual(self.raised()[:2], (None, None))

    def test_a_return_or_a_cancelled_sale_is_never_the_one_read(self):
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.door.sale([("VAT", 5.0, 1, 0)], is_return=1)
        self.door.sale([("VAT", 5.0, 1, 0)], docstatus=2)
        self.door.data["POS Profile"]["Store A"]["tax_category"] = "Standard"
        self.assertEqual(self.raised()[0], "23.35")
        self.assertEqual(self.door.asked[0], ("MILK", "26.9", "Co", "WA", "Standard"))

    def test_a_site_that_does_not_answer_is_tried_again(self):
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.door.item_taxes["MILK"] = RuntimeError("unreachable: timed out")
        with self.assertRaises(RuntimeError):
            self.raised()

    def test_an_approved_price_is_written_even_when_its_tax_cannot_be_read(self, state="Approved"):
        self.raised(state=state)
        self.assertEqual(self.door.rows_of("SELL")[-1]["price_list_rate"], "26.90")
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.door.item_taxes["MILK"] = RuntimeError("500 on ivendnext_mpos.api.v1.get_item_details")
        self.assertIn("Price 27.50 written", self.raised(27.50, state)[2])

    def test_stores_of_one_list_taxed_differently_read_the_highest(self):
        self.door.data["POS Profile"]["Store B"] = {**TILL, "name": "Store B", "selling_price_list": "SELL", "warehouse": "WB",
                                                    "taxes_and_charges": "VAT 20"}
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.assertEqual(self.raised()[0], "23.35")              # Store B has sold nothing yet
        self.door.sale([("VAT", 20.0, 1, 0)], store="Store B", header="VAT 20")
        margin, _, note = self.raised()
        self.assertEqual(margin, "20.01")
        self.assertIn("without the 20% tax", note)

    def test_each_stores_own_fallback_tax_is_read_in_one_call(self):
        for i, pc in ((0, 15), (1, 20), (2, 15)):
            self.door.data["POS Profile"][f"H{i}"] = {**TILL, "name": f"H{i}", "selling_price_list": "SELL", "warehouse": f"W{i}",
                                                      "taxes_and_charges": None}
            self.door.sale([("VAT", pc, 1, 1)], store=f"H{i}", header=None, lines={"MILK": {"VAT": pc}})
        del self.door.data["POS Profile"]["Store A"]
        self.assertEqual(self.raised()[0], "20.01" if self.shape is APR else None)      # the store app asks its own store

    def test_stores_taxed_alike_are_read_once(self):
        for i in range(30):
            self.door.data["POS Profile"][f"S{i}"] = {**TILL, "name": f"S{i}", "selling_price_list": "SELL", "warehouse": f"W{i}"}
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.raised()
        self.assertEqual(len(self.door.asked), 2)                # the new price and the price now

    def test_a_list_no_till_sells_from_is_read_from_its_desk_invoices(self):
        self.door.data["POS Profile"].clear()
        self.door.sale([("VAT", 15.0, 1, 0)], doctype="Sales Invoice", selling_price_list="SELL", is_consolidated=0,
                       set_warehouse="WD")
        self.assertEqual(self.raised()[0], "23.35")
        self.assertEqual(self.door.asked[0][2:], ("Co", "WD", None))


class TaxAtTheFloor(TaxInThePrice):
    """The same figures in the store app, and the floor that reads them."""
    shape = APS

    def test_stores_of_one_list_taxed_differently_read_the_highest(self):
        """In the store app the request's own store decides, whatever another store is taxed."""
        self.door.data["POS Profile"]["Store B"] = {**TILL, "name": "Store B", "selling_price_list": "SELL", "warehouse": "WB",
                                                    "taxes_and_charges": "VAT 20"}
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.door.sale([("VAT", 20.0, 1, 0)], store="Store B", header="VAT 20")
        self.assertEqual(self.raised()[0], "23.35")

    def test_an_approved_price_is_written_even_when_its_tax_cannot_be_read(self):
        super().test_an_approved_price_is_written_even_when_its_tax_cannot_be_read("Head Office Approved")

    def floor(self, pc):
        self.door.data[APS.floor]["f"] = {"name": "f", "item_group": "Dairy", "min_margin_pct": pc}

    def test_a_margin_that_passed_only_with_tax_in_it_goes_to_head_office(self):
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.floor(25)
        self.assertEqual(self.raised()[2], "Goes to head office: the margin 23.35% is below the 25% floor for Dairy. Head office "
                         "approves it. A change of 8.03% from 24.90. The margin is without the 15% tax in the price.")
        self.floor(23.35)
        self.assertNotIn("Goes to head office", self.raised()[2])

    def test_a_store_yes_given_on_the_old_figure_is_checked_again_and_held(self):
        # worked out by the earlier service, still open across the deploy: the store's yes is judged on the new figure
        self.door.sale([("VAT", 15.0, 1, 0)])
        self.floor(25)
        r = self.door.request("Store Approved", 26.90, margin_pct="33.35", service_note="A change of 8.03% from 24.90.")
        self.assertEqual(self.app.handle(r), "held")
        self.assertEqual((self.door.req(r)["margin_pct"], self.door.req(r)["service_note"]),
                         ("23.35", "Waiting for head office: the margin 23.35% is below the 25% floor for Dairy. Head office "
                                   "approves it. A change of 8.03% from 24.90. The margin is without the 15% tax in the price."))
        self.assertEqual(len(self.door.rows_of("SELL")), 1)

    def test_a_tax_that_cannot_be_read_goes_to_head_office_where_there_is_a_floor(self):
        self.assertNotIn("Goes to head office", self.raised()[2])
        self.floor(25)
        self.assertTrue(self.raised()[2].startswith("Goes to head office: Dairy has a 25% floor and the margin is not known. "
                                                    "Head office approves it."))


class Arithmetic(unittest.TestCase):
    def test_the_margin_is_on_the_selling_price(self):
        self.assertEqual(A.margin_pct(A.D(100), A.D(75)), A.D("25.00"))
        self.assertIsNone(A.margin_pct(A.D(100), None))
        self.assertIsNone(A.margin_pct(A.D(0), A.D(1)))

    def test_twelve_and_a_half_is_twelve_fifty(self):
        self.assertTrue(A.same(12.5, "12.50"))
        self.assertTrue(A.same(0, None))                  # the site keeps 0 for a figure left blank
        self.assertFalse(A.same(None, 0))


class Hosted(unittest.TestCase):
    """The hosted entry (``applier/app.py``): its settings, its two routes, a retailer with no key yet."""

    def setUp(self):
        import tempfile
        import app as H  # noqa: PLC0415
        import shops  # noqa: PLC0415
        self.H, self.tmp = H, tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        self.conf = {"IVN_LIBRARY_APP": "ivendnext_aps", "APR_PREFIX": "IVENDNEXT APS", "APR_STORES": "1",
                     "PP_STATE": os.path.join(self.tmp, "state")}

    def test_it_refuses_to_start_without_its_prefix(self):
        with self.assertRaises(SystemExit):
            self.H.Service({"IVN_LIBRARY_APP": "ivendnext_aps"}, store=self.store)

    def test_the_store_app_takes_the_store_shape(self):
        svc = self.H.Service(self.conf, store=self.store)
        self.assertEqual((svc.shape.stores, sorted(svc.shape.apply_from)),
                         (True, ["IVENDNEXT APS Head Office Approved", "IVENDNEXT APS Store Approved"]))
        self.assertFalse(self.H.Service(dict(self.conf, APR_STORES="", APR_PREFIX="IVENDNEXT APR"), store=self.store).shape.stores)

    def test_health_answers_and_nothing_else_does(self):
        svc = self.H.Service(self.conf, store=self.store)
        self.assertEqual(self.H.handle(svc, "GET", "/health", {}, b""), (200, {"ok": 1}))
        self.assertEqual(self.H.handle(svc, "GET", "/", {}, b"")[0], 404)
        self.assertEqual(self.H.handle(svc, "POST", "/apply", {}, b"")[0], 404)

    def test_a_retailer_with_no_key_yet_is_named_and_its_claim_freed(self):
        self.store.put("a.example", {"url": "https://a.example", "secrets": {}})
        out = self.H.Service(self.conf, store=self.store).pass_all(60)
        self.assertEqual(out, {"a.example": {"state": "no_user"}})
        self.assertEqual(self.store.sites(), ["a.example"])

    def many(self, doors: dict, conf=None):
        """The hosted service over ``{site: its door}``, each with an event for every one of its price requests."""
        for n in doors:
            self.store.put(n, {"url": n, "secrets": {"user:x@y": "k:s"}})
        svc = self.H.Service(conf or self.conf, store=self.store, apis=lambda record: doors[record["url"]])

        class Feed:
            def __init__(self, door):
                self.door, self.marked = door, door.__dict__.setdefault("marked", set())

            def events(self, limit=100, page=None):
                got = [n for n in self.door.data[svc.shape.request] if n not in self.marked]
                return [{"id": n, "event": "saved", "doc_type": svc.shape.request, "doc_name": n} for n in got[:limit]], "more" if len(got) > limit else None, len(got)

            def backlog(self):
                return 0

            def done(self, ids):
                self.marked.update(ids)
                return len(ids)

            def failed(self, id_, note):
                pass
        for at, name, new in ((self.H, "Door", lambda api: api), (self.H.F, "DoorFeed", Feed)):
            patch = mock.patch.object(at, name, new)
            patch.start()
            self.addCleanup(patch.stop)
        return svc

    @staticmethod
    def shop(shape):
        door = FakeDoor(shape)
        door.me = lambda: APP_USER
        door.price("SELL", 100.0)
        door.price("BUY", 70.0)
        return door

    def test_sites_that_do_not_answer_hold_up_no_other(self):
        """Two sites take their first call and say nothing until the third retailer's pass is over. A pass that starts meanwhile
        serves the third again and leaves those two alone."""
        over, waited, good, feed = threading.Event(), [], self.shop(APS), self.H.F
        r = good.request("Head Office Approved", 104.0)

        class Silent:
            def me(self):
                waited.append(over.wait(10))
                raise feed.FeedError("unreachable: timed out")
        svc = self.many({"a.example": Silent(), "b.example": Silent(), "c.example": good})
        out, delete = {}, self.store.delete
        gone = threading.Event()

        def released(name):
            delete(name)
            if name == "pass|c.example":
                gone.set()
        self.store.delete = released
        first = threading.Thread(target=lambda: out.update(svc.pass_all(60)))
        first.start()
        self.assertTrue(gone.wait(5), "the third retailer waited for the two that do not answer")
        self.assertEqual([(x["price_list_rate"], x["valid_from"]) for x in good.rows_of("SELL")], [(100.0, "2026-01-01"), ("104.00", TODAY)])
        self.assertEqual(good.req(r)["workflow_state"], APS.applied)
        self.assertEqual(sorted(svc.pass_all(60)), ["c.example"])
        over.set()
        first.join()
        self.assertEqual((waited, sorted(out), out["a.example"]), ([True, True], ["a.example", "b.example", "c.example"], {"error": "FeedError: unreachable: timed out"}))
        self.assertFalse([k for k in json.load(open(self.store.path)) if "|" in k])

    def test_one_retailers_trouble_stops_no_other(self):
        """A fault nobody foresaw: the table that does not give one retailer's record."""
        good, get = self.shop(APS), self.store.get
        r = good.request("Head Office Approved", 104.0)
        svc = self.many({"a.example": self.shop(APS), "b.example": good})
        self.store.get = lambda site: get(site) if site != "a.example" else {}["the table did not answer"]
        self.assertEqual(svc.pass_all(60)["a.example"], {"error": "KeyError"})
        self.assertEqual(good.req(r)["workflow_state"], APS.applied)
        self.assertFalse([k for k in json.load(open(self.store.path)) if "|" in k])

    def test_a_pass_stopped_in_a_long_load_keeps_what_it_did(self):
        """The function's time ends in the middle of fifty new requests, each time after thirty. Another copy, with an empty folder,
        goes on after the pages that were finished, so the approved price behind them is written."""
        door = self.shop(APS)
        for n in range(50):
            door.request("Requested", 101.0 + n)
        r, handle, done = door.request("Head Office Approved", 104.0), A.Applier.handle, []

        class Stopped(BaseException):
            pass

        def until(app, name):
            if len(done) == 30:
                raise Stopped
            done.append(name)
            return handle(app, name)
        with mock.patch.object(A.Applier, "handle", until):
            for copy in range(3):
                done.clear()
                svc = self.many({"a.example": door}, dict(self.conf, PP_STATE=os.path.join(self.tmp, f"copy{copy}")))
                with contextlib.suppress(Stopped):
                    svc.pass_all(300)
        self.assertEqual((door.req(r)["workflow_state"], len(door.marked)), (APS.applied, 51))

    def test_a_site_that_answers_too_late_gets_its_price_once(self):
        """The site takes too long over the price, and then says nothing more: whether that save landed or not, the next pass leaves one."""
        cases = {f"{'landed' if landed else 'lost'}-{state[0].lower()}.example": (landed, f"IVENDNEXT APS {state}") for landed in (True, False) for state in ("Head Office Approved", "Store Approved")}
        doors = {site: self.shop(APS) for site in cases}
        asked = {site: doors[site].request(state.removeprefix("IVENDNEXT APS "), 104.0) for site, (_, state) in cases.items()}

        def gone(*a, **k):
            raise self.H.F.FeedError("unreachable: timed out")

        def slow(site, *a):
            door = doors[site]
            if cases[site][0]:
                FakeDoor.insert(door, *a)
            door.rows = door.doc = door.update = door.insert = gone
            gone()
        svc = self.many(doors)
        for site, door in doors.items():
            door.insert = functools.partial(slow, site)
        svc.pass_all(60)
        for site, (landed, state) in cases.items():
            door = doors[site]
            self.assertEqual((len(door.rows_of("SELL")), door.req(asked[site])["workflow_state"]), (2 if landed else 1, state))
            for f in ("rows", "doc", "update", "insert"):
                del door.__dict__[f]
        svc.pass_all(60)
        for site, door in doors.items():
            self.assertEqual([(x["price_list_rate"], x["valid_from"], x.get("valid_upto")) for x in door.rows_of("SELL")],
                             [(100.0, "2026-01-01", YESTERDAY), ("104.00", TODAY, None)], site)
            self.assertEqual(door.req(asked[site])["workflow_state"], APS.applied)


class _WhatLeaves:
    """A price made for one customer, one supplier or one lot beside each general one: every figure as without them, and none
    of them, and no customer's name, in any answer the service gets. A supplier's cost is a cost, without the supplier's name."""

    NAMES = ("Acacia Hotel", "Baobab Cafe", "Coastal Dairies", "LOT-7", "Walk-in customer", "cashier@store.example", "ACACIA-REF")
    THEIRS = (61.01, 62.02, 63.03, 41.01, 43.03)

    def setUp(self):
        super().setUp()
        d = self.door
        d.data["Item"]["MILK"].update(uoms=[{"uom": "Nos", "conversion_factor": 1}, {"uom": "Case", "conversion_factor": 12}],
                                      customer_items=[{"customer_name": "Acacia Hotel", "ref_code": "ACACIA-REF"}],
                                      supplier_items=[{"supplier": "Coastal Dairies"}])
        d.data["POS Profile"]["Store A"].update(customer="Walk-in customer", applicable_for_users=[{"user": "cashier@store.example"}])

    def theirs(self):
        """Each one newer than the general price, so it would be the price in force if it were taken."""
        d = self.door
        return [d.price("SELL", 61.01, frm="2026-12-01", customer="Acacia Hotel"), d.price("SELL", 62.02, frm="2026-12-01", customer="Baobab Cafe"),
                d.price("SELL", 63.03, frm="2026-12-01", batch_no="LOT-7"), d.price("SELL", 64.04, frm="2026-12-01", supplier="Coastal Dairies"),
                d.price("BUY", 41.01, frm="2026-12-01", customer="Acacia Hotel"), d.price("BUY", 43.03, frm="2026-12-01", batch_no="LOT-7")]

    def nothing_of_theirs_left(self):
        said = json.dumps(self.door.left)
        self.assertEqual([n for n in (*self.NAMES, *map(str, (*self.THEIRS, 64.04))) if n in said], [])

    def raised(self, rate=110.0, **k):
        r = self.door.request("Requested", rate, **k)
        self.app.handle(r)
        return {k: self.door.req(r).get(k) for k in (*A.FIGURES, "service_note")}

    def test_every_figure_is_as_it_is_without_them_and_none_of_them_leaves(self):
        before = self.raised()
        self.assertEqual((before["price_now"], before["cost"], before["margin_pct"]), ("100.00", "70.00", "36.36"))
        self.theirs()
        self.door.left.clear()
        self.assertEqual(self.raised(), before)
        self.nothing_of_theirs_left()

    def test_a_suppliers_cost_is_kept_and_the_supplier_is_not_named(self):
        self.theirs()
        self.door.price("BUY", 66.0, frm="2026-12-02", supplier="Coastal Dairies")
        got = self.raised()
        self.assertEqual((got["cost"], got["margin_pct"]), ("66.00", "40.00"))
        self.nothing_of_theirs_left()

    def test_only_a_customers_price_on_the_list_is_no_price_now(self):
        del self.door.data["Item Price"]["p001"]
        self.theirs()
        self.assertIsNone(self.raised()["price_now"])
        self.nothing_of_theirs_left()

    def test_a_price_that_starts_later_or_has_ended_beside_theirs(self):
        self.theirs()
        self.door.price("SELL", 95.0, frm="2026-12-02", upto="2026-12-09")
        self.door.price("SELL", 65.05, frm="2026-12-20", customer="Baobab Cafe")
        self.door.price("SELL", 105.0, frm="2026-12-20")
        self.assertEqual(self.raised()["price_now"], "100.00")
        self.nothing_of_theirs_left()

    def test_the_price_is_written_and_theirs_are_left_as_they_were(self):
        theirs = self.theirs()
        was = {n: dict(self.door.data["Item Price"][n]) for n in theirs}
        r = self.door.request(self.YES, 110.0)
        self.assertEqual(self.app.handle(r), "set")
        self.assertEqual({n: self.door.data["Item Price"][n] for n in theirs}, was)
        self.assertEqual([(x["price_list_rate"], x["valid_from"], x.get("valid_upto")) for x in self.door.rows_of("SELL")
                          if x["name"] not in theirs], [(100.0, "2026-01-01", "2026-12-09"), ("110.00", TODAY, None)])
        self.nothing_of_theirs_left()

    def test_an_item_with_no_other_unit_and_one_the_site_does_not_give(self):
        self.door.data["Item"]["MILK"]["uoms"] = []
        self.assertEqual(self.app.item("MILK"), {"stock_uom": "Nos", "item_group": "Milk", "has_variants": None, "uoms": [{"uom": None, "conversion_factor": None}]})
        self.assertEqual((self.app.item("GONE"), self.app.store(None), self.app.store("Gone")), ({}, {}, {}))
        self.assertEqual(self.raised()["cost"], "70.00")


class WhatLeavesInTheCompanyApp(_WhatLeaves, Base):
    YES = "Approved"


class WhatLeavesInTheStoreApp(_WhatLeaves, Base):
    shape, YES = APS, "Store Approved"


class _AStepOfTheRetailersOwn:
    """The retailer's administrator adds a step before the app's own yes (*Area manager checked*), in the Workflow Builder: a
    request waiting there is open and the retailer's, so the service leaves it alone; taken on, it ends as any other does."""

    OWN = "Area manager checked"

    def waiting(self, rate, **k):
        r = self.door.request("Requested", rate, **k)
        self.app.handle(r)
        self.door.req(r).update(workflow_state=self.OWN, modified_by="area@x")
        return r

    def test_a_request_waiting_there_is_left_alone_and_the_next_one_is_worked_out(self):
        r = self.waiting(110.0)
        was, writes = dict(self.door.req(r)), len(self.door.writes)
        for _ in range(3):
            self.assertEqual(self.app.handle(r), "nothing")
        self.app.rollout("2026-11-01")
        self.assertEqual((self.door.req(r), len(self.door.writes)), (was, writes))
        self.assertEqual(self.door.rows_of("SELL")[-1]["price_list_rate"], 100.0)           # no price before the app's own yes
        other = self.door.request("Requested", 120.0)
        self.app.handle(other)
        self.assertEqual((self.door.req(other)["price_now"], self.door.req(other)["margin_pct"]), ("100.00", "41.67"))

    def test_a_step_after_the_last_one_keeps_the_tills_counted_and_the_price_as_it_is(self):
        d = self.door
        d.data["Retail Device Trust"]["T1"] = {"name": "T1", "status": "Enrolled", "device_label": "Till 1", "outlet_profile": "Store A",
                                               "last_contact": "2026-12-01 08:00:00"}
        r = d.request(self.YES, 110.0)
        self.assertEqual(self.app.handle(r), "set")
        self.app.rollout("2026-11-01")
        self.assertEqual((d.req(r)["rollout_done"], d.req(r)["rollout_waiting"]), (0, 1))
        d.req(r).update(workflow_state="Shelf label checked", modified_by="clerk@x")       # the retailer's own, after Price set
        rows = d.rows_of("SELL")
        self.assertEqual(self.app.handle(r), "nothing")
        d.data["Retail Device Trust"]["T1"]["last_contact"] = f"{TODAY} 23:00:00"
        self.app.rollout("2026-11-01")
        self.assertEqual((d.req(r)["rollout_done"], d.req(r)["rollout_waiting"], d.req(r)["workflow_state"]), (1, 0, "Shelf label checked"))
        self.assertEqual(d.rows_of("SELL"), rows)

    def test_taken_on_it_ends_as_one_that_never_waited_there(self):
        ends = []
        for own in (False, True):
            self.setUp()
            r = self.waiting(110.0) if own else self.door.request("Requested", 110.0)
            self.app.handle(r)
            self.door.req(r).update(workflow_state=f"{self.shape.prefix} {self.YES}", modified_by="manager@x")
            self.assertEqual(self.app.handle(r), "set")
            ends.append(({k: self.door.req(r).get(k) for k in (*A.FIGURES, "workflow_state")},
                         [(x["price_list_rate"], x["valid_from"], x.get("valid_upto")) for x in self.door.rows_of("SELL")]))
        self.assertEqual(ends[0], ends[1])


class AnOwnStepInTheCompanyApp(_AStepOfTheRetailersOwn, Base):
    YES = "Approved"


class AnOwnStepInTheStoreApp(_AStepOfTheRetailersOwn, Base):
    shape, YES = APS, "Store Approved"

    def test_its_yes_is_still_checked_for_the_floor(self):
        self.door.data[APS.floor]["Milk"] = {"name": "Milk", "item_group": "Milk", "min_margin_pct": 40}
        r = self.waiting(110.0)                                                             # 36.36%, under the 40% floor
        self.door.req(r).update(workflow_state="IVENDNEXT APS Store Approved", modified_by="manager@x")
        self.assertEqual(self.app.handle(r), "held")
        self.assertTrue(self.door.req(r)["service_note"].startswith(A.WAIT))
        self.assertEqual(self.door.rows_of("SELL")[-1]["price_list_rate"], 100.0)


class Addresses(unittest.TestCase):
    """The service's own reads, as sent: a retailer's site refuses a request line over 4,094 bytes."""

    def test_the_longest_names_fit(self):
        import app
        sent = []

        class Api:
            def call(self, method, path, params=None, body=None):
                sent.append(len(f"{method} {path}?{app.urllib.parse.urlencode(params or {})} HTTP/1.1"))
                return {"data": []}
        ap = A.Applier(app.Door(Api()), APS, "svc")
        arabic, plain = "\u0633" * 70, "W" * 140
        for name in (arabic, plain):
            req = {"name": "R1", "item": name, "price_list": name, "store": name, "new_rate": 10, "workflow_state": APS.requested}
            ap.figures(req, {"stock_uom": "Nos"}, TODAY)
            ap.item(name), ap.other_stores(req)
        self.assertGreater(len(sent), 10)
        self.assertLess(max(sent), 4094)


if __name__ == "__main__":
    unittest.main()
