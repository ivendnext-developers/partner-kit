"""S78's rules, with no site: the days an item lasts, the newest sale of a customer's item, the due date, the moves a
sale, a return and the date make, and who gets a reminder on which channel.

    python3 -m unittest discover -s samples/s78_repeat_reminders/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from standin import rpt  # noqa: E402

D = datetime.date.fromisoformat


class DaysTest(unittest.TestCase):
    def setUp(self):
        rpt.use_prefix("PP RPT")

    def test_marked_items_and_the_variants_of_a_marked_template(self):
        f = rpt.field()
        items = [{"name": "PILLS", f: 30}, {"name": "LENS", f: 90, "has_variants": 1}, {"name": "SOAP", f: 0}]
        variants = [{"name": "LENS-1", "variant_of": "LENS", f: 0}, {"name": "LENS-2", "variant_of": "LENS", f: 60},
                    {"name": "OTHER-1", "variant_of": "OTHER", f: None}]
        self.assertEqual(rpt.days_of(items, variants), {"PILLS": 30, "LENS": 90, "LENS-1": 90, "LENS-2": 60})

    def test_a_sales_moment_from_the_sites_time(self):
        self.assertEqual(rpt.at_of("2026-12-01", "9:05:22.123456"), "2026-12-01 09:05:22")
        self.assertEqual(rpt.at_of("2026-12-01", None), "2026-12-01 00:00:00")

    def test_due_on_is_the_date_plus_units_times_days(self):
        self.assertEqual(rpt.due_on("2026-12-01 10:00:00", 3, 30), "2027-03-01")
        self.assertEqual(rpt.due_on("2026-12-01 10:00:00", 0.5, 30), "2026-12-16")
        self.assertEqual(rpt.due_on("2026-12-01 10:00:00", 5, 0.5), "2026-12-04")       # 2.5 days: a half day counts
        self.assertEqual(rpt.due_on("2026-12-01 10:00:00", 1, 1.5), "2026-12-03")
        self.assertEqual(rpt.due_on("2026-12-01 10:00:00", 3, 0.1), "2026-12-01")       # 0.3 of a day: the same day

    def test_a_step_is_two_writes_and_any_other_change_clears_a_mark_left(self):
        self.assertEqual(rpt.writes({"workflow_state": rpt.CLOSED, "closed_why": rpt.LAPSED}),
                         [{rpt.MARK: "Close"}, {"workflow_state": rpt.CLOSED, "closed_why": rpt.LAPSED, rpt.MARK: None}])
        self.assertEqual(rpt.writes({"workflow_state": rpt.DUE_STATE}, "Due soon")[0], {rpt.MARK: "Due soon"})
        self.assertEqual(rpt.writes({"reminder": "R1"}), [{"reminder": "R1"}])
        self.assertEqual(rpt.writes({"reminder": "R1"}, "Due soon"), [{"reminder": "R1", rpt.MARK: None}])


class SalesTest(unittest.TestCase):
    def setUp(self):
        rpt.use_prefix("PP RPT")
        self.days = {"PILLS": 30}

    def line(self, sale, cust, day, qty, time="10:00:00", item="PILLS", store="A"):
        return {"name": sale, "customer": cust, "posting_date": day, "posting_time": time, "item_code": item,
                "stock_qty": qty, "warehouse": store, "set_warehouse": "SET"}

    def test_the_newest_sale_wins_and_its_lines_of_one_item_add_up(self):
        rows = [self.line("S1", "C1", "2026-12-01", 1), self.line("S2", "C1", "2026-12-02", 1),
                self.line("S2", "C1", "2026-12-02", 2), self.line("S3", "C1", "2026-12-02", 9, time="08:00:00"),
                self.line("S4", "W", "2026-12-03", 1), self.line("S5", "C1", "2026-12-03", 1, item="SOAP")]
        got = rpt.newest_sales(rows, {"W"}, self.days)
        self.assertEqual(got, {("C1", "PILLS"): {"sale": "S2", "at": "2026-12-02 10:00:00", "store": "A", "units": 3.0}})

    def test_a_new_record_from_waiting_and_a_moved_one_back_to_waiting(self):
        newest = {("C1", "PILLS"): {"sale": "S2", "at": "2026-12-02 10:00:00", "store": "A", "units": 1.0},
                  ("C2", "PILLS"): {"sale": "S3", "at": "2026-12-02 10:00:00", "store": "A", "units": 1.0}}
        recs = {("C1", "PILLS"): {"name": "R1", "last_sale": "S1", "bought_at": "2026-11-01 10:00:00",
                                  "workflow_state": rpt.DONE}}
        ins, upd = rpt.plan_sales(newest, recs, self.days, D("2026-12-03"))
        self.assertEqual([(i["customer"], i["workflow_state"], i["due_on"]) for i in ins],
                         [("C2", rpt.WAITING, "2027-01-01")])
        self.assertEqual(upd, [("R1", {"last_sale": "S2", "bought_at": "2026-12-02 10:00:00", "store": "A", "units": 1.0,
                                       "returned": 0, "days_per_unit": 30, "due_on": "2027-01-01", "reminder": "",
                                       "closed_why": "", "workflow_state": rpt.WAITING})])

    def test_the_same_or_an_older_sale_moves_nothing_and_a_lapsed_one_makes_nothing(self):
        recs = {("C1", "PILLS"): {"name": "R1", "last_sale": "S2", "bought_at": "2026-12-02 10:00:00",
                                  "workflow_state": rpt.WAITING}}
        same = {("C1", "PILLS"): {"sale": "S2", "at": "2026-12-02 10:00:00", "store": "A", "units": 1.0}}
        older = {("C1", "PILLS"): {"sale": "S1", "at": "2026-12-01 10:00:00", "store": "A", "units": 1.0}}
        lapsed = {("C9", "PILLS"): {"sale": "S0", "at": "2026-09-01 10:00:00", "store": "A", "units": 1.0}}
        for n in (same, older, lapsed):
            self.assertEqual(rpt.plan_sales(n, recs, self.days, D("2026-12-03")), ([], []))

    def test_two_records_of_one_customer_and_item_the_newest_kept(self):
        rows = [{"name": "R1", "customer": "C1", "item": "PILLS", "bought_at": "2026-11-01 10:00:00"},
                {"name": "R2", "customer": "C1", "item": "PILLS", "bought_at": "2026-12-01 10:00:00"}]
        self.assertEqual(rpt.records_by_key(rows)[("C1", "PILLS")]["name"], "R2")


class ReturnTest(unittest.TestCase):
    def setUp(self):
        rpt.use_prefix("PP RPT")
        self.rec = {"name": "R1", "item": "PILLS", "last_sale": "S1", "bought_at": "2026-12-01 10:00:00", "units": 3,
                    "returned": 0, "days_per_unit": 30, "workflow_state": rpt.DUE_STATE}

    def test_part_returned_moves_the_date_in_all_returned_closes(self):
        part = [{"return_against": "S1", "item_code": "PILLS", "stock_qty": -1},
                {"return_against": "S1", "item_code": "SOAP", "stock_qty": -5},
                {"return_against": "S9", "item_code": "PILLS", "stock_qty": -5}]
        self.assertEqual(rpt.plan_returns([self.rec], part), [("R1", {"returned": 1.0, "due_on": "2027-01-30"})])
        whole = part + [{"return_against": "S1", "item_code": "PILLS", "stock_qty": -2}]
        self.assertEqual(rpt.plan_returns([self.rec], whole),
                         [("R1", {"returned": 3.0, "workflow_state": rpt.CLOSED, "closed_why": rpt.RETURNED})])
        self.assertEqual(rpt.plan_returns([dict(self.rec, returned=1)], part), [])


class DatesTest(unittest.TestCase):
    def setUp(self):
        rpt.use_prefix("PP RPT")

    def test_due_within_three_days_never_the_day_bought_and_lapsed_after_thirty(self):
        w = [{"name": "A", "workflow_state": rpt.WAITING, "due_on": "2026-12-18", "bought_at": "2026-11-18 10:00:00"},
             {"name": "B", "workflow_state": rpt.WAITING, "due_on": "2026-12-19", "bought_at": "2026-11-19 10:00:00"},
             {"name": "C", "workflow_state": rpt.WAITING, "due_on": "2026-12-16", "bought_at": "2026-12-15 10:00:00"}]
        o = [{"name": "D", "workflow_state": rpt.DONE, "due_on": "2026-11-14"},
             {"name": "E", "workflow_state": rpt.DUE_STATE, "due_on": "2026-11-15"}]
        self.assertEqual(rpt.plan_dates(w, o, D("2026-12-15")),
                         [("A", {"workflow_state": rpt.DUE_STATE}),
                          ("D", {"workflow_state": rpt.CLOSED, "closed_why": rpt.LAPSED})])
        self.assertTrue(rpt.in_hours(9) and rpt.in_hours(17) and not rpt.in_hours(18) and not rpt.in_hours(8))


    def test_a_record_at_an_added_step_lapses_unless_it_says_why_it_closed(self):
        o = [{"name": "F", "workflow_state": "Called", "due_on": "2026-11-01", "closed_why": ""},
             {"name": "G", "workflow_state": "Filed", "due_on": "2026-11-01", "closed_why": rpt.LAPSED},
             {"name": "H", "workflow_state": rpt.DUE_STATE, "due_on": "2026-11-01", "closed_why": rpt.LAPSED}]   # reopened
        self.assertEqual([n for n, _ in rpt.plan_dates([], o, D("2026-12-15"))], ["F", "H"])

    def test_a_corrected_lasts_dates_again_what_nobody_was_reminded_of(self):
        rec = {"name": "A", "item": "PILLS", "bought_at": "2026-12-01 10:00:00", "units": 3, "returned": 1,
               "days_per_unit": "3.0", "workflow_state": rpt.WAITING, "reminder": ""}
        self.assertEqual(rpt.plan_lasts([rec], {"PILLS": 30}, D("2026-12-02")), [("A", {"days_per_unit": 30, "due_on": "2027-01-30"})])
        due = dict(rec, workflow_state=rpt.DUE_STATE)
        self.assertEqual(rpt.plan_lasts([due], {"PILLS": 30}, D("2026-12-02"))[0][1]["workflow_state"], rpt.WAITING)
        self.assertEqual(rpt.plan_lasts([due], {"PILLS": 30}, D("2027-01-28"))[0][1], {"days_per_unit": 30, "due_on": "2027-01-30"})
        self.assertEqual([n for n, _ in rpt.plan_lasts([rec, dict(due, name="B")], {"PILLS": 30}, D("2026-12-02"))], ["B", "A"])
        for same in (dict(due, reminder="R1"), dict(rec, workflow_state=rpt.DONE), dict(rec, workflow_state="Called"),
                     dict(rec, days_per_unit=30), dict(rec, returned=3), dict(rec, item="SOAP")):
            self.assertEqual(rpt.plan_lasts([same], {"PILLS": 30}, D("2026-12-02")), [])


class ReminderTest(unittest.TestCase):
    def setUp(self):
        rpt.use_prefix("PP RPT")
        self.today = D("2026-12-15")
        self.due = [{"name": "R1", "customer": "C1", "store": "A", "due_on": "2026-12-16", "bought_at": "2026-11-16",
                     "workflow_state": rpt.DUE_STATE, "reminder": ""},
                    {"name": "R2", "customer": "C1", "store": "B", "due_on": "2026-12-17", "bought_at": "2026-11-20",
                     "workflow_state": rpt.DUE_STATE, "reminder": ""}]
        self.cust = {"C1": {"name": "C1", "custom_phone_no": "", "mobile_no": "07700 900123", "custom_email": "bad",
                            "email_id": "c1@example.com"}}

    def test_an_email_only_consent_puts_no_mobile_on_the_reminder(self):
        plan, _ = rpt.plan_reminders(self.due, set(), self.cust, {("C1", "Email"): True}, self.today)
        self.assertEqual((plan[0][1]["channels"], plan[0][1]["mobile"]), ("Email", ""))

    def test_one_reminder_for_a_customers_due_items_on_the_newest_store_with_the_fallback_addresses(self):
        plan, counts = rpt.plan_reminders(self.due, set(), self.cust, {("C1", "WhatsApp"): True, ("C1", "Email"): True},
                                          self.today)
        self.assertEqual(plan, [("C1", {"customer": "C1", "store": "B", "date": "2026-12-15", "mobile": "07700 900123",
                                        "email": "c1@example.com", "channels": "WhatsApp, Email"}, ["R1", "R2"])])
        self.assertEqual(counts["reminders"], 1)

    def test_no_reminder_twice_a_day_past_its_date_or_on_a_reminder_already(self):
        allowed = {("C1", "SMS"): True}
        self.assertEqual(rpt.plan_reminders(self.due, {"C1"}, self.cust, allowed, self.today)[0], [])
        late = [dict(d, due_on="2026-12-14") for d in self.due]
        on = [dict(d, reminder="RPT-R-1") for d in self.due]
        for rows in (late, on):
            self.assertEqual(rpt.plan_reminders(rows, set(), self.cust, allowed, self.today)[0], [])

    def test_the_consent_answer_is_s69s_newest_first(self):
        purpose = {"name": rpt.PURPOSE, "needs_no_consent": 0}
        rows = [{"customer": "C1", "channel": "SMS", "status": "Withdrawn"},
                {"customer": "C1", "channel": "SMS", "status": "Given"},
                {"customer": "C1", "channel": "Email", "status": "Given"}]
        self.assertEqual(rpt.consent_of(purpose, rows), {("C1", "SMS"): False, ("C1", "Email"): True})
        self.assertEqual(rpt.consent_of(dict(purpose, needs_no_consent=1), []), {"*": True})

    def test_the_copied_rule_answers_as_s69s_own(self):
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "s69_consent", "ask.py")
        if not os.path.exists(here):                    # a partner's copy of this sample alone
            self.skipTest("S69 is not beside this sample")
        import importlib.util
        spec = importlib.util.spec_from_file_location("s69_ask", here)
        ask = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ask)
        cases = [(None, []), ({"needs_no_consent": 1}, []), ({"needs_no_consent": 0}, []),
                 ({"needs_no_consent": 0}, [{"status": "Given"}]),
                 ({"needs_no_consent": 0}, [{"status": "Withdrawn"}, {"status": "Given"}])]
        for p, rows in cases:
            self.assertEqual(rpt.answer(p, rows), ask.answer(p, rows))


if __name__ == "__main__":
    unittest.main()
