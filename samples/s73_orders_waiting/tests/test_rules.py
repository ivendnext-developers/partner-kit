"""S73's core: what is still to hand over, which till orders make lines, when a line closes, the stock a store has,
oldest order first, and each line's next state.

    python3 -m unittest discover -s samples/s73_orders_waiting/tests -p 'test_*.py'
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import wfs  # noqa: E402


def so_row(order, row, item, qty, delivered=0, store="Store A", cf=1, status="To Deliver and Bill", docstatus=1,
           customer="C1", day="2026-12-10"):
    return {"name": order, "status": status, "docstatus": docstatus, "customer": customer, "transaction_date": day,
            "row": row, "item_code": item, "warehouse": store, "stock_qty": qty * cf,
            "delivered_qty": delivered, "conversion_factor": cf}


def inv(name, order, selling="Store A", day="2026-12-10"):
    return {"name": name, "set_warehouse": selling, "custom_sale_order_reference_number": order, "posting_date": day}


class DeliverTest(unittest.TestCase):
    def test_what_is_left_is_in_the_stock_unit(self):
        self.assertEqual(wfs.to_deliver({"stock_qty": 12, "delivered_qty": 1, "conversion_factor": 6}), 6)
        self.assertEqual(wfs.to_deliver({"stock_qty": 2, "delivered_qty": 2, "conversion_factor": 1}), 0)
        self.assertEqual(wfs.to_deliver({"stock_qty": 3, "delivered_qty": 0, "conversion_factor": 0}), 3)


class NewLinesTest(unittest.TestCase):
    def setUp(self):
        wfs.use_prefix("PP WFS")

    def test_each_undelivered_stock_line_of_a_till_order_makes_one_waiting_line(self):
        so = wfs.orders([so_row("SO1", "r1", "PHONE", 1, store="Store B"),
                         so_row("SO1", "r2", "CASE", 2, delivered=2), so_row("SO1", "r3", "SERVICE", 1)])
        got = wfs.new_lines([inv("PI1", "SO1")], so, set(), {"PHONE", "CASE"}, {"Store B": "mgr@b"})
        self.assertEqual(len(got), 1)                       # CASE delivered, SERVICE not a stock item
        self.assertEqual({k: got[0][k] for k in ("order_line", "item", "qty", "store", "selling_store", "tell",
                                                 "workflow_state", "customer", "till_order")},
                         {"order_line": "r1", "item": "PHONE", "qty": 1, "store": "Store B", "selling_store": "Store A",
                          "tell": "mgr@b", "workflow_state": wfs.WAITING, "customer": "C1",
                          "till_order": "PI1"})    # filled by Store B: followed there, its person told

    def test_the_oldest_order_is_followed_first(self):
        so = wfs.orders([so_row("SO2", "r2", "PHONE", 1, day="2026-12-12"), so_row("SO1", "r1", "PHONE", 1)])
        got = wfs.new_lines([inv("PI2", "SO2", day="2026-12-12"), inv("PI1", "SO1")], so, set(), {"PHONE"}, {})
        self.assertEqual([g["order_line"] for g in got], ["r1", "r2"])

    def test_a_line_already_followed_or_an_order_closed_makes_none(self):
        so = wfs.orders([so_row("SO1", "r1", "PHONE", 1), so_row("SO2", "r2", "PHONE", 1, status="Closed"),
                         so_row("SO3", "r3", "PHONE", 1, docstatus=2)])
        got = wfs.new_lines([inv("PI1", "SO1"), inv("PI2", "SO2"), inv("PI3", "SO3"), inv("PI4", "SO9")], so,
                            {"r1"}, {"PHONE"}, {})
        self.assertEqual(got, [])

    def test_two_invoices_naming_one_order_make_its_lines_once(self):
        so = wfs.orders([so_row("SO1", "r1", "PHONE", 1)])
        self.assertEqual(len(wfs.new_lines([inv("PI1", "SO1"), inv("PI1b", "SO1")], so, set(), {"PHONE"}, {})), 1)


class ClosingTest(unittest.TestCase):
    def line(self):
        return {"order_line": "r1"}

    def test_why_a_line_closes(self):
        cases = [(None, wfs.CANCELLED), (so_row("SO1", "r1", "X", 1, docstatus=2), wfs.CANCELLED),
                 (so_row("SO1", "r1", "X", 1, status="Closed"), wfs.ORDER_CLOSED),
                 (so_row("SO1", "r9", "X", 1), wfs.CANCELLED),
                 (so_row("SO1", "r1", "X", 1, delivered=1), wfs.DELIVERED),
                 (so_row("SO1", "r1", "X", 1, status="Completed"), wfs.DELIVERED),
                 (so_row("SO1", "r1", "X", 2, delivered=1), "")]
        for row, why in cases:
            order = wfs.orders([row])["SO1"] if row else None
            self.assertEqual(wfs.closing(self.line(), order), why, row)


class StockTest(unittest.TestCase):
    def test_stock_on_hand_less_the_tills_sales_not_yet_booked(self):
        got = wfs.available([{"item_code": "X", "warehouse": "A", "actual_qty": 3}],
                            [{"item_code": "X", "warehouse": "A", "qty": 2}, {"item_code": "Y", "warehouse": "A", "qty": 1}], [])
        self.assertEqual(got, {("X", "A"): 1.0, ("Y", "A"): -1.0})

    def test_units_another_order_holds_are_not_offered_but_our_own_are(self):
        ours = [{"item": "X", "store": "A", "qty": 2}]
        bins = [{"item_code": "X", "warehouse": "A", "actual_qty": 5, "reserved_qty": 3}]     # our 2 and a web order's 1
        self.assertEqual(wfs.available(bins, [], ours), {("X", "A"): 4.0})
        self.assertEqual(wfs.available([dict(bins[0], reserved_qty=1)], [], ours), {("X", "A"): 5.0})

    def test_the_oldest_order_takes_the_units_first(self):
        lines = [{"name": "L2", "item": "X", "store": "A", "qty": 1, "ordered_on": "2026-12-12"},
                 {"name": "L1", "item": "X", "store": "A", "qty": 1, "ordered_on": "2026-12-10"},
                 {"name": "L3", "item": "X", "store": "B", "qty": 1, "ordered_on": "2026-12-01"}]
        self.assertEqual(wfs.covered(lines, {("X", "A"): 1}), {"L1": True, "L2": False, "L3": False})
        self.assertEqual(wfs.covered(lines, {("X", "A"): 2, ("X", "B"): 1}), {"L1": True, "L2": True, "L3": True})


class StateTest(unittest.TestCase):
    def setUp(self):
        wfs.use_prefix("PP WFS")

    def test_waiting_comes_in_only_after_it_waited(self):
        self.assertEqual(wfs.next_state(wfs.WAITING, True, False), wfs.IN_STOCK)
        self.assertEqual(wfs.next_state(wfs.WAITING, True, True), wfs.HAD)
        self.assertEqual(wfs.next_state(wfs.WAITING, False, True), "")

    def test_gone_again_goes_back_to_waiting_but_told_stays(self):
        self.assertEqual(wfs.next_state(wfs.IN_STOCK, False, False), wfs.WAITING)
        self.assertEqual(wfs.next_state(wfs.HAD, False, False), wfs.WAITING)
        self.assertEqual(wfs.next_state(wfs.TOLD, False, False), "")
        self.assertEqual(wfs.next_state(wfs.IN_STOCK, True, False), "")


class PlanTest(unittest.TestCase):
    def setUp(self):
        wfs.use_prefix("PP WFS")

    def test_only_what_changed_is_written(self):
        so = wfs.orders([so_row("SO1", "r1", "X", 2, delivered=1), so_row("SO2", "r2", "X", 1, status="Closed"),
                         so_row("SO3", "r3", "X", 1, day="2026-12-11")])
        lines = [{"name": "L1", "order_line": "r1", "sales_order": "SO1", "item": "X", "qty": 2, "store": "Store A",
                  "ordered_on": "2026-12-10", "tell": "", "workflow_state": wfs.WAITING},
                 {"name": "L2", "order_line": "r2", "sales_order": "SO2", "item": "X", "qty": 1, "store": "Store A",
                  "ordered_on": "2026-12-09", "tell": "", "workflow_state": wfs.TOLD},
                 {"name": "L3", "order_line": "r3", "sales_order": "SO3", "item": "X", "qty": 1, "store": "Store A",
                  "ordered_on": "2026-12-11", "tell": "m@a", "workflow_state": wfs.WAITING}]
        got = dict(wfs.plan(lines, so, {("X", "Store A"): 1}, {"Store A": "m@a"}, set()))
        self.assertEqual(got, {"L1": {"qty": 1, "tell": "m@a", "workflow_state": wfs.IN_STOCK},
                               "L2": {"workflow_state": wfs.CLOSED, "closed_why": wfs.ORDER_CLOSED}})

    def test_a_line_first_seen_with_stock_there_is_never_announced(self):
        so = wfs.orders([so_row("SO1", "r1", "X", 1)])
        lines = [{"name": "L1", "order_line": "r1", "sales_order": "SO1", "item": "X", "qty": 1, "store": "Store A",
                  "ordered_on": "2026-12-10", "tell": "", "workflow_state": wfs.WAITING}]
        self.assertEqual(wfs.plan(lines, so, {("X", "Store A"): 1}, {}, {"L1"}), [("L1", {"workflow_state": wfs.HAD})])


class PrefixTest(unittest.TestCase):
    def tearDown(self):
        wfs.use_prefix("PP WFS")

    def test_the_library_copy_takes_its_own_names(self):
        wfs.use_prefix("IVENDNEXT WFS")
        self.assertEqual((wfs.LINE, wfs.IN_STOCK, wfs.field("tell")),
                         ("IVENDNEXT WFS Waiting Line", "IVENDNEXT WFS In stock", "ivendnext_wfs_tell"))


if __name__ == "__main__":
    unittest.main()
