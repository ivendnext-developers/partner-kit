"""S61's service against a stand-in retailer (``fakeshop.py``): a press checked by its signature, *Work out the payout*
writing exactly the lines owed (till sales and Desk invoices, returns off, the till day's combined invoice and other
companies, drafts and later days left out, lines another payout holds left out, a sale cancelled after its payout taken
back once, at most 500 lines), and *Pay this payout* marking the payout paid only after every line is checked again.

    python3 -m unittest discover -s samples/s61_consignment_payouts/tests -p 'test_*.py'
"""

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import consign  # noqa: E402
from fakeshop import FakeShop  # noqa: E402

CONF = {"PP_WORK_SECRET": "w-secret", "PP_PAY_SECRET": "p-secret", "PP_OWE_SECRET": "o-secret", "PP_PAYING_SECRET": "h-secret"}
ITEM = "pp_csg_"


def body(name="CSG-P-00001", user="back@shop.example", doctype=None):
    return json.dumps({"point": "desk_action/1", "context": {
        "v": 1, "action": "x", "label": "x", "user": user, "lang": "en", "inputs": {}, "idempotency_key": "k",
        "records": [{"doctype": doctype or consign.PAYOUT, "name": name, "fields": {"name": name}}]}}).encode()


def signed(raw, secret, ts=None):
    ts = str(int(ts or time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}


def shop():
    """Consignor C1 at 40% since 1 October, items A and B (B at 60% of its own), C1's sales, and one item of another consignor."""
    s = FakeShop()
    s.consignors = {"C1": {"share": 40, "since": "2026-10-01"}, "C2": {"share": 50, "since": "2026-10-01"}}
    s.items = [{"name": "A", "item_name": "Coat", ITEM + "consignor": "C1", ITEM + "share": 0},
               {"name": "B", "item_name": "Bag", ITEM + "consignor": "C1", ITEM + "share": 60},
               {"name": "Z", "item_name": "Lamp", ITEM + "consignor": "C2", ITEM + "share": 0}]
    s.sale("POS Invoice", "PSI-1", [("pl1", "A", 100.0), ("pl2", "Z", 80.0)], day="2026-10-02")
    s.sale("POS Invoice", "PSI-2", [("pl3", "B", 50.0)], day="2026-10-03")
    s.sale("POS Invoice", "PSI-R", [("pl4", "A", -25.0)], day="2026-10-04", is_return=1)
    s.sale("Sales Invoice", "SI-1", [("sl1", "A", 10.0)], day="2026-10-05")                      # a Desk invoice
    s.sale("Sales Invoice", "SI-CONS", [("sl2", "A", 100.0)], day="2026-10-02", consolidated=1)  # the till day's
    s.sale("POS Invoice", "PSI-OTHER", [("pl5", "A", 70.0)], company="Other Co")
    s.sale("POS Invoice", "PSI-DRAFT", [("pl6", "A", 70.0)], docstatus=0)
    s.sale("POS Invoice", "PSI-LATE", [("pl7", "A", 70.0)], day="2026-11-05")
    s.sale("POS Invoice", "PSI-EARLY", [("pl8", "A", 70.0)], day="2026-09-20")                # before Consigned since
    s.payout("CSG-P-00001")
    return s


def by_name(app, real):
    """A site's list reads once the app's role has lost *Read* on Item: 200, each item by its name and a few words, through the service's own door."""
    def rows(doctype, fields, *a, **k):
        got = real(doctype, fields, *a, **k)
        if doctype != "Item":
            return got
        with unittest.mock.patch.object(app.Tenant, "_data", return_value=[{f: r[f] for f in ("name", "item_name", "item_group") if f in r} for r in got]):
            return app.Tenant("https://x.example", "k", "s").rows(doctype, fields, [])
    return rows


class OweTest(unittest.TestCase):
    """*Work out a payout* on a consignor (CSGOWEDDOOR, the supermarket walk of 10 Dec): what Kiambu Hills Honey is owed."""

    def setUp(self):
        self.s = shop()
        del self.s.payouts["CSG-P-00001"]
        self.svc = app.Service(CONF, self.s)

    def tearDown(self):
        consign.use_prefix("PP CSG")

    def owe(self, name="C1", secret="o-secret"):
        raw = body(name, doctype=consign.CONSIGNOR)
        return self.svc.handle("POST", "/csg/owe", signed(raw, secret), raw)

    def test_o0_a_list_without_a_field_that_was_asked_for_is_a_right_lost(self):
        """What a site answers an app whose role has lost *Read* on Item: 200, the names, and no error."""
        door, names = app.Tenant("https://x.example", "k", "s"), [{"name": "A", "item_name": "A"}]
        with unittest.mock.patch.object(app.Tenant, "_data", return_value=names):
            self.assertEqual(door.rows("Item", ["name", "item_name"], []), names)
            with self.assertRaises(app.TenantError) as e:
                door.rows("Item", ["name", "pp_csg_share"], [])
        self.assertEqual(e.exception.code, 403)

    def test_o1_a_consignor_with_no_draft_gets_one_worked_out_and_opened(self):
        code, out = self.owe()
        self.assertEqual(code, 200, out)
        (name,) = self.s.payouts
        p = self.s.payouts[name]
        self.assertEqual((p["consignor"], p["company"], p["sales_total"], p["payout_total"]), ("C1", "Shop Co", 205.0, 92.0))   # up to today: 5 Nov too
        self.assertTrue(out["refresh"])                    # the consignor shows the figures; no open_record (a presser may
        self.assertNotIn("open_record", out)               # not read payouts: the site would refuse the whole answer)
        c = self.s.consignors["C1"]
        self.assertEqual((c["owed_sales"], c["owed"], c["owed_payout"]), (205.0, 92.0, name))
        self.assertEqual(out["message"]["body"], f"Owed 92.00 USD on 205.00 USD sold since the last payout, up to "
                                                 f"{app.datetime.date.today().day} {app.datetime.date.today().strftime('%b')} "
                                                 f"{app.datetime.date.today().year}. Payout {name} is a draft: whoever pays consignors finds it under Payouts on this form.")
        self.assertLessEqual(len(out["message"]["body"]), 280)
        self.assertNotIn("workflow_state", [k for _, _, b in self.s.writes for k in b])   # nothing paid or booked

    def test_o2_a_consignors_draft_is_worked_out_again_never_a_second(self):
        self.s.payout("CSG-P-00007", up_to="2026-10-31")
        code, out = self.owe()
        self.assertEqual((list(self.s.payouts), self.s.consignors["C1"]["owed_payout"]), (["CSG-P-00007"], "CSG-P-00007"))
        self.assertFalse([w for w in self.s.writes if w[0] == "insert"])

    def test_o3_a_new_payout_takes_the_company_of_the_consignors_last_payout(self):
        self.s.payout("CSG-P-00005", company="Other Co", state=consign.PAID, creation="2026-10-01 09:00:00")
        self.owe()
        (ins,) = [w for w in self.s.writes if w[0] == "insert"]
        self.assertEqual(ins[2]["company"], "Other Co")

    def test_o4_no_default_company_says_where_to_make_it(self):
        self.s.default_company = ""
        code, out = self.owe()
        self.assertEqual((code, out["message"]["body"]), (200, app.NO_COMPANY))
        self.assertEqual(self.s.payouts, {})

    def test_o5_an_unknown_consignor_and_a_wrong_signature(self):
        self.assertEqual(self.owe("NOPE")[1]["message"]["body"], app.GONE_CONSIGNOR)
        self.assertEqual(self.owe(secret="w-secret")[0], 401)
        raw = body("CSG-P-1")                               # a payout sent to the consignor's button
        self.assertEqual(self.svc.handle("POST", "/csg/owe", signed(raw, "o-secret"), raw)[0], 400)

    def test_o7_paying_the_payout_clears_the_consignors_owed_figures(self):
        code, out = self.owe()
        name = self.s.consignors["C1"]["owed_payout"]
        self.s.payouts[name].update(paid_with="Cash", paid_on="2026-12-14")
        raw = body(name)
        code, out = self.svc.handle("POST", "/csg/pay", signed(raw, "p-secret"), raw)
        self.assertEqual(self.s.payouts[name]["workflow_state"], consign.PAID, out)
        c = self.s.consignors["C1"]
        self.assertEqual((c["owed"], c["owed_sales"], c["owed_payout"]), (0, 0, ""))

    def test_o8_a_back_office_draft_keeps_its_date_and_the_words_say_it(self):
        self.s.payout("CSG-P-00007", up_to="2026-10-31")
        code, out = self.owe()
        self.assertIn("up to 31 Oct 2026", out["message"]["body"])
        self.assertEqual(self.s.consignors["C1"]["owed_on"], "2026-10-31")

    def test_o10_a_press_gives_consignors_saved_before_1_2_1_their_list_share(self):
        self.s.consignors["C2"]["share"] = 50
        self.owe()
        self.assertEqual(self.s.consignors["C2"].get("share_shown"), 50)

    def test_o9_nothing_owed_says_so(self):
        self.s.items = [i for i in self.s.items if i["name"] == "Z"]      # C1 has no item left
        code, out = self.owe()
        self.assertTrue(out["message"]["body"].startswith("Nothing owed"), out)

    def test_o6_a_work_out_that_cannot_run_writes_nothing_on_the_consignor(self):
        self.s.payout("CSG-P-00007")
        self.s.payout("CSG-P-00008")                       # two drafts: the work-out refuses, as on the payout
        code, out = self.owe()
        self.assertEqual(out["message"]["level"], "warning")
        self.assertNotIn("owed", self.s.consignors["C1"])


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.s = shop()
        self.svc = app.Service(CONF, self.s)

    def tearDown(self):
        consign.use_prefix("PP CSG")

    def press(self, sub="work", name="CSG-P-00001", secret=None, user="back@shop.example"):
        raw = body(name, user)
        return self.svc.handle("POST", f"/csg/{sub}", signed(raw, secret or CONF[f"PP_{sub.upper()}_SECRET"]), raw)

    def paid_ready(self, name="CSG-P-00001"):
        self.s.payouts[name].update(paid_with="Cash", paid_on="2026-10-31")

    def lines(self, name="CSG-P-00001"):
        return {r["sale_line"]: (r["kind"], round(r["sale_amount"], 2), r["share"], round(r["payout"], 2))
                for r in self.s.payouts[name]["lines"]}

    def test_s1_work_out_writes_the_owed_lines_and_totals(self):
        code, out = self.press()
        self.assertEqual(code, 200, out)
        self.assertEqual(self.lines(), {
            "pl1": ("Sale", 100.0, 40, 40.0),                 # a till sale at the consignor's 40%
            "pl3": ("Sale", 50.0, 60, 30.0),                  # the item's own 60%
            "pl4": ("Return", -25.0, 40, -10.0),              # a till return, negative
            "sl1": ("Sale", 10.0, 40, 4.0)})                  # a Desk invoice
        p = self.s.payouts["CSG-P-00001"]
        self.assertEqual((p["sales_total"], p["payout_total"], p["worked_out_by"]), (135.0, 64.0, "back@shop.example"))
        self.assertEqual(p["summary"], "4 lines: 3 sales, 1 return. Sold for 135.00 USD; the consignor's share 64.00 USD.")
        self.assertEqual(out["message"]["body"], p["summary"])
        self.assertTrue(out["refresh"])
        self.assertEqual([r["sale_line"] for r in p["lines"]], ["pl1", "pl3", "pl4", "sl1"])   # oldest first

    def test_s2_the_reads_ask_only_for_the_consignors_items_and_submitted_or_cancelled_sales(self):
        self.press()
        heads = [r for r in self.s.reads if r[0] == "rows" and r[1] in ("POS Invoice", "Sales Invoice")]
        self.assertEqual({r[1] for r in heads}, {"POS Invoice", "Sales Invoice"})
        self.assertTrue(any("is_consolidated" in r[2] for r in heads if r[1] == "Sales Invoice"))
        self.assertNotIn(("rows", consign.CONSIGNOR, ("name", "consignor_name", "phone", "email"), None), self.s.reads)
        self.assertIn(("rows", consign.CONSIGNOR, ("name", "share", "since", "terms", "supplier"), None), self.s.reads)   # never the name or contact

    def test_s3_a_line_another_payout_holds_is_left_and_a_cancelled_payouts_is_taken(self):
        self.s.payout("CSG-P-00010", consignor="C2", lines=[{"sale_line": "pl1", "sale_type": "POS Invoice", "payout": 40}])
        self.s.payout("CSG-P-00011", state=consign.CANCELLED, lines=[{"sale_line": "pl3", "sale_type": "POS Invoice", "payout": 30}])
        self.press()
        self.assertEqual(sorted(self.lines()), ["pl3", "pl4", "sl1"])     # held by another consignor's draft: left

    def test_s4_pay_marks_it_paid_once_every_line_is_checked(self):
        self.press()
        self.paid_ready()
        n = len(self.s.writes)
        code, out = self.press("pay", user="boss@shop.example")
        self.assertEqual(code, 200)
        self.assertIn("Paid: 64.00 USD", out["message"]["body"])
        self.assertEqual(self.s.writes[n:n + 2], [(consign.PAYOUT, "CSG-P-00001", {"checked_move": "Paid",
                                                                             "paid_by": "boss@shop.example", "lines_paid": 4,
                                                                             "settled_to": "2026-10-31"}),
                                                  (consign.PAYOUT, "CSG-P-00001", {"workflow_state": consign.PAID,
                                                                             "paid_by": "boss@shop.example", "lines_paid": 4,
                                                                             "settled_to": "2026-10-31",
                                                                             "checked_move": None})])   # the mark, then the step
        self.assertEqual([w[:2] for w in self.s.writes[n + 2:]], [(consign.CONSIGNOR, "C1")])    # its owed figures cleared
        self.s.payout("CSG-P-00002")
        self.press(name="CSG-P-00002")
        self.assertEqual(self.lines("CSG-P-00002"), {})                       # nothing is ever paid twice
        self.assertIn("Nothing owed", self.s.payouts["CSG-P-00002"]["summary"])

    def test_s5_pay_refuses_without_how_and_when_it_was_paid(self):
        self.press()
        for fill in ({}, {"paid_with": "Cash"}, {"paid_on": "2026-10-31"}):
            self.s.payouts["CSG-P-00001"].update(dict({"paid_with": None, "paid_on": None}, **fill))
            n = len(self.s.writes)
            out = self.press("pay")[1]
            self.assertIn("Fill Paid with and Paid on first", out["message"]["body"])
            self.assertEqual(len(self.s.writes), n)

    def test_s6_pay_refuses_while_the_lock_is_off(self):
        self.press()
        self.paid_ready()
        for rule in ({"enabled": 0, "mode": "refuse"}, {"enabled": 1, "mode": "flag"}, None):
            self.s.rules = [dict({"name": "R1", "rule_name": consign.LOCK_RULE}, **rule)] if rule else []
            out = self.press("pay")[1]
            self.assertIn(f"Switch on the rule {consign.LOCK_RULE}", out["message"]["body"], rule)
        self.assertEqual(self.s.payouts["CSG-P-00001"]["workflow_state"], consign.DRAFT)

    def test_s7_pay_refuses_a_line_edited_by_hand_or_a_total_that_is_not_the_sum(self):
        self.press()
        self.paid_ready()
        base = json.loads(json.dumps(self.s.payouts["CSG-P-00001"]))
        for field, value, words in (("payout", 99.0, "A line has changed"), ("share", 90, "A line has changed"),
                                    ("kind", "Return", "A line has changed"), ("sale_line", "zz", "no longer owed")):
            self.s.payouts["CSG-P-00001"] = json.loads(json.dumps(base))
            self.s.payouts["CSG-P-00001"]["lines"][0][field] = value
            self.assertIn(words, self.press("pay")[1]["message"]["body"], field)
        self.s.payouts["CSG-P-00001"] = json.loads(json.dumps(base))
        self.s.payouts["CSG-P-00001"]["payout_total"] = 65.0
        self.assertIn("not the sums of its lines", self.press("pay")[1]["message"]["body"])
        self.s.payouts["CSG-P-00001"] = json.loads(json.dumps(base))
        self.s.payouts["CSG-P-00001"]["sales_total"] = 999.0
        self.assertIn("not the sums of its lines", self.press("pay")[1]["message"]["body"])
        self.s.payouts["CSG-P-00001"] = json.loads(json.dumps(base))
        self.s.payouts["CSG-P-00001"]["lines"].append(dict(base["lines"][0]))
        self.assertIn("on this payout twice", self.press("pay")[1]["message"]["body"])
        self.assertEqual(self.s.payouts["CSG-P-00001"]["workflow_state"], consign.DRAFT)

    def test_s8_a_copied_payout_refuses_both_pays_until_one_is_dropped(self):
        self.press()
        self.paid_ready()
        self.s.payout("CSG-P-00001-copy", lines=self.s.payouts["CSG-P-00001"]["lines"], payout_total=64.0, sales_total=135.0,
                      paid_with="Cash", paid_on="2026-10-31")
        for name, other in (("CSG-P-00001", "CSG-P-00001-copy"), ("CSG-P-00001-copy", "CSG-P-00001")):
            self.assertIn(f"Payout {other} for this consignor is not paid yet", self.press("pay", name=name)[1]["message"]["body"])
        self.s.payouts["CSG-P-00001-copy"]["workflow_state"] = consign.CANCELLED      # Drop
        self.assertIn("Paid:", self.press("pay")[1]["message"]["body"])

    def test_s9_a_paid_payout_cancelled_frees_its_lines(self):
        self.press()
        self.paid_ready()
        self.press("pay")
        self.s.payouts["CSG-P-00001"]["workflow_state"] = consign.CANCELLED      # the workflow's Cancel, Accounts Manager
        self.s.payout("CSG-P-00002")
        self.press(name="CSG-P-00002")
        self.assertEqual(sorted(self.lines("CSG-P-00002")), ["pl1", "pl3", "pl4", "sl1"])

    def test_s10_a_sale_cancelled_after_its_payout_was_paid_is_taken_back_once(self):
        self.press()
        self.paid_ready()
        self.press("pay")
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == "PSI-2")["docstatus"] = 2
        self.s.payout("CSG-P-00002")
        self.press(name="CSG-P-00002")
        self.assertEqual(self.lines("CSG-P-00002"), {"pl3/1": ("Taken back", -50.0, 60, -30.0)})
        self.assertEqual(self.s.payouts["CSG-P-00002"]["payout_total"], -30.0)
        self.assertIn("1 line: 1 paid sale taken back. Sold for -50.00", self.s.payouts["CSG-P-00002"]["summary"])
        self.assertIn("set Sales up to later and work it out again", self.s.payouts["CSG-P-00002"]["summary"])
        self.s.payouts["CSG-P-00002"].update(paid_with="Cash", paid_on="2026-10-31")
        self.assertIn("returned is more than the sales", self.press("pay", name="CSG-P-00002")[1]["message"]["body"])
        self.s.payout("CSG-P-00003")                                             # one draft a consignor
        self.assertIn("Payout CSG-P-00002 for this consignor is not paid yet", self.press(name="CSG-P-00003")[1]["message"]["body"])
        self.assertEqual(self.lines("CSG-P-00003"), {})

    def test_s21_a_take_back_paid_then_its_payout_cancelled_is_corrected_once(self):
        self.press()
        self.paid_ready()
        self.press("pay")                                                        # 00001 pays pl3 (30)
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == "PSI-2")["docstatus"] = 2
        self.s.sale("POS Invoice", "PSI-NEW", [("pl9", "B", 100.0)], day="2026-10-20")
        self.s.payout("CSG-P-00002")
        self.press(name="CSG-P-00002")                                           # the take-back and a new sale
        self.assertEqual(self.lines("CSG-P-00002"), {"pl3/1": ("Taken back", -50.0, 60, -30.0), "pl9": ("Sale", 100.0, 60, 60.0)})
        self.s.payouts["CSG-P-00002"].update(paid_with="Cash", paid_on="2026-10-31")
        self.assertIn("Paid:", self.press("pay", name="CSG-P-00002")[1]["message"]["body"])
        self.s.payouts["CSG-P-00001"]["workflow_state"] = consign.CANCELLED      # 00001 was never really paid
        self.s.payout("CSG-P-00003")
        self.press(name="CSG-P-00003")
        self.assertEqual(self.lines("CSG-P-00003"), {"pl1": ("Sale", 100.0, 40, 40.0), "pl4": ("Return", -25.0, 40, -10.0),
                                                     "sl1": ("Sale", 10.0, 40, 4.0),
                                                     "pl3/1": ("Correction", 50.0, 60, 30.0)})   # the -30 given back

    def test_s22_after_an_item_moves_its_paid_sale_is_taken_back_from_the_consignor_who_was_paid(self):
        self.press()
        self.paid_ready()
        self.press("pay")                                                        # C1 paid 30 on the bag (pl3)
        self.s.items[1][ITEM + "consignor"] = "C2"
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == "PSI-2")["docstatus"] = 2
        self.s.payout("CSG-P-00007", consignor="C2")
        self.press(name="CSG-P-00007")
        self.assertEqual(self.lines("CSG-P-00007"), {"pl2": ("Sale", 80.0, 50, 40.0)})   # C2's lamp only: never the bag's
        self.s.payout("CSG-P-00008")
        self.press(name="CSG-P-00008")
        self.assertEqual(self.lines("CSG-P-00008"), {"pl3/1": ("Taken back", -50.0, 60, -30.0)})

    def test_s22b_a_paid_payout_of_another_company_is_never_settled_here(self):
        self.press()
        self.paid_ready()
        self.press("pay")
        self.s.payouts["CSG-P-00001"]["company"] = "Other Co"                    # paid in another company
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == "PSI-2")["docstatus"] = 2
        self.s.payout("CSG-P-00008")
        self.press(name="CSG-P-00008")
        self.assertNotIn("pl3/1", self.lines("CSG-P-00008"))

    def test_s25_the_kept_lines_never_stick_below_zero(self):
        s = self.s
        s.items.append({"name": "M", "item_name": "Many", ITEM + "consignor": "C1", ITEM + "share": 0})
        s.sale("POS Invoice", "PSI-BIG", [("big", "M", -6000.0)], day="2026-10-01", is_return=1)
        for i in range(600):
            s.sale("POS Invoice", f"PSI-M{i:03}", [(f"m{i:03}", "M", 10.0)], day="2026-10-02")
        self.press()
        rows = s.payouts["CSG-P-00001"]["lines"]
        self.assertGreater(len(rows), 500)
        self.assertGreaterEqual(s.payouts["CSG-P-00001"]["payout_total"], 0)

    def test_s23_a_paid_line_moved_to_another_consignor_is_never_paid_again(self):
        self.press()
        self.paid_ready()
        self.press("pay")
        self.s.items[1][ITEM + "consignor"] = "C2"
        self.s.payout("CSG-P-00007", consignor="C2")
        self.press(name="CSG-P-00007")
        self.assertEqual(self.lines("CSG-P-00007"), {"pl2": ("Sale", 80.0, 50, 40.0)})   # the bag's pl3 is on C1's paid payout

    def test_s11_a_sale_cancelled_before_pay_stops_the_pay(self):
        self.press()
        self.paid_ready()
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == "PSI-2")["docstatus"] = 2
        self.assertIn("no longer owed", self.press("pay")[1]["message"]["body"])

    def test_s12_at_most_500_lines_oldest_first_and_the_rest_wait(self):
        s = self.s
        s.items.append({"name": "M", "item_name": "Many", ITEM + "consignor": "C1", ITEM + "share": 0})
        for i in range(501):
            s.sale("POS Invoice", f"PSI-M{i:03}", [(f"m{i:03}", "M", 1.0)], day="2026-10-01")
        self.press()
        rows = s.payouts["CSG-P-00001"]["lines"]
        self.assertEqual(len(rows), 500)
        self.assertEqual(rows[0]["sale_line"], "m000")
        self.assertIn("5 more lines wait for the next payout", s.payouts["CSG-P-00001"]["summary"])

    def test_s24_pay_refuses_a_line_another_consignors_payout_took_meanwhile(self):
        self.press()
        self.paid_ready()
        self.s.payout("CSG-P-00012", consignor="C2", lines=[{"sale_line": "pl1", "sale_type": "POS Invoice", "payout": 40}])
        self.assertIn("also on payout CSG-P-00012", self.press("pay")[1]["message"]["body"])
        self.assertEqual(self.s.payouts["CSG-P-00001"]["workflow_state"], consign.DRAFT)

    def test_s26_a_paid_payout_whose_lines_changed_stops_every_work_out_and_pay(self):
        self.press()
        self.paid_ready()
        self.press("pay")
        self.assertEqual(self.s.payouts["CSG-P-00001"]["lines_paid"], 4)
        self.s.payouts["CSG-P-00001"]["lines"].pop()                            # a line removed after it was paid
        self.s.payout("CSG-P-00002")
        out = self.press(name="CSG-P-00002")[1]["message"]["body"]
        self.assertIn("Paid payout CSG-P-00001 no longer has the lines it was paid with", out)
        self.assertEqual(self.lines("CSG-P-00002"), {})

    def test_s27_an_exchange_in_one_invoice_pays_the_sale_and_takes_off_the_return(self):
        self.s.sale("POS Invoice", "PSI-EX", [("ex1", "A", 60.0), ("ex2", "B", -50.0)], day="2026-10-06")
        self.press()
        got = self.lines()
        self.assertEqual((got["ex1"][3], got["ex2"][3]), (24.0, -30.0))       # 40% of 60, 60% of -50

    def test_s13_only_a_draft_and_only_with_a_consignor(self):
        self.s.payouts["CSG-P-00001"]["workflow_state"] = consign.PAID
        self.assertIn("Only a draft payout", self.press()[1]["message"]["body"])
        self.s.payout("CSG-P-00004", consignor="")
        self.assertIn("Choose the consignor", self.press(name="CSG-P-00004")[1]["message"]["body"])
        del self.s.payouts["CSG-P-00004"]
        self.s.consignors["C1"]["share"] = 0
        self.s.payout("CSG-P-00005")
        self.assertIn("has no share yet", self.press(name="CSG-P-00005")[1]["message"]["body"])
        self.s.consignors["C1"]["share"] = 40
        self.s.items[0][ITEM + "share"] = 120
        self.assertIn("on item A must be a percent", self.press(name="CSG-P-00005")[1]["message"]["body"])
        self.assertEqual(self.s.writes, [])

    def test_s14_the_apps_user_refused_by_the_site_is_said_in_words(self):
        for status, kind in ((401, "AuthenticationError"), (403, "PermissionError"), (417, "PermissionError"),
                             (417, "WorkflowPermissionError")):
            self.s.refuse = (status, kind)
            code, out = self.press()
            self.assertEqual(code, 200)
            self.assertIn("may not read the sales and items", out["message"]["body"])

    def test_s14a_without_the_items_shares_no_payout_is_worked_out(self):
        """Item B's own share is 60%: worked out without it, the consignor would be paid 40%."""
        self.s.rows = by_name(app, self.s.rows)
        self.assertIn("may not read the sales and items", self.press()[1]["message"]["body"])
        self.assertEqual(self.s.writes, [])

    def test_s14b_another_417_is_not_called_a_rights_problem_and_a_long_timestamp_is_refused(self):
        self.s.refuse = (417, "ValidationError")
        self.assertEqual(self.press()[0], 502)
        raw = body()
        h = {"X-iVendNext-Timestamp": "9" * 5000, "X-iVendNext-Signature": "x"}
        self.assertEqual(self.svc.handle("POST", "/csg/work", h, raw)[0], 401)

    def test_s15_an_edit_meanwhile_is_never_written_over(self):
        real = self.s.update

        def edited(doctype, name, b):
            self.s.payouts[name]["modified"] = "someone-else"
            return real(doctype, name, b)
        self.s.update = edited
        self.assertIn("changed while this press read it", self.press()[1]["message"]["body"])
        self.assertEqual(self.s.writes, [])

    def test_s16_out_of_time_writes_nothing(self):
        t = [0.0]

        def clock():
            t[0] += 1.0                  # each read takes a second: past the budget before the write
            return t[0]
        self.svc.clock = clock
        code, out = self.press()
        self.assertEqual(code, 502)
        self.assertEqual(self.s.writes, [])

    def test_s17_each_button_takes_only_its_own_secret_and_a_bad_signature_is_refused(self):
        self.assertEqual(self.press("work", secret="p-secret")[0], 401)
        self.assertEqual(self.press("pay", secret="w-secret")[0], 401)
        raw = body()
        h = signed(raw, "w-secret", ts=time.time() - 1000)
        self.assertEqual(self.svc.handle("POST", "/csg/work", h, raw)[0], 401)
        self.assertEqual(self.s.reads, [])

    def test_s18_another_record_type_or_two_payouts_are_refused_before_any_read(self):
        for raw in (body(doctype="Item"), json.dumps({"point": "desk_action/1", "context": {"v": 1, "records": [
                {"doctype": consign.PAYOUT, "name": "CSG-P-00001"}, {"doctype": consign.PAYOUT, "name": "CSG-P-00002"}]}}).encode()):
            self.assertEqual(self.svc.handle("POST", "/csg/work", signed(raw, "w-secret"), raw)[0], 400)
        self.assertEqual(self.s.reads, [])

    def test_s19_a_missing_payout_is_said_in_words(self):
        self.assertIn("not found", self.press(name="NOPE")[1]["message"]["body"])

    def test_s20_health_and_unknown_routes(self):
        self.assertEqual(self.svc.handle("GET", "/health", {}, b""), (200, {"ok": 1}))
        self.assertEqual(self.svc.handle("POST", "/csg/other", {}, b"{}")[0], 404)


