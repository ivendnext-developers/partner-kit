"""S22's service against an in-memory shop: enrolment, earning, returns while Pending and after Credited, the cap,
cancellation, the crash between the shop's write and the handled-events note, tiers as groups, the member key over
signed presses, and check-by-workflow on the receipt. tests/canaries.py breaks each rule and expects a failure here."""

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402
import loyalty  # noqa: E402
import receipts  # noqa: E402
import wallet  # noqa: E402
import worker  # noqa: E402
import shop as shop_client  # noqa: E402
from fake_shop import sale, shop  # noqa: E402

F = worker.F
L = loyalty.LEDGER


def rows(t, **f):
    return [r for r in t.db.get(L, {}).values() if all(r.get(k) == v for k, v in f.items())]


class Earning(unittest.TestCase):
    def setUp(self):
        self.t = shop()
        self.s = loyalty.Settings.load(self.t)

    def test_enrol_once_into_the_default_group_never_the_walk_in(self):
        self.assertEqual(loyalty.enrol(self.t, self.s, "C1", "2026-10-01"), "enrolled")
        self.assertEqual(loyalty.enrol(self.t, self.s, "C1", "2026-10-01"), "already enrolled")
        self.assertEqual(self.t.db["Customer"]["C1"]["customer_group"], "PP LYL Bronze")
        self.assertEqual(loyalty.enrol(self.t, self.s, "Walk-in — Demo Retail", "2026-10-01"), "skipped")

    def test_a_sale_earns_pending_until_the_return_window_closes_then_credits(self):
        sale(self.t, "S1", "C1", "500.00")
        loyalty.on_sale(self.t, self.s, "S1", "2026-10-01")
        r = self.t.db[L]["POS Invoice:S1:earn"]
        self.assertEqual((r["status"], r["amount"], r["credit_on"]), ("Pending", Decimal("10.00"), "2026-10-16"))
        self.assertEqual(loyalty.credit_due(self.t, self.s, "2026-10-15"), [])
        self.assertEqual(loyalty.credit_due(self.t, self.s, "2026-10-16"), ["POS Invoice:S1:earn"])

    def test_an_order_nothing_was_paid_on_earns_nothing_until_it_is_paid(self):
        self.t.put("POS Invoice", "O1", customer="C1", grand_total="34.84", paid_amount="0.0", posting_date="2026-10-01",
                   is_return=0, docstatus=1)
        self.assertEqual(loyalty.on_sale(self.t, self.s, "O1", "2026-10-01")["result"], "not paid yet")
        self.assertEqual(rows(self.t), [])
        self.t.put("POS Invoice", "D1", customer="C1", grand_total="34.84", paid_amount="34.84", posting_date="2026-10-03",
                   is_return=0, docstatus=1)                       # the delivery's own sale record, paid
        self.assertEqual(loyalty.on_sale(self.t, self.s, "D1", "2026-10-03")["result"], "earned")
        self.assertEqual(len(rows(self.t)), 1)

    def test_a_sale_of_nothing_or_less_writes_no_earn_row(self):
        for name, total in (("S0", "0"), ("SN", "-5.00")):
            sale(self.t, name, "C1", total)
            self.assertEqual(loyalty.on_sale(self.t, self.s, name, "2026-10-01")["result"], "nothing to earn", name)
        self.assertEqual(rows(self.t), [])                              # no Earn row, and nothing else, for either


def line_tax(goods, gift):
    """The shop's own table: a row a line and tax, in the company's currency."""
    return [{"item_row": "L1", "amount": goods}, {"item_row": "L2", "amount": gift}]


