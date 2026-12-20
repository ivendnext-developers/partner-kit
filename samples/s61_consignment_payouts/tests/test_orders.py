"""S61 1.5.0: a till order is paid once, when its goods are handed over, for a share and for a cost per unit sold alike. The
till books an order, each change of it and its hand-over as till invoices of their own, and the hand-over's Sales Invoice
beside them: only that invoice is the sale. A sale paid in full and handed over later is paid on the sale's own line. What
an earlier version paid on an order or a hand-over is taken back once, on a payout a person reads and pays. And every
address the service asks stays under the 4,094 bytes a retailer's site takes.

    python3 -m unittest discover -s samples/s61_consignment_payouts/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import consign  # noqa: E402
from fakeshop import FakeShop  # noqa: E402
from test_service import CONF, ITEM, body, signed  # noqa: E402

T, I = "POS Invoice", "Sales Invoice"          # noqa: E741
TODAY = datetime.date.today()


def days_ago(n):
    return (TODAY - datetime.timedelta(days=n)).isoformat()


class Base(unittest.TestCase):
    """C1 at 40% owns A; the supplier S1 is paid 7.00 a unit of B until ten days ago, 8.00 until two
    days ago and 9.00 since."""

    def setUp(self):
        self.s = FakeShop()
        self.s.consignors = {"C1": {"share": 40, "since": days_ago(60)},
                             "S1": {"share": 0, "since": days_ago(60), "terms": consign.COST_TERMS, "supplier": "SUP"}}
        self.s.items = [{"name": "A", "item_name": "Coat", "stock_uom": "Nos", ITEM + "consignor": "C1", ITEM + "share": 0},
                        {"name": "B", "item_name": "Milk", "stock_uom": "Nos", ITEM + "consignor": "S1", ITEM + "share": 0}]
        self.s.prices = [{"item_code": "B", "price_list_rate": r, "valid_from": d, "supplier": "SUP", "uom": "Nos", "currency": "USD",
                          "buying": 1} for r, d in ((7, days_ago(90)), (8, days_ago(10)), (9, days_ago(2)))]
        self.svc = app.Service(CONF, self.s)
        self.n = 0

    def tearDown(self):
        consign.use_prefix("PP CSG")

    # the till's documents, each with a line of A (100.00) and of B, as the bench's books hold them
    def ring(self, typ, name, qty=2, **kw):
        of = kw.pop("of", None)
        self.s.sale(typ, name, [(f"{name}-A", "A", 100.0 * qty * (-1 if kw.get("is_return") else 1)),
                                (f"{name}-B", "B", 50.0 * qty * (-1 if kw.get("is_return") else 1))], qty=qty,
                    of={f"{name}-{x}": f"{of}-{x}" for x in "AB"} if of else None, **kw)

    def order(self, name, qty=2, day=5):
        self.ring(T, name, qty, mode="Order", day=days_ago(day))

    def hand_over(self, order, qty=2, day=3):
        self.ring(T, f"D-{order}", qty, mode="Delivery", day=days_ago(day), of=order)
        self.ring(I, f"SI-{order}", qty, day=days_ago(day))

    def give_back(self, order, qty=2, day=1):
        self.ring(T, f"R-{order}", qty, mode="Sale Return", is_return=1, return_against=order, day=days_ago(day), of=order)

    def press(self, sub="work", name="P-1"):
        raw = body(name)
        code, out = self.svc.handle("POST", f"/csg/{sub}", signed(raw, {"work": "w-secret", "pay": "p-secret"}[sub]), raw)
        self.assertEqual(code, 200, out)
        return out["message"]["body"]

    def work(self, who, name=None):
        self.n += 1
        name = name or f"P-{self.n}"
        self.s.payout(name, consignor=who, up_to=TODAY.isoformat())
        self.press(name=name)
        return name

    def lines(self, name):
        return {r["sale_line"]: (r["kind"], r["payout"]) for r in self.s.payouts[name]["lines"]}

    def owed(self):
        """What each of the two is owed now, on payouts dropped after."""
        out = []
        for who in ("C1", "S1"):
            p = self.work(who)
            out.append(self.s.payouts[p]["payout_total"])
            self.s.payouts[p]["workflow_state"] = consign.CANCELLED
        return tuple(out)

    def pay(self, name):
        self.s.payouts[name].update(paid_with="Cash", paid_on=TODAY.isoformat())
        return self.press("pay", name)


class AnOrderIsPaidOnce(Base):
    def test_o1_an_order_not_handed_over_owes_nothing(self):
        self.order("O1")
        self.assertEqual(self.owed(), (0.0, 0.0))

    def test_o2_handed_over_it_is_paid_once_on_the_hand_overs_own_invoice(self):
        self.order("O1")
        self.hand_over("O1")
        self.assertEqual(self.owed(), (80.0, 16.0))
        self.assertEqual(self.lines(self.work("C1")), {"SI-O1-A": ("Sale", 80.0)})

    def test_o3_changed_then_handed_over_the_changed_order_alone_is_paid(self):
        self.order("O1")
        self.order("O2", 3)                                        # the till's change: a new order naming the old one
        self.assertEqual(self.owed(), (0.0, 0.0))
        self.hand_over("O2", 3)
        self.assertEqual(self.owed(), (120.0, 24.0))

    def test_o4_a_cancelled_order_shows_no_line(self):
        self.order("O1")
        self.ring(T, "X-O1", mode="Order", is_return=1, return_against="O1", day=days_ago(4), of="O1")
        self.assertEqual(self.lines(self.work("C1")), {})

    def test_o5_a_sale_paid_in_full_and_handed_over_later_is_paid_on_the_sale(self):
        self.ring(T, "S1", mode="Sale", day=days_ago(5))
        self.ring(I, "SI-S1", day=days_ago(5), consolidated=1)     # posted with the sale; its hand-over books no invoice
        self.assertEqual(self.owed(), (80.0, 14.0 + 2.0))
        self.ring(T, "D-S1", mode="Delivery", day=days_ago(3), of="S1")
        self.assertEqual(self.owed(), (80.0, 16.0))

    def test_o6_returned_after_the_hand_over_nothing_is_left_owed(self):
        self.order("O1")
        self.hand_over("O1")
        self.give_back("O1")
        self.assertEqual(self.owed(), (0.0, 0.0))

    def test_o6b_one_of_two_returned_after_the_hand_over_leaves_one_owed(self):
        self.order("O1")
        self.hand_over("O1")
        self.give_back("O1", qty=1)
        self.assertEqual(self.owed(), (40.0, 8.0))

    def test_o7_a_quotation_sells_nothing_and_a_till_sale_with_no_mode_does(self):
        self.ring(T, "Q1", mode="Quotation", day=days_ago(5))
        self.ring(T, "OLD", day=days_ago(5))
        self.s.heads[T][-1]["transaction_mode"] = None
        self.assertEqual(self.owed(), (80.0, 16.0))

    def test_o8_a_return_of_an_order_is_priced_on_the_day_it_was_handed_over(self):
        self.order("O1", day=20)                                   # 7.00 that day
        self.hand_over("O1", day=3)                                # 8.00
        self.give_back("O1")
        p = self.work("S1")
        self.assertEqual(sorted(v for _k, v in self.lines(p).values()), [-16.0, 16.0])

    def test_o9_handed_over_in_visits_the_latest_before_the_return_prices_it(self):
        days = [{"line": "L1", "day": "2026-12-01"}, {"line": "L1", "day": "2026-12-05"}, {"line": "L1", "day": "2026-12-09"},
                {"line": "L2", "day": "2026-12-07"}, {"line": None, "day": "2026-12-07"}]
        self.assertEqual(consign.handed_over({"pos_invoice_item": "L1"}, days, "2026-12-08"), "2026-12-05")
        self.assertIsNone(consign.handed_over({"pos_invoice_item": "L3"}, days, "2026-12-08"))
        self.assertIsNone(consign.handed_over({}, days, "2026-12-08"))


class WhatAnEarlierVersionPaid(Base):
    """A payout paid before 1.5.0 holds the order's line, its hand-over's and the invoice's."""

    def old_payout(self, who, item, sales, amount, part):
        rows = [{"sale_type": t, "sale": n, "sale_row": f"{n}-{item}", "sale_line": f"{n}-{item}", "kind": "Return" if a < 0 else "Sale",
                 "posting_date": days_ago(5), "item_code": item, "item_name": item, "qty": 2, "sale_amount": amount * a, "share": 40,
                 "payout": part * a} for t, n, a in sales]
        self.s.payout("OLD", consignor=who, state=consign.PAID, lines=rows, up_to=days_ago(2), paid_on=days_ago(2),
                      lines_paid=len(rows), settled_to=days_ago(3), payout_total=sum(r["payout"] for r in rows))

    def test_p1_paid_three_times_the_next_payout_takes_two_back_once(self):
        self.order("O1")
        self.hand_over("O1")
        self.old_payout("C1", "A", [(T, "O1", 1), (T, "D-O1", 1), (I, "SI-O1", 1)], 200.0, 80.0)
        self.ring(T, "NEW", 5, mode="Sale", day=days_ago(0))
        p = self.work("C1")
        self.assertEqual(self.lines(p), {"O1-A/1": ("Taken back", -80.0), "D-O1-A/1": ("Taken back", -80.0), "NEW-A": ("Sale", 200.0)})
        self.assertEqual(self.s.payouts[p]["payout_total"], 40.0)
        self.assertEqual(self.s.payouts[p]["summary"], "3 lines: 1 sale, 2 till order lines put right. Sold for 100.00 USD; the "
                         "consignor's share 40.00 USD. Takes off 160.00 USD for till orders earlier payouts paid too early or twice: "
                         "an order is paid once, when it is handed over.")
        self.assertIn("Paid: 40.00 USD", self.pay(p))
        self.assertEqual(self.lines(self.work("C1")), {})          # taken back once

    def test_p2_paid_while_it_waited_it_is_taken_back_and_paid_when_handed_over(self):
        self.order("O1")
        self.old_payout("C1", "A", [(T, "O1", 1)], 200.0, 80.0)
        p = self.work("C1")
        self.assertEqual(self.lines(p), {"O1-A/1": ("Taken back", -80.0)})
        self.assertTrue(self.s.payouts[p]["summary"].startswith("Nothing to pay yet: what is taken back and returned is more"))
        self.assertIn("nothing is owed yet", self.pay(p))          # never paid below zero
        self.hand_over("O1", day=0)
        self.press(name=p)
        self.assertEqual(self.lines(p), {"O1-A/1": ("Taken back", -80.0), "SI-O1-A": ("Sale", 80.0)})
        self.assertIn("Paid: 0.00", self.pay(p))
        self.assertEqual(self.lines(self.work("C1")), {})

    def test_p2b_the_answer_at_the_consignor_says_nothing_to_pay_yet(self):
        self.order("O1")
        self.old_payout("C1", "A", [(T, "O1", 1)], 200.0, 80.0)
        raw = body("C1", doctype=consign.CONSIGNOR)
        _code, out = self.svc.handle("POST", "/csg/owe", signed(raw, "o-secret"), raw)
        self.assertTrue(out["message"]["body"].startswith("Nothing to pay yet: what is taken back and returned is 80.00 USD more "))
        self.assertLess(len(out["message"]["body"]), 280)

    def test_p3_a_supplier_paid_per_unit_the_same(self):
        self.order("O1")
        self.hand_over("O1")
        self.old_payout("S1", "B", [(T, "O1", 1), (T, "D-O1", 1), (I, "SI-O1", 1)], 100.0, 16.0)
        self.assertEqual(self.lines(self.work("S1")), {"O1-B/1": ("Taken back", -16.0), "D-O1-B/1": ("Taken back", -16.0)})

    def aged(self, name, paid):
        self.s.payouts[name].update(paid_on=days_ago(paid))

    def test_p6_a_take_back_is_still_owed_months_later(self):
        self.order("O1")
        self.hand_over("O1")
        self.old_payout("C1", "A", [(T, "O1", 1), (T, "D-O1", 1), (I, "SI-O1", 1)], 200.0, 80.0)
        self.aged("OLD", 125)                                      # nothing paid since: the draft stayed below zero
        self.assertEqual(self.s.payouts[self.work("C1")]["payout_total"], -160.0)

    def test_p7_a_cancelled_order_paid_and_taken_off_on_two_old_payouts_owes_nothing(self):
        self.order("O1")
        self.ring(T, "X-O1", mode="Order", is_return=1, return_against="O1", day=days_ago(4), of="O1")
        self.old_payout("C1", "A", [(T, "X-O1", -1)], 200.0, 80.0)
        self.s.payouts["OLD-2"] = dict(self.s.payouts.pop("OLD"), name="OLD-2")
        for r in self.s.payouts["OLD-2"]["lines"]:
            r["parent"] = "OLD-2"
        self.old_payout("C1", "A", [(T, "O1", 1)], 200.0, 80.0)
        self.aged("OLD", 125)
        self.aged("OLD-2", 90)
        self.assertEqual(self.s.payouts[self.work("C1")]["payout_total"], 0.0)

    def test_p8_the_old_payout_cancelled_after_the_take_back_gives_it_back(self):
        self.order("O1")
        self.hand_over("O1", day=0)
        self.old_payout("C1", "A", [(T, "O1", 1), (T, "D-O1", 1), (I, "SI-O1", 1)], 200.0, 80.0)
        self.ring(T, "NEW", 5, mode="Sale", day=days_ago(0))
        p = self.work("C1")
        self.assertIn("Paid: 40.00", self.pay(p))                  # 200.00 sold, 160.00 taken back
        self.s.payouts["OLD"]["workflow_state"] = consign.CANCELLED
        p = self.work("C1")
        self.assertEqual(self.lines(p), {"O1-A/1": ("Correction", 80.0), "D-O1-A/1": ("Correction", 80.0), "SI-O1-A": ("Sale", 80.0)})

    def test_p4_an_ordinary_sale_already_paid_is_left_as_it_is(self):
        self.ring(T, "S1", mode="Sale", day=days_ago(5))
        self.ring(T, "S2", 1, mode="Sale Return", is_return=1, return_against="S1", day=days_ago(5), of="S1")
        self.old_payout("C1", "A", [(T, "S1", 1), (T, "S2", -0.5)], 200.0, 80.0)
        self.assertEqual(self.lines(self.work("C1")), {})

    def test_p5_the_orders_are_looked_for_by_item_and_only_when_till_lines_were_paid(self):
        self.ring(I, "DESK", day=days_ago(5))
        self.old_payout("C1", "A", [(I, "DESK", 1)], 200.0, 80.0)
        self.s.reads.clear()
        self.work("C1")
        self.assertEqual([r for r in self.s.reads if r[1] == T and r[2] == ("name",)], [("rows", T, ("name",), None)])   # the cancelled


    def test_p5b_only_orders_and_hand_overs_are_read(self):
        self.ring(T, "S1", mode="Sale", day=days_ago(5))
        self.order("O1")
        got = self.svc.orders_paid(self.s, [{"sale_type": T, "kind": "Sale", "sale": n, "item_code": "A", "posting_date": days_ago(5)}
                                            for n in ("S1", "O1")], self.svc.clock())
        self.assertEqual(got, {"O1"})