def hooked(raw, secret="h-secret", header="X-iVendNext-Webhook-Signature"):
    return {header: base64.b64encode(hmac.new(secret.encode(), raw, hashlib.sha256).digest()).decode()}


class PayStepTest(unittest.TestCase):
    """1.3.0: an Accounts Manager takes the workflow's Pay step (Draft → Paying); the step's webhook has the
    service check the payout exactly as Pay this payout does, then move it to Paid, or back to Draft saying why."""

    def setUp(self):
        self.s = shop()
        self.svc = app.Service(CONF, self.s)
        raw = body()
        self.svc.handle("POST", "/csg/work", signed(raw, "w-secret"), raw)
        p = self.s.payouts["CSG-P-00001"]
        p.update(paid_with="Cash", paid_on="2026-10-31")       # a read leaves an empty field out: no pay_refused here
        self.step()

    def tearDown(self):
        consign.use_prefix("PP CSG")

    def step(self, name="CSG-P-00001", who="boss@shop.example"):
        """The Pay step as the site saves it: the state, and who took it."""
        p = self.s.payouts[name]
        p.update(workflow_state=consign.PAYING, modified_by=who)
        p["modified"] = p["modified"] + "-step"

    def hook(self, name="CSG-P-00001", **kw):
        raw = json.dumps({"doctype": consign.PAYOUT, "name": name, "event": "workflow_transition"}).encode()
        return self.svc.handle("POST", "/csg/paying", hooked(raw, **kw), raw)

    def test_h1_the_step_checked_pays_to_the_cent_as_the_person_who_took_it(self):
        before = (self.s.payouts["CSG-P-00001"]["sales_total"], self.s.payouts["CSG-P-00001"]["payout_total"])
        code, out = self.hook()
        p = self.s.payouts["CSG-P-00001"]
        self.assertEqual((code, p["workflow_state"], p["paid_by"], p["lines_paid"]), (200, consign.PAID, "boss@shop.example", 4))
        self.assertEqual((p["sales_total"], p["payout_total"]), before)
        self.assertEqual(before, (135.0, 64.0))                     # 40 + 30 - 10 + 4, to the cent
        self.assertIn("Paid: 64.00 USD", out["message"]["body"])

    def test_h2_a_second_delivery_and_a_later_press_pay_nothing_twice(self):
        self.hook()
        n = len(self.s.writes)
        self.assertEqual(self.hook(), (200, {"done": "nothing to do"}))
        raw = body()
        code, out = self.svc.handle("POST", "/csg/pay", signed(raw, "p-secret"), raw)
        self.assertIn("already paid or cancelled", out["message"]["body"])
        self.assertEqual(self.s.writes[n:], [])                     # nothing written again
        self.s.payout("CSG-P-00002")
        raw = body("CSG-P-00002")
        self.svc.handle("POST", "/csg/work", signed(raw, "w-secret"), raw)
        self.assertEqual(self.s.payouts["CSG-P-00002"]["lines"], [])   # its lines are never owed again

    def test_h3_two_deliveries_at_once_move_it_once(self):
        real = self.s.update
        twin = {}
        other = app.Service(CONF, self.s)   # a second copy of the function (CitiXsys hosting runs several at once)

        def first(doctype, name, body):     # the twin reads the same Paying payout and writes first
            if doctype == consign.PAYOUT and body.get("workflow_state") == consign.PAID and not twin:
                self.s.update = real
                raw = json.dumps({"doctype": consign.PAYOUT, "name": name, "event": "workflow_transition"}).encode()
                twin["out"] = other.handle("POST", "/csg/paying", hooked(raw), raw)
            return real(doctype, name, body)
        self.s.update = first
        code, out = self.hook()
        self.s.update = real
        self.assertEqual(twin["out"][1]["message"]["body"].split(":")[0], "Paid")
        self.assertEqual((code, out), (200, {"done": "moved meanwhile"}))
        paid = [w for w in self.s.writes if w[2].get("workflow_state") == consign.PAID]
        self.assertEqual(len(paid), 1)

    def test_h4_a_sale_cancelled_after_the_work_out_sends_it_back_to_draft_saying_what_to_do(self):
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == "PSI-2")["docstatus"] = 2
        code, out = self.hook()
        p = self.s.payouts["CSG-P-00001"]
        self.assertEqual((code, p["workflow_state"]), (200, consign.DRAFT))
        self.assertEqual(p["pay_refused"], "A line is no longer owed (its sale or item changed, or it was cancelled). "
                                           "Work the payout out again.")
        self.assertNotIn("paid_by", p)
        raw = body()
        self.svc.handle("POST", "/csg/work", signed(raw, "w-secret"), raw)    # worked out again: the note cleared
        p = self.s.payouts["CSG-P-00001"]
        self.assertEqual((p["pay_refused"], sorted(r["sale_line"] for r in p["lines"]), p["payout_total"]),
                         (None, ["pl1", "pl4", "sl1"], 34.0))                # 40 - 10 + 4: the cancelled bag is off
        self.step()
        self.hook()
        self.assertEqual((self.s.payouts["CSG-P-00001"]["workflow_state"], self.s.payouts["CSG-P-00001"]["lines_paid"]),
                         (consign.PAID, 3))

    def test_h9_a_refusal_never_pulls_back_a_payout_another_call_paid_meanwhile(self):
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == "PSI-2")["docstatus"] = 2
        real = self.s.update

        def meanwhile(doctype, name, body):     # Pay this payout (read before the cancel) paid it a moment earlier
            if doctype == consign.PAYOUT:       # 1.4.0: before the first of the move's two writes
                self.s.update = real
                p = self.s.payouts[name]
                p.update(workflow_state=consign.PAID, paid_by="boss@shop.example")
                p["modified"] = p["modified"] + "-paid"
            return real(doctype, name, body)
        self.s.update = meanwhile
        self.assertEqual(self.hook(), (200, {"done": "moved meanwhile"}))
        self.s.update = real
        self.assertEqual(self.s.payouts["CSG-P-00001"]["workflow_state"], consign.PAID)   # never pulled back to Draft
        self.assertIsNone(self.s.payouts["CSG-P-00001"].get("checked_move"))             # and no mark written on it

    def test_h10_a_second_payout_while_one_is_paying_is_refused_and_no_sale_is_lost(self):
        """reviewer-deep: B worked out and paid while A was Paying moved the window past A's sales, and A, worked out
        again, came out empty. A Paying payout is the consignor's open payout: B is refused, and so is a second draft."""
        self.s.payout("CSG-P-00002")
        raw = body("CSG-P-00002")
        out = self.svc.handle("POST", "/csg/work", signed(raw, "w-secret"), raw)[1]
        self.assertIn("Payout CSG-P-00001 for this consignor is at Paying and not paid yet", out["message"]["body"])
        self.assertEqual(self.s.payouts["CSG-P-00002"]["lines"], [])
        raw = json.dumps({"point": "desk_action/1", "context": {"v": 1, "action": "x", "label": "x", "user": "u", "lang": "en",
                          "inputs": {}, "idempotency_key": "k", "records": [{"doctype": consign.CONSIGNOR, "name": "C1",
                                                                             "fields": {"name": "C1"}}]}}).encode()
        n = len(self.s.payouts)
        out = self.svc.handle("POST", "/csg/owe", signed(raw, "o-secret"), raw)[1]
        self.assertIn("Payout CSG-P-00001 for this consignor is being paid", out["message"]["body"])
        self.assertEqual(len(self.s.payouts), n)                         # no second payout made
        self.s.payouts["CSG-P-00002"]["workflow_state"] = consign.CANCELLED   # the empty B dropped, as its refusal says
        self.hook()                                                      # A's check runs: its sales are all still owed
        p = self.s.payouts["CSG-P-00001"]
        self.assertEqual((p["workflow_state"], p["payout_total"], p["lines_paid"]), (consign.PAID, 64.0, 4))

    def test_h11_work_out_the_payout_on_a_paying_payout_writes_nothing(self):
        n = len(self.s.writes)
        raw = body()
        out = self.svc.handle("POST", "/csg/work", signed(raw, "w-secret"), raw)[1]
        self.assertIn("Only a draft payout can be worked out", out["message"]["body"])
        self.assertEqual(self.s.writes[n:], [])

    def test_h5_a_line_edited_while_paying_or_the_lock_off_is_refused_too(self):
        self.s.payouts["CSG-P-00001"]["payout_total"] = 99.0
        self.hook()
        p = self.s.payouts["CSG-P-00001"]
        self.assertEqual((p["workflow_state"], p["pay_refused"]),
                         (consign.DRAFT, "The payout's totals are not the sums of its lines. Work it out again."))
        p["payout_total"] = 64.0
        self.step()
        self.s.rules = [{"name": "R1", "rule_name": consign.LOCK_RULE, "enabled": 0, "mode": "refuse"}]
        self.hook()
        self.assertEqual(self.s.payouts["CSG-P-00001"]["workflow_state"], consign.DRAFT)
        self.assertIn(f"Switch on the rule {consign.LOCK_RULE}", self.s.payouts["CSG-P-00001"]["pay_refused"])

    def test_h12_paid_clears_an_earlier_refusal(self):
        self.s.payouts["CSG-P-00001"]["pay_refused"] = "Payout CSG-P-00009 for this consignor is not paid yet."
        self.hook()
        p = self.s.payouts["CSG-P-00001"]
        self.assertEqual((p["workflow_state"], p["pay_refused"]), (consign.PAID, None))

    def test_h13_the_signature_is_over_the_bytes_received_and_a_call_without_one_is_refused(self):
        raw = json.dumps({"name": "CSG-P-00001", "event": "workflow_transition", "doctype": consign.PAYOUT},
                         indent=4, sort_keys=True).encode()          # as a release that lays the JSON out its own way
        self.assertEqual(self.svc.handle("POST", "/csg/paying", hooked(raw), raw)[0], 200)
        self.assertEqual(self.s.payouts["CSG-P-00001"]["workflow_state"], consign.PAID)
        self.assertEqual(self.svc.handle("POST", "/csg/paying", {}, raw)[0], 401)

    def test_h6_pay_this_payout_finishes_a_payout_left_paying(self):
        raw = body(user="boss@shop.example")                 # a v15 site: the step has no webhook there
        code, out = self.svc.handle("POST", "/csg/pay", signed(raw, "p-secret"), raw)
        self.assertEqual((code, self.s.payouts["CSG-P-00001"]["workflow_state"]), (200, consign.PAID))
        self.assertEqual(self.hook(), (200, {"done": "nothing to do"}))     # its late webhook changes nothing

    def test_h7_only_the_sites_signature_over_the_raw_body_is_taken(self):
        self.assertEqual(self.hook(secret="wrong")[0], 401)
        self.assertEqual(self.hook(header="X-Older-Webhook-Signature")[0], 200)   # an older release's header (S1's)
        raw = json.dumps({"doctype": "Item", "name": "A"}).encode()
        self.assertEqual(self.svc.handle("POST", "/csg/paying", hooked(raw), raw)[0], 400)
        self.assertEqual(self.s.payouts["CSG-P-00001"]["workflow_state"], consign.PAID)

    def test_h8_without_its_secret_the_webhook_is_refused(self):
        svc = app.Service({k: v for k, v in CONF.items() if k != "PP_PAYING_SECRET"}, self.s)
        raw = json.dumps({"doctype": consign.PAYOUT, "name": "CSG-P-00001"}).encode()
        self.assertEqual(svc.handle("POST", "/csg/paying", hooked(raw), raw)[0], 401)
        self.assertEqual(self.s.payouts["CSG-P-00001"]["workflow_state"], consign.PAYING)