class EarningBase(unittest.TestCase):
    """What a sale earns on: what it sold, gift cards aside, less the goods' share of a tender discount; how it was paid
    does not matter (Member cash aside: test_wallet.Earning). Returns take back exactly what the sale earned, and the
    year's spend nets to 0. The lines carry what the engine writes: ``net_amount`` (after a sale discount) and the
    line's share of the tender discount (``custom_tender_discount_apportioned``)."""

    def setUp(self):
        self.t = shop()
        self.s = loyalty.Settings.load(self.t)

    def sell(self, name, total, items=(), payments=(), discount=0, item_wise_tax_details=(), conversion_rate=1, **kw):
        inv = sale(self.t, name, "C1", total, **kw)
        inv["conversion_rate"] = conversion_rate
        inv["items"] = [{"name": f"L{n}", "idx": n, "transaction_mode": ln[0],
                         "net_amount": ln[1], "amount": ln[3] if len(ln) > 3 else ln[1],
                         "custom_tender_discount_apportioned": ln[2] if len(ln) > 2 else 0} for n, ln in enumerate(items, 1)]
        inv["payments"] = [{"type": k, "mode_of_payment": k, "amount": a} for k, a in payments]
        inv["custom_tender_discount_amount"] = discount
        inv["item_wise_tax_details"] = list(item_wise_tax_details)
        return loyalty.on_sale(self.t, self.s, name, kw.get("posting_date", "2026-10-01"))

    def back(self, name, total, against="S1", posting_date="2026-10-02", discount=0):
        return self.sell(name, total, [("Sale Return", total)], discount=discount, is_return=1, return_against=against,
                         posting_date=posting_date)

    def earn(self, name="S1"):
        r = self.t.db[L][f"POS Invoice:{name}:earn"]
        return Decimal(str(r["earned_amount"])), Decimal(str(r["sale_base"]))

    def nets_to_zero(self, sale_name="S1"):
        got = [r for r in rows(self.t) if r["against_sale"] == sale_name]
        earned = sum(Decimal(str(r["earned_amount"])) for r in got if r["entry_type"] == "Earn")
        taken = -sum(Decimal(str(r["amount"])) for r in got if r["entry_type"] != "Earn")
        self.assertEqual(taken, earned)
        self.assertEqual(loyalty.spend(self.t, self.s, "C1", "2026-10-20"), Decimal("0.00"))

    def test_a_gift_card_sold_on_the_sale_earns_nothing_on_it(self):
        self.sell("S1", "180.00", [("Sale", "100.00"), ("Gift Certificate", "50.00"), ("Gift Certificate Recharge", "30.00")])
        self.assertEqual(self.earn(), (Decimal("2.00"), Decimal("100.00")))
        self.assertEqual(self.sell("S2", "50.00", [("Gift Certificate", "50.00")])["result"], "nothing to earn")
        self.assertNotIn("POS Invoice:S2:earn", self.t.db[L])

    def test_a_gift_card_under_a_sale_discount_comes_off_at_what_it_added(self):
        # 10% off the sale: the goods 90 and the card 45 of a 135 grand total
        self.sell("S1", "135.00", [("Sale", "90.00", 0, "100.00"), ("Gift Certificate", "45.00", 0, "50.00")])
        self.assertEqual(self.earn(), (Decimal("1.80"), Decimal("90.00")))

    def test_a_taxed_gift_card_comes_off_with_its_tax_and_the_goods_return_takes_back_exactly(self):
        # the sandbox shop's 8% sales tax on every line, as the bench's till wrote it: 100 + 50 + 12 of tax = 162
        self.sell("S1", "162.00", [("Sale", "100.00"), ("Gift Certificate", "50.00")], item_wise_tax_details=line_tax(8, 4))
        self.assertEqual(self.earn(), (Decimal("2.16"), Decimal("108.00")))
        self.back("R1", "-108.00")
        self.assertEqual(self.t.db[L]["POS Invoice:R1:return"]["amount"], Decimal("-2.16"))
        self.nets_to_zero()

    def test_a_taxed_gift_card_in_another_currency_comes_off_at_the_sales_own_figure(self):
        # a sale in AED for a company in INR (rate 22.6): the tax rows keep each item's tax in the company's currency
        self.sell("S1", "157.50", [("Sale", "100.00"), ("Gift Certificate", "50.00")], item_wise_tax_details=line_tax(113, 56.5), conversion_rate=22.6)
        self.assertEqual(self.earn(), (Decimal("2.10"), Decimal("105.00")))

    def test_a_gift_card_or_on_account_payment_still_earns_once(self):
        # the gift card earned nothing when it was sold, so it earns when it is spent; on account is the customer's own
        self.sell("S1", "100.00", [("Sale", "100.00")], [("Gift Certificate", "40.00"), ("On Account", "60.00")])
        self.assertEqual(self.earn(), (Decimal("2.00"), Decimal("100.00")))

    def test_the_tender_discount_is_left_out(self):
        self.sell("S1", "1000.00", [("Sale", "1000.00", "50.00")], [("Cash", "950.00")], discount="50.00")
        self.assertEqual(self.earn(), (Decimal("19.00"), Decimal("1000.00")))

    def test_a_mixed_sale_earns_on_the_rest_only_and_a_replay_writes_nothing(self):
        # a tender discount of 7.50 spread over the goods (5.00) and the card (2.50): the goods earn on 95
        out = self.sell("S1", "150.00", [("Sale", "100.00", "5.00"), ("Gift Certificate", "50.00", "2.50")],
                        [("Gift Certificate", "30.00"), ("On Account", "20.00"), ("Cash", "92.50")], discount="7.50")
        self.assertEqual(self.earn(), (Decimal("1.90"), Decimal("100.00")))
        self.assertTrue(out["row_made"])
        self.assertFalse(loyalty.on_sale(self.t, self.s, "S1", "2026-10-01")["row_made"])
        self.assertEqual(len(rows(self.t)), 1)

    def test_returning_the_goods_of_a_gift_card_sale_takes_back_exactly_what_was_earned(self):
        # 100 of goods and a gift card of 50 earns 2.00; the goods' return takes 2.00 (by the grand total it took 1.33)
        self.sell("S1", "150.00", [("Sale", "100.00"), ("Gift Certificate", "50.00")])
        self.back("R1", "-100.00")
        self.assertEqual(self.t.db[L]["POS Invoice:R1:return"]["amount"], Decimal("-2.00"))
        self.nets_to_zero()

    def test_returns_after_a_tender_discount_take_back_exactly_what_was_earned(self):
        self.sell("S1", "1000.00", [("Sale", "1000.00", "50.00")], discount="50.00")       # earns 19.00 on 950
        for name in ("R1", "R2"):                                   # each half carries back its half of the discount
            self.back(name, "-500.00", discount="-25.00")
        self.assertEqual(self.t.db[L]["POS Invoice:R1:return"]["amount"], Decimal("-9.50"))
        self.nets_to_zero()

    def test_returns_in_parts_take_back_exactly_what_was_earned_whatever_the_tender_discounts_rounding(self):
        # three lines of 10.00 and a tender discount of 1.01: the engine rounds each return's share (0.34) on its own
        self.sell("S1", "30.00", [("Sale", "10.00", "0.34"), ("Sale", "10.00", "0.34"), ("Sale", "10.00", "0.33")],
                  discount="1.01")
        self.assertEqual(self.earn(), (Decimal("0.58"), Decimal("30.00")))                  # 2% of 28.99
        for name in ("R1", "R2", "R3"):
            self.back(name, "-10.00", discount="-0.34")
        self.nets_to_zero()

    def test_a_mixed_sale_returned_after_its_credit_nets_to_zero(self):
        self.sell("S1", "150.00", [("Sale", "100.00", "5.00"), ("Gift Certificate", "50.00", "2.50")],
                  [("Gift Certificate", "30.00"), ("On Account", "20.00"), ("Cash", "92.50")], discount="7.50")
        loyalty.credit_due(self.t, self.s, "2026-10-16")
        self.back("R1", "-100.00", posting_date="2026-10-17", discount="-5.00")     # the goods' share, as the engine writes
        self.assertEqual(loyalty.balance(self.t, "C1"), (Decimal("0.00"), Decimal("0")))
        self.nets_to_zero()

    def test_a_row_written_before_the_rule_changed_is_still_taken_back_whole(self):
        # an earning written by 1.0.0 kept the whole grand total (1000, a tender discount of 50 inside it)
        self.t.insert({"doctype": L, "source_key": "POS Invoice:S1:earn", "customer": "C1", "entry_type": "Earn",
                       "status": "Pending", "amount": Decimal("20.00"), "earned_amount": Decimal("20.00"),
                       "sale_base": Decimal("1000"), "against_sale": "S1", "posting_date": "2026-10-01",
                       "credit_on": "2026-10-16"})
        self.back("R1", "-1000.00", discount="-50.00")
        self.nets_to_zero()


