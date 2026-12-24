"""S68 0.3: an order counts once, on its invoice. The stand-in keeps the documents a site books for each kind of sale (as
measured on a real site: the till books an order, each change of it, its cancel and its hand-over as POS Invoices) and
answers each read by its own filters, so a filter that is missing or wrong moves a figure here.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import unittest

import test_service as T  # sets the paths
import app
import fls
from test_core import A, B, CO

D1, D2, D3, LY = "2026-12-07", "2026-12-08", "2026-12-09", "2025-12-10"
POS, SI = "POS Invoice", "Sales Invoice"


class Books(T.FakeTenant):
    """Documents in, sums out, by the filters each read names."""

    def __init__(self):
        super().__init__()
        self.docs = []

    def add(self, day, doctype, net, mode=None, store=A, till="A-1", consolidated=0, customer="Mary", is_return=0, docstatus=1,
            company=CO, against=None, opening="No"):
        self.docs.append({"doctype": doctype, "docstatus": docstatus, "company": company, "posting_date": day, "base_net_total": net,
                          "transaction_mode": mode, "is_consolidated": consolidated, "set_warehouse": store, "against_store": against, "till": till,
                          "terminal": till, "customer": customer, "is_return": is_return, "cashier": "ann@x",
                          "posting_time": "09:05:00", "is_opening": opening})

    @staticmethod
    def holds(d, f, op, v):
        got = d[f]
        if op in ("in", "not in"):
            return ((got or "") in v) == (op == "in")        # the site reads a blank as an empty text
        return got == v if op == "=" else got != v

    def rows(self, doctype, fields, filters, timeout=None, group_by=""):
        if doctype not in (POS, SI) or group_by == "company":
            return super().rows(doctype, fields, filters, timeout, group_by)
        self._check(("rows", doctype, "", group_by), timeout)
        docs = [d for d in self.docs if d["doctype"] == doctype and all(self.holds(d, *f) for f in filters)]
        if not group_by:
            return docs
        out = {}
        for d in docs:
            key = (d["till"], None) if doctype == POS else (d["set_warehouse"], d["against_store"])
            r = out.setdefault(key, {"till": key[0], "terminal": key[0], "store": key[0], "against_store": key[1], "net": 0.0, "count": 0})
            r["net"] += d["base_net_total"]
            r["count"] += 1
        return list(out.values())


class Orders(unittest.TestCase):
    def setUp(self):
        self.s = Books()
        self.svc = app.Service(T.CONF, tenant=self.s, now=lambda: T.NOW, clock=T.Clock())

    def flash(self, day):
        name = f"FLS-{day}"
        self.s.reports[name] = {"name": name, "flash_date": day, "company": CO, "workflow_state": fls.DRAFT, "flash_version": 1}
        self.svc.work_out(self.s, T.SITE, name, app.Clock(None, 5.0, T.Clock()))
        return self.s.reports[name]

    def says(self, *want):
        for day, sales, till, invoices in want:
            f = self.flash(day)
            self.assertEqual((f["sales"], f["till_sales"], f["invoice_sales"]), (sales, till, invoices), day)

    def test_an_ordinary_sale_and_its_return_count_on_their_days_and_the_close_s_own_invoice_never(self):
        self.s.add(D1, POS, 300.0, "Sale")
        self.s.add(D1, SI, 300.0, consolidated=1)
        self.s.add(D2, POS, -100.0, "Sale Return", is_return=1)
        self.says((D1, 300.0, 300.0, 0), (D2, -100.0, -100.0, 0))

    def test_a_sale_made_in_desk_with_no_mode_still_counts(self):
        self.s.add(D1, POS, 80.0, None)
        self.says((D1, 80.0, 80.0, 0))

    def test_an_order_counts_once_on_the_day_it_is_handed_over(self):
        self.s.add(D1, POS, 200.0, "Order")
        self.s.add(D2, POS, 200.0, "Delivery")
        self.s.add(D2, SI, 200.0)
        self.says((D1, 0, 0, 0), (D2, 200.0, 0, 200.0))

    def test_a_changed_order_counts_as_it_was_last_changed_and_a_cancelled_one_never(self):
        self.s.add(D1, POS, 200.0, "Order")
        self.s.add(D2, POS, 300.0, "Order")                # the change: a new order, the old one stays
        self.s.add(D3, POS, 300.0, "Delivery")
        self.s.add(D3, SI, 300.0)
        self.s.add(D1, POS, 50.0, "Order", store=B, till="B-1")
        self.s.add(D2, POS, -50.0, "Order", store=B, till="B-1", is_return=1)
        self.says((D1, 0, 0, 0), (D2, 0, 0, 0), (D3, 300.0, 0, 300.0))

    def test_an_order_the_back_office_delivers_counts_the_day_it_is_billed(self):
        self.s.add(D1, POS, 200.0, "Order")
        self.says((D1, 0, 0, 0), (D2, 0, 0, 0))            # delivered on the 8th, not billed: on no flash yet
        self.s.add(D3, SI, 200.0)
        self.says((D3, 200.0, 0, 200.0))

    def test_a_sale_paid_in_full_and_collected_later_counts_the_day_it_is_rung(self):
        self.s.add(D1, POS, 200.0, "Sale")
        self.s.add(D2, POS, 200.0, "Delivery")             # its hand-over makes no invoice of its own
        self.says((D1, 200.0, 200.0, 0), (D2, 0, 0, 0))

    def test_an_order_handed_over_and_returned_at_the_till_comes_off_once(self):
        self.s.add(D1, POS, 200.0, "Delivery")
        self.s.add(D1, SI, 200.0)
        self.s.add(D2, POS, -200.0, "Sale Return", is_return=1)
        self.says((D1, 200.0, 0, 200.0), (D2, -200.0, -200.0, 0))

    def test_an_order_handed_over_in_two_visits_counts_each_part_on_its_day(self):
        self.s.add(D1, POS, 142.0, "Order")
        for day, part in ((D2, 87.0), (D3, 55.0)):
            self.s.add(day, POS, part, "Delivery")
            self.s.add(day, SI, part)
        self.says((D1, 0, 0, 0), (D2, 87.0, 0, 87.0), (D3, 55.0, 0, 55.0))

    def test_a_credit_note_made_in_desk_counts_in_its_invoices_store(self):
        self.s.add(D2, SI, 200.0)
        self.s.add(D2, SI, -50.0, store="", against=A, is_return=1)       # iVendNext makes it with no store of its own
        self.s.add(D2, SI, 10.0, store="")
        self.s.add(LY, SI, -30.0, store="", against=B, is_return=1)
        self.assertEqual({r["store"]: r["sales"] for r in self.flash(D2)["store_lines"]}, {A: 150.0, fls.NO_STORE: 10.0})
        self.assertEqual({r["store"]: r["last_year"] for r in self.flash(D3)["store_lines"] if r["last_year"]}, {B: -30.0})

    def test_an_opening_invoice_is_no_sale_this_year_or_last(self):
        for day in (D1, LY):
            self.s.add(day, SI, 1240.0, store="", opening="Yes")        # a balance brought from the old system
            self.s.add(day, SI, 200.0)
            self.s.add(day, SI, 30.0, opening=None)                     # an invoice that names neither is a sale
        self.says((D1, 230.0, 0, 230.0))
        self.assertEqual(self.flash(D3)["last_year"], 230.0)

    def test_last_year_counts_the_same_way(self):
        for mode in ("Order", "Delivery", "Quotation"):
            self.s.add(LY, POS, 500.0, mode)
        self.s.add(LY, SI, 500.0)
        self.assertEqual(self.flash(D3)["last_year"], 500.0)

    def test_each_store_has_its_own_order_and_a_quotation_is_no_sale(self):
        self.s.add(D1, SI, 200.0, store=A)
        self.s.add(D1, SI, 90.0, store=B)
        self.s.add(D1, POS, 70.0, "Quotation")
        self.assertEqual({r["store"]: r["sales"] for r in self.flash(D1)["store_lines"]}, {A: 200.0, B: 90.0})

    def test_customers_named_and_till_use_count_the_same_sales(self):
        self.s.add(D1, POS, 10.0, "Sale", customer="Walk-in A")
        self.s.add(D1, POS, 200.0, "Order")
        self.s.add(D1, POS, 200.0, "Delivery")
        f = self.flash(D1)
        self.assertEqual((f["capture"], [r["sales"] for r in f["cashier_lines"]], [r["sales"] for r in f["hour_lines"]]), (0.0, [1], [1]))


if __name__ == "__main__":
    unittest.main()
