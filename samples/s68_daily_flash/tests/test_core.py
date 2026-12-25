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
TILL_ROWS = [{"till": "A-1", "net": 1000.0, "tax": 160.0, "gross": 1160.0, "count": 10},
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
# each till's cash customers: its own default and its store's (C-1's store names none)
CASH = {"A-1": {"Walk-in A"}, "A-2": {"Walk-in A"}, "B-1": {"Walk-in B", "B default"}, "C-1": set()}
SALES = [  # the day's till sales one by one (till, cashier, customer, posting_time, is_return)
    {"till": "A-1", "cashier": "ann@x", "customer": "Mary", "posting_time": "9:05:01", "is_return": 0},
    {"till": "A-1", "cashier": "ann@x", "customer": "Walk-in A", "posting_time": "09:20:00", "is_return": 0},
    {"till": "A-1", "cashier": "ann@x", "customer": "", "posting_time": "09:29:59.120000", "is_return": 0},
    # another store's cash customer is an ordinary customer here
    {"till": "A-2", "cashier": "al@x", "customer": "Walk-in B", "posting_time": "09:50:00", "is_return": 0},
    {"till": "A-2", "cashier": "al@x", "customer": "Mary", "posting_time": "10:01:00", "is_return": 1},  # a refund
    {"till": "B-1", "cashier": "bo@x", "customer": "B default", "posting_time": "12:44:59", "is_return": 0},
    {"till": "B-1", "cashier": "bo@x", "customer": "Joe", "posting_time": "12:45:00", "is_return": "0"},
    {"till": "C-1", "cashier": "cy@x", "customer": "Kim", "posting_time": None, "is_return": 0},     # no time
    {"till": "X-9", "cashier": "zed@x", "customer": "Mary", "posting_time": "09:00:00", "is_return": 0},  # another company
]


def flash(**over):
    args = dict(day=DAY, company=CO, currency="KES", tills=TILLS, stores=STORES, till_rows=TILL_ROWS,
                invoice_rows=INVOICE_ROWS, ly_till_rows=LY_TILL, ly_invoice_rows=LY_INVOICE, tender_rows=TENDERS,
                targets=TARGETS, open_tills=fls.not_closed(OPENINGS, CLOSINGS, DAY), sale_rows=SALES, cash=CASH)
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

    def test_0_5_a_store_line_says_what_it_has_nothing_to_compare_with(self):
        new = "Store N"
        f = flash(stores={*STORES, new}, invoice_rows=[*INVOICE_ROWS, {"store": new, "net": 10.0, "count": 1}],
                  targets=[t for t in TARGETS if t["store"] != B])
        by = {r["store"]: r for r in f["store_lines"]}
        self.assertEqual((by[A]["compared"], by[B]["compared"], by[new]["compared"]), ("", "No target", "No target, no last year"))
        self.assertEqual((by[new]["vs_target"], by[new]["vs_last_year"]), (None, None))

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

    def test_takings_by_store_and_tender_are_the_reports_own(self):
        more = TENDERS + [{"store": A, "pos": "A-2", "tender": "Cash", "sales": 100.0, "refund": 0, "net": 100.0}]
        f = flash(tender_rows=more)
        self.assertEqual([(r["store"], r["tender"], r["takings"], r["refunds"]) for r in f["tender_lines"]],
                         [(A, "Card", 480.0, 0.0), (A, "Cash", 780.0, -20.0),
                          (B, "Card", 2320.0, 0.0)])
        self.assertEqual(f["takings"], 3580.0)          # what the tills kept: the report has the change off already


class CustomersNamed(unittest.TestCase):
    def test_by_store_and_cashier_refunds_and_cash_customers_not_named(self):
        f = flash()
        self.assertEqual([(r["store"], r["cashier"], r["sales"], r["named"], r["capture"]) for r in f["cashier_lines"]],
                         [(A, "al@x", 1, 1, 100.0), (A, "ann@x", 3, 1, 33.3), (B, "bo@x", 2, 1, 50.0),
                          (C, "cy@x", 1, 1, 100.0)])
        by = {r["store"]: r for r in f["store_lines"]}
        self.assertEqual([by[s]["capture"] for s in (A, B, C, fls.NO_STORE)], [50.0, 50.0, 100.0, None])
        self.assertEqual(f["capture"], 57.1)                     # 4 of the 7 sales; the refund is not a sale

    def test_no_till_sales_no_share(self):
        f = flash(sale_rows=[])
        self.assertIsNone(f["capture"])
        self.assertEqual((f["cashier_lines"], f["hour_lines"]), ([], []))

    def test_the_cash_customers_are_the_stores_and_every_default_of_its_tills(self):
        profiles = [{"name": "A-1", "warehouse": A, "company": CO, "customer": "Till default"},
                    {"name": "A-2", "warehouse": A, "company": CO, "customer": "Other till default"},
                    {"name": "B-1", "warehouse": B, "company": CO, "customer": None},
                    {"name": "X-9", "warehouse": "X", "company": "Other", "customer": "Theirs"}]
        stores = [{"name": A, "custom_cash_customer": "Walk-in A"}, {"name": B}]   # a store with no cash customer field
        both = {"Till default", "Other till default", "Walk-in A"}
        self.assertEqual(fls.cash_of(profiles, stores, CO), {"A-1": both, "A-2": both, "B-1": set()})


class TillUse(unittest.TestCase):
    def test_sales_and_refunds_by_store_hour_and_quarter_with_the_tills_used(self):
        rows = [(r["store"], r["hour"], r["q1"], r["q2"], r["q3"], r["q4"], r["sales"], r["tills"])
                for r in flash()["hour_lines"]]
        self.assertEqual(rows, [(A, "09:00", 1, 2, 0, 1, 4, 2), (A, "10:00", 1, 0, 0, 0, 1, 1),
                                (B, "12:00", 0, 0, 1, 1, 2, 1)])     # C's sale has no time; X-9 is another company's

    def test_a_till_is_the_terminal_a_sale_names_else_its_profile(self):
        sales = [dict(SALES[0], terminal="T-1"), dict(SALES[1], terminal="T-2"), dict(SALES[2], terminal="")]
        (a9,) = [r for r in flash(sale_rows=sales)["hour_lines"] if r["hour"] == "09:00"]
        self.assertEqual((a9["sales"], a9["tills"]), (3, 3))     # two terminals on one profile, and the profile itself

    def test_a_stores_hours_follow_its_own_time_zone(self):
        stores = [{"name": A, "custom_mpos_time_zone": "Asia/Dubai"}, {"name": B, "custom_mpos_time_zone": "Asia/Kolkata"},
                  {"name": C, "custom_mpos_time_zone": "Not/AZone"}]
        offsets = fls.store_offsets(stores, fls.zoneinfo.ZoneInfo("Asia/Kolkata"), DAY)
        self.assertEqual(offsets, {A: -90})                     # Dubai is 90 minutes behind the site; B is the site's
        rows = [(r["store"], r["hour"], r["q1"], r["q2"], r["q3"], r["q4"]) for r in flash(offsets=offsets)["hour_lines"]]
        # 09:05, 09:20 and 09:29 are 07:35, 07:50 and 07:59 in Dubai; 09:50 and the 10:01 refund 08:20 and 08:31
        self.assertEqual(rows[:2], [(A, "07:00", 0, 0, 1, 2), (A, "08:00", 0, 1, 1, 0)])
        self.assertEqual(fls._hour_and_quarter("00:10:00", -30), (23, 2))       # before midnight on the store's clock

    def test_a_time_it_cannot_read_is_left_out(self):
        for t in (None, "", "25:00:00", "9", "ab:cd"):
            self.assertIsNone(fls._hour_and_quarter(t))
        self.assertEqual(fls._hour_and_quarter("23:59:59"), (23, 3))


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


class ByTerminal(unittest.TestCase):
    """A till on the flash is the POS Terminal: a store with four terminals on one POS Profile shows four tills."""
    ROWS = [{"till": "A-1", "terminal": "Till 1", "net": 600.0, "tax": 96.0, "gross": 696.0, "count": 6},
            {"till": "A-1", "terminal": "Till 2", "net": 400.0, "tax": 64.0, "gross": 464.0, "count": 4},
            {"till": "A-2", "terminal": None, "net": 500.0, "tax": 80.0, "gross": 580.0, "count": 4},     # no terminal on it
            {"till": "A-2", "terminal": "Till 2", "net": 50.0, "tax": 8.0, "gross": 58.0, "count": 1},   # one terminal, two profiles
            {"till": "X-9", "terminal": "Till 9", "net": 9999.0, "tax": 0, "gross": 9999.0, "count": 1}]

    def test_by_till_is_by_terminal_else_profile_and_the_sums_hold(self):
        f = flash(till_rows=self.ROWS)
        self.assertEqual([(r["store"], r["till"], r["sales"], r["transactions"]) for r in f["till_lines"]],
                         [(A, "A-2", 500.0, 4), (A, "Till 1", 600.0, 6), (A, "Till 2", 450.0, 5)])
        self.assertEqual(f["till_sales"], 1550.0)       # the store's sums do not move
        self.assertEqual(sum(r["sales"] for r in f["till_lines"]), f["till_sales"])
        self.assertEqual([s["transactions"] for s in f["store_lines"] if s["store"] == A], [15 + 1])   # its tills' 15, its invoice
        self.assertEqual(flash(till_rows=self.ROWS)["tender_lines"], flash(till_rows=[dict(r, terminal=None) for r in self.ROWS])["tender_lines"])

    def test_a_till_day_not_closed_is_named_by_its_terminal(self):
        opens = [dict(OPENINGS[1], custom_shift_start_on_terminal="Till C"),
                 dict(OPENINGS[2], custom_shift_start_on_terminal="Till B"),     # its closing Queued
                 OPENINGS[3]]                                     # no terminal on it: its profile
        f = flash(open_tills=fls.not_closed(opens, CLOSINGS, DAY))
        self.assertEqual([(r["store"], r["till"]) for r in f["open_tills"]], [(A, "A-2"), (B, "Till B"), (C, "Till C")])
        self.assertTrue(all("terminal" not in r for r in f["open_tills"]))     # only the table's own columns are written
        self.assertIn("Till B (", f["summary"])


class Summary(unittest.TestCase):
    def test_the_summary_says_the_day(self):
        s = flash()["summary"]
        self.assertTrue(s.startswith("Sales 4,300.00 KES in 3 stores (till 3,800.00, invoices 500.00): 86.7% of target"), s)
        self.assertIn("+50.9% on last year", s)
        self.assertTrue(s.endswith("A customer was named on 57.1% of till sales. 3 tills were not closed: A-2 (still open), "
                                   "B-1 (closing queued), C-1 (still open)."), s)

    def test_every_till_closed(self):
        s = flash(open_tills=[], invoice_rows=[], targets=[], ly_till_rows=[], ly_invoice_rows=[], sale_rows=[])["summary"]
        self.assertEqual(s, "Sales 3,800.00 KES in 3 stores. Every till was closed.")
        s = flash(open_tills=[], invoice_rows=[], targets=[], ly_till_rows=[], ly_invoice_rows=[])["summary"]
        self.assertEqual(s, "Sales 3,800.00 KES in 3 stores. A customer was named on 57.1% of till sales. "
                            "Every till was closed.")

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
        doc["open_tills"] = f["open_tills"]
        for k, col in (("hour_lines", "q1"), ("cashier_lines", "named")):     # a change only on a 0.2 table
            doc[k][0][col] += 1
            self.assertTrue(fls.changed(doc, f), k)
            doc[k][0][col] -= 1
        doc["capture"] += 1
        self.assertTrue(fls.changed(doc, f))

    def test_a_record_without_the_new_fields_is_no_change(self):
        # a retailer still on 0.1: its flash has no place for customers named or the till use board
        f = flash()
        doc = {k: (0 if v is None else v) for k, v in f.items() if not isinstance(v, list) and k != "capture"}
        doc.update({k: [{c: (0 if v is None else v) for c, v in r.items() if c != "capture"} for r in f[k]]
                    for k in ("store_lines", "till_lines", "tender_lines", "open_tills")})
        self.assertFalse(fls.changed(doc, f))
        doc["sales"] += 1
        self.assertTrue(fls.changed(doc, f))

    def test_a_record_of_an_earlier_version_is_not_written_again_for_fields_it_lacks(self):
        # a retailer still on 0.4: the flash's store lines have no place for what 0.5 says beside a share of 0%
        f = flash()
        self.assertTrue(any(r["compared"] for r in f["store_lines"]))
        doc = {k: (0 if v is None else v) for k, v in f.items() if not isinstance(v, list)}
        doc.update({k: [{c: (0 if v is None else v) for c, v in r.items() if c != "compared"} for r in f[k]] for k in fls.TABLES})
        self.assertFalse(fls.changed(doc, f))

    def test_the_version_rises_once_after_a_reopen(self):
        self.assertEqual(fls.next_version({"workflow_state": fls.REOPENED, "reopened": "1", "flash_version": 2}),
                         {"flash_version": 3, "reopened": 0})
        self.assertEqual(fls.next_version({"workflow_state": fls.REOPENED, "reopened": 0, "flash_version": 2}), {})
        # sent back to Draft by a step of the retailer's own: still the next version, never the approved one written over
        self.assertEqual(fls.next_version({"workflow_state": fls.DRAFT, "reopened": 1, "flash_version": 1}),
                         {"flash_version": 2, "reopened": 0})
        self.assertEqual(fls.next_version({"workflow_state": fls.DRAFT, "finished_as": "Approved", "reopened": 0, "flash_version": 1}),
                         {"flash_version": 2, "reopened": 0, "finished_as": ""})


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