class Balances(unittest.TestCase):
    """The balance report recipe: one row per member per day, opening = the last closing, idempotent."""

    def setUp(self):
        self.t = shop()
        self.s = loyalty.Settings.load(self.t)
        loyalty.enrol(self.t, self.s, "C1", "2026-10-01")
        sale(self.t, "S1", "C1", "500.00")
        loyalty.on_sale(self.t, self.s, "S1", "2026-10-01")

    def bal(self, d):
        return self.t.db[loyalty.BALANCE][f"balance:C1:{d}"]

    def test_a_day_opens_at_the_last_close_and_a_second_run_writes_nothing(self):
        self.assertEqual(loyalty.daily_balances(self.t, self.s, "2026-10-16"), ["balance:C1:2026-10-15"])
        self.assertEqual((self.bal("2026-10-15")["opening"], self.bal("2026-10-15")["closing"]), (Decimal("0.00"), Decimal("0.00")))
        loyalty.credit_due(self.t, self.s, "2026-10-16")                         # the earning becomes spendable
        self.assertEqual(loyalty.daily_balances(self.t, self.s, "2026-10-17"), ["balance:C1:2026-10-16"])
        d = self.bal("2026-10-16")
        self.assertEqual((d["opening"], d["change"], d["closing"]), (Decimal("0.00"), Decimal("10.00"), Decimal("10.00")))
        self.assertEqual(loyalty.daily_balances(self.t, self.s, "2026-10-17"), [], "a second run of the day wrote again")
        self.assertEqual(loyalty.daily_balances(self.t, self.s, "2026-10-18")[0], "balance:C1:2026-10-17")
        self.assertEqual(self.bal("2026-10-17")["opening"], Decimal("10.00"))

    def test_pending_cash_back_is_not_in_the_balance(self):
        loyalty.daily_balances(self.t, self.s, "2026-10-02")
        self.assertEqual(self.bal("2026-10-01")["closing"], Decimal("0.00"))


class TakingBack(unittest.TestCase):
    def setUp(self):
        self.t = shop()
        self.s = loyalty.Settings.load(self.t)
        sale(self.t, "S1", "C1", "1000.00")
        loyalty.on_sale(self.t, self.s, "S1", "2026-10-01")

    def ret(self, name, value):
        sale(self.t, name, "C1", f"-{value}", is_return=1, return_against="S1", posting_date="2026-10-02")
        return loyalty.on_sale(self.t, self.s, name, "2026-10-02")

    def test_a_partial_return_while_pending_reduces_the_earning(self):
        self.assertEqual(self.ret("R1", "333.33")["amount"], "6.67")
        earn = self.t.db[L]["POS Invoice:S1:earn"]
        self.assertEqual((earn["status"], earn["amount"]), ("Pending", Decimal("13.33")))

    def test_the_credit_settles_an_unsettled_return_first(self):
        # a return's row written but its settle lost (a crash, an error): the daily credit nets it first
        self.t.insert({"doctype": L, "source_key": "POS Invoice:R9:return", "customer": "C1", "entry_type": "Return",
                       "status": "Netted", "amount": Decimal("-5.00"), "sale_base": Decimal("-250"), "against_sale": "S1"})
        loyalty.credit_due(self.t, self.s, "2026-10-30")
        earn = self.t.db[L]["POS Invoice:S1:earn"]
        self.assertEqual((earn["status"], Decimal(str(earn["amount"]))), ("Credited", Decimal("15.00")))

    def test_a_return_after_credit_is_a_negative_row(self):
        loyalty.credit_due(self.t, self.s, "2026-10-16")
        self.ret("R1", "500.00")
        self.assertEqual(self.t.db[L]["POS Invoice:R1:return"]["amount"], Decimal("-10.00"))
        self.assertEqual(loyalty.balance(self.t, "C1"), (Decimal("10.00"), Decimal("0")))

    def test_returns_never_take_back_more_than_was_earned(self):
        for i, v in enumerate(("333.33", "333.33", "333.34", "50.00")):
            self.ret(f"R{i}", v)
        self.assertEqual(-sum(r["amount"] for r in rows(self.t, entry_type="Return")), Decimal("20.00"))

    def test_a_cancelled_sale_takes_back_the_rest(self):
        loyalty.credit_due(self.t, self.s, "2026-10-16")
        self.ret("R1", "250.00")
        self.assertEqual(loyalty.on_cancel(self.t, self.s, "S1", "2026-10-20")["amount"], "15.00")
        self.assertEqual(loyalty.balance(self.t, "C1")[0], Decimal("0.00"))

    def test_cancelling_the_sale_after_a_return_takes_the_returned_part_out_of_the_spend_once(self):
        self.ret("R1", "250.00")
        self.assertEqual(loyalty.spend(self.t, self.s, "C1", "2026-10-20"), Decimal("750.00"))
        loyalty.on_cancel(self.t, self.s, "S1", "2026-10-20")
        self.assertEqual(loyalty.spend(self.t, self.s, "C1", "2026-10-21"), Decimal("0.00"))      # not -250
        loyalty.on_cancel(self.t, self.s, "S1", "2026-10-20")                                    # the replay: same row
        self.assertEqual(loyalty.spend(self.t, self.s, "C1", "2026-10-21"), Decimal("0.00"))

    def test_a_return_that_was_cancelled_first_still_leaves_the_sale_cancelled_at_zero_spend(self):
        self.ret("R1", "250.00")
        self.assertEqual(loyalty.on_cancel(self.t, self.s, "R1", "2026-10-19")["result"], "the sale earned nothing")
        self.assertEqual(len(rows(self.t, entry_type="Return")), 1)                  # the Return row is not removed
        loyalty.on_cancel(self.t, self.s, "S1", "2026-10-20")
        self.assertEqual(loyalty.spend(self.t, self.s, "C1", "2026-10-21"), Decimal("0.00"))
        self.assertEqual(loyalty.balance(self.t, "C1"), (Decimal("0.00"), Decimal("0.00")))   # and the money is right


