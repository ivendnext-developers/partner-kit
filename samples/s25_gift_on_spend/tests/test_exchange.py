"""S25 — an exchange made from its receipt: a return on store credit, then a new sale paid with that credit. One purchase with the first
sale (service/sales.py ``in_the_end``), so its card stays, is taken or grows by what the customer paid in the end, whichever of the two the
service reads first. The amounts are the test bench's own exchanges (item 179), a threshold of 150.00.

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
from fake_shop import sale, shop  # noqa: E402

T0 = dt.datetime(2026, 10, 15, 8, 0, tzinfo=dt.timezone.utc)
HOUR = dt.timedelta(hours=1)
SPENT = sales.SPENT


def at(hours: float) -> str:
    return (dt.datetime(2026, 10, 15, 10, 0) + dt.timedelta(hours=hours)).isoformat(" ")


def store(**settings):
    return shop(**{"threshold": 150, "card_value": 15, "max_cards_per_sale": 2, **settings})


def bought(t, name, total, hour=0.0, **kw):
    return sale(t, name, grand_total=total, creation=at(hour), **kw)


def brought_back(t, name, of, total, hour, how="Store Credit", kept=0, **kw):
    """The return: its value on a new store-credit card named after it, or ``kept`` of it on a second one, as the till makes them."""
    legs = [total - kept, kept] if kept else [total]
    sale(t, name, grand_total=-total, is_return=1, return_against=of, creation=at(hour), payments=[{"type": how, "amount": -a} for a in legs], **kw)
    if how == "Store Credit":
        for n, a in enumerate(legs, 1):
            t.put("Gift Card", f"{name}-SC{n}", pos_invoice=name, balance=a, total=a)


def taken(t, name, card, total, credit, hour, **kw):
    """The new sale: ``credit`` of it from the store-credit card, the rest in money."""
    pays = [{"type": "Gift Certificate", "amount": credit, SPENT: card}] + ([{"type": "Cash", "amount": total - credit}] if total > credit else [])
    return bought(t, name, total, hour, payments=pays, **kw)


def read(t, *names, now=T0):
    out = []
    for n in names:
        s = cards.load_settings(t)
        out.append(cards.on_return(t, n, now) if t.db["POS Invoice"][n]["is_return"] else cards.on_sale(t, s, n, now))
    return out


def held(t) -> dict:
    return {r["name"]: r["status"] for r in t.db.get("PP GCS Card", {}).values() if r["status"] != "Voided"}


def balance(t, key) -> float:
    return float(t.db["Gift Card"][t.card(key)["card_number"]]["balance"])


class Swap(unittest.TestCase):
    def test_the_same_goods_in_another_size_keep_the_card_and_earn_no_second(self):
        t = store()
        bought(t, "S1", 200)
        brought_back(t, "R1", "S1", 100, 1)
        taken(t, "S2", "R1-SC1", 100, 100, 1.01)
        read(t, "S1", "R1", "S2")
        self.assertEqual(held(t), {"S1:1": "Held"})
        self.assertEqual(cards.release_due(t, T0 + 25 * HOUR), [("S1:1", "Released")])
        self.assertEqual(balance(t, "S1:1"), 15)

    def test_what_was_paid_in_the_end_decides(self):
        for first, new, credit, kept, want in ((200, 300, 200, 0, 2), (200, 164, 164, 36, 1), (200, 147, 147, 53, 0), (100, 200, 100, 0, 1), (200, 400, 200, 0, 2)):
            t = store()
            bought(t, "S1", first)
            brought_back(t, "R1", "S1", first, 1, kept=kept)
            taken(t, "S2", "R1-SC1", new, credit, 1.01)
            read(t, "S1", "R1", "S2")
            self.assertEqual(list(held(t)), [f"S1:{n}" for n in range(1, want + 1)], (first, new))

    def test_a_return_read_before_its_exchange_is_booked_gives_the_card_back(self):
        for released in (False, True):
            t = store()
            bought(t, "S1", 200)
            read(t, "S1")
            if released:
                cards.release_due(t, T0 + 25 * HOUR)
            brought_back(t, "R1", "S1", 200, 30)
            read(t, "R1")
            self.assertEqual(held(t), {}, "the return alone takes the card")
            taken(t, "S2", "R1-SC1", 200, 200, 30.01)
            read(t, "S2")
            self.assertEqual(held(t), {"S1:1": "Released" if released else "Held"})
            cards.release_due(t, T0 + 60 * HOUR)
            self.assertEqual((held(t), balance(t, "S1:1")), ({"S1:1": "Released"}, 15.0))
            self.assertEqual([float(b["balance"]) for b in t.balance_entries(t.card("S1:1")["card_number"])], [15, 0, 15] if released else [15])
            read(t, "S2")                          # the event once more
            self.assertEqual(len(t.balance_entries(t.card("S1:1")["card_number"])), 3 if released else 1)

    def test_a_restart_in_the_middle_of_giving_back_gives_it_once(self):
        t = store()
        bought(t, "S1", 200)
        read(t, "S1")
        cards.release_due(t, T0 + 25 * HOUR)
        brought_back(t, "R1", "S1", 200, 30)
        read(t, "R1")
        taken(t, "S2", "R1-SC1", 200, 200, 30.01)
        t.fail_after_insert = "Gift Card Balance"
        with self.assertRaises(SystemExit):
            read(t, "S2")
        t.db["Gift Card"][t.card("S1:1")["card_number"]]["balance"] = 5.0         # she has spent 10 of it since
        read(t, "S2")
        self.assertEqual((held(t), balance(t, "S1:1")), ({"S1:1": "Released"}, 5.0))

    def test_a_second_void_cut_short_is_still_given_back(self):
        """Swapped twice, a card released: the second void's entry lands and its answer is lost. The card then has its value again, not 0."""
        t = store()
        bought(t, "S1", 200)
        read(t, "S1")
        cards.release_due(t, T0 + 25 * HOUR)
        brought_back(t, "R1", "S1", 200, 30)
        read(t, "R1")
        taken(t, "S2", "R1-SC1", 200, 200, 30.01)
        read(t, "S2")
        brought_back(t, "R2", "S2", 200, 40)
        t.fail_after_insert = "Gift Card Balance"
        with self.assertRaises(SystemExit):
            read(t, "R2")
        read(t, "R2")
        taken(t, "S3", "R2-SC1", 200, 200, 40.01)
        read(t, "S3")
        self.assertEqual((held(t), balance(t, "S1:1")), ({"S1:1": "Released"}, 15.0))

    def test_what_was_kept_on_a_card_and_spent_the_same_day_counts(self):
        """200.00 for 164.00, the 36.00 kept on a card of its own and spent an hour later: 200.00 paid in the end."""
        t = store(threshold=190)
        bought(t, "S1", 200)
        read(t, "S1")
        brought_back(t, "R1", "S1", 200, 1, kept=36)
        taken(t, "S2", "R1-SC1", 164, 164, 1.01)
        read(t, "R1", "S2")
        self.assertEqual(held(t), {})
        taken(t, "S3", "R1-SC2", 36, 36, 2)
        read(t, "S3")
        self.assertEqual(list(held(t)), ["S1:1"])

    def test_a_card_used_before_the_exchange_leaves_the_managers_list(self):
        t = store()
        bought(t, "S1", 200)
        read(t, "S1")
        cards.release_due(t, T0 + 25 * HOUR)
        t.redeemed.add(t.card("S1:1")["card_number"])
        t.db["Gift Card"][t.card("S1:1")["card_number"]]["balance"] = 3.0
        brought_back(t, "R1", "S1", 200, 30)
        read(t, "R1")
        self.assertEqual(held(t), {"S1:1": "Review"})
        taken(t, "S2", "R1-SC1", 200, 200, 30.01)
        read(t, "S2")
        self.assertEqual((held(t), balance(t, "S1:1")), ({"S1:1": "Released"}, 3.0))

    def test_a_canceled_sales_card_is_never_given_back(self):
        t = store()
        bought(t, "S1", 200)
        read(t, "S1")
        cards._set(t, t.card("S1:1"), status="Voided", note=f"{cards.CANCELED}; never released")
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "S2", "R1-SC1", 200, 200, 1.01)
        read(t, "R1", "S2")
        self.assertEqual(held(t), {})

    def test_swapped_again_and_brought_back_for_money(self):
        t = store()
        bought(t, "S1", 200)
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "S2", "R1-SC1", 200, 200, 1.01)
        brought_back(t, "R2", "S2", 200, 30)
        taken(t, "S3", "R2-SC1", 200, 200, 30.01)
        read(t, "S1", "R1", "S2", "R2", "S3")
        self.assertEqual(held(t), {"S1:1": "Held"})
        brought_back(t, "R3", "S3", 100, 40, how="Credit Card")
        read(t, "R3")
        self.assertEqual(held(t), {}, "100.00 is left")

    def test_a_canceled_exchange_is_no_exchange(self):
        t = store()
        bought(t, "S1", 200)
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "S2", "R1-SC1", 200, 200, 1.01)
        read(t, "S1", "R1", "S2")
        t.db["POS Invoice"]["S2"]["docstatus"] = 2
        cards.on_cancel(t, "S2")
        self.assertEqual(held(t), {})

    def test_with_the_app_switched_off_the_card_stays_and_nothing_is_earned(self):
        t = store()
        bought(t, "S1", 200)
        read(t, "S1")
        t.db["PP GCS Settings"]["Default"]["enabled"] = 0
        brought_back(t, "R1", "S1", 200, 1)
        read(t, "R1")
        taken(t, "S2", "R1-SC1", 400, 200, 1.01)
        read(t, "S2")
        self.assertEqual(held(t), {"S1:1": "Held"})

    def test_points_on_both_sales_count_on_neither(self):
        t = store()
        bought(t, "S1", 200, loyalty_amount=40, payments=[{"type": "Cash", "amount": 160}])
        sale(t, "R1", grand_total=-200, is_return=1, return_against="S1", creation=at(1), loyalty_amount=-40, payments=[{"type": "Store Credit", "amount": -160}])
        t.put("Gift Card", "R1-SC1", pos_invoice="R1", balance=160, total=160)
        bought(t, "S2", 200, 1.01, loyalty_amount=40, payments=[{"type": "Gift Certificate", "amount": 160, SPENT: "R1-SC1"}])
        read(t, "S1", "R1", "S2")
        self.assertEqual(held(t), {"S1:1": "Held"})


