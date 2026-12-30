"""S96's rules, with nothing of the web: the booked line, the limits, the receipt, the check's answers, readiness, the day.

    python3 -m unittest discover -s samples/s96_bill_payments/tests -p 'test_*.py'
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bills  # noqa: E402

ITEM, ACC = "POWER-BILL", "Held for Kingsbury - DXB"
CALL = {"item": ITEM, "currency": "AED", "digits": 2, "amount_minor": 25037}
BILLER = {"name": "Kingsbury Power", "item": ITEM, "account": ACC, "ready": 1, "stop_taking": 0, "methods": {"Cash Club"}}
SALE = {"docstatus": 1, "currency": "AED", "custom_tender_discount_amount": 0}
LINE = {"qty": 1, "amount": 250.37, "net_amount": 250.37, "income_account": ACC, "item_tax_rate": "{}"}
PAID = {"name": "a1b2c3d4e5", "item": ITEM, "state": bills.LOOKED, "currency": "AED", "digits": 2, "owed": 250.37, "least": 5, "most": 250.37, "biller": "Kingsbury Power", "last_four": "1234"}


class Case(unittest.TestCase):
    def setUp(self):
        bills.use_prefix("PP BIL")


class BookedTest(Case):
    def why(self, call=None, biller=BILLER, sale=None, line=None, taxes=(), paid=None):
        return bills.booked_as_agreed({**CALL, **(call or {})}, biller, {**SALE, **(sale or {})}, {**LINE, **(line or {})}, list(taxes), None if paid is False else {**PAID, **(paid or {})})

    def test_a_line_exactly_as_agreed(self):
        self.assertEqual(self.why(), "")
        self.assertEqual(self.why(call={"amount_minor": 500}, line={"amount": 5, "net_amount": 5}), "")          # the least itself

    def test_each_miss_has_its_own_words(self):
        for more, want in (({"sale": {"docstatus": 2}}, bills.SALE_CANCELLED), ({"biller": None}, bills.NO_BILLER), ({"line": {"income_account": "Sales - DXB"}}, bills.WRONG_ACCOUNT),
                           ({"line": {"qty": 2}}, bills.NOT_ONE), ({"line": {"net_amount": 225.33}}, bills.DISCOUNTED), ({"sale": {"custom_tender_discount_amount": 1}}, bills.DISCOUNTED),
                           ({"paid": False}, bills.NO_LOOKUP), ({"paid": {"item": "WATER-BILL"}}, bills.NO_LOOKUP), ({"paid": {"state": bills.POSTING}}, bills.USED_UP), ({"paid": {"state": bills.CANCELLED}}, bills.USED_UP),
                           ({"paid": {"currency": "USD"}}, bills.OTHER_MONEY), ({"paid": {"digits": 3}}, bills.OTHER_MONEY), ({"sale": {"currency": "USD"}}, bills.OTHER_MONEY),
                           ({"call": {"amount_minor": 25036}}, bills.OUTSIDE), ({"call": {"amount_minor": 25038}, "line": {"amount": 250.38, "net_amount": 250.38}}, bills.OUTSIDE),
                           ({"call": {"amount_minor": 499}, "line": {"amount": 4.99, "net_amount": 4.99}}, bills.OUTSIDE), ({"call": {"amount_minor": 0}, "line": {"amount": 0, "net_amount": 0}, "paid": {"least": 0}}, bills.OUTSIDE)):
            self.assertEqual(self.why(**more), want, more)

    def test_tax_is_the_lines_own_rate(self):
        vat = {"account_head": "VAT - DXB", "rate": 5}
        self.assertEqual(self.why(taxes=[vat]), bills.TAXED)
        self.assertEqual(self.why(taxes=[vat], line={"item_tax_rate": '{"VAT - DXB": 0}'}), "")
        self.assertEqual(self.why(taxes=[vat], line={"item_tax_rate": '{"VAT - DXB": "N/A"}'}), "")
        self.assertEqual(self.why(taxes=[vat, {"account_head": "Levy - DXB", "rate": 1}], line={"item_tax_rate": '{"VAT - DXB": 0}'}), bills.TAXED)      # one account the template does not name

    def test_money_is_counted_in_the_currencys_own_digits(self):
        self.assertEqual((bills.digits("KWD"), bills.digits("JPY"), bills.digits("ZAR")), (3, 0, 2))
        self.assertEqual((bills.minor(1.005, 3), bills.minor(250.37, 2), bills.major(25037, 2), bills.minor(8.115, 3)), (1005, 25037, 250.37, 8115))
        self.assertEqual((bills.money(1234567, "ZAR", 2), bills.money(1500, "JPY", 0), bills.money(8115, "KWD", 3)), ("12,345.67 ZAR", "1,500 JPY", "8.115 KWD"))

    def test_the_limits_in_words(self):
        self.assertEqual(bills.limits(400, PAID), "between 5.00 AED and 250.37 AED")
        self.assertEqual(bills.limits(400, {**PAID, "most": 0}), "at least 5.00 AED")
        self.assertEqual(bills.limits(30000, {**PAID, "least": 0}), "at most 250.37 AED")
        self.assertEqual(bills.limits(10 ** 9, {**PAID, "least": 0, "most": 0}), "")


class CallTest(Case):
    def test_the_customer_is_not_read(self):
        ctx = {"call": "issue", "idempotency_key": "INV-1:abc", "invoice": "INV-1", "store": "Mall", "pos_profile": "Till 1", "currency": "AED", "currency_exponent": 2, "customer": "Aisha",
               "line": {"item_code": ITEM, "face_minor": 25037, "amount_minor": 25037}}
        got = bills.read({"context": ctx})
        self.assertNotIn("Aisha", str(got))
        self.assertEqual((got["line"], got["amount_minor"], got["till"]), ("abc", 25037, "Till 1"))
        for bad in ({}, {"context": {**ctx, "call": "x"}}, {"context": {**ctx, "idempotency_key": ""}}, {"context": {**ctx, "line": {"item_code": ITEM}}}, {"context": {**ctx, "currency_exponent": "2"}}):
            with self.assertRaises(ValueError):
                bills.read(bad)

    def test_the_receipt(self):
        paid = {**PAID, "biller_reference": "KP-000001", "more_lines": "Token 4821 0937\nUnits 81.4\n<b>\nfourth"}
        self.assertEqual(bills.receipt(paid, False), {"verdict": "issued", "ref": "a1b2c3d4e5", "lines": ["Kingsbury Power", "Account ending 1234", "Reference KP-000001", "Token 4821 0937", "Units 81.4"]})
        self.assertEqual(bills.receipt(paid, True)["lines"][0], "TRIAL: nothing was paid to a biller")
        long = bills.receipt({**paid, "biller": "A <very> " + "long name " * 9}, True)
        self.assertTrue(len(long["lines"]) <= 6 and all(len(x) <= 48 and "<" not in x for x in long["lines"]) and long["lines"][1].startswith("A (very)"))

    def test_the_sale_detail(self):
        text = bills.detail(PAID)
        self.assertEqual(text, "a1b2c3d4e5 · Kingsbury Power ending 1234 · 250.37 AED owed")
        self.assertEqual(bills.reference([{"name": "Other", "value": "x"}, {"name": bills.DETAIL, "value": text}]), "a1b2c3d4e5")
        self.assertLessEqual(len(bills.detail({**PAID, "biller": "B" * 140, "owed": 10 ** 12})), 140)

    def test_every_sentence_fits_the_till(self):
        for s in (bills.KEPT_ASK, bills.KEPT_FOR_GOOD, bills.NOT_CLEAR, bills.TWO_BILLS, bills.LOOK_FIRST, bills.LOOK_AGAIN, bills.MONEY_CHANGED, bills.NO_DISCOUNT, bills.APART):
            self.assertTrue(len(s) <= 140 and bills.plain(s, 140) == s, s)
            self.assertNotIn("Cancel code", s)                              # release 27.1.0 gives the till's button another name
        for s in (bills.NO_LOOKUP, bills.NO_BILLER, bills.DISCOUNTED, bills.TAXED, bills.WRONG_ACCOUNT, bills.NOT_ONE, bills.OTHER_MONEY, bills.OUTSIDE, bills.USED_UP, bills.WAS_CANCELLED, bills.SALE_CANCELLED):
            self.assertFalse(s.endswith("."), s)


class CheckTest(Case):
    LINE = {"item_code": ITEM, "item_name": "Kingsbury Power bill", "qty_milli": 1000, "amount_minor": 25037, "discount_minor": 0, "promo_qty_milli": 0}
    GOODS = {"item_code": "MILK", "qty_milli": 1000, "amount_minor": 900}

    def judge(self, line=None, goods=True, biller=None, lookup=None, till=None, wrong=False, detail=True, **ctx):
        line = {**self.LINE, **(line or {})}
        c = {"currency": "AED", "currency_exponent": 2, "lines": [line, self.GOODS] if goods else [line], "totals": {"tax_minor": 43, "discount_minor": 0}, "offered_tenders": ["Cash", "Cash Club"],
             "sale_attributes": [{"name": bills.DETAIL, "value": bills.detail(PAID)}] if detail else [], **ctx}
        return bills.before_payment(c, {ITEM: {**BILLER, **(biller or {})}}, [line], None if lookup is False else {**PAID, **(lookup or {})}, till or {}, wrong)

    def test_a_sale_as_agreed_is_allowed_without_the_methods_not_taken(self):
        self.assertEqual(self.judge(), {"verdict": "allow", "exclude_tenders": ["Cash Club"], "reason": "Kingsbury Power's bills can't be paid this way."})
        self.assertEqual(self.judge(offered_tenders=["Cash"]), {"verdict": "allow"})

    def test_each_slip_is_stopped_in_words_that_say_what_to_do(self):
        for more, want in (({"detail": False}, "Look the bill's account up first"), ({"lookup": False}, "Another account was looked up"), ({"lookup": {"name": "other00000"}}, "Another account was looked up"),
                           ({"lookup": {"item": "WATER"}}, "Another account was looked up"), ({"currency": "USD"}, "The sale's currency changed"), ({"currency_exponent": 3}, "The sale's currency changed"),
                           ({"line": {"amount_minor": 0}}, "Type what the customer pays as the price of Kingsbury Power bill."), ({"line": {"discount_minor": 5}}, "A discount can't be taken"),
                           ({"line": {"promo_qty_milli": 1000}}, "A discount can't be taken"), ({"totals": {"discount_minor": 100}}, "A discount can't be taken"), ({"goods": False}, "This till adds tax to Kingsbury Power's bills"),
                           ({"line": {"amount_minor": 25038}}, "Kingsbury Power takes between 5.00 AED and 250.37 AED. Change the price of"), ({"biller": {"ready": 0}}, "can't be taken now"),
                           ({"biller": {"stop_taking": 1}}, "can't be taken now"), ({"biller": {"company": "Northgate"}, "company": "Southgate"}, "can't be taken at this store"), ({"till": {"income_account": "Sales - DXB"}}, "can't be taken on this till"), ({"wrong": True}, "again once its day is closed")):
            got = self.judge(**more)
            self.assertEqual(got["verdict"], "refuse", more)
            self.assertTrue(want in got["reason"] and len(got["reason"]) <= 140, got)
        self.assertEqual(self.judge(goods=False, totals={"tax_minor": 0})["verdict"], "allow")

    def test_long_names_still_fit(self):
        for more in ({"biller": {"ready": 0}}, {"line": {"item_name": "N" * 140, "amount_minor": 1}}, {"wrong": True, "line": {"item_name": "N" * 140}}, {"wrong": True}, {}):
            got = self.judge(**{**more, "biller": {"name": "B" * 140, **more.get("biller", {})}})
            self.assertLessEqual(len(got["reason"]), 140)
        self.assertTrue(self.judge(line={"item_name": "N" * 140, "amount_minor": 1}, biller={"name": "B" * 140})["reason"].endswith("."))      # what to do is never cut off


class ReadyTest(Case):
    ACCOUNT = {"root_type": "Liability", "account_type": "", "is_group": 0, "disabled": 0}
    ITEM_ = {"name": ITEM, "disabled": 0, "is_stock_item": 0, "custom_is_gift_card": 0, "custom_change_price": 1, "pp_bil_paid_for_customer": 1}

    def lacks(self, account=None, item=None, own=ACC, connection=None, reached=True):
        return bills.what_is_missing(BILLER, None if account is False else {**self.ACCOUNT, **(account or {})}, None if item is False else {**self.ITEM_, **(item or {})}, own,
                                     None if connection is False else connection or {"kind": bills.SIMULATOR}, reached)

    def test_ready(self):
        self.assertEqual(self.lacks(), [])
        self.assertEqual(self.lacks(connection={"kind": bills.SERVICE, "address": "https://x.example", "service_key": "k"}), [])
        self.assertEqual(self.lacks(reached=False), [])                                  # a simulator has no address to reach

    def test_each_thing_that_is_missing(self):
        for more, want in (({"account": False}, "Liabilities"), ({"account": {"root_type": "Income"}}, "Liabilities"), ({"account": {"account_type": "Payable"}}, "Liabilities"), ({"account": {"is_group": 1}}, "Liabilities"),
                           ({"item": False}, "not disabled"), ({"item": {"is_stock_item": 1}}, "Untick Maintain Stock"), ({"item": {"custom_change_price": 0}}, "Press Set up and check"), ({"own": "Sales - DXB"}, "Press Set up and check"),
                           ({"item": {"pp_bil_paid_for_customer": 0}}, "Press Set up and check"), ({"connection": False}, "Biller connection"), ({"connection": {"kind": bills.SERVICE, "address": "https://x.example"}}, "address and key"),
                           ({"own": "Sales - DXB", "item": {"pp_bil_paid_for_customer": 0}}, "Choose an item made for this biller"),
                           ({"connection": {"kind": bills.SERVICE, "address": "https://biller", "service_key": "k"}, "reached": False}, "correct the address")):
            got = self.lacks(**more)
            self.assertTrue(len(got) == 1 and want in got[0], (more, got))


class DayTest(Case):
    def test_a_day_is_what_to_pay_the_biller(self):
        r = lambda day, n, total=0: {"biller": "K", "currency": "AED", "day": day, "n": n, "total": total}      # noqa: E731
        got = bills.by_day([r("2026-12-24", 3, 750.1)], [r("2026-12-24", 1, 250.1), r("2026-12-25", 1, 99.99)], [r("2026-12-24", 2, 40)], [r("2026-12-23", 1)])
        self.assertEqual(got["K", "AED", "2026-12-24"], {"bills_paid": 3, "amount_paid": 750.1, "bills_back": 1, "amount_back": 250.1, "to_pay": 500.0, "waiting": 2, "to_look_at": 0})
        self.assertEqual((got["K", "AED", "2026-12-25"]["to_pay"], got["K", "AED", "2026-12-23"]["to_look_at"]), (-99.99, 1))


if __name__ == "__main__":
    unittest.main()