class Crash(unittest.TestCase):
    """Killed after the shop wrote the row and before the handled-events note: the event comes back, the shop refuses
    the second row by its unique key, still one row."""

    class Feed:
        def __init__(self, events):
            self.q = list(events)

        def events(self, limit=100, page=None):
            return list(self.q), None, len(self.q)

        def done(self, ids):
            self.q = [e for e in self.q if e["id"] not in ids]
            return len(ids)

        def failed(self, id_, note):
            raise AssertionError(note)

        def backlog(self):
            return len(self.q)

    def test_the_replay_after_a_crash_writes_one_row(self):
        t = shop()
        sale(t, "S1", "C1", 1000)
        feed = self.Feed([{"id": "e1", "event": "sale.booked", "doc_type": "POS Invoice", "doc_name": "S1"}])
        store = F.Store(":memory:")
        t.fail_after_insert = L
        with self.assertRaises(SystemExit):
            F.poll(feed, store, worker.handle(t, "2026-10-01"))
        self.assertFalse(store.seen("e1"))
        F.poll(feed, store, worker.handle(t, "2026-10-01"))
        self.assertEqual(len(rows(t, against_sale="S1")), 1)
        self.assertEqual(feed.backlog(), 0)

    def test_the_door_is_asked_with_post(self):
        class Api:
            def call(self, method, path, params=None, body=None):
                self.seen = (method, path, body)
                return {"message": {"events": [], "page": None, "backlog": 0}}
        api = Api()
        F.DoorFeed(api).events(limit=5)
        self.assertEqual(api.seen, ("POST", "/api/method/ivendnext_mpos.api.feed.events", {"limit": 5}))


class ShopClient(unittest.TestCase):
    def test_every_call_to_the_shop_names_the_service_not_the_librarys_default(self):
        seen = []

        class Reply:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"data": {"name": "C1"}}'

        class Opener:
            def open(self, req, timeout=None):
                seen.append(req)
                return Reply()

        c = shop_client.Shop("https://shop.example", "key", "secret")
        c._opener = Opener()
        c.get("Customer", "C1")
        c.list("Customer")
        c.insert({"doctype": "Customer", "customer_name": "C1"})
        c.update("Customer", "C1", {"mobile_no": "1"})
        c.method("ping")
        self.assertEqual(len(seen), 5)
        for req in seen:
            self.assertEqual(req.get_header("User-agent"), shop_client.USER_AGENT)
            self.assertNotIn("urllib", req.get_header("User-agent").lower())


class Tiers(unittest.TestCase):
    def test_spend_moves_the_member_by_moving_the_group(self):
        t = shop()
        s = loyalty.Settings.load(t)
        sale(t, "S1", "C1", "1200.00")
        loyalty.on_sale(t, s, "S1", "2026-10-01")
        self.assertEqual(loyalty.evaluate_tiers(t, s, "2026-10-02"), [{"customer": "C1", "from": "Bronze", "to": "Silver"}])
        self.assertEqual(t.db["Customer"]["C1"]["customer_group"], "PP LYL Silver")
        sale(t, "R1", "C1", "-1200.00", is_return=1, return_against="S1")
        loyalty.on_sale(t, s, "R1", "2026-10-03")
        loyalty.evaluate_tiers(t, s, "2026-10-04")
        self.assertEqual(t.db["Customer"]["C1"]["customer_group"], "PP LYL Bronze")

    def test_a_customer_the_shop_refuses_to_save_does_not_stop_the_others(self):
        t = shop()
        t.put("Customer", "C2", customer_group="Individual")
        s = loyalty.Settings.load(t)
        for name, cust in (("S1", "C1"), ("S2", "C2")):
            sale(t, name, cust, "1200.00")
            loyalty.on_sale(t, s, name, "2026-10-01")
        real = t.update

        def update(dt, name, fields):
            if dt == "Customer" and name == "C1":
                raise loyalty.ShopError(417, "a mandatory field the shop added")
            return real(dt, name, fields)

        t.update = update
        moved = loyalty.evaluate_tiers(t, s, "2026-10-02")
        self.assertIn({"customer": "C1", "refused": 417}, moved)                    # counted, not raised
        self.assertEqual(t.db["PP LYL Member"]["C1"]["plan"], "Bronze")             # its plan waits for its group
        self.assertEqual(t.db["Customer"]["C2"]["customer_group"], "PP LYL Silver")  # the next member still moved
        self.assertEqual(len(loyalty.daily_balances(t, s, "2026-10-02")), 2)          # and the balances still run


