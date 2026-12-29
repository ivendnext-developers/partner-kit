"""S68 0.9.2: a day on which the whole company was shut, but sold a year before, has a flash too. The hourly pass runs morning by morning
against a small site that holds the invoices themselves (``fakesite.py``), and the week's and the month's growth is counted by hand.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import calendar
import contextlib
import datetime
import io
import re
import unittest

import test_service as T  # sets the paths
import app
import fls
from fakesite import Site

D, DAY = datetime.date, datetime.timedelta(days=1)
CO, STORE = "Bakery Group", "High Street - BG"
XMAS = D(2026, 12, 25)
YEAR = datetime.timedelta(days=fls.LAST_YEAR_DAYS)


class Chain(Site):
    """The small site, with the till's and Desk's invoices one by one: its sums and counts by any fields, as the record API's."""

    def __init__(self):
        super().__init__({fls.REPORT: "FLS-{flash_date}-{company}", fls.PERIOD: "{period_name}-{company}", fls.TARGET: "{store}-{target_date}"})
        self.refuse = []             # the values of an ``in`` whose read the site fails
        self.add("System Settings", name="System Settings", time_zone="UTC", first_day_of_the_week="Monday")
        self.company(CO, STORE)

    def company(self, name, store):
        self.add("Company", name=name, default_currency="USD")
        self.add("Warehouse", name=store, warehouse_name=store, company=name, is_group=0)
        self.add("POS Profile", name=f"Till {name}", warehouse=store, company=name)

    def sale(self, day, net=100.0, company=CO, doctype="POS Invoice", **more):
        n = len(self.t.get(doctype, {}))
        own = {"pos_profile": f"Till {company}", "transaction_mode": "Sale"} if doctype == "POS Invoice" else {"set_warehouse": more.pop("store", STORE), "is_consolidated": 0, "is_opening": "No"}
        self.add(doctype, name=f"{doctype}-{n}", company=company, posting_date=str(day), docstatus=1, base_net_total=net, **{**own, **more})

    def report(self, report, filters, timeout=None):
        return {"message": {"columns": [{"fieldname": f} for f in ("tender", "store", "pos", "net", "refund")], "result": []}}

    def rows(self, doctype, fields, filters, timeout=None, group_by="", order_by="", limit=0):
        if any(f[-2:] == ["in", v] for f in filters for v in self.refuse):
            raise app.TenantError(f"GET {doctype} -> HTTP 500", 500)
        if doctype not in ("POS Invoice", "Sales Invoice") or not group_by:
            return super().rows(doctype, fields, filters, timeout, group_by, order_by, limit)
        keys, groups = [k.strip() for k in group_by.split(",")], {}
        for r in super().rows(doctype, ["*"], filters, timeout):
            groups.setdefault(tuple(r.get(k) for k in keys), []).append(r)

        def value(f, rs):
            m = re.fullmatch(r"(sum|count)\((\w+)\)", f)
            return rs[0].get(f) if not m else len(rs) if m[1] == "count" else sum(r.get(m[2]) or 0 for r in rs)
        return [{f.split(" as ")[-1]: value(f.split(" as ")[0], rs) for f in fields} for rs in groups.values()]


