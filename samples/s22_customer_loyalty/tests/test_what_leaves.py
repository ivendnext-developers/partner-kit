"""What the service asks the shop for, and what it is sent back: named fields, never a customer or a sale whole, and nothing of a
customer it saves. And the walk-in customer that nobody named: each store's own (*Cash Customer* on its Warehouse).

    python3 -m unittest discover -s samples/s22_customer_loyalty/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "service"))
import app  # noqa: E402
import loyalty  # noqa: E402
import shop as door  # noqa: E402
import worker  # noqa: E402
from fake_shop import sale, shop  # noqa: E402

PRIVATE = {"contact_mobile": "+254700111444", "contact_email": "c1@example.com", "address_display": "4 Market Road", "tax_id": "TX1"}


class NothingWhole(unittest.TestCase):
    def test_a_members_whole_life_asks_for_named_fields_only(self):
        t = shop()
        t.put("Customer", "C1", customer_group="Individual", mobile_no=PRIVATE["contact_mobile"], email_id=PRIVATE["contact_email"])
        t.db["PP LYL Settings"]["Default"]["wallet_mode_of_payment"] = "Member cash"      # its payments are read too
        h = worker.handle(t, "2026-10-01")
        ev = lambda label, name, dt="POS Invoice": h({"event": label, "doc_name": name, "doc_type": dt}, None)      # noqa: E731
        ev("customer.created", "C1", "Customer")
        line = {"name": "l1", "idx": 1, "transaction_mode": "Sale", "net_amount": 1200, "amount": 1200, "qty": 1, "stock_qty": 1}
        sale(t, "S1", "C1", "1200.00").update(PRIVATE, items=[line], payments=[{"mode_of_payment": "Cash", "amount": 1200}])
        ev("sale.booked", "S1")
        sale(t, "O1", "C1", "1200.00").update(PRIVATE, transaction_mode="Order", items=[line])
        sale(t, "D1", "C1", "1200.00").update(PRIVATE, transaction_mode="Delivery", custom_deliver_against="O1",
                                              items=[dict(line, pos_invoice_item="l1")])
        ev("sale.booked", "D1")
        sale(t, "R1", "C1", "-1200.00", is_return=1, return_against="S1").update(PRIVATE, items=[dict(line, amount=-1200)])
        ev("return.booked", "R1")
        ev("sale.cancelled", "D1")
        worker.daily(t, loyalty.Settings.load(t), "2026-10-20")
        app.member_key(t, loyalty.Settings.load(t), {"context": {"customer": "C1"}}, "2026-10-20")
        self.assertEqual(t.whole, [])
        asked = {f.split(" as ")[0] for _dt, fields in t.read for f in fields}
        self.assertEqual({f for f in asked if any(w in f for w in ("contact", "address", "mobile", "email", "phone", "tax_id", "customer_name"))}, set())
        self.assertIn("payments.mode_of_payment", asked)
        self.assertEqual(t.db["PP LYL Ledger"]["POS Invoice:S1:earn"]["earned_amount"], loyalty.money.D("24.00"))      # and the figures are as they were

    def test_the_lines_come_back_in_the_sales_own_order(self):
        t = shop()
        sale(t, "S1", "C1", "30.00")["items"] = [{"name": f"l{i}", "idx": i} for i in (2, 10, 1)]
        self.assertEqual([i["name"] for i in loyalty.read_sale(t, loyalty.Settings.load(t), "S1")["items"]], ["l1", "l2", "l10"])
        self.assertIsNone(loyalty.read_sale(t, loyalty.Settings.load(t), "S9"))


class Save(unittest.TestCase):
    """The kit's save that answers nothing of the record, and its trap: the shop answers 200 to a refusal."""

    def save(self, answer):
        s = door.Shop("https://x.example", "k", "s")
        sent = []
        s._call = lambda verb, path, params=None, body=None: sent.append((verb, path, body)) or answer
        s.save("Customer", "C1", {"customer_group": "G"})
        return sent

    def refused(self, exc, said=("No",)):
        with self.assertRaises(door.ShopError) as e:
            self.save({"message": {"failed_docs": [{"doc": {}, "exc": "Traceback (most recent call last):\n  x\n" + exc}]},
                       **({"_server_messages": json.dumps(list(said))} if said else {})})
        return e.exception.status

    def test_it_sends_the_fields_named_and_answers_nothing(self):
        (verb, path, body), = self.save({"message": {"failed_docs": []}})
        self.assertEqual((verb, path.rsplit(".", 1)[-1]), ("POST", "bulk_update"))
        self.assertEqual(json.loads(body["docs"]), [{"customer_group": "G", "doctype": "Customer", "docname": "C1"}])

    def test_a_refusal_answered_200_is_a_refusal(self):
        self.assertEqual(self.refused("app.exceptions.ValidationError: Territory is needed"), 417)
        self.assertEqual(self.refused("app.exceptions.LinkValidationError: Could not find Customer Group"), 417)
        self.assertEqual(self.refused("app.exceptions.PermissionError: Not permitted"), 403)
        self.assertEqual(self.refused("app.exceptions.QueryDeadlockError: 1213"), 500)      # another save held it: not the shop's no
        self.assertEqual(self.refused("ValueError: x", said=()), 500)

    def test_an_answer_that_says_nothing_is_no_save(self):
        with self.assertRaises(door.ShopError):
            self.save({"message": None})