class NoSwap(unittest.TestCase):
    def test_store_credit_spent_days_later_is_shopping(self):
        t = store()
        bought(t, "S1", 200)
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "S2", "R1-SC1", 400, 200, 26)
        read(t, "S1", "R1", "S2")
        self.assertEqual(held(t), {"S2:1": "Held"}, "its own 200.00 of new money")

    def test_another_customers_store_credit_is_a_gift_card(self):
        t = store()
        bought(t, "S1", 200)
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "S2", "R1-SC1", 200, 200, 1.01, customer="C2")
        self.assertEqual(sales.swapped_from(t, sales.read_sale(t, "S2")), [])
        read(t, "S1", "R1", "S2")
        self.assertEqual(held(t), {})

    def test_a_gift_card_somebody_bought_is_no_exchange(self):
        t = store()
        t.put("Gift Card", "BOUGHT", pos_invoice="S0", balance=100, total=100)
        bought(t, "S0", 100, items=[{"transaction_mode": "Gift Certificate", "net_amount": 100}])
        taken(t, "S1", "BOUGHT", 300, 100, 1)
        read(t, "S1")
        self.assertEqual(held(t), {"S1:1": "Held"})

    def test_a_first_sale_from_before_the_app_was_on_earns_nothing_by_a_swap(self):
        t = store()
        bought(t, "S1", 200)                       # booked while the app was off: it has no card
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "S2", "R1-SC1", 210, 200, 1.01)
        read(t, "R1", "S2")
        self.assertEqual(held(t), {})
        t = store()
        bought(t, "S1", 200)
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "S2", "R1-SC1", 360, 200, 1.01)
        read(t, "R1", "S2")
        self.assertEqual(held(t), {"S2:1": "Held"}, "160.00 of new money earns, as any sale")
        cards.release_due(t, T0 + 25 * HOUR)
        self.assertEqual(held(t), {"S2:1": "Released"})

    def test_a_sale_that_stood_alone_loses_its_card_when_its_goods_come_back(self):
        t = store()
        bought(t, "S1", 200)                       # before the app was on
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "S2", "R1-SC1", 360, 200, 1.01)
        read(t, "R1", "S2")
        cards.release_due(t, T0 + 25 * HOUR)
        self.assertEqual(held(t), {"S2:1": "Released"})
        brought_back(t, "R2", "S2", 360, 30, how="Cash")
        read(t, "R2")
        self.assertEqual((held(t), balance(t, "S2:1")), ({}, 0.0))

    def test_a_walk_ins_sale_paid_with_a_gift_card_and_returned_reads_no_history(self):
        t = store()
        t.put("Gift Card", "BOUGHT", pos_invoice="S0", balance=100, total=100)
        taken(t, "S1", "BOUGHT", 300, 100, 1, customer="Walk-in — Demo")
        brought_back(t, "R1", "S1", 300, 2, how="Cash", customer="Walk-in — Demo")
        asked, real = [], t.list
        t.list = lambda dt, filters=None, *a, **k: (asked.append((dt, filters)), real(dt, filters, *a, **k))[1]
        read(t, "R1")
        for dt, filters in asked:
            if dt == "POS Invoice":
                self.assertTrue(any(f[0] in ("name", "return_against") for f in filters), filters)

    def test_store_credit_on_a_gift_card_is_not_goods(self):
        t = store()
        bought(t, "S1", 200)
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "S2", "R1-SC1", 200, 200, 1.01, items=[{"transaction_mode": "Gift Certificate", "net_amount": 200}])
        read(t, "S1", "R1", "S2")
        self.assertEqual(held(t), {})


