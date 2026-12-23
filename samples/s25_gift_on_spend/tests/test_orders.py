"""An order counts by its invoices (service/sales.py, cards.judge_orders), and nothing of a customer's or an item's own is asked for.
The documents are shaped as release 26.12.0 leaves them (the test bench wrote each: an order and its hand-over are POS Invoices, the
goods' own Sales Invoice carries what is still owed).

    python3 -m unittest discover -s samples/s25_gift_on_spend/tests -p 'test_*.py'
"""

import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "service"))
import cards  # noqa: E402
import earn  # noqa: E402
import sales  # noqa: E402
import worker  # noqa: E402
from fake_shop import sale, shop  # noqa: E402
from shop import ShopError  # noqa: E402

T0 = dt.datetime(2026, 10, 15, 8, 0, tzinfo=dt.timezone.utc)
LATER = T0 + dt.timedelta(hours=30)
SECRET = {"contact_mobile": "+254700111444", "contact_email": "c1@example.com", "address_display": "4 Market Road", "tax_id": "TX1"}
SO = sales.SO


class Orders(unittest.TestCase):
    def setUp(self):
        self.t = shop(creation="2026-10-01 09:00:00")
        self.n = 0

    def order(self, name, total, so="SO1", paid=(), **kw):
        self.n += 1
        return sale(self.t, name, grand_total=total, transaction_mode="Order", creation=f"2026-10-15 10:{self.n:02d}:00",
                    payments=[{"type": k, "amount": a} for k, a in paid], **{SO: so, **SECRET, **kw})

    def hand_over(self, name, order, total, paid=(), so="SO1", **kw):
        self.n += 1
        return sale(self.t, name, grand_total=total, transaction_mode="Delivery", creation=f"2026-10-15 10:{self.n:02d}:00",
                    payments=[{"type": k, "amount": a} for k, a in paid], custom_deliver_against=order, outstanding_amount=total,
                    **{SO: so, **SECRET, **kw})

    def bill(self, name, total, owed=0, so="SO1", lines=None, is_return=0, **kw):
        """An invoice of the order's goods; ``lines``: (Sales Order, net) of each."""
        return self.t.put("Sales Invoice", name, grand_total=total, outstanding_amount=owed, is_return=is_return,
                          **{"docstatus": 1, "is_consolidated": 0, "modified": "2026-10-15 10:30:00", "posting_date": "2026-10-15", "customer": "C1",
                             "contact_mobile": SECRET["contact_mobile"], **kw},
                          items=[{"sales_order": s, "net_amount": n, "transaction_mode": "Sale"} for s, n in lines or [(so, total)]])

    def event(self, name, label="sale.booked", now=T0):
        return worker.handle(self.t, lambda: now)({"event": label, "doc_name": name, "doc_type": "POS Invoice"}, None)

    def night(self, now=T0):
        return cards.orders_due(self.t, cards.load_settings(self.t), now)

    def held(self):
        return {k: r["status"] for k, r in (self.t.db.get("PP GCS Card") or {}).items()}

    def test_an_order_earns_when_the_till_hands_it_over_once(self):
        self.order("O1", 1200, paid=[("Cash", 200)])
        self.event("O1")
        self.night()
        self.assertEqual(self.held(), {})                       # it waits: no invoice, no card
        self.hand_over("D1", "O1", 1200, [("Cash", 1000)])
        self.bill("I1", 1200)
        self.event("D1")
        self.assertEqual(self.held(), {"O1:1": "Held"})         # on the order, not on the hand-over
        self.event("D1")
        self.night()
        self.assertEqual(self.held(), {"O1:1": "Held"})         # asked again: nothing more
        self.assertEqual(dict(cards.release_due(self.t, LATER)), {"O1:1": "Released"})

    def test_an_order_the_back_office_delivers_earns_the_night_after_its_bill_is_paid(self):
        self.order("O1", 1200)
        self.bill("I1", 1200, owed=1200)
        self.night()
        self.assertEqual(self.held(), {})                       # billed and owed: nothing paid yet
        self.t.db["Sales Invoice"]["I1"].update(outstanding_amount=0, modified="2026-10-16 09:00:00")
        self.night(T0 + dt.timedelta(days=1))
        self.assertEqual(self.held(), {"O1:1": "Held"})

    def test_two_visits_add_up(self):
        self.order("O1", 1200)
        self.hand_over("D1", "O1", 700, [("Cash", 700)])
        self.bill("I1", 700)
        self.event("D1")
        self.assertEqual(self.held(), {})
        self.hand_over("D2", "O1", 500, [("Cash", 500)])
        self.bill("I2", 500)
        self.event("D2")
        self.assertEqual(self.held(), {"O1:1": "Held"})

    def test_a_changed_order_earns_once_on_the_order_first_booked(self):
        self.order("O1", 700)
        self.order("O2", 1200, custom_pos_recall_reference="O1")
        self.hand_over("D1", "O2", 1200)
        self.bill("I1", 1200)
        self.event("D1")
        self.assertEqual(self.held(), {"O1:1": "Held"})

    def test_what_stored_value_paid_does_not_count_wherever_it_was_paid(self):
        for deposit, balance in (([("Gift Certificate", 300)], [("Cash", 900)]), ([("Cash", 900)], [("Store Credit", 300)])):
            self.setUp()
            self.order("O1", 1200, paid=deposit)
            self.hand_over("D1", "O1", 1200, balance)
            self.bill("I1", 1200)
            self.event("D1")
            self.assertEqual(self.held(), {}, (deposit, balance))      # 900 paid with money

    def pay(self, name, amount, kind):
        """Money taken on the order by itself: on a visit that takes a part, or as the balance of goods already delivered."""
        self.n += 1
        return sale(self.t, name, grand_total=0, transaction_mode="AR-SO", creation=f"2026-10-15 10:{self.n:02d}:00", items=[{}],
                    payments=[{"type": kind, "amount": amount}], **{SO: "SO1"})

    def test_a_gift_card_that_paid_a_part_visit_or_the_balance_does_not_count(self):
        for kind, want in (("Gift Certificate", {}), ("Cash", {"O1:1": "Held"})):
            self.setUp()
            self.order("O1", 1200, paid=[("Cash", 200)])
            self.bill("I1", 1200, owed=1000)
            self.night()
            self.t.db["Sales Invoice"]["I1"]["outstanding_amount"] = 0
            self.pay("P1", 1000, kind)
            self.event("P1")                                    # judged at once: the balance taken at the till
            self.assertEqual(self.held(), want, kind)

    def test_goods_brought_back_never_earn_a_card(self):
        self.order("O1", 3000)                                  # billed before the app was set up, or before its update
        self.hand_over("D1", "O1", 3000)
        self.bill("I1", 3000, posting_date="2026-09-30")
        sale(self.t, "R1", grand_total=-100, is_return=1, return_against="O1")
        self.event("R1", "return.booked")
        self.assertEqual(self.held(), {})

    def test_a_return_the_shop_could_not_take_is_tried_again(self):
        self.order("O1", 1200)
        self.hand_over("D1", "O1", 1200)
        self.bill("I1", 1200)
        self.event("D1")
        sale(self.t, "R1", grand_total=-1200, is_return=1, return_against="O1")
        real, self.t.update = self.t.update, lambda *a: (_ for _ in ()).throw(ShopError(500, "held by another save"))
        with self.assertRaises(ShopError):                      # raised: the feed keeps the event
            self.event("R1", "return.booked")
        self.t.update = real
        self.event("R1", "return.booked")
        self.assertEqual(self.held(), {"O1:1": "Voided"})

    def test_a_lower_threshold_gives_an_order_that_has_its_card_no_more(self):
        self.t.db["PP GCS Settings"]["Default"]["max_cards_per_sale"] = 3
        self.order("O1", 1200)
        self.bill("I1", 1200)
        self.night()
        self.t.db["PP GCS Settings"]["Default"]["threshold"] = 400
        self.night()
        self.assertEqual(self.held(), {"O1:1": "Held"})

    def test_a_bill_canceled_to_be_corrected_keeps_the_held_card(self):
        self.order("O1", 1200)
        self.bill("I1", 1200)
        self.night()
        self.t.db["Sales Invoice"]["I1"]["docstatus"] = 2
        self.night()
        self.bill("I1-1", 1200)
        self.assertEqual(dict(cards.release_due(self.t, LATER)), {"O1:1": "Released"})

    def test_one_order_the_shop_refuses_stops_no_other_night(self):
        for n in ("1", "2"):
            self.order(f"O{n}", 1200, so=f"SO{n}")
            self.bill(f"I{n}", 1200, so=f"SO{n}")
        real = self.t.insert

        def insert(doc):
            if doc.get("sale") == "O1":
                raise ShopError(417, "Could not find Customer")
            return real(doc)
        self.t.insert = insert
        self.assertEqual(self.night(), {"O1": "refused 417", "O2": ["Held"]})

    def test_one_invoice_for_two_orders_counts_each_its_own_lines(self):
        self.order("O1", 500, so="SO1")
        self.order("O2", 1100, so="SO2")
        self.bill("I1", 1600, lines=[("SO1", 500), ("SO2", 1100)])
        self.night()
        self.assertEqual(self.held(), {"O2:1": "Held"})

    def test_a_credit_note_made_in_desk_takes_the_card_back(self):
        self.order("O1", 1200)
        self.bill("I1", 1200)
        self.night()
        self.bill("I2", -1200, owed=-1200, is_return=1, return_against="I1")
        self.assertEqual(dict(cards.release_due(self.t, LATER)), {"O1:1": "Voided"})      # held: judged again at its release

    def test_a_credit_note_after_the_release_takes_an_unspent_card_back_the_next_night(self):
        self.order("O1", 1200)
        self.bill("I1", 1200)
        self.night()
        cards.release_due(self.t, LATER)
        self.bill("I2", -1200, owed=-1200, is_return=1, return_against="I1")
        self.night()
        self.assertEqual(self.held(), {"O1:1": "Voided"})

    def test_goods_brought_back_to_the_till_take_the_card_back(self):
        for against in ("O1", "D1"):                            # it may name the order or its hand-over
            self.setUp()
            self.order("O1", 1200)
            self.hand_over("D1", "O1", 1200)
            self.bill("I1", 1200)
            self.event("D1")
            sale(self.t, "R1", grand_total=-1200, is_return=1, return_against=against)
            self.event("R1", "return.booked")
            self.assertEqual(self.held(), {"O1:1": "Voided"}, against)

    def test_switched_off_goods_brought_back_still_take_the_card_back(self):
        self.order("O1", 1200)
        self.hand_over("D1", "O1", 1200)
        self.bill("I1", 1200)
        self.event("D1")
        cards.release_due(self.t, LATER)
        self.t.db["PP GCS Settings"]["Default"]["enabled"] = 0      # the promotion has ended
        sale(self.t, "R1", grand_total=-1200, is_return=1, return_against="O1")
        self.event("R1", "return.booked")
        self.assertEqual(self.held(), {"O1:1": "Voided"})
        self.order("O2", 1200, so="SO2")
        self.hand_over("D2", "O2", 1200, so="SO2")
        self.bill("I2", 1200, so="SO2")
        self.event("D2")
        self.night()
        self.assertEqual(self.held(), {"O1:1": "Voided"})           # and gives no new one

    def test_the_part_of_an_order_canceled_at_the_till_takes_nothing_off_what_was_billed(self):
        self.order("O1", 2000)
        self.hand_over("D1", "O1", 1200)
        self.bill("I1", 1200)
        self.event("D1")
        sale(self.t, "R1", grand_total=-800, is_return=1, return_against="O1", transaction_mode="Order")
        self.event("R1", "return.booked")
        self.assertEqual(self.held(), {"O1:1": "Held"})
        self.assertEqual(dict(cards.release_due(self.t, LATER)), {"O1:1": "Released"})

    def test_a_sale_paid_in_full_and_handed_over_later_earns_once(self):
        sale(self.t, "S1", grand_total=1200)
        self.hand_over("D1", "S1", 1200, so=None)
        self.event("S1")
        self.event("D1")
        self.assertEqual(self.held(), {"S1:1": "Held"})

    def test_the_groups_and_customers_that_never_earn_never_earn_on_an_order(self):
        for kw in ({"customer": "STAFF1", "customer_group": "Staff"}, {"customer": "Walk-in — Demo"}, {"currency": "USD"}):
            self.setUp()
            self.order("O1", 1200, **kw)
            self.bill("I1", 1200)
            self.night()
            self.assertEqual(self.held(), {}, kw)

    def test_an_invoice_from_before_the_app_was_set_up_and_a_desk_sale_earn_nothing(self):
        self.order("O1", 1200)
        self.bill("I1", 1200, posting_date="2026-09-30")
        self.bill("I2", 5000, so="SO9")                         # a Sales Order that no till made
        self.assertEqual(self.night(), {})
        self.assertEqual(self.held(), {})

    def test_a_site_not_updated_is_as_it_was(self):
        self.t.refused.add("Sales Invoice")                     # its app has no Read on Sales Invoice yet
        self.order("O1", 1200)
        self.hand_over("D1", "O1", 1200)
        self.bill("I1", 1200)
        self.event("D1")
        self.night()
        self.assertEqual(self.held(), {})
        sale(self.t, "S1", grand_total=1200)
        self.event("S1")
        self.assertEqual(self.held(), {"S1:1": "Held"})         # its sales earn as before

    def test_a_long_list_of_orders_is_cut_to_fit_an_address(self):
        names = [f"Ordre à l'été {i:04d}" for i in range(400)]
        cut = list(sales.parts(names))
        self.assertEqual(sorted(n for some in cut for n in some), sorted(names))
        self.assertGreater(len(cut), 5)

    def test_the_night_reads_an_orders_own_invoices_of_the_last_days(self):
        self.order("O1", 1200)
        for why, kw in (("a day's own invoice of the till", {"is_consolidated": 1}), ("a draft", {"docstatus": 0}),
                        ("changed before the last days", {"modified": "2026-10-11 23:59:00"})):
            self.t.db.pop("Sales Invoice", None)
            self.bill("I1", 1200, **kw)
            self.assertEqual(self.night(), {}, why)
        self.bill("I1", 1200, modified="2026-10-12 00:01:00")      # three days back: a night that failed is made good
        self.assertEqual(self.night(), {"O1": ["Held"]})

    def test_a_bill_canceled_after_the_release_takes_an_unspent_card_back(self):
        self.order("O1", 1200)
        self.bill("I1", 1200)
        self.night()
        cards.release_due(self.t, LATER)
        self.t.db["Sales Invoice"]["I1"]["docstatus"] = 2
        self.night()
        self.assertEqual(self.held(), {"O1:1": "Voided"})

    def test_points_that_paid_a_draft_and_the_tills_own_day_invoice_do_not_count(self):
        for why, points, more in (("loyalty points", 300, ()), ("a draft and the till's day", 0, (("I2", {"docstatus": 0}), ("I3", {"is_consolidated": 1})))):
            self.setUp()
            self.order("O1", 1200, loyalty_amount=points)
            self.bill("I1", 1200 if points else 900)
            for name, kw in more:
                self.bill(name, 300, **kw)
            self.night()
            self.assertEqual(self.held(), {}, why)                  # 900 paid with money

    def test_the_order_first_booked_is_the_oldest_whatever_the_names(self):
        self.order("O9", 700)
        self.order("O1", 1200)                                  # changed at a till whose numbers run lower
        self.t.db["POS Invoice"] = dict(sorted(self.t.db["POS Invoice"].items()))
        self.bill("I1", 1200)
        self.night()
        self.assertEqual(self.held(), {"O9:1": "Held"})

    def test_the_night_is_taken_once_a_day(self):
        last = {}
        at = lambda h, d=15: dt.datetime(2026, 10, d, h, 5, tzinfo=dt.timezone.utc)      # noqa: E731
        self.assertEqual([worker.takes_the_night(last, "a", at(h)) for h in (1, 2, 3, 23)], [False, True, False, False])
        self.assertTrue(worker.takes_the_night(last, "a", at(2, 16)))


