"""S45: when a dish's ingredients leave stock. The till books an order, its change, its hand-over and its return each as a
till sale of its own, as read on release 26.12.0 (``POS Invoice``: header and line ``transaction_mode``,
``custom_original_transaction_mode``, ``custom_deliver_against``, ``pos_invoice_item``): the food is issued once, when it is
handed over. A burger is one bun and one patty and sells for 80."""

import os
import sys
import unittest

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import test_service  # noqa: E402 (first: it puts the sample and its service on the path)
import app  # noqa: E402
import backoffice as bo  # noqa: E402
import fakeshop as fs  # noqa: E402

TODAY = "2026-10-22"


def line(name, qty, mode="Sale", item="BURGER", **kw):
    return dict({"name": name, "item_code": item, "qty": qty, "stock_qty": qty, "net_amount": 80 * qty, "transaction_mode": mode}, **kw)


def sale(name, lines, mode="Sale", day=TODAY, at="12:00:00", **kw):
    return dict({"name": name, "posting_date": day, "posting_time": at, "owner": "ana@x", "set_warehouse": fs.STORE,
                 "pos_profile": "Café", "company": fs.CO, "docstatus": 1, "transaction_mode": mode, "items": lines}, **kw)


def order(name, qty, replaces=None, **kw):
    return sale(name, [line(f"{name}-1", qty, "Order")], "Order", custom_pos_recall_reference=replaces, **kw)


def handed(name, against, qty, row=None, was="Order", **kw):
    return sale(name, [line(f"{name}-1", qty, "Delivery", custom_original_transaction_mode=was, pos_invoice_item=row or f"{against}-1")],
                "Delivery", **dict({"at": "13:00:00", "custom_deliver_against": against, "custom_pos_recall_reference": against}, **kw))