class Renamed(unittest.TestCase):
    """Desk's Rename moves a member record's customer and leaves the record's own name."""

    def setUp(self):
        self.t = shop()
        self.buy("S1", "C1", "100.00")
        self.t.rename("C1", "C One")

    def buy(self, name, customer, total, **k):
        sale(self.t, name, customer, total, **k)
        return loyalty.on_sale(self.t, loyalty.Settings.load(self.t), name, "2026-10-01")

    def test_a_renamed_member_goes_on_earning_and_keeps_the_balance(self):
        self.assertEqual(self.buy("S2", "C One", "50.00")["earned"], "1.00")
        self.assertEqual(loyalty.balance(self.t, "C One"), (0, Decimal("3.00")))
        self.assertEqual(self.buy("R1", "C One", "-100.00", is_return=1, return_against="S1")["amount"], "2.00")
        self.assertEqual(loyalty.balance(self.t, "C One"), (0, Decimal("1.00")))
        self.assertEqual(len(self.t.db["PP LYL Member"]), 1)

    def test_a_sale_read_after_its_return_gives_the_return_back(self):
        """The version before this one failed a renamed member's sale, which waits in the feed, and passed over its return."""
        sale(self.t, "S2", "C One", "50.00")
        self.assertEqual(self.buy("R2", "C One", "-20.00", is_return=1, return_against="S2")["result"], "the sale earned nothing")
        for _ in range(2):                                      # and the event read once more changes nothing
            loyalty.on_sale(self.t, loyalty.Settings.load(self.t), "S2", "2026-10-02")
            self.assertEqual(loyalty.balance(self.t, "C One"), (0, Decimal("2.60")))           # 2.00 of S1; 30.00 of S2 stayed bought
            self.assertEqual(loyalty.spend(self.t, loyalty.Settings.load(self.t), "C One", "2026-10-02"), Decimal("130.00"))

    def test_the_key_and_the_plans_know_a_renamed_member(self):
        self.buy("S2", "C One", "1000.00")
        self.assertIn({"customer": "C One", "from": "Bronze", "to": "Silver"}, loyalty.evaluate_tiers(self.t, loyalty.Settings.load(self.t), "2026-10-02"))
        self.assertEqual(self.t.db["Customer"]["C One"]["customer_group"], "PP LYL Silver")
        said = app.member_key(self.t, loyalty.Settings.load(self.t), {"context": {"customer": "C One"}}, "2026-10-02")["message"]
        self.assertIn("Silver member", said["title"])
        self.assertIn("USD 22.00 pending", said["body"])
        self.assertEqual(wallet.Wallet(self.t, {}).member(loyalty.Settings.load(self.t), "C One")["plan"], "Silver")

    def test_a_new_customer_with_the_old_name_joins_and_never_earns_for_the_renamed_one(self):
        for updated in (False, True):               # not updated: the shop names the record by its customer, and that name is taken
            self.t.updated = updated
            self.t.put("Customer", "C1", customer_group="Individual")
            self.buy("S2", "C1", "500.00")
            self.assertEqual(loyalty.balance(self.t, "C One"), (0, Decimal("2.00")))
            said = app.member_key(self.t, loyalty.Settings.load(self.t), {"context": {"customer": "C1"}}, "2026-10-02")["message"]
            self.assertEqual(said["title"], "Bronze member" if updated else "Not a member yet")
        self.assertEqual(loyalty.balance(self.t, "C1"), (0, Decimal("10.00")))
        self.assertEqual({m["customer"]: n for n, m in self.t.db["PP LYL Member"].items()}, {"C One": "C1", "C1": "C1 · 2026-10-01"})

    def test_on_a_site_not_updated_a_renamed_member_due_a_move_stops_nobody_after_it(self):
        self.t.updated = False
        self.t.put("Customer", "C2", customer_group="Individual")
        self.buy("S2", "C One", "1000.00")
        self.buy("S3", "C2", "1200.00")
        self.assertEqual(loyalty.evaluate_tiers(self.t, loyalty.Settings.load(self.t), "2026-10-02"),
                         [{"customer": "C One", "refused": 417}, {"customer": "C2", "from": "Bronze", "to": "Silver"}])

    def test_a_renamed_walk_in_customer_leaves_the_plans(self):
        self.t.db["PP LYL Settings"]["Default"]["walk_in_customers"] = "C One"
        loyalty.evaluate_tiers(self.t, loyalty.Settings.load(self.t), "2026-10-02")
        self.assertEqual((self.t.db["Customer"]["C One"]["customer_group"], self.t.db["PP LYL Member"]["C1"]["status"]), ("Individual", "Inactive"))