def app_user():
    from fakeshop import APP_USER
    return APP_USER


class NoUncheckedPaidTest(unittest.TestCase):
    """1.4.0 (the walk of 19 Dec): a person holding the app's role, the Administrator included, is offered no Paid and
    no Not paid, on a draft or on a payout left Paying; only the service's checked two writes move a payout to Paid."""

    PEOPLE = {"the Administrator": ("Administrator", {"PP CSG Integration", "Accounts Manager", "Accounts User",
                                                      "System Manager"}),
              "an accounts manager who holds the app's role": ("acc@shop.example", {"PP CSG Integration",
                                                                                     "Accounts Manager", "Accounts User"})}

    def setUp(self):
        self.s = shop()
        self.svc = app.Service(CONF, self.s)
        raw = body()
        self.svc.handle("POST", "/csg/work", signed(raw, "w-secret"), raw)
        self.p = self.s.payouts["CSG-P-00001"]
        self.p.update(paid_with="Cash", paid_on="2026-10-31", modified_by="back@shop.example")   # the back office's save

    def tearDown(self):
        consign.use_prefix("PP CSG")

    def as_person(self, who):
        self.s.user, self.s.roles = self.PEOPLE[who]

    def test_n1_no_person_is_offered_paid_or_not_paid_on_a_draft_or_a_paying_payout(self):
        for who, (user, roles) in self.PEOPLE.items():
            for state in (consign.DRAFT, consign.PAYING):
                self.p["workflow_state"] = state
                offered = self.s.steps(self.p, roles)
                self.assertNotIn(f"{consign.PREFIX} Paid", offered, (who, state))
                self.assertNotIn(f"{consign.PREFIX} Not paid", offered, (who, state))
        self.p["workflow_state"] = consign.DRAFT
        self.assertEqual(self.s.steps(self.p, self.PEOPLE["the Administrator"][1]),
                         [f"{consign.PREFIX} Pay", f"{consign.PREFIX} Drop"])
        self.p["workflow_state"] = consign.PAYING
        self.assertEqual(self.s.steps(self.p, self.PEOPLE["the Administrator"][1]), [f"{consign.PREFIX} Back to draft"])

    def test_n2_a_person_who_writes_paid_or_the_mark_and_then_paid_is_refused(self):
        for who in self.PEOPLE:
            self.as_person(who)
            for state in (consign.DRAFT, consign.PAYING):
                self.p["workflow_state"] = state
                with self.assertRaises(app.TenantError):           # one write: the step is no person's
                    self.s.update(consign.PAYOUT, "CSG-P-00001", {"workflow_state": consign.PAID})
                self.s.update(consign.PAYOUT, "CSG-P-00001", {"checked_move": "Paid"})   # the mark, as a person
                with self.assertRaises(app.TenantError):           # they are now its last saver: still refused
                    self.s.update(consign.PAYOUT, "CSG-P-00001", {"workflow_state": consign.PAID})
                self.assertNotIn(f"{consign.PREFIX} Paid", self.s.steps(self.p, self.s.roles))
                self.assertEqual(self.p["workflow_state"], state)

    def test_n3_the_apps_own_write_needs_the_mark_first(self):
        with self.assertRaises(app.TenantError):                  # the step in one write, even by the app's own user
            self.s.update(consign.PAYOUT, "CSG-P-00001", {"workflow_state": consign.PAID})
        self.s.update(consign.PAYOUT, "CSG-P-00001", {"checked_move": "Not paid"})
        with self.assertRaises(app.TenantError):                  # the mark names another step
            self.s.update(consign.PAYOUT, "CSG-P-00001", {"workflow_state": consign.PAID})

    def test_n4_pay_this_payout_on_a_draft_pays_through_the_check_as_the_presser(self):
        code, out = self.svc.handle("POST", "/csg/pay", signed(body(user="boss@shop.example"), "p-secret"),
                                    body(user="boss@shop.example"))
        self.assertEqual((code, self.p["workflow_state"], self.p["paid_by"], self.p.get("checked_move")),
                         (200, consign.PAID, "boss@shop.example", None))
        self.assertIn("Paid: 64.00 USD", out["message"]["body"])

    def test_n4b_an_app_user_made_before_december_pays_the_same(self):
        self.s.user = "pp_csg@integration.invalid"           # every install before 2026-12, the walked boxes' included
        code, _ = self.svc.handle("POST", "/csg/pay", signed(body(), "p-secret"), body())
        self.assertEqual((code, self.p["workflow_state"], self.p["lines_paid"]), (200, consign.PAID, 4))

    def test_n5_a_cancelled_sale_writes_no_paid_mark_and_a_paying_payout_goes_back_to_draft(self):
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == "PSI-2")["docstatus"] = 2   # cancelled since
        n = len(self.s.writes)
        _, out = self.svc.handle("POST", "/csg/pay", signed(body(), "p-secret"), body())
        self.assertIn("no longer owed", out["message"]["body"])
        self.assertEqual((self.p["workflow_state"], self.s.writes[n:]), (consign.DRAFT, []))     # refused: nothing written
        self.p["workflow_state"] = consign.PAYING                             # the same, after the Pay step
        self.p["modified_by"] = "boss@shop.example"
        _, out = self.svc.handle("POST", "/csg/pay", signed(body(), "p-secret"), body())
        self.assertEqual([w[2] for w in self.s.writes[n:]][0], {"checked_move": "Not paid"})
        self.assertEqual((self.p["workflow_state"], self.p.get("checked_move")), (consign.DRAFT, None))
        self.assertIn("no longer owed", self.p["pay_refused"])
        self.assertNotIn(f"{consign.PREFIX} Paid", self.s.steps(self.p, self.PEOPLE["the Administrator"][1]))

    def test_n6_the_step_failing_after_the_mark_clears_the_mark(self):
        real = self.s.update
        calls = []

        def flaky(doctype, name, b):
            calls.append(dict(b))
            if b.get("workflow_state"):
                raise app.TenantError("the site did not answer", 502)
            return real(doctype, name, b)

        self.s.update = flaky
        code, _ = self.svc.handle("POST", "/csg/pay", signed(body(), "p-secret"), body())
        self.assertEqual((code, self.p["workflow_state"], self.p.get("checked_move")), (502, consign.DRAFT, None))
        self.assertEqual([c.get("checked_move", "-") for c in calls], ["Paid", None, None])

    def test_n7_a_site_still_on_1_2_0_pays_the_same(self):
        """The hosted service serves every retailer: on 1.2.0 the steps have no condition and the payout no mark."""
        self.s.workflow = False
        code, out = self.svc.handle("POST", "/csg/pay", signed(body(), "p-secret"), body())
        self.assertEqual((code, self.p["workflow_state"], self.p["lines_paid"]), (200, consign.PAID, 4))


    def leave_a_mark(self):
        """A mark the app's own write left behind (its answer lost, and the clean-up failed too): the app's user its last
        saver. Then, and only then, the Administrator would be offered Paid: every later press or work-out clears it."""
        self.p.update(checked_move="Paid", paid_by="boss@shop.example", modified_by=app_user())
        self.assertIn(f"{consign.PREFIX} Paid", self.s.steps(self.p, self.PEOPLE["the Administrator"][1]))

    def test_n8_a_work_out_clears_a_mark_left_behind(self):
        self.leave_a_mark()
        self.svc.handle("POST", "/csg/work", signed(body(), "w-secret"), body())
        self.assertEqual((self.p.get("checked_move"), self.p.get("paid_by")), (None, None))
        self.assertNotIn(f"{consign.PREFIX} Paid", self.s.steps(self.p, self.PEOPLE["the Administrator"][1]))

    def test_n9_a_mark_whose_answer_was_lost_is_cleared_at_once(self):
        real = self.s.update

        def lost(doctype, name, b):
            out = real(doctype, name, b)
            if b.get("checked_move"):
                raise app.TenantError("the site did not answer in time", 504)    # it landed; its answer did not
            return out

        self.s.update = lost
        code, _ = self.svc.handle("POST", "/csg/pay", signed(body(), "p-secret"), body())
        self.s.update = real
        self.assertEqual((code, self.p["workflow_state"], self.p.get("checked_move"), self.p.get("paid_by")),
                         (502, consign.DRAFT, None, None))
        self.assertNotIn(f"{consign.PREFIX} Paid", self.s.steps(self.p, self.PEOPLE["the Administrator"][1]))

    def test_n10_a_refused_press_clears_a_mark_left_behind(self):
        self.leave_a_mark()
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == "PSI-2")["docstatus"] = 2   # cancelled since
        _, out = self.svc.handle("POST", "/csg/pay", signed(body(), "p-secret"), body())
        self.assertIn("no longer owed", out["message"]["body"])
        self.assertEqual((self.p["workflow_state"], self.p.get("checked_move"), self.p.get("paid_by")),
                         (consign.DRAFT, None, None))
        self.assertNotIn(f"{consign.PREFIX} Paid", self.s.steps(self.p, self.PEOPLE["the Administrator"][1]))

    def test_n11_a_second_delivery_after_the_mark_pays_as_the_person_who_took_pay(self):
        self.p.update(workflow_state=consign.PAYING, modified_by="boss@shop.example")
        self.p["modified"] += "-step"
        self.p.update(checked_move="Paid", paid_by="boss@shop.example", modified_by=app_user())   # the first's mark
        raw = json.dumps({"doctype": consign.PAYOUT, "name": "CSG-P-00001", "event": "workflow_transition"}).encode()
        code, out = self.svc.handle("POST", "/csg/paying", hooked(raw), raw)
        self.assertEqual((code, self.p["workflow_state"], self.p["paid_by"]), (200, consign.PAID, "boss@shop.example"))