class Orders(unittest.TestCase):
    svc, press, issue = (getattr(test_service.ServiceTest, k) for k in ("svc", "press", "issue"))

    def shop(self, *sales, **kw):
        return fs.FakeTenant(sales=list(sales), **kw)

    def buns(self, shop):
        return 20 - shop.stock["BUN"]

    def food(self, shop):
        return round(sum(i["food_sales"] for i in shop.issues.values()), 2)

    def old(self, shop, name, lines, status="Issued"):
        """An issue as 1.2.5 wrote it: it took up orders at their placing."""
        shop.issues[name] = {"name": name, "company": fs.CO, "store": fs.STORE, "issue_from": fs.STORE, "posting_date": "2026-10-20",
                             "posting_time": "10:00:00", "status": status, "sale_count": len(lines), "covers": 1,
                             "sales": "\n".join(sorted({ln["sale"] for ln in lines})), "checks": [], "parts": [], "stock_entry": None,
                             "food_sales": sum(ln["amount"] for ln in lines), "lines": lines}

    def was(self, name, qty, row=None):
        return {"sale": name, "item_code": "BURGER", "qty": qty, "amount": 80 * qty, "row": row or f"{name}-1", "has_recipe": 1, "under": ""}

    def test_o1_a_line_counts_by_its_own_mode(self):
        self.assertEqual([bo.handed_over({"transaction_mode": m}) for m in ("Sale", None, "Delivery", "Sale Return", "Item Return",
                                                                           "Order", "FulFillment", "Quotation")],
                         [True] * 5 + [False] * 3)

    def test_o2_an_order_issues_nothing_until_it_is_handed_over_and_then_once(self):
        shop = self.shop(order("O1", 2))
        self.assertEqual(self.issue(shop)[1]["message"]["body"], "Nothing new to issue.")
        self.assertEqual((shop.issues, self.buns(shop)), ({}, 0))
        shop.sales.append(handed("DLV1", "O1", 2))
        self.issue(shop)
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop), [i["sales"] for i in shop.issues.values()]), (2, 160, ["DLV1"]))

    def test_o3_a_changed_order_counts_as_handed_over(self):
        shop = self.shop(order("O1", 2), order("O2", 3, "O1"), handed("DLV1", "O2", 3))
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop)), (3, 240))

    def test_o4_the_issue_is_dated_at_the_hand_over(self):
        shop = self.shop(order("O1", 2, day="2026-10-21"), handed("DLV1", "O1", 2))
        self.issue(shop)
        self.assertEqual([i["posting_date"] for i in shop.issues.values()], [TODAY])

    def test_o5_a_cancelled_order_counts_nothing(self):
        shop = self.shop(order("O1", 2), sale("C1", [line("C1-1", -2, "Order", pos_invoice_item="O1-1")], "Order", is_return=1))
        self.issue(shop)
        self.assertEqual((shop.issues, self.buns(shop)), ({}, 0))

    def test_o6_one_sale_with_a_dish_taken_now_and_one_handed_over_later(self):
        shop = self.shop(sale("S1", [line("S1-1", 1), line("S1-2", 4, "FulFillment")]))
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop)), (1, 80))
        shop.sales.append(handed("DLV1", "S1", 4, "S1-2", "FulFillment"))
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop)), (5, 400))      # the burger taken now never covers the later ones

    def test_o7_a_paid_sale_waiting_is_taken_up_once_and_keeps_its_tip(self):
        shop = self.shop(sale("S1", [line("S1-1", 2, "FulFillment")], custom_mpos_tip_amount=3.0))
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual((iss["status"], iss["sales"], iss["tips"], iss["food_sales"], iss["lines"]), ("Nothing to issue", "S1", 3.0, 0, []))
        self.assertEqual(self.issue(shop)[1]["message"]["body"], "Nothing new to issue.")

    def test_o8_a_return_after_the_hand_over_gives_back_the_sale_not_the_food(self):
        back = sale("R1", [line("R1-1", -2, "Sale Return", custom_original_transaction_mode="Order", pos_invoice_item="O1-1")],
                    "Sale Return", is_return=1, at="14:00:00")
        shop = self.shop(order("O1", 2), handed("DLV1", "O1", 2), back)
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop)), (2, 0))

    def test_o9_a_paid_sale_given_back_before_its_hand_over_counts_nothing(self):
        def back(name, qty):
            return sale(name, [line(f"{name}-1", -qty, "Sale Return", custom_original_transaction_mode="FulFillment",
                                    pos_invoice_item="S1-1")], "Sale Return", is_return=1)
        shop = self.shop(sale("S1", [line("S1-1", 2, "FulFillment")]), back("R1", 1), back("R2", 1))     # in two returns
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop)), (0, 0))

    def test_o10_a_hold_on_an_order_leaves_its_ingredient_out_at_the_hand_over(self):
        d = handed("DLV1", "O1", 2)
        d["items"].append(line("DLV1-2", 2, "Delivery", "NO-PATTY", net_amount=0, pos_invoice_item="O1-2",
                               **{bo.UNDER: "O1-1"}))          # the link is copied from the order: it names the order's row
        shop = self.shop(order("O1", 2), d, settings_=fs.settings(holds=[{"hold": "NO-PATTY", "ingredient": "PATTY"}]))
        shop.items["NO-PATTY"] = {"is_stock_item": 0, "stock_uom": "Nos"}
        self.issue(shop)
        self.assertEqual((self.buns(shop), 20 - shop.stock["PATTY"]), (2, 0))

    # ── orders an issue of 1.2.5 took at their placing ──
    def test_p1_an_order_issued_when_it_was_placed_is_not_issued_again(self):
        shop = self.shop(order("O1", 2, day="2026-09-01"), handed("DLV1", "O1", 2))
        self.old(shop, "RBO-OLD", [self.was("O1", 2)])
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop)), (0, 160))
        new = next(i for n, i in shop.issues.items() if n != "RBO-OLD")
        self.assertEqual((new["status"], new["sales"], new["note"]), ("Nothing to issue", "DLV1", "DLV1: taken off stock when it was ordered"))

    def test_p2_an_order_changed_after_its_issue_takes_only_what_is_more(self):
        shop = self.shop(order("O1", 2), order("O2", 3, "O1"), order("O3", 5, "O2"), handed("DLV1", "O3", 5))
        self.old(shop, "RBO-OLD", [self.was("O1", 2)])
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop)), (3, 400))

    def test_p3_two_visits_of_an_order_issued_at_its_placing(self):
        o = sale("O1", [line("O1-1", 2, "Order"), line("O1-2", 3, "Order")], "Order")
        shop = self.shop(o, handed("DLV1", "O1", 2, "O1-1", at="9:00:00"), handed("DLV2", "O1", 3, "O1-2", at="11:00:00"))
        self.old(shop, "RBO-OLD", [self.was("O1", 2, "O1-1"), self.was("O1", 1, "O1-2")])     # 3 of the 5 were taken
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop)), (2, 400))
        lines = {ln["sale"]: ln["qty"] for n, i in shop.issues.items() if n != "RBO-OLD" for ln in i["lines"]}
        self.assertEqual(lines, {"DLV1": 0, "DLV2": 2})                          # the first visit uses it up first, 9:00 before 11:00

    def test_p4_a_visit_an_old_issue_names_uses_it_up_too(self):
        o = sale("O1", [line("O1-1", 2, "Order"), line("O1-2", 3, "Order", "COFFEE")], "Order")
        shop = self.shop(o, handed("DLV1", "O1", 2, "O1-1"), handed("DLV2", "O1", 2, "O1-1", at="15:00:00"))
        self.old(shop, "RBO-OLD", [self.was("O1", 2), self.was("DLV1", 2)])
        shop.issues["RBO-OLD"]["posting_date"] = TODAY
        self.issue(shop)
        self.assertEqual(self.buns(shop), 2)                                  # DLV1 used the order's two: DLV2's are new

    def test_p5_a_paid_sale_issued_at_the_sale_is_not_issued_again_its_dish_taken_now_apart(self):
        shop = self.shop(sale("S1", [line("S1-1", 1), line("S1-2", 4, "FulFillment")]), handed("DLV1", "S1", 4, "S1-2", "FulFillment"))
        self.old(shop, "RBO-OLD", [self.was("S1", 1, "S1-1"), self.was("S1", 4, "S1-2")])
        shop.issues["RBO-OLD"]["posting_date"] = TODAY
        self.issue(shop)
        self.assertEqual(self.buns(shop), 0)

    def test_p6_an_old_issue_still_short_lets_its_orders_go_and_the_hand_over_takes_them(self):
        shop = self.shop(order("O1", 2), handed("DLV1", "O1", 2), sale("S1", [line("S1-1", 1)], day="2026-10-20"))
        self.old(shop, "RBO-OLD", [self.was("O1", 2), self.was("S1", 1)], "Short")
        self.issue(shop)
        old = shop.issues["RBO-OLD"]
        self.assertEqual((self.buns(shop), self.food(shop), old["status"], [ln["sale"] for ln in old["lines"]]), (3, 240, "Issued", ["S1"]))

    def test_p7_an_old_issue_left_pending_lets_its_orders_go_too(self):
        shop = self.shop(order("O1", 2), handed("DLV1", "O1", 2))
        self.old(shop, "RBO-OLD", [self.was("O1", 2)], "Pending")
        shop.issues["RBO-OLD"]["parts"] = [{"item_code": "BUN", "qty": 2}, {"item_code": "PATTY", "qty": 2}]
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop), shop.issues["RBO-OLD"]["status"]), (2, 160, "Nothing to issue"))

    def test_p8_a_paid_sale_an_old_issue_counted_and_given_back_before_its_hand_over_gives_back_its_sale(self):
        back = sale("R1", [line("R1-1", -2, "Sale Return", custom_original_transaction_mode="FulFillment", pos_invoice_item="S1-1")],
                    "Sale Return", is_return=1)
        shop = self.shop(sale("S1", [line("S1-1", 2, "FulFillment")], day="2026-10-20"), back)
        self.old(shop, "RBO-OLD", [self.was("S1", 2)])
        self.issue(shop)
        self.assertEqual((self.buns(shop), self.food(shop)), (0, 0))

    def test_p9_a_hand_over_on_an_old_issue_still_short_counts_what_was_taken_at_the_order(self):
        for status in ("Short", "Refused", "Pending"):
            with self.subTest(status):
                shop = self.shop(order("O1", 10, day="2026-10-20"), handed("DLV1", "O1", 10, day="2026-10-21"),
                                 sale("S1", [line("S1-1", 3)], day="2026-10-21"), stock={"BUN": 0, "PATTY": 0})
                self.old(shop, "RBO-O", [self.was("O1", 10)])
                self.old(shop, "RBO-D", [self.was("DLV1", 10), self.was("S1", 3)], status)
                self.issue(shop)                                    # the store is still out of stock
                self.issue(shop)
                shop.stock.update(BUN=20, PATTY=20)
                self.issue(shop)
                self.issue(shop)
                self.assertEqual((self.buns(shop), self.food(shop)), (3, 1040))         # 10 at the order, 3 now

    def test_p10_an_order_on_an_issue_left_out_is_issued_at_its_hand_over(self):
        shop = self.shop(order("O1", 2), handed("DLV1", "O1", 2))
        self.old(shop, "RBO-OLD", [self.was("O1", 2)], "Left out")
        self.issue(shop)
        self.assertEqual(self.buns(shop), 2)                        # the manager's *Left out* took nothing off stock

    def test_p11_a_site_whose_records_are_older_than_1_2_0_still_books(self):
        back = sale("R1", [line("R1-1", -2, "Sale Return", custom_original_transaction_mode="FulFillment", pos_invoice_item="S1-1")],
                    "Sale Return", is_return=1)
        shop = self.shop(order("O1", 2), handed("DLV1", "O1", 3), sale("S1", [line("S1-1", 2, "FulFillment")]), back, old_records=True)
        was = self.was("O1", 2)
        was.pop("row")
        self.old(shop, "RBO-OLD", [was])
        code, out = self.issue(shop)
        self.assertEqual((code, self.buns(shop), self.food(shop)), (200, 1, 240), out)

    def test_q1_an_ordinary_day_costs_no_new_reads(self):
        shop = fs.FakeTenant()
        self.issue(shop)
        self.assertEqual([c for c in shop.calls if c.startswith("LIST POS Invoice")], ["LIST POS Invoice", "LIST POS Invoice Item"])
        self.assertNotIn("LIST PP RBO Issue Line", shop.calls)