class GroupLocked(unittest.TestCase):
    """The retailer keeps Customer Group for its managers. The shop answers the app's save as done and keeps the old group."""

    def night(self, day):
        return worker.daily(self.t, loyalty.Settings.load(self.t), day)["moved"]

    def member(self):
        m = self.t.db["PP LYL Member"]["C1"]
        return m["plan"], self.t.db["Customer"]["C1"]["customer_group"], m.get("group_held")

    def setUp(self):
        self.t = shop()
        sale(self.t, "S1", "C1", "1200.00")
        loyalty.on_sale(self.t, loyalty.Settings.load(self.t), "S1", "2026-10-01")

    def test_the_plan_waits_for_its_group_the_record_says_so_and_the_mark_goes_once_it_moves(self):
        for level in ("", "read"):                              # the app reads nothing of the field, or reads and cannot change it
            with self.subTest(level=level):
                self.setUp()
                self.t.locked["Customer", "customer_group"] = level
                self.assertEqual(self.night("2026-10-02"), [{"customer": "C1", "refused": "locked"}])
                self.assertEqual(self.member(), ("Bronze", "PP LYL Bronze", 1))
                writes = []
                real, self.t.update = self.t.update, lambda dt, *a: writes.append(dt) or real(dt, *a)
                self.night("2026-10-03")
                self.assertNotIn("PP LYL Member", writes)       # said once, never written again each night
                self.t.locked.clear()
                self.assertEqual(self.night("2026-10-04"), [{"customer": "C1", "from": "Bronze", "to": "Silver"}])
                self.assertEqual(self.member(), ("Silver", "PP LYL Silver", 0))

    def test_a_site_not_updated_has_no_mark_and_the_night_goes_on(self):
        self.t.lacks["PP LYL Member"] = {"group_held"}
        self.t.locked["Customer", "customer_group"] = ""
        self.assertEqual(self.night("2026-10-02"), [{"customer": "C1", "refused": "locked"}])
        self.assertEqual(self.member(), ("Bronze", "PP LYL Bronze", None))
        self.assertEqual(len(self.t.db["PP LYL Balance"]), 1)

    def test_a_customer_the_shop_refuses_is_marked_and_a_busy_shop_marks_nobody(self):
        real = self.t.save
        for status, mark in ((500, None), (417, 1), (500, 1), (403, 1)):
            if status == 403:
                self.t.db["PP LYL Member"]["C1"].pop("group_held")

            def save(*a, status=status):
                raise loyalty.ShopError(status, "refused")
            self.t.save = save
            self.assertEqual(self.night("2026-10-02"), [{"customer": "C1", "refused": status}])
            self.assertEqual(self.member(), ("Bronze", "PP LYL Bronze", mark))
        self.t.save = real

    def test_a_save_that_times_out_moves_neither(self):
        def save(*a):
            raise loyalty.ShopError(0, "unreachable: timed out")       # no HTTP status at all
        self.t.save = save
        self.assertEqual(self.night("2026-10-02"), [{"customer": "C1", "refused": "unreachable"}])
        self.assertEqual(self.member(), ("Bronze", "PP LYL Bronze", None))
        self.t.db["PP LYL Settings"]["Default"]["walk_in_customers"] = "C1"
        self.assertEqual(self.night("2026-10-03"), [{"customer": "C1", "refused": "unreachable"}])      # never said to be back

    def test_the_key_promises_no_move_while_the_group_is_kept(self):
        self.t.locked["Customer", "customer_group"] = ""
        self.night("2026-10-02")
        body = app.member_key(self.t, loyalty.Settings.load(self.t), {"context": {"customer": "C1"}}, "2026-10-02")["message"]["body"]
        self.assertIn("Plan moves are on hold", body)
        self.assertNotIn("reaches Silver", body)

    def test_a_walk_in_customers_group_is_never_said_to_be_back_when_it_is_not(self):
        self.t.db["PP LYL Settings"]["Default"]["walk_in_customers"] = "C1"
        self.t.locked["Customer", "customer_group"] = "read"
        self.assertEqual(self.night("2026-10-02"), [{"customer": "C1", "walk_in": "put its group back by hand"}, {"customer": "C1", "walk_in": "taken off the plans"}])


