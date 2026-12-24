"""S93's core: which months a comparison may use, whose stores it takes, how reads are cut, and what the sentence says.

    python3 -m unittest discover -s samples/s93_sales_vs_last_year/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import svl  # noqa: E402

D = datetime.date


def months(*pairs):
    return [D(y, m, 1) for y, m in pairs]


class MonthsTest(unittest.TestCase):
    def ask(self, today=D(2027, 5, 10), **kw):
        return svl.asked({"name": "SVL-1", "store": "S01 - A", **kw}, today)

    def test_a_month_is_over_from_the_2nd_of_the_next_one(self):
        self.assertEqual([svl.last_over(D(2027, 5, 1)), svl.last_over(D(2027, 5, 2)), svl.last_over(D(2027, 1, 2))], months((2027, 3), (2027, 4), (2026, 12)))

    def test_blank_months_mean_the_last_finished_one(self):
        self.assertEqual(self.ask().months, months((2027, 4)))
        self.assertEqual(self.ask(today=D(2027, 5, 1)).months, months((2027, 3)))

    def test_any_day_counts_for_its_whole_month_and_one_blank_is_filled(self):
        self.assertEqual(self.ask(first_month="2027-02-17", last_month="2027-03-02").months, months((2027, 2), (2027, 3)))
        self.assertEqual(self.ask(first_month="2027-02-17").months, months((2027, 2), (2027, 3), (2027, 4)))
        self.assertEqual(self.ask(last_month="2027-02-17").months, months((2027, 2)))

    def test_what_cannot_be_asked_is_said_in_words(self):
        self.assertEqual(self.ask(first_month="2027-05-10"), "May 2027 is not over yet. Compare it from 2 June.")
        self.assertEqual(self.ask(first_month="2027-12-10"), "December 2027 is not over yet. Compare it from 2 January.")
        self.assertEqual(self.ask(first_month="2027-03-10", last_month="2027-02-10"), "First month is after Last month. Put them in order, then press Compare.")
        self.assertEqual(self.ask(first_month="2026-03-10", last_month="2027-03-10"), "That is 13 months. Choose at most 12, then press Compare.")
        self.assertEqual(len(self.ask(first_month="2026-04-10", last_month="2027-03-10").months), 12)
        self.assertEqual(self.ask(store=" "), "Choose the store, or a group of stores, then press Compare.")

    def test_a_run_of_months_reads_as_a_person_says_it(self):
        self.assertEqual(svl.period(months((2027, 3))), "March 2027")
        self.assertEqual(svl.period(months((2027, 6), (2027, 4), (2027, 5))), "April to June 2027")
        self.assertEqual(svl.period(months((2026, 12), (2027, 1), (2027, 4))), "December 2026 to January 2027 and April 2027")


class HeldTest(unittest.TestCase):
    def totals(self, own=(), old=()):
        t = svl.Totals()
        for y, m in own:
            t.add_own("till", f"{y}-{m:02}-10", "S", 100, 4)
        for y, m in old:
            t.add_old(f"{y}-{m:02}", "S", 90)
        return t

    def ask(self, first, last, today=D(2027, 7, 10)):
        return svl.asked({"name": "x", "store": "S", "first_month": first, "last_month": last}, today)

    def test_months_with_no_year_before_or_not_over_are_left_out_and_named(self):
        ask = self.ask("2026-08-01", "2027-07-31")
        got = svl.months_of(ask, self.totals(own=[(2027, 4), (2027, 5), (2027, 6)] + [(2026, m) for m in range(8, 13)], old=[(2026, 5), (2026, 6)]))
        self.assertEqual(got[0], months((2027, 5), (2027, 6)))
        self.assertEqual([(w, svl.period(m)) for w, m in got[1]], [("not over yet", "July 2027"), ("nothing is held for the year before", "August 2026 to April 2027")])

    def test_a_month_with_no_sales_now_is_left_out_too(self):
        got = svl.months_of(self.ask("2027-01-01", "2027-05-01"), self.totals(own=[(2027, 4), (2027, 5)], old=[(2026, m) for m in range(1, 6)]))
        self.assertEqual((got[0], [(w, svl.period(m)) for w, m in got[1]]), (months((2027, 4), (2027, 5)), [("no sales are held", "January to March 2027")]))

    def test_none_that_counts_says_what_to_do(self):
        self.assertEqual(svl.months_of(self.ask("2027-03-01", "2027-03-31"), self.totals(own=[(2027, 3)])),
                         "Nothing is held for March 2026 at the stores asked for. Load it from your old system, or choose a month with a year of sales behind it.")
        self.assertEqual(svl.months_of(self.ask("2027-03-01", "2027-03-31"), self.totals(old=[(2026, 3)])),
                         "No sales are held for March 2027 here. Choose another month or store.")


class PlaceTest(unittest.TestCase):
    W = [{"name": "All - A", "warehouse_name": "All", "parent_warehouse": "", "is_group": 1, "company": "Ace"},
         {"name": "North - A", "warehouse_name": "North", "parent_warehouse": "All - A", "is_group": 1, "company": "Ace"},
         {"name": "S1 - A", "warehouse_name": "S1", "parent_warehouse": "North - A", "is_group": 0, "company": "Ace"},
         {"name": "S2 - A", "warehouse_name": "S2", "parent_warehouse": "All - A", "is_group": 0, "company": "Ace"},
         {"name": "All - B", "warehouse_name": "All", "parent_warehouse": None, "is_group": 1, "company": "Bee"}]
    P = [{"name": "T1", "warehouse": "S1 - A", "company": "Ace"}, {"name": "T2", "warehouse": "S2 - A", "company": "Ace"}, {"name": "TB", "warehouse": "", "company": "Bee"}]

    def at(self, store):
        return svl.place(svl.Ask("x", store, "", "Item", [], D(2027, 1, 1)), self.W, self.P)

    def test_a_store_a_group_and_the_whole_company(self):
        one, group, whole = self.at("S1 - A"), self.at("North - A"), self.at("All - A")
        self.assertEqual((one.stores, one.tills, one.whole, one.label), ({"S1 - A"}, {"T1": "S1 - A"}, False, "S1"))
        self.assertEqual((group.stores, set(group.tills), group.whole, group.label), ({"North - A", "S1 - A"}, {"T1"}, False, "North and the stores under it"))
        self.assertEqual((whole.stores, set(whole.tills), whole.whole, whole.label, whole.only_company), ({"All - A", "North - A", "S1 - A", "S2 - A"}, {"T1", "T2"}, True, "all stores", False))

    def test_an_invoice_that_names_no_store_is_the_whole_companys_alone(self):
        row = {"store": None, "against_store": None}
        self.assertEqual((self.at("All - A").store_of(row), self.at("North - A").store_of(row)), (svl.NO_STORE, None))
        self.assertEqual(self.at("North - A").store_of({"store": "", "against_store": "S1 - A"}), "S1 - A")     # a credit note takes its invoice's
        self.assertIsNone(self.at("S1 - A").store_of({"store": "S2 - A", "against_store": "S1 - A"}))

    def test_a_store_that_is_gone(self):
        self.assertIn("was not found", self.at("S9 - A"))


class SpansTest(unittest.TestCase):
    def test_no_read_takes_more_sales_than_it_may_and_no_day_is_lost_or_read_twice(self):
        days = {D(2027, 1, 1) + datetime.timedelta(days=i): 40 for i in range(59)}
        got = svl.spans(days, months((2027, 1), (2027, 2)), 1000, False)
        self.assertEqual([(b - a).days + 1 for a, b in got], [25, 25, 9])
        self.assertEqual(got[1][0], D(2027, 1, 26))
        self.assertEqual(svl.spans(days, months((2027, 1), (2027, 2)), 10 ** 6, False), [(D(2027, 1, 1), D(2027, 2, 28))])
        self.assertEqual(svl.spans(days, months((2027, 1), (2027, 2)), 10 ** 6, True), [(D(2027, 1, 1), D(2027, 1, 31)), (D(2027, 2, 1), D(2027, 2, 28))])

    def test_a_left_out_month_is_never_inside_a_run_and_a_huge_day_stands_alone(self):
        days = {D(2027, 1, 31): 5, D(2027, 2, 10): 5, D(2027, 3, 1): 5000, D(2027, 3, 2): 5}
        self.assertEqual(svl.spans({D(2027, 1, 31): 5, D(2027, 3, 1): 5}, months((2027, 1), (2027, 3)), 1000, False), [(D(2027, 1, 1), D(2027, 1, 31)), (D(2027, 3, 1), D(2027, 3, 31))])
        self.assertEqual(svl.spans(days, months((2027, 1), (2027, 3)), 1000, False), [(D(2027, 1, 1), D(2027, 1, 31)), (D(2027, 3, 1), D(2027, 3, 1)), (D(2027, 3, 2), D(2027, 3, 31))])
        self.assertEqual(svl.spans(days, months((2027, 4)), 1000, False), [])


class PressTest(unittest.TestCase):
    def test_the_signature_and_the_record(self):
        import base64
        import hashlib
        import hmac
        sig = base64.b64encode(hmac.new(b"k", b"1000.{}", hashlib.sha256).digest()).decode()
        self.assertEqual(svl.verify("1000", sig, b"{}", "k", now=1200), "")
        for a in (("1000", sig, b"{}", "other", 1200), ("1000", sig, b"{ }", "k", 1200), ("1000", sig, b"{}", "k", 1400), (None, sig, b"{}", "k", 1200)):
            self.assertTrue(svl.verify(*a[:4], now=a[4]), a)
        body = {"point": "desk_action/1", "context": {"v": 1, "records": [{"doctype": svl.COMPARISON, "name": "SVL-1"}]}}
        self.assertEqual(svl.pressed(body), "SVL-1")
        for bad in ({**body, "point": "x"}, {"point": "desk_action/1", "context": {"v": 1, "records": []}}, {"point": "desk_action/1", "context": {"v": 1, "records": [{"doctype": "Item", "name": "a"}]}}):
            self.assertRaises(ValueError, svl.pressed, bad)

    def test_three_decimals_where_the_currency_has_them(self):
        self.assertEqual((svl.money(1234.5, "USD"), svl.money(1234.5, "KWD")), ("1,234.50", "1,234.500"))


if __name__ == "__main__":
    unittest.main()
