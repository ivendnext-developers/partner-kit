"""S93's service against a stand-in retailer: what counts as a sale, both years added up, what is left out and named, the limits of one
save and one address, a press that runs out of time and the pass that finishes it.

    python3 -m unittest discover -s samples/s93_sales_vs_last_year/tests -p 'test_*.py'
"""

import base64
import datetime
import hashlib
import hmac
import importlib.util
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [HERE, SAMPLE]
_spec = importlib.util.spec_from_file_location("s93_app", os.path.join(SAMPLE, "service", "app.py"))
app = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(app)
svl = app.svl
import fakeshop  # noqa: E402

NOW = datetime.datetime(2027, 5, 10, 9, tzinfo=datetime.timezone.utc).timestamp()


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        svl.use_prefix("PP SVL")
        self.clock, self.now = Clock(), NOW
        self.d = d = fakeshop.Door(svl, app)
        self.s = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "a:b", "IVN_WORK_SECRET": "sec"}, tenant=d, now=lambda: self.now, clock=self.clock)
        d.put("Company", name="Ace", default_currency="USD")
        for n, up, grp in (("All", "", 1), ("North", "All", 1), ("Quay Road", "North", 0), ("Mill Street", "North", 0), ("Airport", "All", 0)):
            d.put("Warehouse", name=f"{n} - A", warehouse_name=n, parent_warehouse=up and f"{up} - A", is_group=grp, company="Ace")
        for t, w in (("Q1", "Quay Road"), ("Q2", "Quay Road"), ("M1", "Mill Street"), ("A1", "Airport")):
            d.put("POS Profile", name=t, warehouse=f"{w} - A", company="Ace")
        for g, up in (("All Item Groups", ""), ("Shoes", "All Item Groups"), ("Boots", "Shoes"), ("Hats", "All Item Groups")):
            d.put("Item Group", name=g, parent_item_group=up)
        for i, n, g in (("SHOE-42", "Runner 42", "Shoes"), ("SHOE-43", "Runner 43", "Shoes"), ("BOOT-1", "Hiker", "Boots"), ("HAT-1", "Cap", "Hats")):
            d.put("Item", name=i, item_name=n, item_group=g)

    def press(self, **kw):
        n = self.d.ask(**{"store": "All - A", "first_month": "2027-04-01", **kw})
        self.said, self.level = self.s.work(self.d, n)
        return self.d.read(n)

    def lines(self, r):
        return {x["code"] or x["line_name"]: (x["quantity"], x["sales"], x["quantity_before"], x["sales_before"]) for x in r["lines"]}