class WalkInNamedLate(unittest.TestCase):
    """A store's walk-in customer that joined before it was named in the settings: no plan moves it, so the till never gives an
    anonymous sale a member's price."""

    def setUp(self):
        self.t = shop()
        self.t.put("Customer", "W1", customer_group="Individual")
        self.join("W1", "C1")

    def join(self, *customers):
        s = loyalty.Settings.load(self.t)
        for c in customers:
            loyalty.enrol(self.t, s, c, "2026-10-01")
            sale(self.t, f"S-{c}", c, "2700.00")
            loyalty.on_sale(self.t, s, f"S-{c}", "2026-10-01")

    def named(self, *names):
        self.t.db["PP LYL Settings"]["Default"]["walk_in_customers"] = "\n".join(names)

    def night(self, today="2026-10-02"):
        return worker.daily(self.t, loyalty.Settings.load(self.t), today)

    def group(self, c="W1"):
        return self.t.db["Customer"][c]["customer_group"]

    def said(self, night):
        return [r.get("walk_in") or r.get("refused") for r in night["moved"] if r["customer"] == "W1"]

    def member(self, c="W1"):
        return self.t.db["PP LYL Member"][c]

    def test_it_leaves_the_plans_and_gets_its_own_group_back(self):
        self.night()
        self.assertEqual(self.group(), "PP LYL Gold")                                  # on the store's own sales
        self.named("W1")
        self.assertEqual(self.said(self.night("2026-10-03")), ["group put back", "taken off the plans"])
        self.assertEqual((self.group(), self.member()["status"]), ("Individual", "Inactive"))
        self.assertEqual(self.group("C1"), "PP LYL Gold")                              # the real member beside it stays as it is
        self.assertEqual(self.night("2026-10-04")["moved"], [])                        # the next night finds nothing to do
        self.assertEqual(self.group(), "Individual")

    def test_a_group_put_back_by_hand_stays(self):
        self.night()
        self.named("W1")
        self.t.db["Customer"]["W1"]["customer_group"] = "Walk-ins"                     # the manager's own choice, not the old group
        self.assertEqual(self.said(self.night("2026-10-03")), ["taken off the plans"])
        self.assertEqual(self.said(self.night("2026-10-04")), [])
        self.assertEqual(self.group(), "Walk-ins")

    def test_one_that_joined_before_this_version_drops_to_the_first_plan_and_waits_for_a_person(self):
        self.night()
        del self.member()["group_before"]                                              # the record does not say which group it had
        self.named("W1")
        self.assertEqual(self.said(self.night("2026-10-03")), ["put its group back by hand", "taken off the plans"])
        self.assertEqual(self.group(), "PP LYL Bronze")                                # no more Gold's price; its own group is never guessed
        self.assertEqual(self.said(self.night("2026-10-04")), ["put its group back by hand"])      # said until a person has
        self.t.db["Customer"]["W1"]["customer_group"] = "Individual"
        self.assertEqual(self.night("2026-10-05")["moved"], [])
        self.assertEqual(self.group(), "Individual")

    def test_one_a_person_had_already_set_inactive_leaves_its_plans_group_too(self):
        self.night()
        self.member()["status"] = "Inactive"                                           # the manager's first try: the price stayed Gold's
        self.named("W1")
        self.assertEqual(self.said(self.night("2026-10-03")), ["group put back"])
        self.assertEqual(self.group(), "Individual")

    def test_a_plan_switched_off_is_still_a_plan(self):
        self.night()
        self.t.db["PP LYL Plan"]["Gold"]["active"] = 0                                 # its promotion is a record of its own, and still on
        self.named("W1")
        self.night("2026-10-03")
        self.assertEqual(self.group(), "Individual")

    def test_an_old_group_the_shop_no_longer_takes(self):
        self.night()
        self.named("W1")
        real = self.t.update

        def update(dt, name, fields):
            if fields.get("customer_group") == "Individual":
                raise loyalty.ShopError(417, "Could not find Customer Group: Individual")
            return real(dt, name, fields)
        self.t.update = update
        self.assertEqual(self.said(self.night("2026-10-03")), ["put its group back by hand", "taken off the plans"])
        self.assertEqual(self.group(), "PP LYL Bronze")

    def test_with_no_plan_to_join_the_first_plan_is_the_one_with_no_spend(self):
        self.night()
        del self.member()["group_before"]
        self.t.db["PP LYL Settings"]["Default"]["default_plan"] = ""                    # the retailer has stopped new members
        self.named("W1")
        self.night("2026-10-03")
        self.assertEqual(self.group(), "PP LYL Bronze")

    def test_its_cash_back_is_neither_credited_nor_taken(self):
        self.named("W1")
        self.night("2026-10-20")
        self.assertEqual([(r["status"], r["amount"]) for r in rows(self.t, customer="W1")], [("Pending", Decimal("54.00"))])
        self.assertEqual([r["status"] for r in rows(self.t, customer="C1")], ["Credited"])

    def test_off_the_list_again_it_earns_and_a_person_starts_its_moves(self):
        self.named("W1")
        self.night()
        self.named()
        self.night("2026-10-20")
        self.assertEqual(self.group(), "Individual")                                   # a name lost from the list moves nobody up
        self.assertEqual([r["status"] for r in rows(self.t, customer="W1")], ["Credited"])
        self.t.db["PP LYL Member"]["W1"]["status"] = "Active"
        self.night("2026-10-21")
        self.assertEqual(self.group(), "PP LYL Gold")

    def test_one_the_shop_refuses_stops_no_other_and_is_tried_again_the_next_night(self):
        for status, broken in ((417, "Customer"), (403, "Customer"), (500, "PP LYL Member")):
            with self.subTest(status=status, broken=broken):
                self.setUp()
                self.night()
                self.named("W1")
                real = self.t.update

                def update(dt, name, fields, real=real, status=status, broken=broken):
                    if (dt, name) == (broken, "W1"):
                        raise loyalty.ShopError(status, "refused")
                    return real(dt, name, fields)
                self.t.update = update
                sale(self.t, "R-C1", "C1", "-2700.00", is_return=1, return_against="S-C1")
                loyalty.on_sale(self.t, loyalty.Settings.load(self.t), "R-C1", "2026-10-03")
                self.assertIn(status, self.said(self.night("2026-10-03")))
                self.assertEqual(self.group("C1"), "PP LYL Bronze")                    # the member after it still moves
                self.assertEqual(self.group(), "PP LYL Gold" if broken == "Customer" else "Individual")      # the price first
                self.t.update = real
                self.night("2026-10-04")
                self.assertEqual((self.group(), self.member()["status"]), ("Individual", "Inactive"))

    def test_a_name_in_another_letter_case_or_spacing_is_the_same_customer(self):
        self.t.put("Customer", "Walk-in Customer Leeds", customer_group="Individual")
        self.named("  walk-in   customer LEEDS ")
        s = loyalty.Settings.load(self.t)
        self.assertEqual(loyalty.enrol(self.t, s, "Walk-in Customer Leeds", "2026-10-01"), "skipped")
        self.named()
        self.join("Walk-in Customer Leeds")
        self.named("  walk-in   customer LEEDS ")
        self.night()
        self.assertEqual(self.group("Walk-in Customer Leeds"), "Individual")
        self.assertIsNone(loyalty.member(self.t, loyalty.Settings.load(self.t), "Walk-in Customer Leeds", "2026-10-02"))

    def test_the_stores_that_named_it_first_cost_one_read(self):
        self.named(*[f"Walk-in {n}" for n in range(40)])
        self.t.calls.clear()
        reads = []
        real = self.t.list
        self.t.list = lambda dt, *a, **k: reads.append(dt) or real(dt, *a, **k)
        self.assertEqual(loyalty._walk_ins(self.t, loyalty.Settings.load(self.t)), (set(), []))
        self.assertEqual(reads.count("PP LYL Member"), 1)

    def test_a_group_the_customer_joined_with_is_kept_only_when_it_is_not_a_plans(self):
        self.t.put("Customer", "G1", customer_group="PP LYL Gold")                     # the retailer put it on a plan itself
        self.join("G1")
        self.assertNotIn("group_before", self.t.db["PP LYL Member"]["G1"])
        self.assertEqual(self.t.db["PP LYL Member"]["C1"]["group_before"], "Individual")