class PlainSale(unittest.TestCase):
    """A sale as the shop sends it by its fields: each of them still reaches the rule."""

    def cards_of(self, **kw):
        t = shop()
        sale(t, "S1", **kw)
        cards.on_sale(t, cards.load_settings(t), "S1", T0)
        return sorted(t.db.get("PP GCS Card") or {})

    def test_what_is_owed_a_tender_discount_and_a_taxed_gift_card_line_come_off(self):
        self.assertEqual(self.cards_of(grand_total=1000), ["S1:1"])
        self.assertEqual(self.cards_of(grand_total=1100, outstanding_amount=101), [])
        self.assertEqual(self.cards_of(grand_total=1100, custom_tender_discount_amount=101), [])
        goods = {"name": "l1", "transaction_mode": "Sale", "net_amount": 990}
        gift = {"name": "l2", "transaction_mode": "Gift Certificate", "net_amount": 200}
        tax = [{"item_row": "l2", "amount": 60}]                # in the company's money: 30 in the sale's
        self.assertEqual(self.cards_of(grand_total=1220, items=[goods, gift], item_wise_tax_details=tax, conversion_rate=2), [])      # 990 of goods
        self.assertEqual(self.cards_of(grand_total=1230, items=[goods, gift], item_wise_tax_details=tax, conversion_rate=2), ["S1:1"])
        gift["custom_tender_discount_apportioned"] = 20
        self.assertEqual(self.cards_of(grand_total=1250, items=[goods, gift], item_wise_tax_details=tax, conversion_rate=2,
                                       custom_tender_discount_amount=40), ["S1:1"])      # 20 of it is the card line's own
        self.assertEqual(self.cards_of(grand_total=1249, items=[goods, gift], item_wise_tax_details=tax, conversion_rate=2,
                                       custom_tender_discount_amount=40), [])


    def test_a_sale_that_can_earn_nothing_is_read_no_further(self):
        for kw, reads in (({"customer": "Walk-in — Demo"}, 1), ({}, 3)):       # the third: each store's walk-in customer, once a pass
            t = shop()
            sale(t, "S1", grand_total=500, **kw)
            s = cards.load_settings(t)
            t.read.clear()
            sales.read_sale(t, "S1", s)
            self.assertEqual(len(t.read), reads, kw)


