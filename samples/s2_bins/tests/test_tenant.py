"""The sample's door into the shop (service/tenant.py): an answer cut short is an error the service already handles.

    python3 -m unittest discover -s samples/s2_bins/tests -p 'test_*.py'
"""
import http.client
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "service"))
sys.path[1:1] = [str(HERE.parent), str(HERE)]     # core, for the own-server key; the answer's facts
import bins  # noqa: E402
import tenant  # noqa: E402
from facts import lacks  # noqa: E402


def cut_answer(*args, **kwargs):
    """What ``urlopen`` gives back when the answer starts and the connection closes before its end: reading it raises
    ``http.client.IncompleteRead``, an ``HTTPException`` that is not an ``OSError``."""
    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, *n):
            raise http.client.IncompleteRead(b"")
    return Answer()


class AnswerCutShort(unittest.TestCase):
    def test_an_answer_cut_short_is_a_tenant_error_never_a_crash(self):
        t = tenant.Tenant("https://shop.example", "k", "s")
        with mock.patch.object(tenant.urllib.request, "urlopen", cut_answer):
            with self.assertRaises(tenant.TenantError) as e:
                t.get("Item", "X")
        self.assertIn("IncompleteRead", str(e.exception))


if __name__ == "__main__":
    unittest.main()


class BookedSale(unittest.TestCase):
    """What a till's documents take off the shop floor: 5 of A in one bin, and an order of 2 from the order to its bill."""

    def left(self, *sales):
        row = {"name": "SF-01--A", "item": "A", "bin": "SF-01", "qty": 5, "kind": "Shop floor", "movements": []}

        class Shop:
            def get(self, doctype, name):
                return dict(row) if doctype == bins.ITEM_IN_BIN else {"docstatus": 1, "name": name, **dict(sales)[name]}

            def list(self, *a):
                return [{"name": row["name"]}]

            def update(self, doctype, name, body):
                row.update(body)
        for name, sale in sales:
            bins.booked_sale(Shop(), "Sales Invoice" if name.startswith("SI") else "POS Invoice", name)
        return row["qty"]

    def test_an_order_takes_its_goods_once_when_they_leave(self):
        line = {"item_code": "A", "qty": 2, "warehouse": "Main"}
        self.assertEqual(self.left(("O1", {"transaction_mode": "Order", "items": [line]})), 5)
        self.assertEqual(self.left(("O1", {"transaction_mode": "Order", "items": [line]}), ("P1", {"transaction_mode": "AR-SO", "items": []}),
                                   ("D1", {"transaction_mode": "Delivery", "items": [line]}), ("SI-1", {"update_stock": 0, "items": [line]})), 3)
        self.assertEqual(self.left(("S1", {"transaction_mode": "Sale", "items": [{**line, "transaction_mode": "FulFillment"}, {**line, "qty": 1}]})), 4)


class OwnServerNames(unittest.TestCase):
    """The own-server key (``bins.point_names``): names it cannot read leave the codes, never a refusal."""

    def test_a_refused_names_read_answers_with_codes(self):
        import bins
        import core

        class Shop:
            def list(self, doctype, fields, filters, **k):
                if doctype == "Item":
                    raise tenant.TenantError("not permitted", 403)
                return [{"name": "x", "item": "LMK-PA-01", "bin": "AU-E1-49", "qty": 40, "kind": "Shop floor"}]

        ctx = {"store": "Austin", "lines": [{"item_code": "LMK-PA-01", "qty": 1, "uom": "Nos", "luid": "1"}]}
        self.assertEqual(bins.point_names(Shop(), ctx), {})
        m = core.where_answer(ctx, bins.point_rows(Shop(), ctx), bins.point_names(Shop(), ctx))["message"]
        self.assertEqual(m["level"], "success")
        self.assertEqual(lacks(m["body"], [("LMK-PA-01", "AU-E1-49", 40)]), [])   # the facts, never the sentence