class ShutDays(unittest.TestCase):
    def setUp(self):
        self.s = Chain()

    def pass_on(self, today):
        """The pass at noon on ``today``: what it answered."""
        svc = app.Service(T.CONF, tenant=self.s, now=lambda: calendar.timegm(today.timetuple()) + 43200, clock=T.Clock())
        with contextlib.redirect_stdout(io.StringIO()) as said:
            out = svc.pass_site(self.s, T.SITE)
        self.said = said.getvalue()
        return out

    def trade(self, first, last, shut=(), company=CO, last_year=True, shut_last_year=(D(2025, 12, 25), D(2026, 1, 1)), target=0):
        """100.00 a day, this year and a year before, but for the shut days."""
        day = first
        while day <= last:
            if day not in shut:
                self.s.sale(day, company=company)
            if last_year and day - YEAR not in shut_last_year:
                self.s.sale(day - YEAR, company=company)
            if target:
                self.s.add(fls.TARGET, store=STORE, target_date=str(day), amount=0 if day in shut else target, last_year=0)
            day += DAY

    def held(self, company=CO):
        return {f["flash_date"]: f for f in self.s.t.get(fls.REPORT, {}).values() if f["company"] == company}

    def test_a_chain_shut_on_25_december_reads_its_week_and_its_month_right(self):
        """Shut on 25 December in both years and on 1 January 2026. By hand the week of 21 December sold 600 against 600, and December
        3,000 against 2,900. Without the 25th's flash they read +20.0% and +7.1%."""
        self.trade(D(2026, 12, 1), D(2026, 12, 31), shut={XMAS}, target=90)
        for i in range(31):
            self.pass_on(D(2026, 12, 2) + i * DAY)
        self.assertEqual(len(self.held()), 31)
        f = self.held()["2026-12-25"]
        self.assertEqual((f["sales"], f["last_year"], f["vs_last_year"], f["stores"], f["workflow_state"] if "workflow_state" in f else None), (0, 100.0, -100.0, 0, None))
        self.assertEqual([(x["store"], x["sales"], x["last_year"], x["like_for_like"]) for x in f["store_lines"]], [(STORE, 0, 100.0, 0)])
        self.assertEqual(f["summary"], "Nothing was sold this day: -100% on last year. Every till was closed.")
        p = self.s.t[fls.PERIOD]
        week, month = p[f"Week of 21 Dec 2026-{CO}"], p[f"December 2026-{CO}"]
        self.assertEqual([(x["sales"], x["last_year"], x["vs_last_year"], x["days_held"]) for x in (week, month)], [(600, 600, "+0.0%", 7), (3000, 2900, "+3.4%", 31)])
        self.assertEqual((month["against"], month["vs_same"]), (300, "+0.0%"))       # 30 days of 100 against 90; the shut day has no target
        self.assertNotIn("no daily flash", month["summary"])

    def test_the_first_pass_after_the_update_makes_the_shut_days_of_the_last_35(self):
        shut = {XMAS, D(2026, 11, 26), D(2026, 11, 20)}
        self.trade(D(2026, 11, 10), D(2026, 12, 28), shut=shut)
        for i in range(48):
            d = D(2026, 11, 10) + i * DAY
            if d not in shut:                        # as the version before left them
                self.s.add(fls.REPORT, flash_date=str(d), company=CO, sales=100.0, workflow_state=fls.DRAFT, worked_out_at="2026-12-01 01:00:00")
        out = self.pass_on(D(2026, 12, 29))
        self.assertEqual((out["made"], out["failed"]), (3, 0))              # yesterday's, 25 December's and 26 November's
        self.assertEqual({d for d in ("2026-12-25", "2026-11-26", "2026-11-20") if d in self.held()}, {"2026-12-25", "2026-11-26"})
        self.assertEqual(self.pass_on(D(2026, 12, 29))["made"], 0)

    def test_a_day_shut_this_year_and_last_has_none(self):
        self.trade(D(2026, 12, 14), D(2026, 12, 30), shut={D(2026, 12, 24)})           # last year's same weekday is 25 December
        for i in range(12):
            self.pass_on(D(2026, 12, 15) + i * DAY)
        self.assertNotIn("2026-12-24", self.held())
        self.assertIn("2026-12-25", self.held())

    def test_a_company_that_no_longer_trades_gets_none_and_a_sister_open_that_day_is_as_it_was(self):
        for co, store in (("Closed Co", "Old Mill"), ("Sister Co", "Quay")):
            self.s.company(co, store)
        self.trade(D(2026, 12, 14), D(2026, 12, 26), shut={XMAS})
        self.trade(D(2026, 12, 14), D(2026, 12, 26), company="Sister Co")
        self.trade(D(2026, 12, 14), D(2026, 12, 26), shut={D(2026, 12, 14) + i * DAY for i in range(13)}, company="Closed Co")
        self.s.add(fls.REPORT, flash_date="2026-12-14", company="Closed Co", sales=0, workflow_state=fls.APPROVED, worked_out_at="x")       # made by hand
        for i in range(13):
            self.pass_on(D(2026, 12, 15) + i * DAY)
        self.assertEqual([len(self.held(c)) for c in (CO, "Sister Co", "Closed Co")], [13, 13, 1])

    def test_a_chain_in_its_first_year_counts_the_last_year_it_imported(self):
        self.s.add("Warehouse", name="Elsewhere", company="Other", is_group=0)
        self.trade(D(2026, 12, 14), D(2026, 12, 26), shut={XMAS, D(2026, 12, 22), D(2026, 12, 23)}, last_year=False)
        for day, store, ly in ((XMAS, STORE, 80.0), (D(2026, 12, 22), STORE, 0), (D(2026, 12, 23), "Elsewhere", 80.0)):
            self.s.add(fls.TARGET, store=store, target_date=str(day), amount=0, last_year=ly)
        for i in range(13):
            self.pass_on(D(2026, 12, 15) + i * DAY)
        self.assertEqual(self.held()["2026-12-25"]["last_year"], 80.0)
        self.assertEqual(len(self.held()), 11)          # none for the 22nd, which imported nothing, nor for the 23rd, another company's store

    def test_no_flash_is_made_for_the_days_before_the_app_came_nor_for_a_day_that_sold(self):
        self.trade(D(2026, 12, 14), D(2026, 12, 28), shut={D(2026, 12, 18), D(2026, 12, 22)})
        self.s.sale(D(2026, 12, 22), doctype="Sales Invoice")            # that day Desk alone sold
        self.pass_on(D(2026, 12, 21))                   # the first pass after the install: the 20th alone
        self.assertEqual(set(self.held()), {"2026-12-20"})
        self.pass_on(D(2026, 12, 24))                   # the service was away for two days that sold: finance makes those, as before
        self.assertEqual(set(self.held()), {"2026-12-20", "2026-12-23"})

    def test_what_is_no_sale_never_counts_as_last_years(self):
        self.trade(D(2026, 12, 14), D(2026, 12, 26), shut={XMAS}, last_year=False)
        ly = XMAS - YEAR
        self.s.sale(ly, transaction_mode="Order")
        self.s.sale(ly, net=0)
        self.s.sale(ly, doctype="Sales Invoice", is_consolidated=1)
        self.s.sale(ly, doctype="Sales Invoice", is_opening="Yes")
        for i in range(13):
            self.pass_on(D(2026, 12, 15) + i * DAY)
        self.assertNotIn("2026-12-25", self.held())
        self.s.sale(ly, doctype="Sales Invoice")        # one that Desk made is
        self.assertEqual(self.pass_on(D(2026, 12, 27))["made"], 1)

    def test_a_shut_days_flash_never_worked_out_is_worked_out_by_a_later_pass_and_an_approved_one_is_left(self):
        self.trade(D(2026, 12, 14), D(2027, 1, 5), shut={XMAS})
        for i in range(12):
            self.pass_on(D(2026, 12, 15) + i * DAY)
        f = self.held()["2026-12-25"]
        for k in ("sales", "last_year", "worked_out_at", "store_lines", "summary"):
            f.pop(k)
        f["workflow_state"] = fls.DRAFT                 # as an insert whose reads then failed leaves it, a week ago
        self.pass_on(D(2027, 1, 5))
        self.assertEqual(self.held()["2026-12-25"]["last_year"], 100.0)
        f.pop("worked_out_at")
        f.update(workflow_state=fls.APPROVED, last_year=7.0)
        self.pass_on(D(2027, 1, 5))
        self.assertEqual(self.held()["2026-12-25"]["last_year"], 7.0)

    def test_a_read_of_the_shut_days_that_fails_never_costs_yesterday_its_flash(self):
        self.trade(D(2026, 12, 23), D(2026, 12, 26), shut={XMAS})
        self.pass_on(D(2026, 12, 24))
        self.pass_on(D(2026, 12, 25))
        self.s.refuse = [["2026-12-25"]]
        out = self.pass_on(D(2026, 12, 27))
        self.assertEqual((out["made"], out["worked"], out["failed"]), (1, 1, 1))
        self.assertIn("shut days", self.said)
        self.s.refuse = []
        self.assertEqual(self.pass_on(D(2026, 12, 27))["made"], 1)

    def test_a_chain_with_no_gap_costs_no_read_more(self):
        self.trade(D(2026, 12, 20), D(2026, 12, 24))
        for i in range(5):
            self.pass_on(D(2026, 12, 21) + i * DAY)
        self.s.reads.clear()
        self.pass_on(D(2026, 12, 25))
        self.assertFalse([f for _, fs in self.s.reads for f in fs if f[-2] == "in"])


if __name__ == "__main__":
    unittest.main()