class Order(unittest.TestCase):
    def order(self, t):
        head = {"custom_sale_order_reference_number": "SO1"}
        bought(t, "O1", 200, transaction_mode="Order", **head)
        bought(t, "D1", 200, 1, transaction_mode="Delivery", custom_deliver_against="O1", payments=[], **head)
        t.put("Sales Invoice", "I1", customer="C1", docstatus=1, is_consolidated=0, is_return=0, grand_total=200, outstanding_amount=0, items=[{"sales_order": "SO1", "net_amount": 200}])

    def goods(self, t, new, credit):
        self.order(t)
        read(t, "D1")
        brought_back(t, "R1", "D1", 200, 2)
        read(t, "R1")
        taken(t, "S2", "R1-SC1", new, credit, 2.01)
        read(t, "S2")

    def test_goods_of_an_order_swapped_keep_the_orders_card(self):
        t = store()
        self.goods(t, 200, 200)
        self.assertEqual(held(t), {"O1:1": "Held"})
        cards.release_due(t, T0 + 25 * HOUR)
        self.assertEqual((held(t), balance(t, "O1:1")), ({"O1:1": "Released"}, 15.0))

    def test_a_hold_that_ends_in_the_middle_of_the_exchange_loses_nothing(self):
        """The release reads the return before the return's own event is handled, and writes its own words on the card."""
        t = store()
        real = cards.on_return
        cards.on_return = lambda t, n, now: [cards.release_due(t, T0 + 25 * HOUR), real(t, n, now)]
        try:
            self.goods(t, 200, 200)
        finally:
            cards.on_return = real
        self.assertEqual(held(t), {"O1:1": "Held"})

    def test_brought_back_in_two_goes_and_bought_once_counts_the_new_money_once(self):
        t = store()
        self.order(t)
        brought_back(t, "R1", "D1", 100, 2)
        brought_back(t, "R2", "D1", 100, 2.1)
        bought(t, "S2", 250, 2.2, payments=[{"type": "Gift Certificate", "amount": 100, SPENT: "R1-SC1"}, {"type": "Gift Certificate", "amount": 100, SPENT: "R2-SC1"}, {"type": "Cash", "amount": 50}])
        read(t, "D1", "R1", "R2", "S2")
        self.assertEqual(sales.orders(t, ["SO1"])["SO1"]["spend"], 250)
        self.assertEqual(held(t), {"O1:1": "Held"})

    def test_an_order_from_before_the_app_was_on_earns_nothing_by_a_swap(self):
        t = store()
        self.order(t)
        brought_back(t, "R1", "D1", 200, 2)
        taken(t, "S2", "R1-SC1", 210, 200, 2.01)
        read(t, "R1", "S2")
        self.assertEqual(held(t), {})

    def test_with_the_app_switched_off_an_orders_card_stays_and_nothing_is_earned(self):
        t = store()
        self.order(t)
        read(t, "D1")
        t.db["PP GCS Settings"]["Default"]["enabled"] = 0
        brought_back(t, "R1", "D1", 200, 2)
        read(t, "R1")
        taken(t, "S2", "R1-SC1", 400, 200, 2.01)
        read(t, "S2")
        self.assertEqual(held(t), {"O1:1": "Held"})

    def test_an_order_paid_with_the_store_credit_is_an_order(self):
        t = store()
        bought(t, "S1", 200)
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "O2", "R1-SC1", 200, 200, 1.01, transaction_mode="Order")
        self.assertEqual(sales.swapped_from(t, sales.read_sale(t, "O2")), [])

    def test_swapped_for_less_they_lose_it(self):
        t = store()
        self.goods(t, 100, 100)
        self.assertEqual(held(t), {})


class Said(unittest.TestCase):
    def test_the_receipt_says_nothing_of_a_card_on_an_exchange(self):
        t = store()
        bought(t, "S1", 200)
        brought_back(t, "R1", "S1", 200, 1)
        taken(t, "S2", "R1-SC1", 400, 200, 1.01)
        self.assertEqual(earn.answer(t, {"invoice": "S2"}), earn.NONE)
        self.assertEqual(earn.answer(t, {"invoice": "S1"})["verdict"], "earned")


if __name__ == "__main__":
    unittest.main()