class Addresses(unittest.TestCase):
    """A site refuses a request line over 4,094 bytes: every long read is cut to fit, whatever the names' length (the
    stand-in shop refuses a longer one too)."""

    def test_u2_a_kitchen_of_three_hundred_ingredients_is_short_and_works_out_its_food_cost(self):
        parts = [f"INGREDIENT WITH A LONG NAME {i:03d}" for i in range(300)]
        shop = fs.FakeTenant(sales=[sale(f"ACC-PSINV-2026-{i:05d}", [line(f"row-{i}", 1, item="FEAST")], pos_profile=f"Till number {i}")
                                    for i in range(150)], stock={})
        shop.items.update({p: {"is_stock_item": 1, "stock_uom": "Kg"} for p in parts}, FEAST={"is_stock_item": 0, "default_bom": "BOM-FEAST"})
        shop.boms["BOM-FEAST"] = {"docstatus": 1, "is_active": 1, "quantity": 1, "items": [{"item_code": p, "stock_qty": 1} for p in parts]}
        svc = Orders.svc(self, shop)
        self.assertIn("short of stock", Orders.press(self, svc, "/press/issue", "PP RBO Settings", [fs.CO])[1]["message"]["body"])
        shop.ledger = [{"item_code": p, "actual_qty": -1, "stock_value_difference": -1, "voucher_type": "Sales Invoice", "voucher_no": "x"}
                       for p in parts]
        shop.recos = {f"MAT-RECO-2026-{i:05d}": [] for i in range(200)}
        shop.foodcosts = {"FC": {"name": "FC", "company": fs.CO, "store": fs.STORE, "from_date": TODAY, "to_date": TODAY}}
        code, out = Orders.press(self, svc, "/press/foodcost", "PP RBO Food Cost", ["FC"])
        self.assertEqual((code, len(shop.foodcosts["FC"]["lines"])), (200, 300), out)

    def test_u1_every_part_of_a_long_read_fits_and_none_is_lost(self):
        for name in ("ACC-PSINV-2026-{:05d}", "CAFÉ CRÈME & BRÛLÉE, LARGE — {:05d}", "x" * 130 + "{:05d}"):
            door, seen, sizes = app.Tenant("https://a-long-store-name.staging.ivendnext.com", "k", "s"), [], []

            def data(method, path, body=None, query=None, kind=dict, door=door, seen=seen, sizes=sizes):
                sizes.append(len(f"GET {door._url(path, query)} HTTP/1.1"))
                seen.extend(query["filters"][-1][2])
                return []
            door._data = data
            names = [name.format(i) for i in range(400)]
            door.rows_in("POS Invoice Item", ["parent", "name", "item_code", "qty", "stock_qty", "net_amount", "warehouse", bo.UNDER,
                                              "transaction_mode", "custom_original_transaction_mode", "pos_invoice_item"],
                         "parent", names, [["docstatus", "=", 1]], parent="POS Invoice")
            self.assertEqual(sorted(seen), sorted(names))
            self.assertLessEqual(max(sizes), 4094)
            self.assertGreater(max(sizes), 3500)


if __name__ == "__main__":
    unittest.main()