class EveryAddress(Base):
    def test_a1_every_address_stays_under_the_sites_limit(self):
        # a supplier with 300 items, 400 till sales, 150 orders handed over, 120 returns of them, and a paid payout behind
        for i in range(300):
            self.s.items.append({"name": f"SUP \u0643 {i:04d}/330 ml", "item_name": "x", "stock_uom": "Nos", ITEM + "consignor": "S1"})
        code = [x["name"] for x in self.s.items if x[ITEM + "consignor"] == "S1"]
        self.s.prices = [{"item_code": c, "price_list_rate": 7, "valid_from": days_ago(90), "supplier": "SUP", "uom": "Nos",
                          "currency": "USD", "buying": 1} for c in code]
        for i in range(400):
            self.s.sale(T, f"ACC-PSINV-2026-{i:05d}", [(f"row{i:06d}", code[i % 301], 10.0)], day=days_ago(5), mode="Sale")
        for i in range(150):
            o = f"ACC-PSINV-2026-1{i:04d}"
            self.s.sale(T, o, [(f"ord{i:06d}", code[i], 10.0)], day=days_ago(5), mode="Order")
            self.s.sale(T, o + "D", [(f"dlv{i:06d}", code[i], 10.0)], day=days_ago(4), mode="Delivery", of={f"dlv{i:06d}": f"ord{i:06d}"})
            self.s.sale(I, o.replace("PS", "S"), [(f"inv{i:06d}", code[i], 10.0)], day=days_ago(4))
            if i < 120:
                self.s.sale(T, o + "R", [(f"ret{i:06d}", code[i], -10.0)], day=days_ago(1), mode="Sale Return", is_return=1,
                            return_against=o, of={f"ret{i:06d}": f"ord{i:06d}"})
        rows = [{"sale_type": T, "sale": f"ACC-PSINV-2026-1{i:04d}", "sale_row": f"ord{i:06d}", "sale_line": f"ord{i:06d}", "kind": "Sale",
                 "posting_date": days_ago(5), "item_code": code[i], "qty": 1, "sale_amount": 10.0, "share": 0, "payout": 7.0} for i in range(150)]
        self.s.payout("OLD", consignor="S1", state=consign.PAID, lines=rows, paid_on=days_ago(2), lines_paid=150)
        real, seen = app.Tenant("https://a-long-retailer-name.staging.example.com", "k", "s"), []

        class Opened(Exception):
            pass

        def opener(*_a):
            class O:                    # noqa: E742
                def open(self, req, timeout=None):
                    seen.append(req.full_url)
                    raise Opened
            return O()
        fake, was = self.s.rows, app.urllib.request.build_opener
        app.urllib.request.build_opener = opener       # for the whole test: the long lists' reads run side by side
        self.addCleanup(setattr, app.urllib.request, "build_opener", was)

        def rows_(doctype, fields, filters, parent=None, timeout=None):
            try:
                real.rows(doctype, fields, filters, parent=parent)
            except Opened:
                pass
            return fake(doctype, fields, filters, parent=parent)
        self.s.rows = rows_
        p = self.work("S1")
        self.assertEqual(len(self.s.payouts[p]["lines"]), 500)     # 400 sales, 150 invoices, 120 returns, 150 taken back: the cap
        size = max(len("GET  HTTP/1.1\r\n") + len(u.split(".com", 1)[1]) for u in seen)
        self.assertGreater(len(seen), 40)
        self.assertLess(size, 4094)

    def test_a2_a_list_is_cut_by_its_bytes_and_loses_nothing(self):
        names = [f"ACC-PSINV-2026-{i:05d}" for i in range(500)]
        got = app.chunks(names)
        self.assertEqual([x for c in got for x in c], names)
        self.assertTrue(all(len(urllib.parse.quote(str(c))) < app.CHUNK_BYTES * 1.2 for c in got))
        self.assertEqual(app.chunks([]), [])


if __name__ == "__main__":
    unittest.main()