class StoresOwnWalkIn(unittest.TestCase):
    """Two stores, one with none; nobody wrote either walk-in customer in the settings."""

    def setUp(self):
        self.t = shop(creation="2026-10-01 09:00:00")
        for w, c in (("Store 1", "W1"), ("Store 2", "W2"), ("Back room", None)):
            self.t.put("Warehouse", w, custom_cash_customer=c)

    def pass_of(self, *customers):
        h = worker.handle(self.t, lambda: T0)
        for c in customers:
            sale(self.t, f"S-{c}", customer=c, grand_total=1200)
            h({"event": "sale.booked", "doc_name": f"S-{c}", "doc_type": "POS Invoice"}, None)
        return sorted(self.t.db.get("PP GCS Card") or {})

    def test_no_stores_own_walk_in_customer_earns_and_a_named_customer_does(self):
        self.assertEqual(self.pass_of("W1", "W2", "C1", "Walk-in — Demo"), ["S-C1:1"])
        self.assertEqual([r for r in self.t.read if r[0] == "Warehouse"], [("Warehouse", ("custom_cash_customer",))])       # once a pass

    def test_nor_on_an_order_the_back_office_bills(self):
        sale(self.t, "O1", customer="W1", grand_total=1200, transaction_mode="Order", **{SO: "SO1"})
        self.t.put("Sales Invoice", "I1", docstatus=1, is_consolidated=0, is_return=0, modified="2026-10-15 10:00:00", posting_date="2026-10-15",
                   grand_total=1200, outstanding_amount=0, items=[{"sales_order": "SO1", "net_amount": 1200, "transaction_mode": "Sale"}])
        self.assertEqual(cards.orders_due(self.t, cards.load_settings(self.t), T0), {})

    def test_a_site_not_updated_goes_by_the_list(self):
        self.t.refused.add("Warehouse")
        self.assertEqual(self.pass_of("W1", "Walk-in — Demo", "C1"), ["S-C1:1", "S-W1:1"])

    def test_a_shop_that_does_not_answer_is_not_a_shop_with_none(self):
        real = self.t.list
        self.t.list = lambda d, *a, **k: (_ for _ in ()).throw(ShopError(500, "x")) if d == "Warehouse" else real(d, *a, **k)
        with self.assertRaises(ShopError):
            self.pass_of("W1")

    def test_the_tills_line_waits_for_no_list_of_stores(self):
        sale(self.t, "S1", grand_total=1200)
        self.assertEqual(earn.answer(self.t, {"invoice": "S1"})["verdict"], "earned")
        self.assertNotIn("Warehouse", {d for d, _f in self.t.read})


