"""S100's pass: what it asks, how far it has read, and that it leaves the same records however often it runs."""

import datetime
import unittest
import unittest.mock

import standin
from standin import CASE, LAPTOP, PLAN, TV, Standin, app, exw


class PassTest(unittest.TestCase):
    def setUp(self):
        self.s = Standin().begin()

    def sell(self, n=1):
        return [self.s.sale((LAPTOP, 1, [f"A{self.s.seq}"]), (PLAN, 1, None, 0)) for _ in range(n)]

    def test_a_second_look_writes_nothing(self):
        self.sell(3)
        self.assertEqual(self.s.later()["kept"], 3)
        self.s.calls.clear()
        self.assertEqual(self.s.later(), {"kept": 0, "changed": 0, "expired": 0})
        self.assertEqual({m for m, _d in self.s.calls}, {"GET"})

    def test_a_place_that_is_lost_makes_nothing_twice(self):
        self.sell(3)
        self.s.later()
        at = self.s.marks.get()
        self.s.marks.put({"at": at["first"], "first": at["first"]})
        self.assertEqual(self.s.later()["kept"], 0)
        self.assertEqual(len(self.s.recs()), 3)

    def test_a_right_that_was_away_passes_no_plan_over(self):
        """What a site answers once the app's role has lost *Read* on Item: 200, each item by its name and a few words, and no error. Plans sold
        meanwhile get their records at the first pass after it is given back."""
        real, at = self.s.rows, self.s.marks.get()

        def rows(doctype, fields, *a, **k):
            got = real(doctype, fields, *a, **k)
            if doctype != app.ITEM:
                return got
            with unittest.mock.patch.object(app.Site, "_data", return_value=[{f: r[f] for f in ("name", "item_name") if f in r} for r in got]):
                return app.Site("https://x.example", "k:s").rows(doctype, fields, *a, **k)
        self.s.rows = rows
        self.sell(2)
        for _ in range(3):
            with self.assertRaises(app.SiteError) as e:
                self.s.later(hours=1)
            self.assertEqual((e.exception.code, str(e.exception)), (403, "GET Item -> no months: the app's role may not read it"))
        self.assertEqual((self.s.recs(), self.s.marks.get()), ([], at))
        self.s.rows = real
        self.assertEqual(self.s.later()["kept"], 2)

    def test_a_right_to_write_that_was_away_passes_no_plan_over(self):
        at = self.s.marks.get()
        self.sell(2)
        for _ in range(3):
            self.s.fail[("POST", exw.RECORD)] = app.SiteError("POST -> HTTP 403", 403, "PermissionError")
            with self.assertRaises(app.SiteError):
                self.s.later(hours=1)
        self.assertEqual((self.s.recs(), self.s.marks.get()), ([], at))
        self.assertEqual(self.s.later()["kept"], 2)

    def test_a_first_look_refused_keeps_its_place(self):
        """*Connect again* starts the seconds since the install anew: a plan sold before it, while the items could not be read, is still kept."""
        s = Standin()
        s.sale((CASE, 1))
        real = s.rows
        s.rows = lambda doctype, *a, **k: (_ for _ in ()).throw(app.SiteError("GET Item -> HTTP 403", 403)) if doctype == app.ITEM else real(doctype, *a, **k)
        with self.assertRaises(app.SiteError):
            s.work()
        s.now += datetime.timedelta(hours=2)
        s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0))
        s.now += datetime.timedelta(hours=2)
        s.sale((CASE, 1))
        s.rows = real
        self.assertEqual(s.work()["kept"], 1)

    def test_two_passes_at_one_moment(self):
        self.sell()
        real = self.s.insert

        def first(doctype, body):
            self.s.insert = real
            real(doctype, dict(body))
            return real(doctype, body)
        self.s.insert = first
        self.assertEqual(self.s.later(), {"kept": 0, "changed": 0, "expired": 0})
        self.assertEqual(len(self.s.recs()), 1)

    def test_a_site_that_breaks_off_is_read_again_from_there(self):
        self.sell(2)
        self.s.fail = {("POST", exw.RECORD): app.SiteError("POST -> TimeoutError")}
        before = self.s.marks.get()
        with self.assertRaises(app.SiteError):
            self.s.later()
        self.assertEqual(self.s.marks.get(), before)
        self.s.later()
        self.assertEqual(self.s.recs("status"), [("Covered",)] * 2)

    def test_one_record_the_site_refuses_holds_up_no_other(self):
        self.sell(2)
        self.s.fail = {("POST", exw.RECORD): app.SiteError("POST -> HTTP 417", 417, "LinkValidationError")}
        self.assertEqual(self.s.later(), {"kept": 1, "changed": 0, "expired": 0, "errors": 1})

    def test_more_than_a_page_and_a_page_of_one_moment(self):
        real, app.PAGE = app.PAGE, 5
        try:
            self.sell(23)
            self.assertEqual(self.s.later()["kept"], 23)
            for n in self.sell(12):
                self.s.t[app.SALE][n]["modified"] = "2027-02-10 12:07:00.000001"
            self.assertEqual(self.s.later()["kept"], 12)
        finally:
            app.PAGE = real

    def test_a_pass_with_no_time_left_goes_on_at_the_next(self):
        self.sell(2)
        self.s.until = app.NEEDS_S
        self.assertEqual(self.s.later(), {"kept": 0, "changed": 0, "expired": 0, "later": 1})
        self.s.until = None
        self.assertEqual(self.s.later()["kept"], 2)

    def test_a_sale_booked_out_of_order_is_read(self):
        self.sell()
        self.s.later()
        n = self.sell()[0]
        self.s.t[app.SALE][n]["modified"] = "2027-02-10 12:01:30.000000"         # stamped before one that was read already
        self.assertEqual(self.s.later()["kept"], 1)

    def test_the_first_look_goes_back_to_the_install(self):
        s = Standin()
        s.sale((LAPTOP, 1, ["OLD"]), (PLAN, 1, None, 0))
        s.now += datetime.timedelta(hours=2)
        s.sale((LAPTOP, 1, ["NEW"]), (PLAN, 1, None, 0))
        s.now += datetime.timedelta(minutes=5)
        s.sale((LAPTOP, 1, ["NEWER"]), (PLAN, 1, None, 0))
        app.Pass(s, s.marks, s.now.date(), 600).work()
        self.assertEqual(s.said(), [("Covered", "NEW"), ("Covered", "NEWER")])

    def test_one_long_list_beside_a_short_one(self):
        """More plans sold than a page holds, and one return an hour after them: the place never jumps past what was not read."""
        old, real, app.PAGE = self.sell(), app.PAGE, 5
        try:
            self.s.later()
            self.sell(18)
            self.s.now += datetime.timedelta(hours=1)
            self.s.back(old[0], 0, 1)
            self.assertEqual(self.s.later()["kept"], 18)
        finally:
            app.PAGE = real

    def test_a_site_that_has_never_sold(self):
        s = Standin()
        s.work()
        s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0))
        s.later()
        self.assertEqual(s.said(), [("Covered", "A1")])

    def test_a_retailer_with_no_plan_is_asked_little(self):
        s = Standin().begin()
        s.t[app.ITEM][PLAN][exw.MONTHS] = s.t[app.ITEM][standin.PLAN3][exw.MONTHS] = 0
        for _ in range(50):
            s.sale((CASE, 1))
        s.calls.clear()
        s.later()
        self.assertLess(len(s.calls), 8)

    def test_many_sales_are_read_together(self):
        self.sell(40)
        self.s.calls.clear()
        self.s.later()
        self.assertLess(len([c for c in self.s.calls if c[0] == "GET"]), 15)

    def test_plans_that_wait_for_the_days_cost_little(self):
        """A whole item file typed in words: every plan waits, and a pass reads the products again, never the sales."""
        self.s.t[app.ITEM][TV]["warranty_period"] = "12 months"
        for _ in range(200):
            self.s.sale((TV, 1), (standin.PLAN3, 1, None, 0))
        self.assertEqual(self.s.later(minutes=30)["kept"], 200)
        self.s.now += datetime.timedelta(minutes=30)
        self.sell()
        self.s.later()
        self.s.calls.clear()
        self.s.later()
        self.assertLess(len(self.s.calls), 20)

    def test_it_reads_no_price_no_payment_and_no_name(self):
        asked = {x.partition(" as ")[0].removeprefix("items.") for x in app.HEAD + app.LINES}
        self.assertEqual(asked, {"name", "docstatus", "is_return", "return_against", "transaction_mode", "posting_date", "creation", "customer", "set_warehouse", exw.KEY, exw.REF, exw.EXCHANGE,
                                 "idx", "item_code", "item_name", "qty", "serial_no", "warehouse", "pos_invoice_item", exw.LINK})

    def test_a_television_exchanged(self):
        n = self.s.sale((TV, 1), (PLAN, 1, None, 0))
        self.s.later()
        r = self.s.back(n, 0, key="x1")
        self.s.sale((TV, 1), key="x1")
        self.s.later()
        self.assertEqual(self.s.recs("status", "changed_by"), [("Covered", r)])


if __name__ == "__main__":
    unittest.main()