class StoresOwnWalkIn(unittest.TestCase):
    """Two stores; nobody wrote either walk-in customer in the settings."""

    def setUp(self):
        self.t = shop()
        for w in ("W1", "W2"):
            self.t.put("Customer", w, customer_group="Retail")
        self.t.refused = {"Warehouse"}                       # the app before this version: it may not read a store
        self.sell("W1", "W2", "C1")
        self.night("2026-10-02")

    def sell(self, *customers, day="2026-10-01"):
        for c in customers:
            sale(self.t, f"S-{c}-{day}", c, "2700.00", posting_date=day)
            loyalty.on_sale(self.t, loyalty.Settings.load(self.t), f"S-{c}-{day}", day)

    def night(self, today):
        return worker.daily(self.t, loyalty.Settings.load(self.t), today)["moved"]

    def groups(self):
        return [self.t.db["Customer"][c]["customer_group"] for c in ("W1", "W2", "C1")]

    def stores(self):
        self.t.refused = set()
        self.t.put("Warehouse", "Store 1", custom_cash_customer="W1")
        self.t.put("Warehouse", "Store 2", custom_cash_customer="W2")
        self.t.put("Warehouse", "Back room", custom_cash_customer=None)

    def test_on_a_site_not_updated_it_climbs_as_before(self):
        self.assertEqual(self.groups(), ["PP LYL Gold"] * 3)

    def test_updated_each_stores_own_leaves_the_plans_the_next_night_and_the_member_stays(self):
        self.stores()
        self.night("2026-10-03")
        self.assertEqual(self.groups(), ["Retail", "Retail", "PP LYL Gold"])
        self.assertEqual([self.t.db["PP LYL Member"][w]["status"] for w in ("W1", "W2")], ["Inactive"] * 2)
        self.sell("W1", "C1", day="2026-10-04")
        self.assertEqual(self.night("2026-10-05"), [])       # and stays off, on its own sales
        self.assertEqual(self.groups(), ["Retail", "Retail", "PP LYL Gold"])

    def test_a_store_opened_after_the_update_never_has_its_walk_in_join(self):
        self.stores()
        self.t.put("Customer", "W3", customer_group="Retail")
        self.t.put("Warehouse", "Store 3", custom_cash_customer="W3")
        self.assertEqual(loyalty.enrol(self.t, loyalty.Settings.load(self.t), "W3", "2026-10-03"), "skipped")
        self.sell("W3", day="2026-10-03")
        self.assertNotIn("W3", self.t.db["PP LYL Member"])

    def test_the_stores_are_asked_once_a_job_and_not_for_a_name_already_on_the_list(self):
        self.stores()
        s, n = loyalty.Settings.load(self.t), []
        real = self.t.list
        self.t.list = lambda dt, *a, **k: n.append(dt) or real(dt, *a, **k)
        self.assertTrue(s.is_walk_in("Walk-in — Demo Retail"))
        self.assertEqual(n, [])
        self.assertEqual([s.is_walk_in(c) for c in ("W1", "W2", "C1")], [True, True, False])
        self.assertEqual(n, ["Warehouse"])

    def test_a_pass_asks_the_stores_once_and_a_members_press_not_at_all(self):
        self.stores()
        n, real, h = [], self.t.list, worker.handle(self.t, "2026-10-04")
        self.t.list = lambda dt, *a, **k: n.append(dt) or real(dt, *a, **k)
        for c in ("C1", "W1", "C1"):
            name = f"P-{len(n)}"
            sale(self.t, name, c, "10.00", posting_date="2026-10-04")
            h({"event": "sale.booked", "doc_name": name, "doc_type": "POS Invoice"}, None)
        self.assertEqual(n.count("Warehouse"), 1)
        n.clear()
        press = lambda c: app.member_key(self.t, loyalty.Settings.load(self.t), {"context": {"customer": c}}, "2026-10-04")["message"]["title"]      # noqa: E731
        self.assertTrue(press("C1").startswith("Gold member"))
        self.assertEqual(n.count("Warehouse"), 0)
        self.night("2026-10-05")
        self.t.put("Warehouse", "Store 3", custom_cash_customer="W3")
        self.assertEqual([press(c) for c in ("W1", "W3", "Walk-in — Demo Retail", "C9")], ["No member on this sale"] * 3 + ["Not a member yet"])

    def test_a_shop_that_does_not_answer_is_not_a_shop_with_no_walk_in(self):
        self.stores()
        self.t.list = lambda dt, *a, **k: (_ for _ in ()).throw(loyalty.ShopError(500, "x"))
        with self.assertRaises(loyalty.ShopError):
            loyalty._store_walk_ins(self.t)


if __name__ == "__main__":
    unittest.main()