class CountsTest(Base):
    """What counts as a sale, and at which store."""

    def setUp(self):
        super().setUp()
        self.d.old("Quay Road - A", "SHOE-42", "2026-04", 10, 1000)

    def test_an_order_counts_when_it_is_billed_never_when_it_is_placed(self):
        for mode in ("Order", "Delivery", "Quotation"):
            self.d.sale("2027-04-05", "Q1", ("SHOE-42", 2, 200), mode=mode)
        self.d.invoice("2027-04-09", "Quay Road - A", ("SHOE-42", 2, 200))
        self.d.invoice("2027-04-30", "Quay Road - A", ("SHOE-42", 50, 5000), is_consolidated=1)       # the till's day close: its sales again
        self.d.sale("2027-04-05", "Q1", ("SHOE-42", 7, 700), docstatus=0)
        self.d.invoice("2027-04-05", "Quay Road - A", ("SHOE-42", 7, 700), docstatus=2)
        self.d.sale("2027-04-05", "Q1", ("SHOE-42", 3, 300), ("HAT-1", 1, 20))
        self.d.sale("2027-04-06", "Q1", ("SHOE-42", -1, -100), is_return=1)
        self.assertEqual(self.lines(self.press()), {"SHOE-42": (4, 400, 10, 1000), "HAT-1": (1, 20, 0, 0)})

    def test_an_opening_balance_is_no_sale(self):
        self.d.invoice("2027-04-01", None, (None, 1, 1240), is_opening="Yes")
        self.d.invoice("2027-04-09", "Quay Road - A", ("SHOE-42", 2, 200), is_opening="No")
        r = self.press()
        self.assertEqual((self.lines(r), r["sales"]), ({"SHOE-42": (2, 200, 10, 1000)}, 200))

    def test_an_invoices_typed_line_names_no_item(self):
        self.d.invoice("2027-04-09", "Quay Road - A", (None, 1, 15))
        r = self.press()
        self.assertEqual([(x["line_name"], x["code"], x["sales"], x["note"]) for x in r["lines"]], [("Runner 42", "SHOE-42", 0, "Not sold now"), ("No item code", "", 15, "Not sold a year before")])

    def test_a_day_that_sold_only_a_gift_counts_in_two_months_as_in_one(self):
        self.d.old("Quay Road - A", "SHOE-42", "2026-03", 10, 1000)
        self.d.sale("2027-03-20", "Q1", ("SHOE-42", 1, 100))
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 1, 100))
        self.d.sale("2027-04-28", "Q1", ("HAT-1", 1, 0))
        self.assertEqual(self.lines(self.press())["HAT-1"], (1, 0, 0, 0))
        self.assertEqual(self.lines(self.press(first_month="2027-03-01", last_month="2027-04-30"))["HAT-1"], (1, 0, 0, 0))

    def test_a_swap_at_the_same_price_and_a_gift_count_their_pieces_and_a_payment_on_account_nothing(self):
        self.d.sale("2027-04-05", "Q1", ("SHOE-43", 1, 100), ("SHOE-42", -1, -100))
        self.d.sale("2027-04-05", "Q1", ("HAT-1", 1, 0))
        self.d.sale("2027-04-05", "Q1")
        self.d.sale("2027-04-05", "Q1", ("BOOT-1", 1, 80))
        r = self.press()
        self.assertEqual(self.lines(r), {"SHOE-42": (-1, -100, 10, 1000), "SHOE-43": (1, 100, 0, 0), "HAT-1": (1, 0, 0, 0), "BOOT-1": (1, 80, 0, 0)})
        self.assertEqual(r["sales"], 80)

    def test_a_credit_note_with_no_store_takes_its_invoices_and_one_with_none_is_the_whole_companys(self):
        self.d.invoice("2027-04-01", "Quay Road - A", ("SHOE-42", 5, 500), name="SI-1")
        self.d.invoice("2027-04-02", None, ("SHOE-42", -1, -100), return_against="SI-1")
        self.d.invoice("2027-04-02", None, ("SHOE-42", 2, 200))
        self.assertEqual(self.press(store="Quay Road - A")["sales"], 400)
        self.assertEqual(self.press()["sales"], 600)
        self.assertEqual(self.lines(self.press(show_by="Store")), {"Quay Road": (0, 400, 0, 1000), "No store": (0, 200, 0, 0)})

    def test_another_companys_sales_and_stores_are_not_its_own(self):
        self.d.put("Warehouse", name="All - B", warehouse_name="All", parent_warehouse="", is_group=1, company="Bee")
        self.d.put("POS Profile", name="B1", warehouse="All - B", company="Bee")
        self.d.sale("2027-04-05", "B1", ("SHOE-42", 9, 900), company="Bee")
        self.d.old("All - B", "SHOE-42", "2026-04", 9, 900)
        self.d.sale("2027-04-05", "Q1", ("SHOE-42", 1, 100))
        r = self.press()
        self.assertEqual((r["sales"], r["sales_before"], r["currency"]), (100, 1000, "USD"))
        self.d.put("Company", name="Bee", default_currency="KWD")
        r = self.press(store="All - B")
        self.assertEqual((r["sales"], r["sales_before"], r["currency"]), (900, 900, "KWD"))

    def test_a_till_of_the_store_asked_for_alone(self):
        for t in ("Q1", "Q2", "M1", "A1"):
            self.d.sale("2027-04-05", t, ("SHOE-42", 1, 100))
        self.d.old("Airport - A", "SHOE-42", "2026-04", 1, 70)
        self.assertEqual([(r["sales"], r["sales_before"]) for r in (self.press(store=s) for s in ("Quay Road - A", "North - A", "All - A"))], [(200, 1000), (300, 1000), (400, 1070)])


