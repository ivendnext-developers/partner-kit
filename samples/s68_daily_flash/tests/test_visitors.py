"""S68 0.4: *Store visitors*. A door counter's hours in, who bought beside them, by hand.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import datetime
import unittest

import test_service as T  # sets the paths
import app
import fakesite as S
import fls
import visits
from test_core import A, B, CO

POS = "POS Invoice"
D = datetime.date
TODAY, D8, D9 = D(2026, 12, 10), D(2026, 12, 8), D(2026, 12, 9)


def shop():
    s = S.Site({fls.VISITORS: "{store}-{day}", fls.PERIOD: "{period_name}-{company}", fls.STORE: "{warehouse}"})
    s.t = {POS: {}, fls.VISITORS: {}, fls.PERIOD: {}, fls.REPORT: {}, fls.TARGET: {}, "Sales Invoice": {},
           "System Settings": {"System Settings": {"time_zone": "Africa/Nairobi"}}, "Company": {c: {"name": c, "default_currency": "KES"} for c in (CO, "Other")}}
    for store, till in ((A, "A-1"), (A, "A-2"), (B, "B-1")):
        s.t.setdefault("POS Profile", {})[till] = {"name": till, "warehouse": store, "company": CO}
        s.t.setdefault("Warehouse", {})[store] = {"name": store, "company": CO, "is_group": 0}
    return s


class Visitors(unittest.TestCase):
    def setUp(self):
        self.s = shop()
        self.svc = app.Service(T.CONF, tenant=self.s, now=lambda: T.NOW, clock=T.Clock())

    def rung(self, day, time, mode="Sale", till="A-1", net=100.0, name=None, before=None, is_return=0, docstatus=1):
        return self.s.add(POS, name=name or f"S{len(self.s.t[POS])}", pos_profile=till, posting_date=str(day), posting_time=time, transaction_mode=mode,
                          base_net_total=net, custom_pos_recall_reference=before, is_return=is_return, docstatus=docstatus)["name"]

    def count(self, day, hours, store=A, who="counter@x"):
        return self.s.add(fls.VISITORS, who, store=store, day=str(day), hours=[{"hour": str(h), "visitors": v} for h, v in hours])["name"]

    def work(self):
        return self.svc.pass_visits(self.s, T.SITE, TODAY, app.Clock(None, 5.0, T.Clock()))

    def says(self, name, visitors, bought, share, week, note=""):
        d = self.s.t[fls.VISITORS][name]
        self.assertEqual((d["visitors"], d["bought"], d["share"], d["week_share"], d["note"]), (visitors, bought, share, week, note))

    def test_v1_who_bought_by_hour_a_return_left_out(self):
        n = self.count(D9, [(9, 41), (10, 63)])
        for t in ("9:05:00", "09:59:59", "10:00:00"):
            self.rung(D9, t, till="A-2")
        self.rung(D9, "10:30:00", "Sale Return", net=-50.0, is_return=1)
        self.rung(D9, "10:30:30", "Item Return", net=-50.0)                  # with no receipt: the till does not call it a return
        self.rung(D9, "10:31:00", net=0)                                     # a payment on account sold nothing
        self.rung(D9, "10:32:00", docstatus=2)
        self.rung(D9, "10:00:00", till="B-1")                                # another store's
        self.assertEqual(self.work(), {"written": 1, "left": 0})
        self.says(n, 104, 3, "2.9%", "2.9% (1 day)")
        self.assertEqual([(h["hour"], h["visitors"], h["bought"], h["share"]) for h in self.s.t[fls.VISITORS][n]["hours"]], [("9", 41, 2, "4.9%"), ("10", 63, 1, "1.6%")])
        self.assertEqual(self.s.t[fls.VISITORS][n]["counted_at"], "2026-12-10 07:00:00")

    def test_v2_an_order_counts_when_the_visitor_places_it_once(self):
        d8, d9 = self.count(D8, [(9, 10)]), self.count(D9, [(9, 10)])
        self.rung(D8, "09:01:00", "Quotation", name="Q")
        self.rung(D8, "09:10:00", "Order", name="O1", before="Q")            # made from a quotation: a buyer
        self.rung(D9, "09:10:00", "Order", name="O2", before="O1")           # changed the next day
        self.rung(D9, "09:20:00", "Order", name="O3", before="O2")
        self.rung(D9, "09:30:00", "Delivery")
        self.rung(D9, "09:40:00", "Order", net=-100.0, is_return=1)          # canceled
        self.work()
        self.says(d8, 10, 1, "10.0%", "10.0% (1 day)")
        self.says(d9, 10, 0, "0.0%", "5.0% (2 days)")

    def test_v3_visitors_and_no_sales_is_0_and_a_day_not_read_yet_is_empty(self):
        n = self.count(D9, [(9, 41)])
        self.assertNotIn("share", self.s.t[fls.VISITORS][n])
        self.work()
        self.says(n, 41, 0, "0.0%", "0.0% (1 day)")

    def test_v4_seven_days_are_the_sums_never_an_average_and_a_late_day_moves_the_ones_after_it(self):
        days = [D(2026, 12, i) for i in range(1, 10)]
        names = {d: self.count(d, [(9, 100 if d == D(2026, 12, 9) else 10)]) for d in days if d != D(2026, 12, 5)}
        for i in range(5):
            self.rung(D(2026, 12, 9), f"09:0{i}:00")
        self.rung(D(2026, 12, 4), "09:00:00")
        self.work()
        self.says(names[D9], 100, 5, "5.0%", "4.0% (6 days)")                 # 6 of 150, where the average of the shares is 2.5%
        self.rung(D(2026, 12, 5), "09:00:00")
        self.count(D(2026, 12, 5), [(9, 10)])
        self.work()
        self.says(names[D9], 100, 5, "5.0%", "4.4%")                         # 7 of 160
        self.says(names[D(2026, 12, 2)], 10, 0, "0.0%", "0.0% (2 days)")
        self.assertEqual(self.work()["written"], 0)

    def test_v5_an_hour_twice_is_not_added_up_and_says_what_to_do(self):
        n = self.count(D9, [(9, 41), (9, 41)])
        self.rung(D9, "09:05:00")
        self.work()
        self.says(n, 82, 0, "", "", "09:00 is there twice. Keep one row for each hour.")
        self.assertEqual(self.work()["written"], 0)
        self.s.put(fls.VISITORS, n, {"hours": [{"hour": "9", "visitors": 41}]})
        self.work()
        self.says(n, 41, 1, "2.4%", "2.4% (1 day)")

    def test_v6_a_second_record_of_a_day_is_refused(self):
        self.count(D9, [(9, 41)])
        with self.assertRaises(app.TenantError):
            self.count(D9, [(9, 41)])

    def test_v7_an_hour_with_no_count_is_left_out_sales_and_all_and_said_once_the_day_is_over(self):
        n, today = self.count(D9, [(9, 10)]), self.count(TODAY, [(6, 10)])
        self.rung(D9, "09:05:00")
        self.rung(D9, "21:05:00")
        self.rung(TODAY, "06:10:00")
        self.rung(TODAY, "07:00:00")
        self.work()
        self.says(n, 10, 1, "10.0%", "10.0% (1 day)", "1 sale was in hours with no count, so it is left out.")
        self.says(today, 10, 1, "10.0%", "10.0% (2 days)")
        self.rung(D9, "22:05:00")
        self.work()
        self.assertEqual(self.s.t[fls.VISITORS][n]["note"], "2 sales were in hours with no count, so they are left out.")

    def test_v8_a_store_no_till_sells_from_and_a_day_to_come_have_no_share(self):
        n, later = self.count(D9, [(9, 10)], store="Back room"), self.count(D(2026, 12, 25), [(9, 10)])
        self.work()
        self.says(n, 10, 0, "", "", visits.NO_TILL)
        self.says(later, 10, 0, "", "", visits.NOT_YET)

    def test_v9_more_sales_than_visitors_is_shown_as_it_is(self):
        n = self.count(D9, [(9, 2)])
        for i in range(3):
            self.rung(D9, f"09:0{i}:00")
        self.work()
        self.says(n, 2, 3, "150.0%", "150.0% (1 day)")

    def test_v10_an_old_week_loaded_is_read_once_and_the_last_four_days_again(self):
        old, new = self.count(D(2026, 11, 2), [(9, 10)]), self.count(D9, [(9, 10)])
        self.work()
        self.rung(D(2026, 11, 2), "09:00:00")
        self.rung(D9, "09:00:00")                                            # came late
        self.work()
        self.says(old, 10, 0, "0.0%", "0.0% (1 day)")
        self.says(new, 10, 1, "10.0%", "10.0% (1 day)")
        self.s.reads.clear()
        self.work()
        self.assertNotIn(["posting_date", "=", "2026-11-02"], [f for dt, fs in self.s.reads for f in fs if dt == POS])

    def test_v11_the_counter_sends_the_days_hours_again_the_same_and_the_figures_come_back(self):
        n = self.count(D(2026, 11, 2), [(9, 10)])
        self.rung(D(2026, 11, 2), "09:00:00")
        self.work()
        self.s.put(fls.VISITORS, n, {"hours": [{"hour": "9", "visitors": 10}]}, "counter@x")
        self.work()
        self.assertEqual([(h["bought"], h["share"]) for h in self.s.t[fls.VISITORS][n]["hours"]], [(1, "10.0%")])

    def test_v12_a_count_that_arrives_while_the_pass_works_is_never_written_over(self):
        n = self.count(D9, [(9, 10)])
        real = self.s.update

        def update(doctype, name, body, timeout=None):
            if name == n and len(self.s.t[doctype][n]["hours"]) == 1:
                self.s.put(doctype, n, {"hours": [{"hour": "9", "visitors": 10}, {"hour": "10", "visitors": 7}]}, "counter@x")
            return real(doctype, name, body, timeout)
        self.s.update = update
        self.assertEqual(self.work()["written"], 0)
        self.assertEqual([h["visitors"] for h in self.s.t[fls.VISITORS][n]["hours"]], [10, 7])
        self.work()
        self.says(n, 17, 0, "0.0%", "0.0% (1 day)")

    def test_v16_one_record_the_site_refuses_does_not_stop_the_others_nor_the_flash(self):
        a, b = self.count(D8, [(9, 10)]), self.count(D9, [(9, 10)])
        real = self.s.update

        def update(doctype, name, body, timeout=None):
            if name == a:
                raise app.TenantError("PUT -> HTTP 417", 417, "ValidationError")
            return real(doctype, name, body, timeout)
        self.s.update = update
        self.assertEqual(self.work()["written"], 1)
        self.assertNotIn("share", self.s.t[fls.VISITORS][a])
        self.says(b, 10, 0, "0.0%", "0.0% (2 days)")
        self.svc.pass_visits = lambda *a: {}["odd"]
        out = self.svc.pass_site(self.s, T.SITE)
        self.assertEqual((out["visits"], out["periods"]), ("failed: KeyError", {"made": 0, "written": 0}))

    def test_v13_a_store_on_another_clock_has_its_own_hours_and_its_own_day(self):
        self.s.t["Warehouse"][A]["custom_mpos_time_zone"] = "Africa/Lagos"      # two hours behind the site's Nairobi
        n = self.count(D8, [(9, 10), (23, 10)])
        self.rung(D8, "11:05:00")                                            # 09:05 there
        self.rung(D9, "01:05:00")                                            # 23:05 on the 8th there
        self.rung(D8, "01:05:00")                                            # the evening before
        self.work()
        self.says(n, 20, 2, "10.0%", "10.0% (1 day)")

    def test_v14_what_the_time_does_not_allow_waits_for_the_next_pass(self):
        for i in range(1, 6):
            self.count(D(2026, 11, i), [(9, 10)])
        clock = T.Clock()
        svc = app.Service(T.CONF, tenant=self.s, now=lambda: T.NOW, clock=clock)
        app.BATCH, was = 2, app.BATCH
        real = self.s.rows

        def rows(doctype, *a, **k):
            clock.t += 20 if doctype == POS else 0
            return real(doctype, *a, **k)
        self.s.rows = rows
        try:
            out = svc.pass_visits(self.s, T.SITE, TODAY, app.Clock(None, 5.0, clock))
        finally:
            app.BATCH = was
        self.assertEqual(out["left"], 0)
        done = [d["day"] for d in self.s.t[fls.VISITORS].values() if "share" in d]
        self.assertEqual(done, [f"2026-11-0{i}" for i in range(1, 6)])
        app.VISITS_S, was = 30.0, app.VISITS_S
        app.BATCH = 2
        try:
            for i in range(6, 12):
                self.count(D(2026, 11, i), [(9, 10)])
            self.assertEqual(svc.pass_visits(self.s, T.SITE, TODAY, app.Clock(None, 5.0, clock))["left"], 1)
        finally:
            app.VISITS_S, app.BATCH = was, 200
        self.assertIn("share", self.s.t[fls.VISITORS][f"{A}-2026-11-06"])        # the oldest first
        self.assertNotIn("share", self.s.t[fls.VISITORS][f"{A}-2026-11-11"])

    def test_v15_a_long_list_of_stores_is_read_in_lines_a_site_accepts(self):
        for i in range(300):
            self.s.t["Warehouse"][f"Store number {i:03d}"] = {"name": f"Store number {i:03d}", "company": CO, "is_group": 0}
            self.count(D9, [(9, 1)], store=f"Store number {i:03d}")
        self.work()
        for _dt, fs in self.s.reads:
            self.assertLess(sum(len(app.urllib.parse.quote_plus(app.json.dumps(f))) for f in fs), 2600)


if __name__ == "__main__":
    unittest.main()