class OneRefused(unittest.TestCase):
    """Met on a demo site: a card whose sale had been deleted could not be saved, and no later card of that site was released for weeks."""

    def setUp(self):
        self.t = shop()
        for n in ("S1", "S2"):
            sale(self.t, n, grand_total=1200)
            cards.on_sale(self.t, cards.load_settings(self.t), n, T0)
        del self.t.db["POS Invoice"]["S1"]
        self.real = self.t.update

    def refuse(self, status):
        def update(dt, name, fields):
            if name == "S1:1":
                raise ShopError(status, "Could not find Sale that earned it: S1")
            return self.real(dt, name, fields)
        self.t.update = update

    def test_a_card_the_shop_refuses_stops_no_other_release(self):
        self.refuse(417)
        self.assertEqual(dict(cards.release_due(self.t, LATER)), {"S1:1": "refused 417", "S2:1": "Released"})

    def test_a_shop_that_does_not_answer_stops_the_pass(self):
        self.refuse(0)
        with self.assertRaises(ShopError):
            cards.release_due(self.t, LATER)


class WhatLeaves(unittest.TestCase):
    """The shop is asked for named fields only: nothing of the retailer's is read whole, and no field names a customer's details or an
    item's cost."""

    def test_no_record_of_the_retailers_is_read_whole(self):
        o = Orders()
        o.setUp()
        t = o.t
        o.order("O1", 1200)
        o.hand_over("D1", "O1", 1200)
        o.bill("I1", 1200)
        sale(t, "S1", grand_total=1200, **SECRET)
        sale(t, "S2", grand_total=1200, **SECRET)
        for n in ("S1", "S2", "D1"):
            o.event(n)
        earn.answer(t, {"invoice": "S1"})
        sale(t, "R1", grand_total=-1200, is_return=1, return_against="S1", **SECRET)
        o.event("R1", "return.booked")
        o.night()
        cards.release_due(t, LATER)
        t.db["POS Invoice"]["S2"]["docstatus"] = 2
        o.event("S2", "sale.cancelled")
        self.assertEqual(t.whole, [])
        asked = {(d, f.split(" as ")[0]) for d, fields in t.read for f in fields}
        allowed = {("POS Invoice", "customer"), ("POS Invoice", "customer_name"), ("POS Invoice", "customer_group"), ("Customer", "customer_group"),
                   ("Warehouse", "custom_cash_customer")}
        told = {(d, f) for d, f in asked if any(w in f for w in ("customer", "contact", "address", "mobile", "email", "phone", "tax_id", "first_name",
                                                                "valuation", "cost", "supplier", "ref_code", "rate"))}
        self.assertEqual(told - allowed - {("POS Invoice", "conversion_rate")}, set())
        self.assertNotIn(("Sales Invoice", "customer"), asked)


if __name__ == "__main__":
    unittest.main()
