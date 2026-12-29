"""S35 1.3.0: what a store's tills hold (``app.held_by_tills``), each kind of till sale counted by hand. The record API's list
read is stood in by one that applies the filters it is given to the sales below, so a filter left out gives a wrong count.
Our test bench rings the same sales at a real till and compares the figure with the engine's own.

    python3 -m unittest discover -s samples/s35_call_centre_orders/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402

LINE, PART = "POS Invoice Item", "Packed Item"


def sale(*lines, mode="Sale", booked="", note="", status=1, parts=(), ago=0):
    """A till document of ``ago`` days back: ``lines`` are (item, units, how it was sold, handed over, brought back); ``parts`` (item, units, line)."""
    day = datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=ago)
    return {"docstatus": status, "posting_date": day.isoformat(), "transaction_mode": mode, "consolidated_invoice": booked, "custom_consolidated_credit_note": note,
            LINE: [{"name": f"r{i}", "item_code": x[0], "warehouse": "W", "stock_qty": x[1], "transaction_mode": x[2],
                    "custom_is_fulfillment_delivered": (x + (0, 0))[3], "custom_is_fulfillment_returned": (x + (0, 0))[4]} for i, x in enumerate(lines)],
            PART: [{"item_code": p[0], "warehouse": "W", "qty": p[1], "parent_detail_docname": p[2]} for p in parts]}


def rows_of(sales):
    """The list read over ``sales``: a sale joined with its lines and its sets' parts, filtered, and summed when grouped."""
    def ok(row, f):
        table, field, op, want = f if len(f) == 4 else ("POS Invoice", *f)
        have = row[table].get(field) if row.get(table) else None
        return {"=": lambda: have == want, "!=": lambda: (have or "") != want, "in": lambda: have in want, ">=": lambda: have >= want,
                "is": lambda: bool(have) == (want == "set")}[op]()

    def rows(doctype, fields, filters, group_by=""):
        assert doctype == "POS Invoice"
        out, tables = [], {x[0] for x in filters if len(x) == 4} | ({PART} if any(PART in x for x in fields) else set())
        for s in sales:
            for ln in (s[LINE] or [None]) if LINE in tables or any(LINE in x for x in fields) else [None]:
                for p in (s[PART] or [None]) if PART in tables else [None]:
                    row = {"POS Invoice": s, LINE: ln, PART: p}
                    if all(ok(row, f) for f in filters):
                        got = p if PART in fields[0] else ln
                        out.append({"item_code": got["item_code"], "warehouse": got["warehouse"], "qty": got.get("qty", got.get("stock_qty")),
                                    "of_line": got.get("parent_detail_docname"), "line": (ln or {}).get("name")})
        if group_by:
            total: dict = {}
            for r in out:
                k = (r["item_code"], r["warehouse"])
                total[k] = total.get(k, 0) + r["qty"]
            return [{"item_code": i, "warehouse": w, "qty": q} for (i, w), q in total.items()]
        return out
    return rows


def held(*sales, item="A", stores=("W",)):
    reads = app.held_by_tills(rows_of(sales), [item], list(stores) if stores else None)
    return sum(r["qty"] for read in reads for r in read())


class TillsHold(unittest.TestCase):
    def test_a_sale_holds_its_units_until_it_is_booked(self):
        self.assertEqual(held(sale(("A", 3, "Sale"))), 3)
        self.assertEqual(held(sale(("A", 3, "Sale"), booked="SINV-1")), 0)
        self.assertEqual(held(sale(("A", 3, "Sale"), status=2)), 0)                       # canceled
        self.assertEqual(held(sale(("A", 3, "Sale")), item="B"), 0)

    def test_a_return_gives_its_units_back_until_it_is_booked_and_never_after(self):
        self.assertEqual(held(sale(("A", 3, "Sale")), sale(("A", -2, "Item Return"), mode="Sale Return")), 1)
        self.assertEqual(held(sale(("A", -2, "Item Return"), mode="Sale Return", note="SINV-RET-1")), 0)     # the shelf has them

    def test_goods_paid_for_and_not_collected_are_held(self):
        self.assertEqual(held(sale(("A", 4, "FulFillment"))), 4)
        self.assertEqual(held(sale(("A", 4, "FulFillment"), booked="SINV-1")), 4)
        self.assertEqual(held(sale(("A", 4, "FulFillment", 1), booked="SINV-1"), sale(("A", 4, "Delivery"), mode="Delivery", booked="SINV-1")), 0)
        self.assertEqual(held(sale(("A", 4, "FulFillment", 0, 1), booked="SINV-1")), 0)     # brought back before it was collected

    def test_a_till_order_is_held_by_its_sales_order_and_not_again_here(self):
        self.assertEqual(held(sale(("A", 4, "Order"), mode="Order")), 0)
        self.assertEqual(held(sale(("A", 4, "Order"), mode="Order"), sale(("A", 4, "Delivery"), mode="Delivery")), 0)

    def test_a_set_holds_its_parts_as_its_own_line_was_sold(self):
        part = [("A", 2, "r0")]
        self.assertEqual(held(sale(("SET", 1, "Sale"), parts=part)), 2)
        self.assertEqual(held(sale(("SET", 1, "Sale"), booked="S", parts=part)), 0)
        self.assertEqual(held(sale(("SET", 1, "FulFillment"), booked="S", parts=part)), 2)      # paid for, not collected
        self.assertEqual(held(sale(("SET", 1, "FulFillment", 1), booked="S", parts=part)), 0)
        self.assertEqual(held(sale(("SET", 1, "Order"), mode="Order", parts=part)), 0)
        # taken now, beside another line to be collected: only that line's own parts are held once the sale is booked
        self.assertEqual(held(sale(("SET", 1, "Sale"), ("B", 1, "FulFillment"), booked="S", parts=part)), 0)
        self.assertEqual(held(sale(("SET", 1, "Sale"), ("B", 1, "Sale"), parts=part)), 2)        # counted once, not once a line

    def test_with_no_stores_named_every_store_is_read(self):
        self.assertEqual(held(sale(("A", 3, "Sale")), stores=None), 3)
        self.assertEqual(held(sale(("A", 3, "Sale")), stores=("X",)), 0)

    def free(self, *sales, shelf=20):
        """The app's own figure for A at W, the shelf's units less what the reads above give."""
        door = app.Tenant("https://shop.example", "k", "s")
        door.rows = lambda doctype, fields, filters, group_by="": (
            [{"item_code": "A", "warehouse": "W", "actual_qty": shelf, "reserved_qty": 0}] if doctype == "Bin"
            else rows_of(sales)(doctype, fields, filters, group_by))
        return door.stock(["A"], ["W"])[("A", "W")]

    def test_a_sale_not_booked_is_looked_for_in_the_last_two_weeks_alone(self):
        """In every sale ever rung, a best-seller's read outlasts the press (a million sales, bench, 30 Dec). A sale still not booked
        after two weeks is a close that failed; goods paid for and not collected count however old."""
        self.assertEqual(self.free(sale(("A", 3, "Sale"), ago=13), sale(("A", 5, "Sale"), ago=16)), 17)
        self.assertEqual(self.free(sale(("SET", 1, "Sale"), parts=[("A", 2, "r0")], ago=13), sale(("SET", 1, "Sale"), parts=[("A", 4, "r0")], ago=16)), 18)
        self.assertEqual(self.free(sale(("A", 4, "FulFillment"), booked="SINV-1", ago=200),
                                   sale(("SET", 1, "FulFillment"), booked="SINV-2", parts=[("A", 2, "r0")], ago=200)), 14)


if __name__ == "__main__":
    unittest.main()