class BothYearsTest(Base):
    def test_the_month_of_the_change_is_both_systems_together_and_is_named(self):
        self.d.old("Quay Road - A", "SHOE-42", "2026-04", 4, 400)
        self.d.sale("2026-04-20", "Q1", ("SHOE-42", 6, 600))
        self.d.sale("2027-04-02", "Q1", ("SHOE-42", 5, 500))
        r = self.press()
        self.assertEqual(self.lines(r), {"SHOE-42": (5, 500, 10, 1000)})
        self.assertEqual((r["change"], r["change_pct"], r["has_change_pct"]), (-500, -50.0, 1))
        self.assertIn("The year before came partly from the old system. Both systems sold in April 2026: right for the month you changed over, a sign of a wrong file in any other.", r["compared"])

    def test_two_stores_that_changed_a_month_apart_are_no_wrong_file(self):
        self.d.old("Mill Street - A", "SHOE-42", "2026-04", 4, 400)
        self.d.sale("2026-04-02", "Q1", ("SHOE-42", 6, 600))
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 5, 500))
        self.assertNotIn("Both systems", self.press()["compared"])

    def test_a_year_before_that_starts_late_in_its_month_says_so(self):
        self.d.sale("2026-04-12", "Q1", ("SHOE-42", 6, 600))
        self.d.sale("2026-04-20", "Q1", ("SHOE-42", 6, 600))
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 5, 500))
        self.assertIn("A part of a month is held for Quay Road from 12 April 2026 and Quay Road from 20 April 2027.", self.press()["compared"])
        self.d.sale("2027-04-02", "Q1", ("SHOE-42", 5, 500))
        self.d.old("Mill Street - A", "SHOE-42", "2026-04", 4, 400)                # another store's old rows hide nothing
        self.assertIn("A part of a month is held for Quay Road from 12 April 2026.", self.press()["compared"])
        self.d.old("Quay Road - A", "SHOE-42", "2026-04", 4, 400)
        self.assertNotIn("A part of a month", self.press()["compared"])

    def test_the_first_month_after_the_change_says_it_is_a_part(self):
        self.d.old("Quay Road - A", "SHOE-42", "2026-04", 30, 3000)
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 11, 1100))
        self.assertIn("A part of a month is held for Quay Road from 20 April 2027.", self.press()["compared"])

    def test_a_store_whose_old_rows_begin_late_is_named_with_its_months(self):
        for m in (2, 3, 4):
            self.d.old("Mill Street - A", "SHOE-42", f"2026-{m:02}", 1, 100)
            for t in ("Q1", "M1"):
                self.d.sale(f"2027-{m:02}-02", t, ("SHOE-42", 1, 100))
        self.d.old("Quay Road - A", "SHOE-42", "2026-04", 1, 100)
        self.assertIn("Sold in only one of the two years: Quay Road (February to March 2027).", self.press(first_month="2027-02-01", last_month="2027-04-30")["compared"])

    def test_the_second_year_is_iVendNexts_own_on_both_sides(self):
        self.d.sale("2026-04-03", "Q1", ("SHOE-42", 6, 600))
        self.d.sale("2027-04-02", "Q1", ("SHOE-42", 5, 500))
        r = self.press()
        self.assertEqual(r["compared"], "April 2027 against April 2026, all stores. Sales 500.00 against 600.00 USD.")
        self.assertEqual((r["first_month"], r["last_month"], r["status"], r["currency"]), ("2027-04-01", "2027-04-30", "Done", "USD"))

    def test_an_old_code_with_no_item_counts_and_is_named_and_one_in_small_letters_is_the_item(self):
        self.d.old("Quay Road - A", "shoe-42", "2026-04", 4, 400)
        self.d.old("Quay Road - A", "GONE-9", "2026-04", 2, 63.1)
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 5, 500))
        r = self.press()
        self.assertEqual(self.lines(r), {"SHOE-42": (5, 500, 4, 400), "GONE-9": (0, 0, 2, 63.1)})
        self.assertEqual([(x["line_name"], x["note"]) for x in r["lines"]], [("GONE-9", "No item here"), ("Runner 42", "")])
        self.assertIn("1 old code (63.10) is not an item in iVendNext.", r["compared"])
        self.assertIn("All of the year before came from the old system.", r["compared"])

    def test_under_an_item_group_the_old_codes_with_no_item_are_left_out_and_said(self):
        self.d.old("Quay Road - A", "SHOE-42", "2026-04", 4, 400)
        self.d.old("Quay Road - A", "GONE-9", "2026-04", 2, 63.1)
        self.d.old("Quay Road - A", "GONE-8", "2026-04", 2, 10)
        for i, q, n in (("SHOE-42", 5, 500), ("BOOT-1", 1, 80), ("HAT-1", 1, 20)):
            self.d.sale("2027-04-20", "Q1", (i, q, n))
        for show in ("Item", "Item group", "Store", "Month"):
            r = self.press(item_group="Shoes", show_by=show)
            self.assertEqual((r["sales"], r["sales_before"]), (580, 400), show)
            self.assertIn("2 old codes (73.10) are not items in iVendNext, so they have no item group and are not counted.", r["compared"])
        self.assertIn("April 2027 against April 2026, all stores, Shoes and the groups under it.", r["compared"])

    def test_every_way_to_show_it_adds_up_to_the_same_two_totals(self):
        for m, q in ((2, 3), (3, 4), (4, 5)):
            for t in ("Q1", "M1", "A1"):
                self.d.sale(f"2027-{m:02}-11", t, ("SHOE-42", q, 100 * q), ("HAT-1", 1, 20))
                self.d.sale(f"2026-{m:02}-28", t, ("BOOT-1", q, 90 * q))
            self.d.old("Quay Road - A", "GONE-1", f"2026-{m:02}", 1, 7)
        for show, n in (("Item", 4), ("Item group", 4), ("Store", 3), ("Month", 3)):
            r = self.press(first_month="2027-02-01", last_month="2027-04-30", show_by=show)
            self.assertEqual((r["sales"], r["sales_before"], len(r["lines"])), (3780, 3261, n), show)
            self.assertEqual((sum(x["sales"] for x in r["lines"]), sum(x["sales_before"] for x in r["lines"]), sum(x["change"] for x in r["lines"])), (3780, 3261, 519))
            self.assertEqual({x["by_item"] for x in r["lines"]}, {int(show == "Item")})
        self.assertEqual([x["line_name"] for x in r["lines"]], ["February 2027", "March 2027", "April 2027"])

    def test_the_largest_fall_comes_first_and_the_notes(self):
        self.d.old("Quay Road - A", "SHOE-43", "2026-04", 3, 300)
        self.d.old("Quay Road - A", "SHOE-42", "2026-04", 1, 100)
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 5, 500), ("HAT-1", 1, 20))
        r = self.press()
        self.assertEqual([(x["code"], x["change"], x["note"], x["has_change_pct"]) for x in r["lines"]],
                         [("SHOE-43", -300, "Not sold now", 1), ("HAT-1", 20, "Not sold a year before", 0), ("SHOE-42", 400, "", 1)])

    def test_a_store_that_sold_in_one_year_only_is_named(self):
        self.d.old("Quay Road - A", "SHOE-42", "2026-04", 1, 100)
        self.d.old("Mill Street - A", "SHOE-42", "2026-04", 1, 100)
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 5, 500))
        self.d.sale("2027-04-20", "A1", ("SHOE-42", 5, 500))
        self.assertIn("Sold in only one of the two years: Airport and Mill Street.", self.press()["compared"])
        self.assertNotIn("only one of the two", self.press(store="Quay Road - A")["compared"])

    def test_months_that_cannot_be_compared_are_on_neither_side(self):
        for m in (1, 2, 3, 4):
            self.d.sale(f"2027-{m:02}-11", "Q1", ("SHOE-42", 1, 100))
        self.d.old("Quay Road - A", "SHOE-42", "2026-03", 1, 90)
        self.d.old("Quay Road - A", "SHOE-42", "2026-06", 1, 5000)
        self.d.sale("2027-05-03", "Q1", ("SHOE-42", 1, 9999))
        r = self.press(first_month="2027-01-01", last_month="2027-05-31")
        self.assertEqual((r["sales"], r["sales_before"]), (100, 90))
        self.assertTrue(r["compared"].startswith("March 2027 against March 2026"), r["compared"])
        for show in ("Store", "Month"):
            x = self.press(first_month="2027-01-01", last_month="2027-05-31", show_by=show)
            self.assertEqual((x["sales"], x["sales_before"], len(x["lines"])), (100, 90, 1), show)
        self.assertIn("Left out: May 2027, not over yet; January to February 2027 and April 2027, nothing is held for the year before.", r["compared"])

    def test_nothing_to_compare_writes_nothing(self):
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 5, 500))
        r = self.press()
        self.assertEqual((self.said, self.level, r["status"], self.d.saves), ("Nothing is held for April 2026 at the stores asked for. Load it from your old system, or choose a month with a year of sales behind it.", "warning", "Draft", []))