class MemberKey(unittest.TestCase):
    SECRET = "m" * 32

    def press(self, svc, body, secret=None, ts=None):
        raw = json.dumps(body).encode()
        ts = str(int(ts or time.time()))
        sig = base64.b64encode(hmac.new((secret or self.SECRET).encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
        return svc.press({"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig.decode()}, raw)

    def test_the_key_shows_plan_balance_and_next_tier_and_refuses_a_bad_signature(self):
        t = shop()
        s = loyalty.Settings.load(t)
        sale(t, "S1", "C1", "400.00")
        loyalty.on_sale(t, s, "S1", "2026-10-01")
        svc = app.Service({"PP_KEY_SECRET": self.SECRET}, shop=t)
        code, ans = self.press(svc, {"app": "pp_lyl", "key": "pp_lyl_member", "context": {"customer": "C1", "lines": []}})
        self.assertEqual(code, 200)
        self.assertEqual(ans["message"]["title"], "Bronze member")
        self.assertIn("USD 8.00 pending", ans["message"]["body"])
        self.assertIn("more reaches Silver (spend over the last 365 days).", ans["message"]["body"])
        t.db["PP LYL Settings"]["Default"]["tier_window_days"] = 90                # the shop's own window, in its words
        self.assertIn("(spend over the last 90 days).", self.press(svc, {"context": {"customer": "C1"}})[1]["message"]["body"])
        t.db["PP LYL Member"]["C1"]["status"] = "Inactive"                          # no move promised to an inactive member
        body = self.press(svc, {"context": {"customer": "C1"}})[1]["message"]["body"]
        self.assertIn("Plan moves are stopped", body)
        self.assertNotIn("reaches Silver", body)
        self.assertEqual(self.press(svc, {"context": {}}, secret="x" * 32)[0], 401)
        self.assertEqual(self.press(svc, {"context": {}}, ts=time.time() - 3600)[0], 401)


class CheckByWorkflow(unittest.TestCase):
    def setUp(self):
        self.t = shop()
        self.t.put("Purchase Order", "PO1", items=[{"name": "poi1", "qty": 10, "received_qty": 6}])
        self.t.put("Purchase Receipt", "PR1", docstatus=0, workflow_state=receipts.PENDING,
                   items=[{"idx": 1, "item_code": "A", "qty": 5, "purchase_order": "PO1", "purchase_order_item": "poi1"}])

    def test_verified_only_when_the_check_passes_and_only_once(self):
        self.assertEqual(receipts.on_receipt(self.t, "PR1")["result"], "not verified")       # 5 received, 4 awaited
        self.assertEqual(self.t.db["Purchase Receipt"]["PR1"]["workflow_state"], receipts.PENDING)
        self.assertEqual(len(self.t.db["Comment"]), 1)
        self.t.db["Purchase Receipt"]["PR1"]["items"][0]["qty"] = 4
        self.assertEqual(receipts.on_receipt(self.t, "PR1")["result"], "verified")
        self.assertEqual(receipts.on_receipt(self.t, "PR1")["result"], "not waiting for verification")
        self.assertEqual(self.t.calls.count(("method", "ivendnext_mpos.api.v1.apply_workflow")), 1)


class TestCall(unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py) at each signed point route: checked
    exactly as a real call to that route, then answered 200 {"test": "ok", "point": <key>} without the point's handler;
    a route the service does not have is 404."""
    BAD = b"not a call"          # a body the point's handler refuses: a real call with it is never answered 200

    def setUp(self):
        self.svc = app.Service({"PP_KEY_SECRET": "s22-test-call-secret"}, shop=object())
        # route -> (the point's key as the site knows it, its secret)
        self.routes = {"/lyl/member": ("pp_lyl_member", "s22-test-call-secret")}

    def call(self, path, raw, secret, test=True):
        import base64, hashlib, hmac, time
        ts = str(int(time.time()))
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        h = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}
        if test:
            h["X-iVendNext-Test"] = "1"
        return app.handle(self.svc, "POST", path, h, raw)

    def test_a_signed_test_call_is_answered_ok_without_the_handler(self):
        for path, (key, secret) in self.routes.items():
            with self.subTest(path):
                self.assertNotEqual(self.call(path, self.BAD, secret, test=False)[0], 200)   # the handler ran, and refused
                self.assertEqual(self.call(path, self.BAD, secret), (200, {"test": "ok", "point": key}))   # it did not run

    def test_a_mis_signed_test_call_gets_the_real_refusal(self):
        for path in self.routes:
            with self.subTest(path):
                real = self.call(path, self.BAD, "not-the-secret", test=False)
                self.assertEqual(real[0], 401)
                self.assertEqual(self.call(path, self.BAD, "not-the-secret"), real)

    def test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404(self):
        path, (_, secret) = next(iter(self.routes.items()))
        for wrong in ("/point/nothing", path + "/extra", path.rsplit("/", 1)[0] + "/nothing"):
            with self.subTest(wrong):
                self.assertEqual(self.call(wrong, self.BAD, secret)[0], 404)


if __name__ == "__main__":
    unittest.main()
