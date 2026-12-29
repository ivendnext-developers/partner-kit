"""S65's service against a stand-in retailer (``fakeshop.py``): a press checked by its signature; *Work out the safe*
adding the store's day up from its till days and closes (floats, pick-ups by their reason, counted cash, bankings, the
clerk's own lines kept; other stores, drafts and other days left out) and making one variance review per close with a
difference, straight to treasury above the store's limit; *Close the safe day* closing only a counted safe whose
difference has a reason; the banking's notes and coins, expected and hand-over; the audit's spot counts.

    python3 -m unittest discover -s samples/s65_cash_office/tests -p 'test_*.py'
"""

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import cof  # noqa: E402
from fakeshop import FakeShop  # noqa: E402

CONF = {f"PP_{k.upper()}_SECRET": f"{k}-secret" for k in app.KEYS}
DAY = "2026-12-09"


def body(name="SAFE-1", user="clerk@shop.example", doctype=None):
    return json.dumps({"point": "desk_action/1", "context": {
        "v": 1, "action": "x", "label": "x", "user": user, "lang": "en", "inputs": {}, "idempotency_key": "k",
        "records": [{"doctype": doctype or cof.SAFE, "name": name, "fields": {"name": name}}]}}).encode()


def signed(raw, secret, ts=None):
    ts = str(int(ts or time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}


def shop():
    """Westlands' 9 December: two tills each opened with a 5,000 float, three pick-ups (one cash out to a supplier is
    not one), Till 1 short 50, Till 2 over 600 (above the store's 500), M-Pesa and card counted right; yesterday's safe
    closed at 40,000; yesterday's banking of 30,000 handed over today; the clerk's petty cash of 200."""
    s = FakeShop()
    s.till_day("OPE-1", "Till 1", moves=[("Cash Out", "PICKUP", 10000.0), ("Cash Out", "PICKUP", 10000.0),
                                          ("Cash Out", "SUPPLIER", 300.0), ("Cash In", "SUPPLIER", 50.0)],
               close={"Cash": (12000.0, 11950.0), "M-Pesa": (30000.0, 30000.0), "Card": (8000.0, 8000.0)})
    s.till_day("OPE-2", "Till 2", moves=[("Cash Out", "PICKUP", 15000.0)],
               close={"Cash": (9000.0, 9600.0), "M-Pesa": (20000.0, 20000.0)})
    s.till_day("OPE-OTHER", "Other till", moves=[("Cash Out", "PICKUP", 999.0)], close={"Cash": (1.0, 2.0)})
    s.till_day("OPE-DRAFT", "Till 1", docstatus=0, close={"Cash": (1.0, 3.0)})
    s.till_day("OPE-OLD", "Till 1", day="2026-12-08", moves=[("Cash Out", "PICKUP", 777.0)],
               close={"Cash": (1.0, 4.0), "M-Pesa": (10.0, 10.0)})             # the closed day counted it
    s.till_day("OPE-NEXT", "Till 1", day="2026-12-20", close={"Cash": (1.0, 5.0)})   # after the safe day's date
    s.till_day("OPE-OPEN", "Till 2", float_=2000.0)                        # opened today, not closed yet
    s.opening_rows.append({"parent": "OPE-1", "mode_of_payment": "M-Pesa", "opening_amount": 1000.0})   # not cash
    s.modes.append({"name": "Voucher", "type": "Custom", "custom_counted": 1})
    s.denoms.append({"parent": "Voucher", "code": "V", "description": "Voucher 3", "value": 3.0})       # not cash
    s.record(cof.SAFE, "SAFE-0", store=s.store, date="2026-12-08", workflow_state=cof.S_CLOSED, counted=40000.0,
             to_bank=30000.0, lines=[{"kind": "Float issued", "source": "OPE-OLD", "source_row": ""},     # counted then
                                     {"kind": "Pick-up", "source": "OPE-OLD", "source_row": "OPE-OLD-m0"},
                                     {"kind": "Till close", "source": "OPE-OLD-CL", "source_row": ""}])
    s.record(cof.REV, "VAR-OLD", close="OPE-OLD-CL", route="Store", workflow_state=cof.R_ACC)
    s.record(cof.SAFE, "SAFE-00", store=s.store, date="2026-12-07", workflow_state=cof.S_CLOSED, counted=1.0)
    s.record(cof.BANK, "BANK-0", store=s.store, safe_day="SAFE-0", workflow_state=cof.B_HANDED, prepared=30000.0,
             handed_over_on=DAY, deposit_reference="DS-77")
    s.record(cof.BANK, "BANK-OTHER", store="Other - QS", workflow_state=cof.B_HANDED, prepared=111.0,
             handed_over_on=DAY)                                                    # another store's
    s.record(cof.BANK, "BANK-PREP", store=s.store, workflow_state=cof.B_PREP, prepared=222.0,
             handed_over_on=DAY)                                                    # not handed over yet
    s.safe_day(lines=[{"kind": "Petty cash", "note": "milk", "amount_in": 0, "amount_out": 200.0, "source": ""},
                      {"kind": "Till close", "till": "stale", "amount_in": 5.0, "amount_out": 0,
                       "source": "OLD-CL"}])
    return s


class Base(unittest.TestCase):
    def setUp(self):
        self.s = shop()
        self.svc = app.Service(CONF, self.s)

    def press(self, sub="safe", name="SAFE-1", doctype=None, secret=None, raw=None):
        raw = raw or body(name, doctype=doctype or getattr(cof, app.Service.DOCTYPE[sub]))
        return self.svc.handle("POST", f"/cof/{sub}", signed(raw, secret or f"{sub}-secret"), raw)

    def safe(self):
        return self.s.own[cof.SAFE]["SAFE-1"]


class SafeTest02(Base):
    """0.2: a safe day carrying the 0.2 fields reads the till's store
    expenses against the store's limit, never moves a review, and names the workflow's own steps."""

    def setUp(self):
        super().setUp()
        self.s.own[cof.BANK].pop("BANK-PREP")
        self.safe()[cof.SINCE_0_2] = 0                       # a 0.2 install's safe day carries the field
        self.s.warehouses[0]["pp_cof_expenses_above"] = 500.0
        for i, (opening, amount, typ) in enumerate((("OPE-1", 300.0, "Cleaning"), ("OPE-2", 350.0, "Fuel"),
                                                   ("OPE-OTHER", 999.0, "Fuel"), ("OPE-OLD", 777.0, "Fuel"))):
            self.s.expenses.append({"name": f"SEXP-{i}", "posting_date": DAY, "owner": f"cashier-{i}@shop.example",
                                    "expense_type": typ, "amount": amount, "pos_opening_entry": opening, "docstatus": 1})
        self.s.expenses.append({"name": "SEXP-OPEN", "posting_date": DAY, "owner": "x", "expense_type": "Fuel",
                                "amount": 80.0, "pos_opening_entry": "OPE-OPEN", "docstatus": 1})  # its till still trading
        self.s.expenses.append({"name": "SEXP-DRAFT", "posting_date": DAY, "owner": "x", "expense_type": "Fuel",
                                "amount": 50.0, "pos_opening_entry": "OPE-1", "docstatus": 0})

    def test_e1_the_till_expenses_of_its_till_days_against_the_store_limit(self):
        code, out = self.press()
        self.assertEqual(code, 200, out)
        d = self.safe()
        self.assertEqual([(x["expense"], x["expense_type"], x["amount"]) for x in d["expense_lines"]],
                         [("SEXP-0", "Cleaning", 300.0), ("SEXP-1", "Fuel", 350.0)])    # its till days, submitted only
        self.assertEqual((d["till_expenses"], d["expenses_limit"], d["expenses_over"]), (650.0, 500.0, 150.0))
        self.assertIn("over the store limit by 150.00", d["summary"])

    def test_e1c_a_one_retailer_service_starts_with_the_three_secrets_of_1_1(self):
        conf = {k: v for k, v in CONF.items() if k not in ("PP_CLOSE_SECRET", "PP_HANDOVER_SECRET")}
        svc = app.Service(conf, self.s)
        raw = body("SAFE-1")
        code, _ = svc.handle("POST", "/cof/close", signed(raw, ""), raw)     # no secret: nothing to check against
        self.assertEqual(code, 401)
        code, _ = svc.handle("POST", "/cof/safe", signed(raw, "safe-secret"), raw)
        self.assertEqual(code, 200)

    def test_e2_no_limit_no_over(self):
        self.s.warehouses[0]["pp_cof_expenses_above"] = 0
        self.press()
        self.assertEqual((self.safe()["till_expenses"], self.safe()["expenses_over"]), (650.0, 0.0))

    def test_e3_a_review_for_treasury_is_made_in_to_review_and_never_moved(self):
        self.press()
        self.press()
        revs = {r["close"]: r for r in self.s.own[cof.REV].values() if r["name"] != "VAR-OLD"}
        self.assertEqual({c: (r["route"], r["workflow_state"]) for c, r in revs.items()},
                         {"OPE-1-CL": ("Store", cof.R_OPEN), "OPE-2-CL": ("Treasury", cof.R_OPEN)})
        self.assertFalse([w for w in self.s.writes if w[0] == cof.REV])              # the store manager sends it
        self.assertFalse([b for _, b in self.s.inserts if "move" in b])

    def test_e4_the_words_name_what_close_still_needs_then_the_step(self):
        self.safe()["counted"] = 54300.0                     # 50 short of the expected
        code, out = self.press()
        words = out["message"]["body"]
        self.assertIn("Fill in Reason for the difference and Reason for the expenses (over the limit by 150.00)", words)
        self.assertIn("take the next step from Actions (Close the day)", words)
        self.safe().update(difference_reason="miscount", expense_reason="a broken fridge")
        code, out = self.press()
        self.assertTrue(out["message"]["body"].endswith("Take the next step from Actions (Close the day)."), out["message"]["body"])

    def test_e5_a_1_0_safe_day_reads_no_expense_and_writes_none(self):
        del self.safe()[cof.SINCE_0_2]
        self.press()
        self.assertFalse([r for r in self.s.reads if r[1] == "Store Expense"])
        self.assertNotIn("till_expenses", self.s.writes[-1][2])


    def test_e1b_an_expense_follows_its_tills_close(self):
        # the last closed day counted OPE-OLD's close (with no float line: a till opened with no cash); a till still
        # trading (OPE-OPEN) brings its expense with its close, on the day that counts it
        prev = self.s.own[cof.SAFE]["SAFE-0"]
        prev["lines"] = [x for x in prev["lines"] if x["kind"] != "Float issued"]
        self.press()
        self.assertEqual([x["expense"] for x in self.safe()["expense_lines"]], ["SEXP-0", "SEXP-1"])
        self.assertEqual(self.safe()["till_expenses"], 650.0)

    def test_e6_the_banking_names_hand_over_in_actions(self):
        self.safe()["counted"] = 54350.0
        self.safe()["workflow_state"] = cof.S_CLOSED          # closed by the workflow's step
        self.press()
        self.s.record(cof.BANK, "BANK-9", safe_day="SAFE-1", workflow_state=cof.B_PREP, notes=[])
        self.press("banking", "BANK-9")
        for r in self.s.own[cof.BANK]["BANK-9"]["notes"]:
            r["count"] = 1 if r["value"] == 1000.0 else 0
        code, out = self.press("banking", "BANK-9")
        self.assertIn("take the next step from Actions (Hand over)", out["message"]["body"])

    def test_e7_1_2_the_banking_asks_only_for_what_is_not_in(self):
        """The walk of 19 Dec (V4): the crew and the receipt typed before the work-out are not asked for again."""
        self.safe()["counted"] = 54350.0
        self.safe()["workflow_state"] = cof.S_CLOSED
        self.press()
        self.s.record(cof.BANK, "BANK-9", safe_day="SAFE-1", workflow_state=cof.B_PREP, notes=[], crew_name="R. Okafor",
                      crew_id="LSA-20417", handed_over_on=DAY, handed_over_at="16:45:00")
        self.press("banking", "BANK-9")
        for r in self.s.own[cof.BANK]["BANK-9"]["notes"]:
            r["count"] = 1 if r["value"] == 1000.0 else 0
        code, out = self.press("banking", "BANK-9")
        words = out["message"]["body"]
        self.assertIn("Fill in the signed receipt", words)
        self.assertTrue(words.endswith(", save, then take the next step from Actions (Hand over)."), words)
        self.assertNotIn("crew member's name", words)
        b = self.s.own[cof.BANK]["BANK-9"]
        self.assertEqual(b["notes_worked"], len(b["notes"]))           # Hand over's row count (1.2)
        self.s.own[cof.BANK]["BANK-9"]["receipt"] = "/private/files/r.pdf"
        code, out = self.press("banking", "BANK-9")
        words = out["message"]["body"]
        b = self.s.own[cof.BANK]["BANK-9"]
        if b["difference"]:            # one list: the reason is named with whatever else Hand over waits for
            self.assertTrue(words.endswith("Fill in the Reason for the difference, save, then take the next step from "
                                           "Actions (Hand over)."), words)
            b["difference_reason"] = "coins kept for change"
            code, out = self.press("banking", "BANK-9")
            words = out["message"]["body"]
        self.assertTrue(words.endswith("Take the next step from Actions (Hand over)."), words)
        b.update(receipt="", difference_reason="")
        code, out = self.press("banking", "BANK-9")
        if b["difference"]:
            self.assertIn("Fill in the signed receipt and the Reason for the difference, save", out["message"]["body"])

    def test_e10_1_2_one_retailer_starts_with_the_three_secrets_a_1_1_install_hands_back(self):
        conf = {"PP_BASE": "http://x", "PP_KEY": "k", "PP_SECRET": "s", "PP_SAFE_SECRET": "1", "PP_BANKING_SECRET": "2",
                "PP_AUDIT_SECRET": "3"}
        self.assertTrue(app.one_retailer(conf))
        self.assertFalse(app.one_retailer(dict(conf, PP_BANKING_SECRET="")))

    def test_e8_1_2_the_summary_states_the_over_and_the_line_names_who_paid(self):
        """V7: the summary stays on a closed day, so it says the over and no step; V6: each line keeps the cashier's
        user for its name."""
        self.press()
        self.assertIn("over the store limit by 150.00.", self.safe()["summary"])
        self.assertNotIn("say why", self.safe()["summary"])
        self.assertEqual([(x["cashier"], x["paid_by_user"]) for x in self.safe()["expense_lines"]],
                         [("cashier-0@shop.example",) * 2, ("cashier-1@shop.example",) * 2])

    def test_e9_1_2_the_first_safe_day_with_no_opening_asks_for_the_opening(self):
        """V3: on the store's first safe day a count with no Opening is told to type the Opening, not to explain the
        whole count; once typed, the words are the usual ones."""
        for n in ("SAFE-0", "SAFE-00"):
            self.s.own[cof.SAFE].pop(n)
        self.safe()["counted"] = 485.0
        code, out = self.press()
        words = out["message"]["body"]
        self.assertIn("This store's first safe day: type the Opening", words)
        self.assertNotIn("Fill in Reason for the difference", words)
        self.safe().update(difference_reason="the safe was empty before today")   # a truly empty safe: no loop
        code, out = self.press()
        self.assertNotIn("first safe day", out["message"]["body"])
        self.safe().update(opening=1234.0, difference_reason="")
        code, out = self.press()
        self.assertNotIn("first safe day", out["message"]["body"])


class SafeTest(Base):
    def test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line(self):
        code, out = self.press()
        self.assertEqual(code, 200, out)
        d = self.safe()
        got = sorted((x["kind"], x["till"], x["amount_in"], x["amount_out"]) for x in d["lines"])
        self.assertEqual(got, sorted([
            ("Float issued", "Till 1-T", 0.0, 5000.0), ("Float issued", "Till 2-T", 0.0, 5000.0),
            ("Float issued", "Till 2-T", 0.0, 2000.0),
            ("Pick-up", "Till 1-T", 10000.0, 0.0), ("Pick-up", "Till 1-T", 10000.0, 0.0),
            ("Pick-up", "Till 2-T", 15000.0, 0.0),
            ("Till close", "Till 1-T", 11950.0, 0.0), ("Till close", "Till 2-T", 9600.0, 0.0),
            ("Banking", "", 0.0, 30000.0), ("Banking", "", 0.0, 0.0), ("Petty cash", "", 0.0, 200.0)]))
        self.assertEqual((d["opening"], d["total_in"], d["total_out"], d["expected"]), (40000.0, 56550.0, 42200.0, 54350.0))
        self.assertEqual({m["mode_of_payment"]: (m["expected"], m["counted"], m["closes"]) for m in d["methods"]},
                         {"M-Pesa": (50000.0, 50000.0, 2), "Card": (8000.0, 8000.0, 1)})
        self.assertEqual((d["company"], d["currency"], d["worked_out_by"]), ("Quick Shop", "KES", "clerk@shop.example"))
        self.assertIn("Expected 54,350.00 (opening", out["message"]["body"])      # one word for money: the form's own sign
        self.assertIn("Count the safe", out["message"]["body"])

    def test_s1b_a_till_day_with_no_terminal_names_its_closes_lane(self):
        """The supermarket walk (COFDESKWALK 4): a float read the POS Profile beside its close's lane."""
        for o in self.s.openings:
            o["custom_active_pos_terminal"] = None           # the opening records no terminal; its close does
        self.press("safe")
        floats = sorted({x["till"] for x in self.safe()["lines"] if x["kind"] == "Float issued"})
        closes = sorted({x["till"] for x in self.safe()["lines"] if x["kind"] == "Till close"})
        self.assertLessEqual(set(closes), set(floats))       # each closed day's float names its close's lane
        self.assertEqual(sorted(set(floats) - set(closes)), ["Till 2"])   # a day not closed yet keeps its profile

    def test_s2_one_review_per_close_with_a_difference_the_large_one_to_treasury_and_never_twice(self):
        self.press()
        self.assertEqual({r["close"]: r["workflow_state"] for r in self.s.own[cof.REV].values() if r["name"] != "VAR-OLD"},
                         {"OPE-1-CL": cof.R_OPEN, "OPE-2-CL": cof.R_TREAS})      # moved by the first press itself
        self.press()
        revs = {r["close"]: r for r in self.s.own[cof.REV].values() if r["name"] != "VAR-OLD"}
        self.assertEqual(sorted(revs), ["OPE-1-CL", "OPE-2-CL"])
        self.assertEqual((revs["OPE-1-CL"]["route"], revs["OPE-1-CL"]["workflow_state"], revs["OPE-1-CL"]["difference"],
                          revs["OPE-1-CL"]["size"]), ("Store", cof.R_OPEN, -50.0, 50.0))
        self.assertEqual((revs["OPE-2-CL"]["route"], revs["OPE-2-CL"]["workflow_state"], revs["OPE-2-CL"]["size"]),
                         ("Treasury", cof.R_TREAS, 600.0))
        self.assertEqual((revs["OPE-2-CL"]["cashier"], revs["OPE-2-CL"]["store"], revs["OPE-2-CL"]["details"]),
                         ("cashier-2@shop.example", "Westlands - QS", "Cash +600.00"))
        self.assertEqual(len(self.s.inserts), 2)
        self.assertEqual({b.get("workflow_state") for _, b in self.s.inserts}, {None})       # made in To review
        self.assertEqual([(w[0], w[2]) for w in self.s.writes if w[0] == cof.REV], [(cof.REV, {"workflow_state": cof.R_TREAS})])
        self.assertEqual(sum(1 for x in self.safe()["lines"] if x["kind"] == "Petty cash"), 1)

    def test_s3_no_treasury_limit_keeps_every_review_with_the_store(self):
        self.s.warehouses[0]["pp_cof_treasury_above"] = 0
        self.press()
        self.assertEqual({r["route"] for r in self.s.own[cof.REV].values()}, {"Store"})

    def test_s4_close_needs_a_count_and_a_reason_for_a_difference_then_closes_once(self):
        code, out = self.press("close")
        self.assertEqual((out["message"]["level"], self.safe()["workflow_state"]), ("warning", cof.S_OPEN))
        self.assertIn("Count the safe", out["message"]["body"])
        self.safe().update(counted=54300.0)
        code, out = self.press("close")
        self.assertIn("short by 50.00", out["message"]["body"])
        self.assertEqual(self.safe()["workflow_state"], cof.S_OPEN)
        self.safe().update(difference_reason="a 50 note in the wrong bag")
        code, out = self.press("close")
        self.assertEqual((out.get("refresh"), self.safe()["workflow_state"]), (True, cof.S_CLOSED))
        self.assertEqual(out["message"]["body"], "Closed: counted 54,300.00, short by 50.00. To bank 54,300.00: press + "
                                                 "beside Banking at the top of this form.")   # KITAPPSOWED3
        self.assertEqual((self.safe()["difference"], self.safe()["to_bank"]), (-50.0, 54300.0))
        code, out = self.press("safe")
        self.assertEqual(out["message"]["body"], app.NOT_OPEN)

    def test_s4b_work_out_with_a_count_answers_in_one_line(self):
        """KITAPPSOWED3 (the walk of 14 Dec): Work out changed the figures with no word."""
        self.safe().update(counted=54350.0, float_kept=10000.0)
        code, out = self.press("safe")
        self.assertEqual((out.get("refresh"), out["message"]["body"]), (True, "Worked out: expected 54,350.00, counted "
                         "54,350.00, it adds up. To bank 44,350.00 (222.00 of it is bagged already) once you close the day."))

    def test_s5b_a_close_with_nothing_to_bank_says_so(self):
        self.safe().update(counted=54350.0, float_kept=54350.0)
        code, out = self.press("close")
        self.assertEqual(out["message"]["body"], "Closed: counted 54,350.00, it adds up. Nothing to bank.")

    def test_s5_a_count_that_adds_up_closes_without_a_reason_and_keeps_the_float(self):
        self.safe().update(counted=54350.0, float_kept=10000.0)
        code, out = self.press("close")
        self.assertEqual(self.safe()["workflow_state"], cof.S_CLOSED, out)
        self.assertEqual((self.safe()["difference"], self.safe()["to_bank"]), (0.0, 44350.0))
        self.assertIn("The count adds up", self.safe()["summary"])
        self.assertEqual((out.get("refresh"), out["message"]["body"]), (True, "Closed: counted 54,350.00, it adds up. To "
                         "bank 44,350.00: press + beside Banking at the top of this form."))

    def test_s6_the_first_safe_day_keeps_its_typed_opening(self):
        for n in ("SAFE-0", "SAFE-00"):
            self.s.own[cof.SAFE].pop(n)
        self.safe().update(opening=1234.0)
        self.press()
        self.assertEqual((self.safe()["opening"], self.safe()["expected"]), (1234.0, 15584.0))

    def test_s6b_an_earlier_safe_day_left_open_is_closed_first(self):
        self.s.own[cof.SAFE]["SAFE-0"]["workflow_state"] = cof.S_OPEN
        code, out = self.press()
        self.assertEqual(out["message"]["body"], app.EARLIER_OPEN.format("SAFE-0", "2026-12-08"))
        self.assertEqual((self.s.writes, self.s.inserts), ([], []))

    def test_s6c_a_close_or_hand_over_after_the_last_day_closed_is_counted_the_next_day(self):
        self.s.till_day("OPE-LATE", "Till 1", day="2026-12-08", float_=0.0, close={"Cash": (700.0, 700.0)})
        self.s.record(cof.BANK, "BANK-LATE", store=self.s.store, workflow_state=cof.B_HANDED, prepared=500.0,
                      handed_over_on="2026-12-08")
        self.press()
        got = {(x["kind"], x["source"]) for x in self.safe()["lines"]}
        self.assertIn(("Till close", "OPE-LATE-CL"), got)
        self.assertIn(("Banking", "BANK-LATE"), got)
        self.assertNotIn(("Till close", "OPE-OLD-CL"), got)                 # the closed day counted it
        self.assertEqual(self.safe()["expected"], 54350.0 + 700.0 - 500.0)

    def test_s6d_a_cash_in_with_a_ticked_reason_is_change_out_of_the_safe(self):
        self.s.moves.append({"name": "OPE-2-m9", "parent": "OPE-2", "transaction_type": "Cash In",
                             "reason_code": "PICKUP", "amount": 500.0})
        self.press()
        self.assertIn(("Float issued", 0.0, 500.0),
                      {(x["kind"], x["amount_in"], x["amount_out"]) for x in self.safe()["lines"]})
        self.assertEqual(self.safe()["expected"], 54350.0 - 500.0)

    def test_s6e_a_review_for_treasury_left_in_to_review_is_moved_there(self):
        self.s.record(cof.REV, "VAR-STUCK", close="OPE-2-CL", route="Treasury", workflow_state=cof.R_OPEN)
        self.press()
        self.assertEqual(self.s.own[cof.REV]["VAR-STUCK"]["workflow_state"], cof.R_TREAS)
        self.assertEqual([b["close"] for _, b in self.s.inserts], ["OPE-1-CL"])

    def test_s6f_past_the_presss_time_nothing_is_written(self):
        late, real = {"on": False}, self.s.rows

        def rows(doctype, *a, **k):                       # the last round's reads take the press past its time
            out = real(doctype, *a, **k)
            if doctype == "POS Closing Entry Detail":
                late["on"] = True
            return out
        self.s.rows = rows
        self.svc.clock = lambda: 99.0 if late["on"] else 0.0
        code, out = self.press()
        self.assertEqual(code, 502)
        self.assertEqual([w for w in self.s.writes if w[0] == cof.SAFE], [])

    def test_s7_an_edit_meanwhile_is_never_written_over(self):
        real = self.s.doc

        def doc(doctype, name, timeout=None):
            d = real(doctype, name)
            self.s.own[doctype][name]["modified"] = "someone-else"
            return d
        self.s.doc = doc
        code, out = self.press()
        self.assertEqual(out["message"]["body"], app.CHANGED)
        self.assertEqual([w for w in self.s.writes if w[0] == cof.SAFE], [])      # the reviews stand on their own

    def test_s8_the_reads_ask_only_for_the_tills_cash_records(self):
        self.press()
        types = {r[1] for r in self.s.reads}
        self.assertEqual(types, {cof.SAFE, cof.BANK, cof.REV, "POS Profile", "Warehouse", "Reason Code Master",
                                 "Mode of Payment", "POS Opening Entry", "POS Closing Entry", "POS Opening Entry Detail",
                                 "Cash In Out", "POS Closing Entry Detail", cof.SLINE})
        self.assertNotIn(("rows", "POS Invoice"), {r[:2] for r in self.s.reads})


class BankingTest(Base):
    def setUp(self):
        super().setUp()
        self.safe()["counted"] = 54350.0
        self.press("close")
        self.s.own[cof.BANK].pop("BANK-PREP")                # a bag of a day before would be off what this day has to bank
        self.s.record(cof.BANK, "BANK-1", store=self.s.store, safe_day="SAFE-1", workflow_state=cof.B_PREP, notes=[])

    def bank(self):
        return self.s.own[cof.BANK]["BANK-1"]

    def test_b1_from_an_open_safe_day_nothing_is_worked_out(self):
        self.s.own[cof.SAFE]["SAFE-1"]["workflow_state"] = cof.S_OPEN
        code, out = self.press("banking", "BANK-1")
        self.assertIn("Close safe day SAFE-1 first", out["message"]["body"])
        self.assertEqual([w for w in self.s.writes if w[0] == cof.BANK], [])

    def test_b2_the_notes_and_coins_then_the_count_and_the_expected(self):
        self.s.record(cof.BANK, "BANK-2", safe_day="SAFE-1", workflow_state=cof.B_PREP, prepared=4350.0)
        self.s.record(cof.BANK, "BANK-3", safe_day="SAFE-1", workflow_state=cof.B_CANC, prepared=999.0)
        self.press("banking", "BANK-1")
        b = self.bank()
        self.assertEqual([(r["denomination"], r["value"], r["count"]) for r in b["notes"]][:2],
                         [("KES 1000", 1000.0, 0), ("KES 500", 500.0, 0)])
        self.assertEqual((b["expected"], b["prepared"], b["store"]), (50000.0, 0.0, "Westlands - QS"))
        for r in b["notes"]:
            r["count"] = {1000.0: 49, 500.0: 1, 200.0: 2, 100.0: 1}.get(r["value"], 0)
        code, out = self.press("banking", "BANK-1")
        self.assertEqual((self.bank()["prepared"], self.bank()["difference"]), (50000.0, 0.0))
        self.assertIn("prepared 50,000.00 in 4 kinds of notes and coins.", self.bank()["summary"])
        self.assertEqual(out, {"refresh": True})

    def test_b2b_hand_over_before_any_count_is_refused_and_the_first_press_asks_for_the_counts(self):
        code, out = self.press("banking", "BANK-1")
        self.assertIn("Type the count of each note and coin, save, then press Work out the banking again",
                      out["message"]["body"])
        self.assertNotIn("short", out["message"]["body"])
        code, out = self.press("handover", "BANK-1")
        self.assertIn("Type the count of each note and coin", out["message"]["body"])
        self.assertEqual(self.bank()["workflow_state"], cof.B_PREP)
        self.assertNotIn("Voucher 3", [r["denomination"] for r in self.bank()["notes"]])

    def test_b3_hand_over_needs_the_crew_the_time_and_the_signed_receipt(self):
        self.press("banking", "BANK-1")
        for r in self.bank()["notes"]:
            r["count"] = 54 if r["value"] == 1000.0 else 0
        code, out = self.press("handover", "BANK-1")
        self.assertIn("the crew member's name, their ID, the date, the time and the signed receipt", out["message"]["body"])
        self.bank().update(crew_name="J. Otieno", crew_id="ID 2231", handed_over_on="2026-12-10",
                           handed_over_at="09:15:00", receipt="/private/files/receipt.pdf")
        code, out = self.press("handover", "BANK-1")
        self.assertIn("short by 350.00", out["message"]["body"])
        self.assertEqual(self.bank()["workflow_state"], cof.B_PREP)
        self.bank()["difference_reason"] = "coins kept for change"
        code, out = self.press("handover", "BANK-1")
        self.assertEqual((self.bank()["workflow_state"], out["message"]["level"]), (cof.B_HANDED, "success"))
        code, out = self.press("banking", "BANK-1")
        self.assertEqual(out["message"]["body"], app.NOT_PREPARED)

    def test_b4_a_handed_over_banking_is_on_the_next_safe_day(self):
        self.press("banking", "BANK-1")
        for r in self.bank()["notes"]:
            r["count"] = 54 if r["value"] == 1000.0 else (3 if r["value"] == 100.0 else (1 if r["value"] == 50.0 else 0))
        self.bank().update(crew_name="J", crew_id="1", handed_over_on="2026-12-10", handed_over_at="09:00:00",
                           receipt="/f.pdf")
        self.press("handover", "BANK-1")
        self.s.record(cof.SAFE, "SAFE-2", store=self.s.store, date="2026-12-10", workflow_state=cof.S_OPEN, lines=[])
        self.press("safe", "SAFE-2")
        d = self.s.own[cof.SAFE]["SAFE-2"]
        self.assertEqual((d["opening"], [(x["kind"], x["amount_out"], x["note"]) for x in d["lines"]]),
                         (54350.0, [("Banking", 54350.0, "")]))


class AuditTest(Base):
    def test_a1_the_days_spot_counts_and_the_safes_expected(self):
        self.s.spot = [{"name": "sc1", "pos_opening_entry": "OPE-1", "counted_amount": 14900.0,
                        "expected_amount": 15000.0, "counted_by": "mgr@shop.example", "counted_at": "2026-12-09 12:00:00"},
                       {"name": "sc2", "pos_opening_entry": "OPE-OTHER", "counted_amount": 1.0, "expected_amount": 0.0,
                        "counted_by": "x", "counted_at": "2026-12-09 12:00:00"},
                       {"name": "sc3", "pos_opening_entry": "OPE-OLD", "counted_amount": 1.0, "expected_amount": 0.0,
                        "counted_by": "x", "counted_at": "2026-12-08 12:00:00"}]
        self.press()
        self.s.record(cof.AUDIT, "AUDIT-1", store=self.s.store, date=DAY, kind="Spot", safe_counted=54000.0)
        code, out = self.press("audit", "AUDIT-1")
        a = self.s.own[cof.AUDIT]["AUDIT-1"]
        self.assertEqual([(t["till"], t["difference"], t["counted_by"]) for t in a["tills"]],
                         [("Till 1-T", -100.0, "mgr@shop.example")])
        self.assertEqual((a["safe_expected"], a["safe_difference"], a["tills_difference"]), (54350.0, -350.0, -100.0))
        self.assertIn("The safe is short by 350.00", out["message"]["body"])


class CallTest(Base):
    def test_c1_each_button_takes_only_its_own_secret_and_a_bad_signature_is_refused(self):
        self.assertEqual(self.press("safe", secret="close-secret")[0], 401)
        raw = body()
        h = signed(raw, "safe-secret", ts=time.time() - 3600)
        self.assertEqual(self.svc.handle("POST", "/cof/safe", h, raw)[0], 401)
        self.assertEqual(self.s.reads, [])
        self.assertEqual(self.press("safe")[0], 200)

    def test_c2_a_record_of_another_type_is_refused_before_anything_is_read(self):
        code, out = self.press("banking", "SAFE-1", doctype=cof.SAFE)
        self.assertEqual(code, 400)
        self.assertEqual(self.s.reads, [])

    def test_c3_the_apps_user_refused_by_the_site_is_said_in_words(self):
        self.s.refuse = (403, "PermissionError")
        code, out = self.press()
        self.assertEqual((code, out["message"]["body"]), (200, app.REFUSED))

    def test_c4_another_417_is_not_called_a_rights_problem(self):
        self.s.refuse = (417, "ValidationError")
        self.assertEqual(self.press()[0], 502)

    def test_c5_a_test_call_runs_nothing(self):
        raw = body()
        h = dict(signed(raw, "safe-secret"), **{"X-iVendNext-Test": "1"})
        self.assertEqual(self.svc.handle("POST", "/cof/safe", h, raw), (200, {"test": "ok", "point": "safe"}))
        self.assertEqual(self.s.reads, [])

    def test_c6_health_and_an_unknown_route(self):
        self.assertEqual(self.svc.handle("GET", "/health", {}, b""), (200, {"ok": 1}))
        self.assertEqual(self.svc.handle("POST", "/", {}, b"")[0], 404)


if __name__ == "__main__":
    unittest.main()