class LimitsTest(Base):
    def test_a_thousand_lines_at_most_and_the_others_in_one(self):
        for i in range(1200):
            self.d.old("Quay Road - A", f"OLD-{i:04}", "2026-04", 1, 1 + i)
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 5, 5000))
        r = self.press()
        self.assertEqual((len(r["lines"]), r["lines"][0]["code"], r["lines"][-1]["line_name"], r["lines"][-1]["note"]), (1000, "OLD-1199", "202 others", ""))
        self.assertEqual((round(sum(x["sales_before"] for x in r["lines"]), 2), round(sum(x["change"] for x in r["lines"]), 2)), (r["sales_before"], r["change"]))
        self.assertEqual(sum(x["quantity_before"] for x in r["lines"]), 1200)
        self.assertIn("The 999 largest changes show; 202 others are added up in one line.", r["compared"])

    def test_every_address_stays_under_the_sites_limit(self):
        for i in range(160):
            self.d.put("Warehouse", name=f"Süd & Größe store number {i:03} - A", warehouse_name=f"n{i}", parent_warehouse="North - A", is_group=0, company="Ace")
            self.d.put("POS Profile", name=f"Süd & Größe till of store {i:03} — R1", warehouse=f"Süd & Größe store number {i:03} - A", company="Ace")
            self.d.sale("2027-04-20", f"Süd & Größe till of store {i:03} — R1", (f"Schuh & Größe/{i:03}", 1, 1))
            self.d.old(f"Süd & Größe store number {i:03} - A", "SHOE-42", "2026-04", 1, 2)
        self.d.put("Warehouse", name="All - B", warehouse_name="All", parent_warehouse="", is_group=1, company="Bee")       # so the old rows need the stores' names
        r = self.press(store="North - A", first_month="2026-05-01", last_month="2027-04-30", show_by="Store", item_group="All Item Groups")
        self.assertEqual((r["sales"], r["sales_before"]), (0, 320))              # those codes are no items here
        self.assertEqual(self.press(store="North - A")["sales"], 160)
        self.assertLess(max(k["size"] for w, k in self.d.calls if w == "rows"), 4094)

    def test_a_long_item_list_is_read_a_page_at_a_time(self):
        for i in range(app.ITEMS_BY_NAME + 1):
            self.d.put("Item", name=f"IT-{i:04}", item_name=f"Name {i}", item_group="Hats")
            self.d.old("Quay Road - A", f"it-{i:04}", "2026-04", 1, 1)
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 5, 5000))
        page, app.ITEM_PAGE = app.ITEM_PAGE, 50
        try:
            r = self.press()
        finally:
            app.ITEM_PAGE = page
        self.assertNotIn("not items", r["compared"])
        self.assertEqual(sum(k["doctype"] == "Item" for w, k in self.d.calls), 13)

    def test_no_customer_no_cashier_and_no_sale_is_read(self):
        self.d.old("Quay Road - A", "SHOE-42", "2026-04", 1, 100)
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 5, 500))
        self.press()
        for w, k in self.d.calls:
            if w == "rows" and k["doctype"] in ("POS Invoice", "Sales Invoice"):
                self.assertTrue(k["group_by"], k)
                self.assertFalse([f for f in k["fields"] if "customer" in f or "owner" in f or f == "name"], k["fields"])
        self.assertEqual({k["doctype"] for w, k in self.d.calls if w == "update"}, {svl.COMPARISON})