class TestCall(unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py) at each signed point route: checked
    exactly as a real call to that route, then answered 200 {"test": "ok", "point": <key>} without the point's handler;
    a route the service does not have is 404."""
    BAD = b"not a call"          # a body the point's handler refuses: a real call with it is never answered 200

    def setUp(self):
        self.svc = app.Service(CONF, object())
        # route -> (the point's key as the site knows it, its secret)
        self.routes = {p: (k, CONF[f"PP_{k.upper()}_SECRET"]) for p, k in app.ROUTES.items()}
        self.assertEqual(set(self.routes), set(app.ROUTES))     # every signed point route of the service

    def call(self, path, raw, secret, test=True):
        import base64, hashlib, hmac, time
        ts = str(int(time.time()))
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        h = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}
        if test:
            h["X-iVendNext-Test"] = "1"
        return self.svc.handle("POST", path, h, raw)

    def test_the_pay_steps_webhook_answers_its_test_call(self):
        raw = self.BAD
        self.assertEqual(self.svc.handle("POST", app.HOOK_PATH, hooked(raw), raw)[0], 400)          # the handler ran
        self.assertEqual(self.svc.handle("POST", app.HOOK_PATH, dict(hooked(raw), **{"X-iVendNext-Test": "1"}), raw),
                         (200, {"test": "ok", "point": "hook"}))

    def test_a_signed_test_call_is_answered_ok_without_the_handler(self):
        for path, (key, secret) in self.routes.items():
            with self.subTest(path):
                self.assertNotEqual(self.call(path, self.BAD, secret, test=False)[0], 200)   # the handler ran, and refused
                self.assertEqual(self.call(path, self.BAD, secret), (200, {"test": "ok", "point": key}))   # it did not run

    def test_a_mis_signed_test_call_gets_the_real_refusal(self):
        for path in self.routes:
            with self.subTest(path):
                real = self.call(path, self.BAD, "not-the-secret", test=False)
                self.assertEqual(real[0], 401)
                self.assertEqual(self.call(path, self.BAD, "not-the-secret"), real)

    def test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404(self):
        path, (_, secret) = next(iter(self.routes.items()))
        for wrong in ("/point/nothing", path + "/extra", path.rsplit("/", 1)[0] + "/nothing"):
            with self.subTest(wrong):
                self.assertEqual(self.call(wrong, self.BAD, secret)[0], 404)


if __name__ == "__main__":
    unittest.main()
