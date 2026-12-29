"""S45: an ingredient that a stock count put right is never taken off a second time, and one nobody counted is still taken.
A coffee is 0.018 Kg of beans and 0.02 litre of milk here, so 100 coffees are 1.8 and 2."""

import os
import sys
import unittest

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import test_service  # noqa: E402 (first: it puts the sample and its service on the path)
import app  # noqa: E402
import fakeshop as fs  # noqa: E402

DAY = "2026-10-22"


def coffees(name, qty, at="12:00:00", day=DAY, store=fs.STORE):
    return {"name": name, "posting_date": day, "posting_time": at, "owner": "ana@x", "set_warehouse": store, "pos_profile": "Café",
            "company": fs.CO, "docstatus": 1, "items": [{"item_code": "COFFEE", "qty": qty, "stock_qty": qty, "net_amount": qty * 10, "name": f"{name}-1"}]}


class Counted(unittest.TestCase):
    def shop(self, *sales, beans=1.2, milk=10.0, **kw):
        shop = fs.FakeTenant(sales=list(sales) or [coffees("S1", 100)], stock={"BEANS": beans, "MILK": milk}, **kw)
        shop.boms["BOM-COFFEE"]["items"][1]["stock_qty"] = 0.02
        return shop

    def press(self, shop):
        return test_service.ServiceTest().issue(shop)[1]["message"]["body"]

    def books(self, shop, beans, milk):
        self.assertEqual({k: round(v, 6) for k, v in shop.stock.items()}, {"BEANS": beans, "MILK": milk})

    def test_c1_short_counted_after_the_sales_and_pressed_again(self):
        shop = self.shop()
        self.assertIn("short of stock", self.press(shop))
        shop.count("C1", (DAY, "23:00:00"), BEANS=3.0)
        self.assertIn("Issued the ingredients of 1 store-day", self.press(shop))
        self.books(shop, 3.0, 8.0)
        (iss,), (se,) = shop.issues.values(), shop.entries.values()
        self.assertEqual([(r["item_code"], r["qty"]) for r in se["items"]], [("MILK", 2.0)])
        self.assertEqual((iss["status"], iss["note"]), ("Issued", "Not taken off, because a stock count had already left it out: BEANS 1.8"))
        self.assertEqual([p["item_code"] for p in iss["parts"]], ["BEANS", "MILK"])     # what the dishes used, still said
        self.assertEqual(self.press(shop), "Nothing new to issue.")
        self.books(shop, 3.0, 8.0)

    def test_c2_every_ingredient_counted_books_no_entry_and_says_so(self):
        shop = self.shop()
        self.press(shop)
        shop.count("C1", (DAY, "23:00:00"), BEANS=3.0, MILK=8.5)
        self.assertEqual(self.press(shop), "1 store-day needed no stock issue: a stock count had already left its ingredients out.")
        (iss,) = shop.issues.values()
        self.assertEqual((iss["status"], iss["problem"], shop.entries), ("Nothing to issue", "", {}))
        self.assertIn("BEANS 1.8, MILK 2", iss["note"])
        self.assertEqual(self.press(shop), "Nothing new to issue.")
        self.books(shop, 3.0, 8.5)

    def test_c3_counted_before_the_first_press(self):
        shop = self.shop()
        shop.count("C1", (DAY, "23:00:00"), BEANS=3.0)
        real = shop.create

        def dated(doctype, b):          # at the sales' own time the books still held 1.2
            if doctype == "Stock Entry" and b.get("set_posting_time"):
                self.assertEqual(len(b["items"]), 2)
                raise app.TenantError("417", 417, app.SHORT, "BEANS needed")
            return real(doctype, b)
        shop.create = dated
        self.press(shop)
        self.books(shop, 3.0, 8.0)

    def test_c4_an_entry_dated_before_the_count_is_whole(self):
        """The shop lets a later count stand, so an entry at the sales' own time names every part: the food cost by recipe is whole."""
        shop = self.shop(beans=5)
        shop.count("C1", (DAY, "23:00:00"), BEANS=3.0)
        self.press(shop)
        (se,), (iss,) = shop.entries.values(), shop.issues.values()
        self.assertEqual(({r["item_code"]: r["qty"] for r in se["items"]}, iss["note"]), ({"BEANS": 1.8, "MILK": 2.0}, ""))
        self.books(shop, 3.0, 8.0)

    def test_c5_counted_between_two_sales_takes_what_sold_after(self):
        shop = self.shop(coffees("S1", 40, "10:00:00"), coffees("S2", 60, "18:00:00"), beans=5)
        shop.count("C1", (DAY, "15:00:00"), BEANS=3.0)
        self.press(shop)
        self.books(shop, 1.92, 8.0)
        (iss,) = shop.issues.values()
        self.assertTrue(iss["note"].endswith("BEANS 0.72"))

    def test_c6_the_last_count_is_the_one_that_holds(self):
        shop = self.shop(coffees("S1", 40, "10:00:00"), coffees("S2", 60, "18:00:00"), beans=0.1)
        shop.count("C1", (DAY, "15:00:00"), BEANS=0.5)
        self.press(shop)
        shop.count("C2", ("2026-10-23", "08:00:00"), BEANS=3.0)
        self.press(shop)
        self.books(shop, 3.0, 8.0)

    def test_c7_nobody_counted_it_a_delivery_did(self):
        shop = self.shop()
        self.press(shop)
        shop.stock["BEANS"] += 3
        self.press(shop)
        self.books(shop, 2.4, 8.0)

    def test_c8_one_of_two_counted_and_the_other_still_short(self):
        shop = self.shop(milk=1.0)
        self.press(shop)
        shop.count("C1", (DAY, "23:00:00"), BEANS=3.0)
        self.press(shop)
        (iss,) = shop.issues.values()
        self.assertEqual(iss["status"], "Short")
        self.assertIn("short of MILK (needs 2, has 1). ", iss["problem"])      # never the beans again
        shop.stock["MILK"] += 5
        self.press(shop)
        self.books(shop, 3.0, 4.0)

    def test_c9_no_count_of_it(self):
        """Another store's count, one before the day, a draft, a canceled one, an adjustment of the value, and a row that only put the cost right."""
        shop = self.shop()
        self.press(shop)
        shop.count("ELSEWHERE", (DAY, "23:00:00"), store="Other - CC", BEANS=1.2)
        shop.recos["ELSEWHERE"][0]["current_qty"] = 9
        shop.count("BEFORE", ("2026-10-21", "23:00:00"), BEANS=1.2)
        shop.recos["BEFORE"][0]["current_qty"] = 9
        shop.count("COST", (DAY, "23:00:00"), BEANS=1.2)
        for n, like in (("DRAFT", {"docstatus": 0}), ("CANCELED", {"docstatus": 2}), ("VALUE", {"purpose": "Adjustment Entry"}), ("ANOTHER", {"company": "Other Co"})):
            shop.count(n, (DAY, "23:00:00"), like=like, BEANS=9)
        shop.stock["BEANS"] += 3
        self.press(shop)
        self.books(shop, 2.4, 8.0)

    def test_c10_two_stores_one_kitchen(self):
        shop = self.shop(coffees("S1", 100), coffees("S2", 100, store="Bar - CC"), settings_=fs.settings(kitchen_store=fs.STORE))
        self.assertIn("2 store-days are short", self.press(shop))
        shop.count("C1", (DAY, "23:00:00"), BEANS=3.0)
        self.press(shop)
        self.books(shop, 3.0, 6.0)

    def test_c11_an_entry_too_early_for_the_site_is_booked_at_the_press(self):
        """Back-dated entries kept to a role; the milk's lot counted since; its value adjusted since."""
        for kind in ("BackDatedStockTransaction", "SerialNoExistsInFutureTransactionError", "BackdatedEntryBeforeAdjustmentError"):
            shop = self.shop(beans=5)
            shop.count("C1", (DAY, "23:00:00"), MILK=8.5)
            real = shop.create

            def early(doctype, b, real=real, kind=kind):
                if doctype == "Stock Entry" and b.get("set_posting_time"):
                    raise app.TenantError("417", 417, kind, "Last Stock Transaction for item BEANS")
                return real(doctype, b)
            shop.create = early
            self.press(shop)
            self.books(shop, 3.2, 8.5)
            (iss,) = shop.issues.values()
            self.assertEqual(iss["status"], "Issued", kind)

    def test_c12_a_right_the_app_has_lost_books_nothing(self):
        shop = self.shop(beans=5, refuse=("LIST Stock Reconciliation", 403))
        self.assertEqual(self.press(shop), app.REFUSED)
        self.assertEqual(shop.entries, {})

    def test_c13_a_hold_rung_after_the_count_still_leaves_its_ingredient_out(self):
        after = coffees("S2", 60, "18:00:00")
        after["items"].append({"item_code": "NOMILK", "qty": 60, "stock_qty": 60, "net_amount": 0, "name": "S2-2", app.bo.UNDER: "S2-1"})
        for beans in (5, 1.2):          # at the first press; and Short, tried again once the beans came
            shop = self.shop(coffees("S1", 40, "10:00:00"), after, beans=beans, settings_=fs.settings(holds=[{"hold": "NOMILK", "ingredient": "MILK"}]))
            shop.items["NOMILK"] = {"is_stock_item": 0}
            shop.count("C1", (DAY, "15:00:00"), MILK=4)
            self.press(shop)
            if beans == 1.2:
                shop.stock["BEANS"] = 5
                self.press(shop)
            self.books(shop, 3.2, 4)

    def test_c14_a_cost_put_right_after_the_sales_does_not_swallow_the_issue(self):
        shop = self.shop(beans=5)
        shop.count("COST", (DAY, "23:00:00"), BEANS=5)
        self.press(shop)
        self.books(shop, 3.2, 8.0)

    def test_c15_two_days_that_one_count_cleared(self):
        shop = self.shop(coffees("S0", 100, day="2026-10-21"), coffees("S1", 100))
        self.press(shop)
        shop.count("C1", (DAY, "23:00:00"), BEANS=3.0, MILK=8.5)
        self.assertEqual(self.press(shop), "2 store-days needed no stock issue: a stock count had already left their ingredients out.")
        self.books(shop, 3.0, 8.5)


if __name__ == "__main__":
    unittest.main()