class TimeTest(Base):
    """A press that runs out of time, and the pass that finishes it."""

    def setUp(self):
        super().setUp()
        self.d.old("Quay Road - A", "SHOE-42", "2026-04", 1, 100)
        self.d.sale("2027-04-20", "Q1", ("SHOE-42", 5, 500))

    def slow(self, seconds, doctype="POS Invoice"):
        def on_read(what, kw):
            if what == "rows" and kw["doctype"] == doctype:
                self.clock.t += seconds
        self.d.on_read = on_read

    def test_a_press_too_large_reads_working_and_the_pass_finishes_it(self):
        self.d.put(svl.COMPARISON, name="OTHER", status="Draft", modified="0")
        self.slow(3)
        r = self.press(sales=77, lines=[{"line_name": "old"}], compared="an older sentence")
        self.assertEqual((self.said, r["status"], r["lines"], r["sales"], r["compared"]), (app.LARGE, "Working", [], 0, app.LARGE))
        self.assertEqual(self.s.pass_all(900), {"shop.example": {"done": 1}})
        self.assertEqual((r["status"], r["sales"], r["sales_before"], r["working_until"]), ("Done", 500, 100, None))
        self.assertEqual(self.d.read("OTHER")["status"], "Draft")
        n = len(self.d.saves)
        self.assertEqual((self.s.pass_all(900), len(self.d.saves)), ({"shop.example": {}}, n))

    def test_a_read_that_times_out_is_late_too(self):
        def fail(what, kw):
            if what == "rows" and kw["doctype"] == "POS Invoice":
                return app.TenantError("GET POS Invoice -> TimeoutError")
        self.d.fail = fail
        self.assertEqual((self.press()["status"], self.said), ("Working", app.LARGE))

    def test_a_press_while_the_pass_works_says_so(self):
        n = self.d.ask(store="All - A", first_month="2027-04-01", status="Working")
        seen = []

        def on_read(what, kw):
            if what == "rows" and kw["doctype"] == "Item" and not seen:
                seen.append(self.s.work(self.d, n))
        self.d.on_read = on_read
        self.s.pass_all(900)
        self.assertEqual((seen, self.d.read(n)["status"]), ([(app.BUSY, "warning")], "Done"))

    def test_a_pass_cut_off_lets_go_after_its_time(self):
        n = self.d.ask(store="All - A", first_month="2027-04-01", status="Working", working_until=str(int(self.now + 200)))
        self.assertEqual(self.s.pass_all(900), {"shop.example": {"left": 1}})
        self.now += 201
        self.assertEqual((self.s.pass_all(900), self.d.read(n)["status"]), ({"shop.example": {"done": 1}}, "Done"))

    def test_longer_than_one_may_take_says_what_to_choose(self):
        n = self.d.ask(store="All - A", first_month="2027-04-01", status="Working")
        self.slow(130)
        self.assertEqual(self.s.pass_all(900), {"shop.example": {"failed": 1}})
        r = self.d.read(n)
        self.assertEqual((r["status"], r["compared"], r["working_until"]), ("Draft", app.TOO_MUCH, None))

    def test_a_short_share_of_the_pass_is_no_verdict(self):
        n = self.d.ask(store="All - A", first_month="2027-04-01", status="Working")
        self.slow(50)
        self.assertEqual(self.s.pass_all(160), {"shop.example": {"again": 1}})
        self.assertEqual((self.d.read(n)["status"], self.d.read(n)["working_until"]), ("Working", None))

    def test_with_many_retailers_a_long_one_still_ends(self):
        n = self.d.ask(store="All - A", first_month="2027-04-01", status="Working")
        self.slow(50)

        class Store(dict):
            def sites(self):
                return [f"s{i}.example" for i in range(9)]

            def claim(self, *_a):
                return True

            def delete(self, *_a):
                pass
        self.s.app, self.s.store = "pp_svl", Store()
        other = fakeshop.Door(svl, app)
        self.s.retailer = lambda site, store=None: (site, [], self.d if site == "s0.example" else other)
        out = self.s.pass_all(900)
        self.assertEqual((out["s0.example"], self.d.read(n)["status"], out["s8.example"]), ({"done": 1}, "Done", {}))

    def test_a_site_being_updated_is_tried_again_and_a_refusal_is_said(self):
        n = self.d.ask(store="All - A", first_month="2027-04-01", status="Working")
        code = [503]
        self.d.fail = lambda w, k: app.TenantError(f"GET -> HTTP {code[0]}", code[0]) if w == "rows" and k["doctype"] == "POS Invoice" else None
        self.assertEqual((self.s.pass_all(900), self.d.read(n)["status"]), ({"shop.example": {"again": 1}}, "Working"))
        code[0] = 403
        self.s.pass_all(900)
        self.assertEqual((self.d.read(n)["status"], self.d.read(n)["compared"]), ("Draft", app.REFUSED))

    def test_changed_while_it_was_worked_out_nothing_is_written_over(self):
        n = self.d.ask(store="All - A", first_month="2027-04-01")

        def on_read(what, kw):
            if what == "rows" and kw["doctype"] == "Item":
                self.d.read(n).update(store="Quay Road - A", modified="typed")
        self.d.on_read = on_read
        code, out = self.call(n)
        self.assertEqual((code, out["message"]["body"], self.d.read(n)["status"], self.d.read(n)["store"]), (200, app.MEANWHILE, "Draft", "Quay Road - A"))

    def call(self, name, secret="sec", headers=None):
        raw = json.dumps({"point": "desk_action/1", "context": {"v": 1, "records": [{"doctype": svl.COMPARISON, "name": name}], "user": "u"}}).encode()
        ts = str(int(app.time.time()))
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        code, body, _ = self.s.handle("POST", "/svl/compare", {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig, **(headers or {})}, raw)
        return code, json.loads(body)

    def test_the_press_over_the_door(self):
        n = self.d.ask(store="All - A", first_month="2027-04-01")
        self.assertEqual(self.call(n, secret="other")[0], 401)
        self.assertEqual((self.call(n, headers={"X-iVendNext-Test": "1"})[1], self.d.calls), ({"test": "ok", "point": "compare"}, []))
        code, out = self.call(n)
        self.assertEqual((code, out["refresh"], out["message"]["level"], self.d.read(n)["status"]), (200, True, "success", "Done"))
        self.assertTrue(out["message"]["body"].startswith("April 2027 against April 2026, all stores."))
        self.assertEqual(self.s.handle("GET", "/health", {}, b"")[0], 200)

    def test_a_refusal_in_words(self):
        n = self.d.ask(store="All - A", first_month="2027-04-01")
        self.d.fail = lambda w, k: app.TenantError("GET -> HTTP 403", 403) if w == "rows" else None
        self.assertEqual(self.call(n)[1]["message"]["body"], app.REFUSED[:279] + ("…" if len(app.REFUSED) > 280 else app.REFUSED[279:]))
        self.d.fail = lambda w, k: app.TenantError("GET -> URLError")
        self.assertEqual(self.call(n)[1]["message"]["body"], app.SLOW)


if __name__ == "__main__":
    unittest.main()
