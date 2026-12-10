"""S68's pure core: the figures by store, till, channel and tender; the day's targets, last year and like-for-like; the
tills not closed; the summary; the change test; the version; the press's own checks.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import base64
import datetime
import hashlib
import hmac
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import fls  # noqa: E402

DAY = datetime.date(2026, 12, 9)
CO = "Chain Ltd"
A, B, C = "Store A - CL", "Store B - CL", "Store C - CL"
TILLS = {"A-1": A, "A-2": A, "B-1": B, "C-1": C}
STORES = {A, B, C, "Depot - CL"}
TILL_ROWS = [{"till": "A-1", "net": 1000.0, "tax": 160.0, "gross": 1160.0, "count": 10, "change_given": 30.0},
             {"till": "A-2", "net": 500.0, "tax": 80.0, "gross": 580.0, "count": 4},
             {"till": "B-1", "net": 2000.0, "tax": 320.0, "gross": 2320.0, "count": 20},
             {"till": "C-1", "net": 300.0, "tax": 48.0, "gross": 348.0, "count": 3},
             {"till": "X-9", "net": 9999.0, "tax": 0, "gross": 9999.0, "count": 1}]       # another company's till
INVOICE_ROWS = [{"store": A, "net": 400.0, "count": 1}, {"store": None, "net": 100.0, "count": 1}]
LY_TILL = [{"till": "A-1", "net": 1200.0, "count": 9}, {"till": "B-1", "net": 1600.0, "count": 15}]
LY_INVOICE = [{"store": None, "net": 50.0, "count": 1}]       # last year's invoices with no store
TENDERS = [{"store": A, "pos": "A-1", "tender": "Cash", "sales": 700.0, "refund": -20.0, "net": 680.0},
           {"store": A, "pos": "A-1", "tender": "Card", "sales": 480.0, "refund": 0, "net": 480.0},
           {"store": B, "pos": "B-1", "tender": "Card", "sales": 2320.0, "refund": 0, "net": 2320.0},
           {"store": "X", "pos": "X-9", "tender": "Cash", "sales": 9999.0, "refund": 0, "net": 9999.0}]
TARGETS = [{"store": A, "amount": 2000.0}, {"store": B, "amount": 2500.0}, {"store": "Elsewhere - OT", "amount": 99.0}]
OPENINGS = [
    {"name": "POS-OPE-1", "pos_profile": "A-1", "user": "ann@x", "status": "Closed", "period_start_date": "2026-12-09 08:00:00"},
    {"name": "POS-OPE-2", "pos_profile": "C-1", "user": "cy@x", "status": "Open", "period_start_date": "2026-12-09 08:30:00"},
    # closed by its cashier, its closing still Queued: the merge leaves the till day Open until it works
    {"name": "POS-OPE-3", "pos_profile": "B-1", "user": "bo@x", "status": "Open", "period_start_date": "2026-12-09 07:00:00"},
    {"name": "POS-OPE-0", "pos_profile": "A-2", "user": "al@x", "status": "Open", "period_start_date": "2026-12-08 09:00:00"},
]
CLOSINGS = [{"name": "POS-CLO-3", "status": "Queued", "pos_opening_entry": "POS-OPE-3"}]


def flash(**over):
    args = dict(day=DAY, company=CO, currency="KES", tills=TILLS, stores=STORES, till_rows=TILL_ROWS,
                invoice_rows=INVOICE_ROWS, ly_till_rows=LY_TILL, ly_invoice_rows=LY_INVOICE, tender_rows=TENDERS,
                targets=TARGETS, open_tills=fls.not_closed(OPENINGS, CLOSINGS, DAY))
    args.update(over)
    return fls.figures(**args)


class Figures(unittest.TestCase):
    def test_store_lines_add_their_tills_and_invoices_and_the_stores_add_to_the_flash(self):
        f = flash()
        by = {r["store"]: r for r in f["store_lines"]}
        self.assertEqual(sorted(by), sorted([A, B, C, fls.NO_STORE]))
        self.assertEqual((by[A]["till_sales"], by[A]["invoice_sales"], by[A]["sales"]), (1500.0, 400.0, 1900.0))
        self.assertEqual(by[fls.NO_STORE]["sales"], 100.0)
        self.assertEqual(f["stores"], 3)                 # invoices with no store are not a store
        self.assertEqual(f["sales"], sum(r["sales"] for r in f["store_lines"]))
        self.assertEqual((f["till_sales"], f["invoice_sales"], f["sales"]), (3800.0, 500.0, 4300.0))
        self.assertEqual(sum(r["sales"] for r in f["till_lines"]), f["till_sales"])
        self.assertEqual([r["till"] for r in f["till_lines"]], ["A-1", "A-2", "B-1", "C-1"])     # another company's left out
        self.assertEqual(by[A]["transactions"], 15)

    def test_against_target_reads_only_the_stores_with_one(self):
        f = flash()
        by = {r["store"]: r for r in f["store_lines"]}
        self.assertEqual((by[A]["target"], by[A]["vs_target"]), (2000.0, 95.0))
        self.assertEqual((by[B]["target"], by[B]["vs_target"]), (2500.0, 80.0))
        self.assertIsNone(by[C]["target"])
        self.assertIsNone(by[C]["vs_target"])
        self.assertEqual(f["target"], 4500.0)
        self.assertEqual(f["vs_target"], round((1900 + 2000) / 4500 * 100, 1))   # C's sales are not counted against it
        self.assertNotIn("Elsewhere - OT", by)                                  # another company's store's target

    def test_a_store_with_a_target_and_no_sales_shows_none_of_it(self):
        f = flash(targets=TARGETS + [{"store": "Depot - CL", "amount": 50.0}])
        by = {r["store"]: r for r in f["store_lines"]}
        self.assertEqual((by["Depot - CL"]["sales"], by["Depot - CL"]["vs_target"]), (0.0, 0.0))
        self.assertEqual(f["stores"], 3)          # the stores that sold

    def test_last_year_and_like_for_like(self):
        f = flash()
        by = {r["store"]: r for r in f["store_lines"]}
        self.assertEqual([by[s]["like_for_like"] for s in (A, B, C, fls.NO_STORE)], [1, 1, 0, 0])
        self.assertEqual(by[fls.NO_STORE]["last_year"], 50.0)       # last year's invoices count in last year
        self.assertEqual((by[A]["last_year"], by[A]["vs_last_year"]), (1200.0, round((1900 - 1200) / 1200 * 100, 1)))
        self.assertIsNone(by[C]["vs_last_year"])
        self.assertEqual(f["last_year"], 2850.0)
        self.assertEqual((f["lfl_sales"], f["lfl_last_year"]), (3900.0, 2800.0))
        self.assertEqual(f["vs_lfl"], round((3900 - 2800) / 2800 * 100, 1))
        self.assertEqual(f["vs_last_year"], round((4300 - 2850) / 2850 * 100, 1))
        self.assertEqual(fls.last_year(DAY), datetime.date(2025, 12, 10))
        self.assertEqual(fls.last_year(DAY).weekday(), DAY.weekday())

    def test_last_years_sales_imported_with_the_target_count_only_where_none_are_held(self):
        imported = [{"store": A, "amount": 2000.0, "last_year": 999.0}, {"store": C, "amount": 0, "last_year": 250.0}]
        f = flash(targets=imported)
        by = {r["store"]: r for r in f["store_lines"]}
        self.assertEqual(by[A]["last_year"], 1200.0)     # iVendNext holds A's last year: the imported figure is not used
        self.assertEqual((by[C]["last_year"], by[C]["like_for_like"]), (250.0, 1))   # a first year: the imported one

    def test_takings_by_store_and_tender_from_the_report_less_the_change_given(self):
        more = TENDERS + [{"store": A, "pos": "A-2", "tender": "Cash", "sales": 100.0, "refund": 0, "net": 100.0}]
        f = flash(tender_rows=more)
        self.assertEqual([(r["store"], r["tender"], r["takings"], r["refunds"]) for r in f["tender_lines"]],
                         [(A, "Card", 480.0, 0.0), (A, "Cash", 780.0, -20.0), (A, fls.CHANGE, -30.0, 0.0),
                          (B, "Card", 2320.0, 0.0)])
        self.assertEqual(f["takings"], 3550.0)          # what the tills kept: the change went back out


class NotClosed(unittest.TestCase):
    def test_open_queued_failed_and_an_earlier_day_still_open(self):
        rows = fls.not_closed(OPENINGS, CLOSINGS + [{"name": "x", "status": "Submitted", "pos_opening_entry": "POS-OPE-1"}], DAY)
        self.assertEqual([(r["till"], r["why"]) for r in rows],
                         [("A-2", fls.WHY_OPEN), ("B-1", fls.WHY_WAITING), ("C-1", fls.WHY_OPEN)])
        self.assertNotIn("POS-OPE-1", [r["opening_entry"] for r in rows])     # closed and merged
        self.assertEqual(rows[2]["cashier"], "cy@x")

    def test_a_failed_closing_of_an_earlier_day_is_named(self):
        earlier = [{"name": "POS-OPE-8", "pos_profile": "B-1", "user": "bo@x", "status": "Open",
                    "period_start_date": "2026-12-07 07:00:00"}]
        rows = fls.not_closed(earlier, [{"name": "c", "status": "Failed", "pos_opening_entry": "POS-OPE-8"}], DAY)
        self.assertEqual([(r["till"], r["why"]) for r in rows], [("B-1", fls.WHY_FAILED)])

    def test_a_day_opened_after_the_flash_day_is_not_its(self):
        later = [{"name": "N", "pos_profile": "A-1", "user": "u", "status": "Open", "period_start_date": "2026-12-10 08:00:00"}]
        self.assertEqual(fls.not_closed(later, [], DAY), [])

    def test_the_flash_names_its_companys_tills_with_their_store(self):
        f = flash()
        self.assertEqual([(r["till"], r["store"]) for r in f["open_tills"]], [("A-2", A), ("B-1", B), ("C-1", C)])
        self.assertEqual(f["tills_not_closed"], 3)


class Summary(unittest.TestCase):
    def test_the_summary_says_the_day(self):
        s = flash()["summary"]
        self.assertTrue(s.startswith("Sales 4,300.00 KES in 3 stores (till 3,800.00, invoices 500.00): 86.7% of target"), s)
        self.assertIn("+50.9% on last year", s)
        self.assertTrue(s.endswith("3 tills were not closed: A-2 (still open), B-1 (closing queued), C-1 (still open)."), s)

    def test_every_till_closed(self):
        s = flash(open_tills=[], invoice_rows=[], targets=[], ly_till_rows=[], ly_invoice_rows=[])["summary"]
        self.assertEqual(s, "Sales 3,800.00 KES in 3 stores. Every till was closed.")

    def test_more_than_five_named_then_counted(self):
        many = [{"name": f"O{i}", "pos_profile": "A-1", "user": "u", "status": "Open",
                 "period_start_date": "2026-12-09 08:00:00"} for i in range(7)]
        s = flash(open_tills=fls.not_closed(many, [], DAY))["summary"]
        self.assertIn("7 tills were not closed:", s)
        self.assertIn("and 2 more.", s)


class Changed(unittest.TestCase):
    def test_the_same_figures_are_no_change_and_a_blank_number_reads_as_0(self):
        f = flash()
        doc = {k: (0 if v is None else v) for k, v in f.items() if not isinstance(v, list)}
        doc.update({k: [{c: (0 if v is None else v) for c, v in r.items()} for r in f[k]] for k in fls.TABLES})
        self.assertFalse(fls.changed(doc, f))
        doc["till_lines"][0]["sales"] += 1
        self.assertTrue(fls.changed(doc, f))
        doc["till_lines"][0]["sales"] -= 1
        doc["open_tills"] = doc["open_tills"][1:]
        self.assertTrue(fls.changed(doc, f))

    def test_the_version_rises_once_after_a_reopen(self):
        self.assertEqual(fls.next_version({"workflow_state": fls.REOPENED, "reopened": "1", "flash_version": 2}),
                         {"flash_version": 3, "reopened": 0})
        self.assertEqual(fls.next_version({"workflow_state": fls.REOPENED, "reopened": 0, "flash_version": 2}), {})
        self.assertEqual(fls.next_version({"workflow_state": fls.DRAFT, "reopened": 1, "flash_version": 1}), {})


class Press(unittest.TestCase):
    def test_verify(self):
        raw, ts = b'{"a":1}', str(int(1_800_000_000))
        sig = base64.b64encode(hmac.new(b"s", ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        self.assertEqual(fls.verify(ts, sig, raw, "s", now=1_800_000_000), "")
        self.assertNotEqual(fls.verify(ts, sig, raw, "t", now=1_800_000_000), "")
        self.assertNotEqual(fls.verify(ts, sig, raw, "s", now=1_800_000_000 + fls.SKEW_S + 1), "")

    def test_one_flash_a_press(self):
        ok = {"point": "desk_action/1", "context": {"v": 1, "user": "u",
                                                    "records": [{"doctype": fls.REPORT, "name": "FLS-1"}]}}
        self.assertEqual(fls.report_of_press(ok), ("FLS-1", "u"))
        for bad in ({"point": "x"}, {"point": "desk_action/1", "context": {"v": 1, "records": []}},
                    {"point": "desk_action/1", "context": {"v": 1, "records": [{"doctype": "Item", "name": "I"}]}}):
            with self.assertRaises(ValueError):
                fls.report_of_press(bad)

    def test_a_report_with_no_date_or_company_says_what_to_fix(self):
        self.assertIn("fill the date", fls.day_of({"name": "F", "company": CO}))
        self.assertIn("fill the company", fls.day_of({"name": "F", "flash_date": "2026-12-09"}))
        self.assertEqual(fls.day_of({"name": "F", "flash_date": "2026-12-09", "company": CO}), (DAY, CO))

    def test_every_answer_fits_the_extension_points_words(self):
        m = fls.message("x" * 400)["message"]
        self.assertEqual(len(m["body"]), 280)


if __name__ == "__main__":
    unittest.main()
