"""S66's rules, with no network: grading each kind of answer, the score, the required items a certification waits
for, who gets a finding and when it is due, and when a template opens its day's runs.

    python3 -m unittest discover -s samples/s66_store_tasks/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tsk  # noqa: E402

NUM = {"kind": "Number", "low": "0", "high": "5", "unit": "°C"}


class GradeTest(unittest.TestCase):
    def test_yes_is_in_order_and_no_is_a_finding(self):
        self.assertEqual(tsk.grade({"kind": "Yes or no"}, "Yes"), ("Yes", "In order"))
        self.assertEqual(tsk.grade({"kind": "Yes or no"}, "No"), ("No", "Finding"))
        for bad in ("yes", "", None, 1, "Y"):
            with self.assertRaises(tsk.Refusal):
                tsk.grade({"kind": "Yes or no"}, bad)

    def test_a_number_is_checked_against_its_range_ends_included(self):
        for x, want in (("0", "In order"), ("5", "In order"), ("2.50", "In order"), ("5.1", "Finding"),
                        ("-0.5", "Finding"), (" 3 ", "In order"), (4, "In order")):
            self.assertEqual(tsk.grade(NUM, x)[1], want, x)
        self.assertEqual(tsk.grade(NUM, "2.50")[0], "2.5")
        self.assertEqual(tsk.grade({"kind": "Number", "high": "-18"}, "-15")[1], "Finding")     # a freezer
        self.assertEqual(tsk.grade({"kind": "Number", "low": "-25", "high": "-18"}, "-20")[1], "In order")
        self.assertEqual(tsk.grade({"kind": "Number"}, "1000")[1], "In order")                  # no range: any figure
        self.assertEqual(tsk.grade(NUM, "4,5"), ("4.5", "In order"))                           # a comma-decimal phone
        self.assertEqual(tsk.grade({"kind": "Number", "low": "-25", "high": "-18,5"}, "-18,2")[1], "Finding")
        self.assertTrue(tsk.signed({"low": "-25", "high": "-18"}) and not tsk.signed(NUM))
        for bad in ("warm", "", "1,5,0", "1.000,5", "1e3", True):
            with self.assertRaises(tsk.Refusal):
                tsk.grade(NUM, bad)

    def test_a_photo_needs_the_photo_and_a_text_needs_words(self):
        with self.assertRaises(tsk.Refusal):
            tsk.grade({"kind": "Photo"}, None)
        self.assertEqual(tsk.grade({"kind": "Photo"}, None, photo="/private/files/a.jpg"), ("Photo", "In order"))
        self.assertEqual(tsk.grade({"kind": "Text"}, "  Shutter stiff "), ("Shutter stiff", "In order"))
        self.assertEqual(len(tsk.grade({"kind": "Text"}, "x" * 500)[0]), tsk.ANSWER_MAX)
        with self.assertRaises(tsk.Refusal):
            tsk.grade({"kind": "Text"}, "   ")

    def test_the_range_in_words(self):
        self.assertEqual(tsk.range_words(NUM), "0 to 5 °C")
        self.assertEqual(tsk.range_words({"high": "-18", "unit": "°C"}), "at most -18 °C")
        self.assertEqual(tsk.range_words({"low": "2"}), "at least 2")
        self.assertEqual(tsk.range_words({}), "")


class RunTest(unittest.TestCase):
    ROWS = [{"question": "A", "required": 1, "result": "In order"}, {"question": "B", "required": 1, "result": "Finding"},
            {"question": "C", "required": 1, "result": ""}, {"question": "D", "required": 0, "result": ""}]

    def test_the_score_counts_required_items_and_answered_optional_ones(self):
        self.assertEqual(tsk.score(self.ROWS), 33.3)                     # D (optional, blank) counts neither way
        self.assertEqual(tsk.score([]), 0.0)
        self.assertEqual(tsk.score([{"result": "In order"}] * 2 + [{"result": ""}]), 66.7)
        self.assertEqual(tsk.score([{"result": "In order"}, {"required": 0, "result": ""}]), 100.0)
        self.assertEqual(tsk.score([{"result": "In order"}, {"required": 0, "result": "Finding"}]), 50.0)
        self.assertEqual(tsk.findings(self.ROWS), 1)

    def test_a_certification_waits_for_required_items_only(self):
        self.assertEqual(tsk.missing(self.ROWS), ["C"])
        self.assertEqual(tsk.refusal_to_certify(self.ROWS), "Not yet: 1 required item has no answer: C.")
        many = [{"question": f"Q{i}", "required": 1} for i in range(7)]
        self.assertEqual(tsk.refusal_to_certify(many),
                         "Not yet: 7 required items have no answer: Q0, Q1, Q2, Q3, Q4 and 2 more.")
        self.assertEqual(tsk.refusal_to_certify(self.ROWS[:2] + self.ROWS[3:]), "")

    def test_the_questions_are_copied_in_order_with_blank_ones_left_out(self):
        rows = tsk.questions({"items": [{"question": " Exits clear "}, {"question": ""},
                                        {"question": "Chiller", "kind": "Number", "low": 0, "high": 5.0, "required": 0,
                                         "fix_days": 3}, {"question": "Odd", "kind": "Dance"}]})
        self.assertEqual([r["question"] for r in rows], ["Exits clear", "Chiller", "Odd"])
        self.assertEqual((rows[0]["kind"], rows[0]["required"], rows[0]["fix_days"]), ("Yes or no", 1, 1))
        self.assertEqual((rows[1]["low"], rows[1]["high"], rows[1]["required"], rows[1]["fix_days"]), ("0", "5", 0, 3))
        self.assertEqual(rows[2]["kind"], "Yes or no")


class FindingTest(unittest.TestCase):
    def test_who_gets_it_and_when_it_is_due(self):
        self.assertEqual(tsk.owner_of({"finding_owner": "fresh@x"}, "mgr@x", "ho@x", "ana@x"), "fresh@x")
        self.assertEqual(tsk.owner_of({}, "mgr@x", "ho@x", "ana@x"), "mgr@x")
        self.assertEqual(tsk.owner_of({}, "", "ho@x", "ana@x"), "ho@x")
        self.assertEqual(tsk.owner_of({}, "", "", "ana@x"), "ana@x")
        d = datetime.date(2026, 12, 31)
        self.assertEqual(tsk.due_of({"fix_days": 2}, d), datetime.date(2027, 1, 2))
        self.assertEqual(tsk.due_of({"fix_days": 0}, d), datetime.date(2027, 1, 1))

    def test_what_the_finding_keeps(self):
        f = tsk.new_finding({"name": "TSK-R-1", "template": "Pre", "store": "S1"},
                            {"name": "r2", "question": "Chiller", "kind": "Number", "low": "0", "high": "5", "unit": "°C",
                             "answer": "7.5"}, "mgr@x", datetime.date(2026, 12, 11), "ana@x", "2026-12-10 07:00:00")
        self.assertEqual((f["answer"], f["due"], f["status"], f["finding_owner"], f["run"], f["row"], f["store"]),
                         ("7.5 (in order: 0 to 5 °C)", "2026-12-11", "Open", "mgr@x", "TSK-R-1", "r2", "S1"))
        self.assertIn("&lt;b&gt;", tsk.todo_text("<b>", datetime.date(2026, 12, 11)))
        self.assertEqual(len(tsk.subject("S" * 100, "T" * 100, {"question": "Q"})), tsk.SUBJECT_MAX)
        self.assertEqual(tsk.subject("Store 1", "Pre-opening", {"question": "Chiller"}), "Chiller: Store 1, Pre-opening")


class OpensTest(unittest.TestCase):
    def test_a_template_opens_from_its_hour_every_day_unless_disabled(self):
        t = {"every_day": 1, "opens_at": "05:00:00", "disabled": 0}
        at = lambda h, m=0: datetime.datetime(2026, 12, 10, h, m)   # noqa: E731
        self.assertFalse(tsk.opens_now(t, at(4, 59)))
        self.assertTrue(tsk.opens_now(t, at(5)))
        self.assertFalse(tsk.opens_now(dict(t, every_day=0), at(9)))
        self.assertFalse(tsk.opens_now(dict(t, disabled=1), at(9)))
        self.assertTrue(tsk.opens_now(dict(t, opens_at=None), at(0)))
        self.assertEqual(tsk.due_at({"due_by": "8:00"}, datetime.date(2026, 12, 10)), "2026-12-10 08:00:00")
        self.assertEqual(tsk.due_at({}, datetime.date(2026, 12, 10)), "2026-12-10 23:59:59")
        # 0.5.1: a Due by earlier than Opens at is the next day's; the same time, or one blank, stays on the day
        for opens, due, want in (("22:00:00", "06:00:00", "2027-01-01 06:00:00"), ("22:00", "8:00", "2027-01-01 08:00:00"), ("22:00:00", "22:00:00", "2026-12-31 22:00:00"),
                                 ("05:00:00", "08:00:00", "2026-12-31 08:00:00"), ("22:00:00", None, "2026-12-31 23:59:59"), (None, "00:00:00", "2026-12-31 00:00:00")):
            self.assertEqual(tsk.due_at({"opens_at": opens, "due_by": due}, datetime.date(2026, 12, 31)), want, (opens, due))
        self.assertEqual(tsk.run_key("Pre", "S1", datetime.date(2026, 12, 10)), "Pre|S1|2026-12-10")

    def test_the_names_follow_the_prefix(self):
        try:
            tsk.use_prefix("IVENDNEXT TSK")
            self.assertEqual((tsk.RUN, tsk.FINDING_DT, tsk.SUPERVISOR, tsk.field("owner")),
                             ("IVENDNEXT TSK Run", "IVENDNEXT TSK Finding", "IVENDNEXT TSK Supervisor", "ivendnext_tsk_owner"))
        finally:
            tsk.use_prefix("PP TSK")


if __name__ == "__main__":
    unittest.main()
