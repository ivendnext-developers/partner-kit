"""S40's two Desk buttons against the stand-in shop: *Block these batches* on a recall notice and *Refresh* on an
expiry worklist. Each test's number is the scenario it proves (README, *What it does*).

    python3 -m unittest discover -s samples/s40_expiry_recall/tests -p 'test_*.py'
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakeshop import DISP, FRONT, QUAR, SECRETS, FakeTenant, call, check_body, day, press_body, service  # noqa: E402
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools", "contracts"))
from reading_point import ReadingPoint  # noqa: E402

import app  # noqa: E402
import recall  # noqa: E402

NOTICE = "PP RCL Recall Notice"


def notice_fields(lots, cls="Class I", depth="", received="2026-10-22 08:00:00"):
    return {"name": "RCL-00001", "recall_class": cls, "depth": depth, "received_on": received, "start_by": None,
            "complete_by": None, "lots": [{"batch": b} for b in lots]}


class Recall(unittest.TestCase):
    def setUp(self):
        self.shop = FakeTenant()
        self.shop.put_own("Recall Notice", "RCL-00001", {"notice_ref": "PPB/RCL/2026/17", "recall_class": "Class I",
                                                          "status": "Open", "lots": []})
        self.svc = service(self.shop)

    def press(self, lots, **kw):
        return call(self.svc, "/press/block", press_body(NOTICE, "RCL-00001", notice_fields(lots, **kw)))

    def notice(self):
        return self.shop.get_own("Recall Notice", "RCL-00001")

    def test_r1_a_lot_with_an_expiry_is_blocked_with_the_row_as_read(self):
        code, out = self.press(["AMOX-A"])
        self.assertEqual(code, 200)
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)
        put = [w for w in self.shop.writes if w[1] == "Batch"]
        self.assertEqual(put, [("save", "Batch", "AMOX-A", {"disabled": 1, "modified": "2026-10-20 10:00:00.000001"})])
        self.assertEqual(out["message"]["level"], "success")
        self.assertTrue(out["refresh"])
        self.assertIn("Blocked 1 lot.", out["message"]["body"])

    def test_r2b_with_read_on_item_taken_away_nothing_is_blocked_or_guessed(self):
        """The site then lists the items' names alone: a lot with no expiry date looked like one of an item that has none, and its save would write a guessed date."""
        self.shop.no_read = {"Item"}
        code, out = self.press(["AMOX-N", "AMOX-A"])
        self.assertEqual((code, out["message"]["body"]), (200, app.REFUSED))
        self.assertEqual(self.shop.writes, [])

    def test_r2_a_lot_with_no_expiry_is_never_saved(self):
        """Saving it would make the shop write a guessed expiry (manufacturing date + shelf life)."""
        code, out = self.press(["AMOX-N", "AMOX-A"])
        self.assertEqual([w[2] for w in self.shop.writes if w[1] == "Batch"], ["AMOX-A"])
        self.assertEqual(self.shop.lots["AMOX-N"]["disabled"], 0)
        self.assertEqual(out["message"]["level"], "warning")
        rows = {r["batch"]: r["outcome"] for r in self.notice()["lots"]}
        self.assertEqual(rows["AMOX-N"], recall.OUTCOME_WORDS["no_expiry"])

    def test_r2b_a_lot_of_an_item_that_does_not_track_expiry_is_blocked(self):
        code, out = self.press(["SOAP-N"])
        self.assertEqual(self.shop.lots["SOAP-N"]["disabled"], 1)

    def test_r3_already_blocked_and_unknown_lots_are_named_and_not_written(self):
        code, out = self.press(["AMOX-B", "NOPE-1"])
        self.assertEqual([w for w in self.shop.writes if w[1] == "Batch"], [])
        self.assertEqual({r["batch"]: r["outcome"] for r in self.notice()["lots"]},
                         {"AMOX-B": "already blocked", "NOPE-1": "not found"})
        self.assertIn("1 already blocked. 1 not found.", out["message"]["body"])

    def test_r4_stock_found_per_store_from_the_ledger_never_a_pos_sales_own_bundle(self):
        self.press(["AMOX-A"])
        self.assertEqual({(r["store"], r["batch"]): r["qty"] for r in self.notice()["stock"]},
                         {(DISP, "AMOX-A"): 35, (FRONT, "AMOX-A"): 9})

    def test_r5_the_ledger_is_read_whatever_the_lot_state(self):
        """The shop's own lot read drops a disabled lot; the trace must not: a second press still finds the stock."""
        self.press(["AMOX-A"])
        self.press(["AMOX-A"])
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)
        self.assertEqual(len(self.notice()["stock"]), 2)
        self.assertEqual(sum(1 for w in self.shop.writes if w[1] == "Batch"), 1)

    def test_r6_customers_supplied_at_consumer_depth_a_till_sale_before_and_after_its_day_closes(self):
        self.press(["AMOX-A"])
        got = {(r["customer"], r["document"]): r["qty"] for r in self.notice()["customers"]}
        self.assertEqual(got, {("CUST-1", "POS-1"): 3, ("CUST-5", "SI-MERGED"): 3, ("CUST-2", "SI-2"): 2,
                               ("CUST-4", "DN-1"): 1})
        self.assertNotIn("CUST-3", {r["customer"] for r in self.notice()["customers"]})    # a cancelled sale

    def test_r6b_the_headline_counts_sales_and_customers(self):
        code, out = self.press(["AMOX-A"])
        self.assertIn("4 sales to 4 customers", out["message"]["body"])

    def test_r6c_no_store_progress_for_a_quarantine_store(self):
        self.shop.bundles.append({"name": "B13", "voucher_type": "Stock Entry", "voucher_no": "STE-3", "warehouse": QUAR,
                                  "docstatus": 1, "is_cancelled": 0, "entries": [{"batch_no": "AMOX-A", "qty": 5}]})
        self.press(["AMOX-A"])
        stores = {r["store"] for (d, _), r in self.shop.own.items() if d == "PP RCL Recall Store Progress"}
        self.assertNotIn(QUAR, stores)
        self.assertIn(QUAR, {r["store"] for r in self.notice()["stock"]})

    def test_r7_retail_depth_traces_no_customer(self):
        code, out = self.press(["AMOX-A"], cls="Class II")
        self.assertEqual(self.notice().get("customers", []), [])
        self.assertEqual(self.notice()["depth"], "Retail")
        self.assertIn("customers not traced at retail depth", out["message"]["body"])
        # the till's documents are asked for how they were posted, never for who bought
        self.assertEqual([r[1:] for r in self.shop.reads if r[0] == "rows" and r[1] in recall.SALES],
                         [("POS Invoice", '[["name", "in", ["POS-1"]]]'),
                          ("Sales Invoice", '[["name", "in", ["SI-2", "SI-MERGED"]], ["update_stock", "=", 0]]')])

    def test_r7b_clocks_left_blank_fill_no_deadline(self):
        for k in ("class_1_start_hours", "class_1_days"):
            self.shop.settings.pop(k)
        self.press(["AMOX-A"])
        n = self.notice()
        self.assertFalse(n.get("start_by") or n.get("complete_by"))

    def test_r8_the_clock_fills_what_the_notice_left_blank_and_never_overwrites(self):
        self.press(["AMOX-A"])
        n = self.notice()
        self.assertEqual((n["start_by"], n["complete_by"]), ("2026-10-23 08:00:00", "2026-11-05 08:00:00"))
        self.assertEqual((n["status"], n["blocked_on"]), ("Blocked", "2026-10-22 09:00:00"))
        self.shop.get_own("Recall Notice", "RCL-00001").update({"complete_by": "2026-10-30 17:00:00"})
        self.press(["AMOX-A"])
        self.assertEqual(self.notice()["complete_by"], "2026-10-30 17:00:00")

    def test_r9_a_store_progress_per_store_and_a_stores_own_work_kept(self):
        self.press(["AMOX-A"])
        dt = "PP RCL Recall Store Progress"
        made = {r["store"]: r for (d, _), r in self.shop.own.items() if d == dt}
        self.assertEqual({s: (r["qty_found"], r["status"]) for s, r in made.items()},
                         {DISP: (35, "To do"), FRONT: (9, "To do")})
        made[FRONT].update({"status": "Done", "qty_quarantined": 9})
        self.shop.bundles.append({"name": "B12", "voucher_type": "Stock Entry", "voucher_no": "STE-2", "warehouse": FRONT,
                                  "docstatus": 1, "is_cancelled": 0, "entries": [{"batch_no": "AMOX-A", "qty": -9}]})
        self.press(["AMOX-A"])
        front = self.shop.own[(dt, f"RCL-00001--{FRONT}")]
        self.assertEqual((front["qty_found"], front["status"], front["qty_quarantined"]), (0, "Done", 9))
        self.assertEqual(sum(1 for w in self.shop.writes if w[0] == "create" and w[1] == dt), 2)

    def test_r9b_a_lot_the_shop_will_not_let_the_app_block_is_said(self):
        self.shop.fail_reblock = {"AMOX-A"}
        code, out = self.press(["AMOX-A"])
        self.assertEqual((self.shop.lots["AMOX-A"]["disabled"], out["message"]["level"]), (0, "warning"))
        self.assertIn(f"1 {recall.OUTCOME_WORDS['refused']}", out["message"]["body"])
        self.assertEqual(self.notice()["lots"][0]["outcome"], recall.OUTCOME_WORDS["refused"])

    def test_r10_a_lot_changed_meanwhile_is_reported_and_not_written_over(self):
        self.shop.stale_lot = "AMOX-A"
        code, out = self.press(["AMOX-A"])
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 0)
        self.assertEqual(self.notice()["lots"][0]["outcome"], recall.OUTCOME_WORDS["changed"])
        self.assertEqual(out["message"]["level"], "warning")

    def test_r11_a_recall_works_before_the_settings_record_exists(self):
        self.shop.settings = None
        self.press(["AMOX-A"])
        n = self.notice()
        self.assertEqual(n["status"], "Blocked")
        self.assertFalse(n.get("start_by") or n.get("complete_by"))

    def test_r12_the_apps_user_refused_is_said_in_words(self):
        self.shop.refuse = 403
        self.assertEqual(self.press(["AMOX-A"])[1]["message"]["body"], app.REFUSED)

    def test_r13_a_press_must_be_signed_with_the_buttons_own_secret(self):
        raw = press_body(NOTICE, "RCL-00001", notice_fields(["AMOX-A"]))
        for secret in ("s40-receipt", "nope"):
            self.assertEqual(call(self.svc, "/press/block", raw, secret)[0], 401)
        self.assertEqual(self.shop.writes, [])

    def test_r14_a_press_on_another_record_type_is_refused_and_one_with_no_lot_is_answered_in_words(self):
        self.assertEqual(call(self.svc, "/press/block", press_body("Batch", "AMOX-A", {}))[0], 400)
        code, out = call(self.svc, "/press/block", press_body(NOTICE, "RCL-00001", notice_fields([])))
        self.assertEqual((code, out["message"]["level"]), (200, "warning"))
        self.assertIn("Add the lots", out["message"]["body"])
        self.assertEqual(self.shop.reads, [])

    def test_r15_a_press_at_another_depth_never_wipes_customers_already_traced(self):
        self.press(["AMOX-A"])
        self.assertEqual(len(self.notice()["customers"]), 4)
        self.press(["AMOX-A"], cls="Class II")
        self.assertEqual(len(self.notice()["customers"]), 4)


class Quarantine(unittest.TestCase):
    """*Move to quarantine* (the Kenyan walk, PH-AF2B A1 job 3: a blocked lot could not reach Quarantine from Desk; the
    shop refuses any stock move of a disabled lot). Driven as Desk sends the press, after *Block these batches*."""

    def setUp(self):
        self.shop = FakeTenant()
        self.shop.put_own("Recall Notice", "RCL-00001", {"notice_ref": "PPB/RC/2026/0415", "recall_class": "Class I",
                                                          "status": "Open", "lots": []})
        self.svc = service(self.shop)
        call(self.svc, "/press/block", press_body(NOTICE, "RCL-00001", notice_fields(["AMOX-A"])))
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)

    def move(self, lots=("AMOX-A",)):
        f = {"name": "RCL-00001", "notice_ref": "PPB/RC/2026/0415", "lots": [{"batch": b} for b in lots]}
        return call(self.svc, "/press/quarantine", press_body(NOTICE, "RCL-00001", f))

    def progress(self):
        return {r["store"]: r for (d, _), r in self.shop.own.items() if d == "PP RCL Recall Store Progress"}

    def test_q1_each_stores_stock_moves_to_quarantine_and_the_lot_stays_blocked(self):
        code, out = self.move()
        self.assertEqual((code, out["message"]["level"]), (200, "success"), out)
        (entry, _), = self.shop.stock_entries                     # one company, one transfer: one post
        moved = [(r["s_warehouse"], r["batch_no"], r["qty"], r["t_warehouse"], r["use_serial_batch_fields"])
                 for r in entry["items"]]
        # the dispensary's ledger holds 35, of which a till sale whose day is still open handed 3 over
        self.assertEqual(moved, [(DISP, "AMOX-A", 32, QUAR, 1), (FRONT, "AMOX-A", 9, QUAR, 1)])
        self.assertTrue(all(b["company"] == "iStore" and b["docstatus"] == 1 and "PPB/RC/2026/0415" in b["remarks"]
                            for b, _ in self.shop.stock_entries))
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)
        lot_writes = [w[3]["disabled"] for w in self.shop.writes if w[1] == "Batch"]
        self.assertEqual(lot_writes, [1, 0, 1])                    # blocked, unblocked for the transfers, blocked again
        self.assertEqual({(r["store"], r["qty"]) for r in self.shop.get_own("Recall Notice", "RCL-00001")["stock"]},
                         {(DISP, 3), (QUAR, 41)})
        pr = self.progress()
        self.assertEqual((pr[FRONT]["qty_found"], pr[FRONT]["qty_quarantined"], pr[FRONT]["status"],
                          pr[FRONT]["done_on"]), (0, 9, "Done", "2026-10-22"))
        self.assertEqual((pr[DISP]["qty_found"], pr[DISP]["qty_quarantined"], pr[DISP]["status"]), (3, 32, "To do"))
        self.assertEqual(out["message"]["body"], f"Sold on a till day still open, so left in place: {DISP} 3. Press again after "
                                                 f"the day's close. Moved 32 from {DISP}, 9 from {FRONT} into {QUAR} (MAT-STE-00001).")

    def test_q2_a_second_press_moves_nothing_more_and_after_the_close_settles_the_store(self):
        self.move()
        n = len(self.shop.stock_entries)
        code, out = self.move()
        self.assertEqual(len(self.shop.stock_entries), n)
        self.assertIn(f"left in place: {DISP} 3", out["message"]["body"])
        # the day closes: the till sale's lot record moves onto the merged invoice, which takes the 3 from the store
        b2 = next(b for b in self.shop.bundles if b["name"] == "B2")
        b2.update(voucher_type="Sales Invoice", voucher_no="SI-MERGED-2")
        code, out = self.move()
        self.assertEqual(out["message"]["body"], "No stock of these lots is left outside quarantine.")
        self.assertEqual((self.progress()[DISP]["qty_found"], self.progress()[DISP]["status"]), (0, "Done"))

    def test_q3_a_refused_transfer_is_named_and_the_lot_is_blocked_again(self):
        self.shop.refuse_transfer = DISP
        code, out = self.move()
        self.assertEqual(out["message"]["level"], "warning")
        self.assertIn(f"Not moved: {DISP}, {FRONT}: the transfer was refused or not answered; press Move to quarantine again",
                      out["message"]["body"])
        self.assertEqual(self.shop.stock_entries, [])
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)
        self.shop.refuse_transfer = None                         # pressed again: the ledger is read again
        self.move()
        self.assertEqual(len(self.shop.stock_entries), 1)

    def test_q3b_a_till_return_on_an_open_day_is_not_moved(self):
        """A pack brought back to the till today is not on the ledger yet: moving it would ask for more than the store
        holds, and the shop would refuse the whole transfer."""
        self.shop.bundles.append({"name": "B14", "voucher_type": "POS Invoice", "voucher_no": "POS-RET", "warehouse": FRONT,
                                  "docstatus": 1, "is_cancelled": 0, "entries": [{"batch_no": "AMOX-A", "qty": 2}]})
        code, out = self.move()
        self.assertEqual(out["message"]["level"], "success", out)
        (entry, _), = self.shop.stock_entries
        self.assertEqual({r["s_warehouse"]: r["qty"] for r in entry["items"]}, {DISP: 32, FRONT: 9})

    def test_q4b_the_lots_are_blocked_again_when_the_app_may_not_post_the_transfer(self):
        orig = self.shop.create

        def refused(doctype, body, timeout=None):
            if doctype == "Stock Entry":
                raise app.TenantError("POST Stock Entry -> HTTP 403", 403, "PermissionError")
            return orig(doctype, body, timeout)
        self.shop.create = refused
        code, out = self.move()
        self.assertEqual(out["message"]["body"], app.REFUSED)
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)

    def test_q4c_a_lot_unblocked_before_another_refused_its_unblock_is_blocked_again(self):
        call(self.svc, "/press/block", press_body(NOTICE, "RCL-00001", notice_fields(["AMOX-A", "TRAM-A"])))
        self.assertEqual(self.shop.lots["TRAM-A"]["disabled"], 1)
        self.shop.stale_lot = "TRAM-A"                          # its unblock is refused: changed meanwhile
        code, out = self.move(("AMOX-A", "TRAM-A"))
        self.assertEqual(self.shop.stock_entries, [])
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)
        self.assertEqual(out["message"]["level"], "warning")

    def test_q4e_a_lot_not_blocked_again_is_said_even_when_the_transfer_failed(self):
        self.shop.refuse = None
        orig = self.shop.create

        def refused(doctype, body, timeout=None):
            raise app.TenantError("POST Stock Entry -> HTTP 403", 403, "PermissionError")
        self.shop.create = refused
        self.shop.fail_reblock = {"AMOX-A"}
        code, out = self.move()
        self.assertTrue(out["message"]["body"].startswith("Lot AMOX-A is not blocked again"), out["message"]["body"])

    def test_q4d_the_problems_come_first_so_desks_280_characters_never_cut_them(self):
        for i in range(6):
            store = f"Westlands branch number {i} - ICG"
            self.shop.warehouses[store] = "iStore"
            self.shop.bundles.append({"name": f"X{i}", "voucher_type": "Stock Entry", "voucher_no": f"STE-X{i}",
                                      "warehouse": store, "docstatus": 1, "is_cancelled": 0,
                                      "entries": [{"batch_no": "AMOX-A", "qty": 1}]})
        self.shop.refuse_transfer = FRONT
        code, out = self.move()
        self.assertTrue(out["message"]["body"].startswith(f"Not moved: "), out["message"]["body"])

    def test_q4_a_lot_the_app_cannot_block_again_is_said_first(self):
        self.shop.fail_reblock = {"AMOX-A"}
        code, out = self.move()
        self.assertTrue(out["message"]["body"].startswith("Lot AMOX-A is not blocked again: press Block these batches now."),
                        out["message"]["body"])
        self.assertEqual(out["message"]["level"], "warning")

    def test_q5_no_quarantine_store_in_the_settings_is_said_and_nothing_moves(self):
        self.shop.settings["quarantine_stores"] = ""
        code, out = self.move()
        self.assertIn("List your quarantine stores", out["message"]["body"])
        self.assertEqual(self.shop.stock_entries, [])
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)

    def test_q6_a_company_with_two_quarantine_stores_names_one_on_the_stores_progress(self):
        self.shop.warehouses["Quarantine 2 - ICG"] = "iStore"
        code, out = self.move()
        self.assertEqual(self.shop.stock_entries, [])
        self.assertIn(f"{DISP}, {FRONT}: name a quarantine store on Recall store progress", out["message"]["body"])
        self.progress()[DISP]["quarantine_store"] = "Quarantine 2 - ICG"
        self.move()
        self.assertEqual([(r["s_warehouse"], r["t_warehouse"]) for b, _ in self.shop.stock_entries for r in b["items"]],
                         [(DISP, "Quarantine 2 - ICG")])

    def test_q6b_of_a_companys_quarantine_stores_the_one_under_the_stores_own_parent_is_used(self):
        """A chain keeps one quarantine store per store: no one names it on every recall."""
        self.shop.warehouses["Quarantine 2 - ICG"] = "iStore"
        self.shop.parents.update({DISP: "Nairobi - ICG", QUAR: "Nairobi - ICG", FRONT: "Mombasa - ICG",
                                  "Quarantine 2 - ICG": "Mombasa - ICG"})
        code, out = self.move()
        self.assertEqual(out["message"]["level"], "success", out)
        self.assertEqual({r["s_warehouse"]: r["t_warehouse"] for b, _ in self.shop.stock_entries for r in b["items"]},
                         {DISP: QUAR, FRONT: "Quarantine 2 - ICG"})

    def test_q6c_the_answer_names_each_store_its_count_and_where_it_went_in_140_characters(self):
        """The walk (PH-AF2C A4): *Moved 29 to quarantine from 3 stores* named neither the stores nor where."""
        moved = [(f"Branch {i} - WP", "Quarantine - WP", 9 + i, "MAT-STE-00001") for i in range(8)]
        words, counted = recall.moved_words(moved)
        self.assertTrue(counted)
        self.assertLessEqual(len(words), 140)
        self.assertTrue(words.startswith("Moved 9 from Branch 0 - WP, 10 from Branch 1 - WP"), words)
        self.assertRegex(words, r" into Quarantine - WP, and \d more stores$")
        two, counted = recall.moved_words([("Nyali", "Quarantine - MB", 10, ""), ("Westlands", "Quarantine - WP", 9, "")])
        self.assertEqual((two, counted), ("Moved 10 from Nyali into Quarantine - MB; 9 from Westlands into Quarantine - WP", False))

    def test_q7_the_moved_stock_can_then_be_disposed_of_from_quarantine(self):
        """The walk's next stop: the disposal entry found no stock of the lot in Quarantine."""
        self.move()
        held = sum(e["qty"] for b in self.shop.bundles if b["warehouse"] == QUAR for e in b["entries"]
                   if e["batch_no"] == "AMOX-A")
        self.assertEqual(held, 41)

    def test_q8_the_press_is_signed_with_its_own_secret(self):
        f = {"name": "RCL-00001", "lots": [{"batch": "AMOX-A"}]}
        raw = press_body(NOTICE, "RCL-00001", f)
        self.assertEqual(call(self.svc, "/press/quarantine", raw, "s40-block")[0], 401)


DISPOSAL = "PP RCL Disposal Record"


class Disposal(unittest.TestCase):
    """*Prepare the disposal* on a recall notice and *Make stock entry* on its disposal record (the Kenyan walk, PH-AF2C
    A4: the recalled lot could not be chosen on the record, and after *Record the visit* nothing took the destroyed
    packs off the stock). Driven as Desk sends the presses, after *Block these batches* and *Move to quarantine*; the
    issue passes the app's own disposal check, called as the shop calls it before the issue books."""

    def setUp(self):
        self.shop = FakeTenant()
        self.shop.put_own("Recall Notice", "RCL-00001", {"notice_ref": "PPB/RC/2026/0415", "recall_class": "Class I",
                                                          "status": "Open", "lots": []})
        self.svc = service(self.shop)
        self.shop.issue_check = self.check
        call(self.svc, "/press/block", press_body(NOTICE, "RCL-00001", notice_fields(["AMOX-A"])))

    def check(self, body):
        """The shop's call of the disposal check on the app's own issue: the subscription's fields, in thousandths."""
        fields = {"name": body["name"], "purpose": body["purpose"], "posting_date": day(0),
                  "pp_rcl_disposal_record": body.get("pp_rcl_disposal_record"),
                  "items": [{"item_code": r["item_code"], "qty": r["qty"] * 1000, "transfer_qty": r["qty"] * 1000,
                             "s_warehouse": r["s_warehouse"], "t_warehouse": None, "batch_no": r.get("batch_no"),
                             "serial_and_batch_bundle": None} for r in body["items"]]}
        code, out = call(self.svc, "/check/disposal", check_body("Stock Entry", fields, user="officer@shop"))
        self.verdicts.append(out)
        return out["verdict"]

    verdicts: list

    def move(self):
        f = {"name": "RCL-00001", "notice_ref": "PPB/RC/2026/0415", "lots": [{"batch": "AMOX-A"}]}
        return call(self.svc, "/press/quarantine", press_body(NOTICE, "RCL-00001", f))

    def prepare(self):
        self.verdicts = []
        f = {"name": "RCL-00001", "notice_ref": "PPB/RC/2026/0415", "lots": [{"batch": "AMOX-A"}]}
        return call(self.svc, "/press/dispose", press_body(NOTICE, "RCL-00001", f))

    def record_visit(self, name="DSP-00001"):
        """The officer, with the inspector there: the visit's four fields, then *Record the visit*."""
        self.shop.get_own("Disposal Record", name).update(
            workflow_state="PP RCL Visit recorded", officer_name="J. Mwangi", authority="PPB", visit_date=day(0),
            signed_form="/private/files/ppb-form.pdf")

    def issue(self, name="DSP-00001"):
        self.verdicts = []
        return call(self.svc, "/press/dispose", press_body(DISPOSAL, name, {"name": name}))

    def held(self, store=QUAR, lot="AMOX-A"):
        return sum(e["qty"] for b in self.shop.bundles if b["warehouse"] == store and b["docstatus"] == 1
                   for e in b["entries"] if e["batch_no"] == lot)

    def test_p1_one_record_per_quarantine_store_filled_from_the_notice_and_opened(self):
        self.move()
        code, out = self.prepare()
        self.assertEqual(code, 200)
        rec = self.shop.get_own("Disposal Record", "DSP-00001")
        self.assertEqual((rec["store"], rec["notice"], rec["reason"], rec["lines"]),
                         (QUAR, "RCL-00001", "Recalled", [{"item": "AMOX", "batch": "AMOX-A", "qty": 41}]))
        self.assertEqual(out["open_record"], {"doctype": DISPOSAL, "name": "DSP-00001"})
        self.assertEqual(out["message"]["body"], "DSP-00001 is open: set each line's count to what was destroyed (the "
                                                 "counts lock at Record the visit), record the regulator's visit, then "
                                                 f"press Make stock entry. Prepared DSP-00001 ({QUAR}: 41 of lot AMOX-A).")
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)            # the lot is filled, never unblocked

    def test_p2_a_second_press_makes_no_second_record_while_its_stock_entry_is_not_made(self):
        self.move()
        self.prepare()
        self.record_visit()
        code, out = self.prepare()
        self.assertEqual(sum(1 for dt, _ in self.shop.own if dt == DISPOSAL), 1)
        self.assertEqual(out["open_record"]["name"], "DSP-00001")
        self.assertEqual(out["message"]["body"], "DSP-00001 is open: its visit is recorded, so press Make stock entry. "
                                                 f"Already prepared, its stock entry not yet made: DSP-00001 ({QUAR}; "
                                                 "visit recorded).")

    def test_p2b_a_record_in_a_step_the_customer_added_gets_no_second_and_the_answer_says_where_it_is(self):
        self.move()
        self.prepare()
        self.shop.get_own("Disposal Record", "DSP-00001")["workflow_state"] = "Area manager checked"
        code, out = self.prepare()
        self.assertEqual(sum(1 for dt, _ in self.shop.own if dt == DISPOSAL), 1)
        self.assertEqual(out["message"]["body"], "DSP-00001 is open, at Area manager checked: Make stock entry shows only at "
                                                 f"Visit recorded. Already prepared, its stock entry not yet made: DSP-00001 ({QUAR}; "
                                                 "at Area manager checked).")

    def test_p3_each_quarantine_store_gets_its_own_record_for_its_own_stores_disposal_check(self):
        self.shop.warehouses["Quarantine 2 - ICG"] = "iStore"
        self.shop.parents.update({DISP: "Nairobi - ICG", QUAR: "Nairobi - ICG", FRONT: "Mombasa - ICG",
                                  "Quarantine 2 - ICG": "Mombasa - ICG"})
        self.move()
        code, out = self.prepare()
        recs = {r["store"]: r["lines"][0]["qty"] for (dt, _), r in self.shop.own.items() if dt == DISPOSAL}
        self.assertEqual(recs, {QUAR: 32, "Quarantine 2 - ICG": 9})
        self.assertEqual(out["open_record"]["name"], "DSP-00001")
        self.record_visit()
        code, out = self.issue()
        self.assertEqual(out["message"]["level"], "success", out)
        self.assertEqual((self.held(), self.held("Quarantine 2 - ICG")), (0, 9))      # the other store's stays

    def test_p4_before_the_move_nothing_is_prepared_and_the_next_step_is_named(self):
        code, out = self.prepare()
        self.assertEqual(out["message"]["level"], "warning")
        self.assertIn("press Move to quarantine first", out["message"]["body"])
        self.assertFalse(any(dt == DISPOSAL for dt, _ in self.shop.own))

    def test_i1_make_stock_entry_takes_the_destroyed_packs_off_and_the_lot_stays_blocked(self):
        self.move()
        self.prepare()
        self.record_visit()
        writes = len([w for w in self.shop.writes if w[1] == "Batch"])
        code, out = self.issue()
        self.assertEqual((code, out["message"]["level"]), (200, "success"), out)
        (body, name), = [e for e in self.shop.stock_entries if e[0]["purpose"] == "Material Issue"]
        self.assertEqual((body["stock_entry_type"], body["company"], body["pp_rcl_disposal_record"], body["docstatus"]),
                         ("Material Issue", "iStore", "DSP-00001", 1))
        self.assertEqual([(r["item_code"], r["batch_no"], r["qty"], r["s_warehouse"], r["use_serial_batch_fields"])
                          for r in body["items"]], [("AMOX", "AMOX-A", 41, QUAR, 1)])
        self.assertEqual(self.verdicts, [{"verdict": "allow"}])           # the witness rule's own check let it through
        self.assertEqual(self.held(), 0)                                   # Quarantine falls by the destroyed packs
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)
        self.assertEqual([w[3]["disabled"] for w in self.shop.writes if w[1] == "Batch"][writes:], [0, 1])
        self.assertEqual(out["message"]["body"], f"Took 41 of lot AMOX-A off the stock of {QUAR} ({name}).")
        self.assertTrue(out["refresh"])

    def test_i2_a_second_press_issues_nothing_more(self):
        self.move()
        self.prepare()
        self.record_visit()
        self.issue()
        n = len(self.shop.stock_entries)
        code, out = self.issue()
        self.assertEqual(len(self.shop.stock_entries), n)
        self.assertEqual(out["message"]["body"], "Already taken off the stock by MAT-STE-00002.")
        code, out = self.prepare()                                        # and nothing is left to prepare
        self.assertIn("None of these lots is in a quarantine store", out["message"]["body"])

    def test_i3_a_refused_issue_is_said_and_the_lot_is_blocked_again(self):
        self.move()
        self.prepare()
        self.record_visit()
        self.shop.lock_rule_on = False                                     # the disposal check now refuses it
        code, out = self.issue()
        self.assertEqual(out["message"]["level"], "warning")
        self.assertIn("iVendNext refused to take it off the stock", out["message"]["body"])
        self.assertEqual(self.verdicts[0]["verdict"], "refuse")
        self.assertEqual((self.held(), self.shop.lots["AMOX-A"]["disabled"]), (41, 1))

    def test_i4_a_lot_the_app_cannot_block_again_is_said_first(self):
        self.move()
        self.prepare()
        self.record_visit()
        self.shop.fail_reblock = {"AMOX-A"}
        code, out = self.issue()
        self.assertTrue(out["message"]["body"].startswith("Lot AMOX-A is not blocked again"), out["message"]["body"])
        self.assertEqual(out["message"]["level"], "warning")

    def test_i5_a_line_counted_0_is_left_out_and_a_record_with_no_count_is_never_issued(self):
        """A lot on the record that was not destroyed is counted 0: it stays in quarantine."""
        call(self.svc, "/press/block", press_body(NOTICE, "RCL-00001", notice_fields(["AMOX-A", "TRAM-A"])))
        f = {"name": "RCL-00001", "notice_ref": "PPB/RC/2026/0415", "lots": [{"batch": "AMOX-A"}, {"batch": "TRAM-A"}]}
        call(self.svc, "/press/quarantine", press_body(NOTICE, "RCL-00001", f))
        call(self.svc, "/press/dispose", press_body(NOTICE, "RCL-00001", f))
        rec = self.shop.get_own("Disposal Record", "DSP-00001")
        for line in rec["lines"]:
            line["qty"] = 0
        self.record_visit()
        code, out = self.issue()
        self.assertTrue(out["message"]["body"].startswith("DSP-00001 cannot be issued: no line has a count above 0."),
                        out["message"]["body"])
        self.assertFalse([e for e in self.shop.stock_entries if e[0]["purpose"] == "Material Issue"])
        rec["lines"][1]["qty"] = 4                                          # TRAM-A: 4 destroyed, AMOX-A none
        code, out = self.issue()
        (body, _), = [e for e in self.shop.stock_entries if e[0]["purpose"] == "Material Issue"]
        self.assertEqual([(r["batch_no"], r["qty"]) for r in body["items"]], [("TRAM-A", 4)])
        self.assertEqual((self.held(), self.held(lot="TRAM-A")), (41, 6))
        self.assertEqual((self.shop.lots["AMOX-A"]["disabled"], self.shop.lots["TRAM-A"]["disabled"]), (1, 1))

    def test_i8_the_lots_count_comes_off_its_own_store_and_lot_only(self):
        """Quarantine holds 29 of the recalled lot and 7 of another lot of the item; the front store still holds some
        of the recalled lot. 9 destroyed: Quarantine's recalled lot falls to 20, nothing else moves."""
        self.shop.lots["AMOX-C"] = {"item": "AMOX", "expiry_date": day(450), "disabled": 0, "batch_qty": 7,
                                    "modified": "2026-10-20 10:00:00.000001"}
        self.shop.bundles.append({"name": "BQ", "voucher_type": "Purchase Receipt", "voucher_no": "PR-Q", "warehouse": QUAR,
                                  "docstatus": 1, "is_cancelled": 0,
                                  "entries": [{"batch_no": "AMOX-A", "qty": 29}, {"batch_no": "AMOX-C", "qty": 7}]})
        self.shop.create(DISPOSAL, {"store": QUAR, "notice": "RCL-00001", "reason": "Recalled",
                                    "lines": [{"item": "AMOX", "batch": "AMOX-A", "qty": 9}]})
        self.record_visit()
        front = self.held(FRONT)
        code, out = self.issue()
        self.assertEqual(out["message"]["level"], "success", out)
        self.assertEqual((self.held(), self.held(lot="AMOX-C"), self.held(FRONT)), (20, 7, front))
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)

    def test_i9_never_more_than_the_store_holds_even_where_the_shop_allows_negative_stock(self):
        """Where the shop allows negative stock the engine skips its lot check, so an issue of more than the store
        holds would book: the app reads the ledger first and refuses it, the lot never unblocked."""
        self.shop.negative_stock = True
        self.move()
        self.prepare()
        self.shop.get_own("Disposal Record", "DSP-00001")["lines"][0]["qty"] = 50
        self.record_visit()
        writes = len([w for w in self.shop.writes if w[1] == "Batch"])
        code, out = self.issue()
        self.assertEqual(out["message"]["body"], f"DSP-00001 cannot be issued: {QUAR} holds 41 of lot AMOX-A, not 50. "
                                                 + recall.WAY_OUT)
        self.assertFalse([e for e in self.shop.stock_entries if e[0]["purpose"] == "Material Issue"])
        self.assertEqual(len([w for w in self.shop.writes if w[1] == "Batch"]), writes)
        self.assertEqual(self.held(), 41)

    def test_i10_the_shop_refusing_the_apps_user_is_said_and_the_lot_is_blocked_again(self):
        self.move()
        self.prepare()
        self.record_visit()
        orig = self.shop.create

        def refused(doctype, body, timeout=None):
            if doctype == "Stock Entry":
                raise app.TenantError("POST Stock Entry -> HTTP 403", 403, "PermissionError")
            return orig(doctype, body, timeout)
        self.shop.create = refused
        code, out = self.issue()
        self.assertEqual(out["message"]["body"], app.REFUSED)
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)
        self.assertEqual([w[3]["disabled"] for w in self.shop.writes if w[1] == "Batch"][-2:], [0, 1])

    def test_p5_a_hand_made_record_with_no_lot_is_not_this_notices_and_is_never_issued(self):
        """The walk's DSP-00021: opened from the notice by hand, the recalled lot could not be chosen, so it was saved
        with its store, item and count, no lot, and its visit recorded."""
        self.move()
        self.shop.create(DISPOSAL, {"store": QUAR, "notice": "RCL-00001", "reason": "Expired",
                                    "lines": [{"item": "AMOX", "batch": None, "qty": 9}]})
        self.record_visit("DSP-00001")
        code, out = self.prepare()
        rec = self.shop.get_own("Disposal Record", "DSP-00002")
        self.assertEqual((out["open_record"]["name"], rec["reason"], rec["lines"]),
                         ("DSP-00002", "Recalled", [{"item": "AMOX", "batch": "AMOX-A", "qty": 41}]))
        code, out = self.issue("DSP-00001")
        self.assertEqual(out["message"]["level"], "warning")
        self.assertEqual(out["message"]["body"], "DSP-00001 cannot be issued: line 1 names no lot of AMOX. A wrong line "
                                                 "after the visit: your administrator deletes this record, then press "
                                                 "Prepare the disposal again.")
        self.assertFalse([e for e in self.shop.stock_entries if e[0]["purpose"] == "Material Issue"])
        self.assertEqual(self.held(), 41)

    def test_p6_a_waiting_records_count_set_to_what_was_destroyed_is_said_beside_the_stores(self):
        self.move()
        self.prepare()
        self.shop.get_own("Disposal Record", "DSP-00001")["lines"][0]["qty"] = 30      # the inspector saw 30 destroyed
        code, out = self.prepare()
        self.assertIn(f"DSP-00001 ({QUAR}: lists 30, the store now holds 41)", out["message"]["body"])
        self.record_visit()
        code, out = self.issue()
        self.assertEqual((out["message"]["body"], self.held()),
                         (f"Took 30 of lot AMOX-A off the stock of {QUAR} (MAT-STE-00002).", 11))
        code, out = self.prepare()                          # what is left gets a record of its own
        self.assertEqual(out["open_record"]["name"], "DSP-00002")
        self.assertEqual(self.shop.get_own("Disposal Record", "DSP-00002")["lines"],
                         [{"item": "AMOX", "batch": "AMOX-A", "qty": 11}])

    def test_p7_a_notice_of_several_lots_gives_one_record_a_line_per_lot_issued_together(self):
        call(self.svc, "/press/block", press_body(NOTICE, "RCL-00001", notice_fields(["AMOX-A", "TRAM-A"])))
        f = {"name": "RCL-00001", "notice_ref": "PPB/RC/2026/0415", "lots": [{"batch": "AMOX-A"}, {"batch": "TRAM-A"}]}
        call(self.svc, "/press/quarantine", press_body(NOTICE, "RCL-00001", f))
        self.verdicts = []
        code, out = call(self.svc, "/press/dispose", press_body(NOTICE, "RCL-00001", f))
        rec = self.shop.get_own("Disposal Record", "DSP-00001")
        self.assertEqual(rec["lines"], [{"item": "AMOX", "batch": "AMOX-A", "qty": 41},
                                        {"item": "TRAM", "batch": "TRAM-A", "qty": 10}])
        self.assertIn(f"({QUAR}: 51 of 2 lots)", out["message"]["body"])
        self.record_visit()
        code, out = self.issue()
        self.assertEqual(out["message"]["body"], f"Took 51 of 2 lots off the stock of {QUAR} (MAT-STE-00002).")
        self.assertEqual((self.held(), self.held(lot="TRAM-A")), (0, 0))
        self.assertEqual((self.shop.lots["AMOX-A"]["disabled"], self.shop.lots["TRAM-A"]["disabled"]), (1, 1))

    def test_i7_a_post_not_answered_in_time_is_said_and_a_second_press_checks(self):
        self.move()
        self.prepare()
        self.record_visit()
        self.shop.issue_times_out = True                    # it booked; its answer never came
        code, out = self.issue()
        self.assertEqual((code, out["message"]["level"]), (200, "warning"))
        self.assertEqual(out["message"]["body"], "iVendNext did not answer in time, so it may not have been taken off the "
                                                 "stock. Press Make stock entry again to check.")
        self.assertEqual(self.shop.lots["AMOX-A"]["disabled"], 1)
        self.shop.issue_times_out = False
        code, out = self.issue()
        self.assertEqual(out["message"]["body"], "Already taken off the stock by MAT-STE-00002.")

    def test_i6_the_two_buttons_answer_on_their_own_secret(self):
        raw = press_body(DISPOSAL, "DSP-00001", {"name": "DSP-00001"})
        self.assertEqual(call(self.svc, "/press/dispose", raw, "s40-quarantine")[0], 401)


class Worklist(unittest.TestCase):
    def setUp(self):
        self.shop = FakeTenant()
        self.shop.put_own("Expiry Worklist", "EXW-00001", {"store": None, "near": [], "no_expiry": []})
        self.svc = service(self.shop)

    def press(self, store=None, window=None):
        raw = press_body("PP RCL Expiry Worklist", "EXW-00001", {"name": "EXW-00001", "store": store, "window_days": window})
        return call(self.svc, "/press/worklist", raw)

    def doc(self):
        return self.shop.get_own("Expiry Worklist", "EXW-00001")

    def test_w1_lots_with_stock_inside_the_window_and_past_their_date(self):
        code, out = self.press()
        self.assertEqual(code, 200)
        got = [(r["batch"], r["store"], r["qty"], r["days_left"]) for r in self.doc()["near"]]
        self.assertEqual(got, [("TRAM-X", DISP, 4, -3), ("PARA-A", DISP, 20, 30)])
        self.assertEqual(self.doc()["window_days"], 90)

    def test_w1b_each_row_names_the_product_and_its_expiry_and_the_message_reads_right(self):
        """The walk (PH-AF2B A1 job 2): rows showed only a lot code; *1 lot expire*."""
        self.shop.lots["PARA-A"]["item_name"] = "Paracetamol 500 mg tablets"
        code, out = self.press(window=40)
        row = next(r for r in self.doc()["near"] if r["batch"] == "PARA-A")
        self.assertEqual((row["item_name"], row["expiry_date"]), ("Paracetamol 500 mg tablets", day(30)))
        tram = next(r for r in self.doc()["near"] if r["batch"] == "TRAM-X")
        self.assertEqual(tram["item_name"], "TRAM")                  # a lot with no name read shows its item code
        # one line over the rows (KITAPPSOWED3): the count, the past and today's; each row says When
        self.assertEqual((out.get("refresh"), out["message"]["body"]), (True, "Refreshed: 2 lots near expiry, 1 past its date."))
        t_exp, p_exp = recall.date_of(day(-3)), recall.date_of(day(30))
        mon = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
        self.assertEqual((tram["when"], row["when"]), (f"Past its date ({t_exp.day} {mon[t_exp.month - 1]})",
                                                      f"In 30 days, {p_exp.day} {mon[p_exp.month - 1]}"))
        self.assertEqual([recall.when_words(n) for n in (0, 1, 5)], ["Today", "Tomorrow", "In 5 days"])
        d = recall.date_of("2026-12-14")
        self.assertEqual([recall.when_words(0, d), recall.when_words(1, d)], ["Today, 14 Dec", "Tomorrow, 14 Dec"])

    def test_w2_a_narrower_window_and_one_store(self):
        self.press(window=10)
        self.assertEqual([r["batch"] for r in self.doc()["near"]], ["TRAM-X"])
        self.press(store=QUAR)
        self.assertEqual(self.doc()["near"], [])

    def test_w3_the_pharmacists_action_is_kept_across_a_refresh(self):
        self.press()
        self.shop.get_own("Expiry Worklist", "EXW-00001")["near"][1]["action"] = "Returned to supplier"
        self.press()
        self.assertEqual({r["batch"]: r["action"] for r in self.doc()["near"]},
                         {"TRAM-X": "To check", "PARA-A": "Returned to supplier"})

    def price(self, rate, lot="PARA-A", frm=-1, upto=30, **kw):
        self.shop.prices.append(dict({"name": f"IP-{len(self.shop.prices)}", "batch_no": lot, "price_list_rate": rate,
                                      "currency": "KES", "selling": 1, "valid_from": day(frm),
                                      "valid_upto": day(upto) if upto is not None else None}, **kw))

    def test_w6_a_marked_down_lot_shows_its_price_and_end_and_reads_marked_down(self):
        """The walk (PH-AF2C A5a): after Mark down the worklist still read *To check*, even after Refresh, and showed no
        price. Each lot's own selling price valid today is read from the shop's prices (whoever wrote it)."""
        self.price(700, price_list="Members")                   # another list's: the lowest of today's is shown
        self.price(680)
        self.price(650, frm=-10, upto=-1)                       # ended yesterday: not today's
        self.price(600, frm=2)                                  # starts after today: not today's
        self.price(500, buying=1, selling=0)                    # a buying price is never the lot's selling price
        code, out = self.press()
        rows = {r["batch"]: r for r in self.doc()["near"]}
        mon = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
        end = recall.date_of(day(30))
        self.assertEqual((rows["PARA-A"]["price"], rows["PARA-A"]["action"]),
                         (f"KES 680.00 until {end.day} {mon[end.month - 1]}", "Marked down"))
        self.assertEqual((rows["TRAM-X"]["price"], rows["TRAM-X"]["action"]), ("", "To check"))
        self.assertIn(("rows", "Item Price", '[["batch_no", "in", ["PARA-A", "TRAM-X"]], ["selling", "=", 1], '
                       '["customer", "is", "not set"], ["supplier", "is", "not set"]]'),
                      self.shop.reads)

    def test_w6b_the_shops_own_selling_list_first_then_the_lowest_in_its_currency(self):
        self.shop.selling = "Standard Selling"
        self.price(650, price_list="Members")
        self.price(5, price_list="Dollar list", currency="USD")          # another currency: never compared
        self.price(680, price_list="Standard Selling")
        self.press()
        self.assertTrue({r["batch"]: r for r in self.doc()["near"]}["PARA-A"]["price"].startswith("KES 680.00"))
        self.shop.prices = [p for p in self.shop.prices if p["price_list"] != "Standard Selling"]
        self.press()
        self.assertTrue({r["batch"]: r for r in self.doc()["near"]}["PARA-A"]["price"].startswith("KES 650.00"))

    def near(self):
        self.shop.received.clear()
        self.press()
        return {r["batch"]: (r["price"].split(" until")[0], r["action"]) for r in self.doc()["near"]}

    def test_w8_a_price_made_for_one_customer_never_leaves_the_site_and_is_not_the_lots(self):
        """A lot one customer has a price for read *Marked down*, though nobody had marked it down."""
        self.price(5, customer="Weaverbird Clinic")
        self.assertEqual(self.near(), {"PARA-A": ("", "To check"), "TRAM-X": ("", "To check")})
        self.assertEqual(self.shop.received, [])
        self.price(680)                                         # beside the store's own price for the lot: that one is shown
        self.assertEqual(self.near()["PARA-A"], ("KES 680.00", "Marked down"))
        self.assertEqual([r["price_list_rate"] for r in self.shop.received], [680])

    def test_w8b_a_price_made_with_one_supplier_the_same(self):
        self.price(4, supplier="Dairy Co", buying=1)             # a list kept for buying and selling holds both
        self.assertEqual(self.near()["PARA-A"], ("", "To check"))
        self.price(680)
        self.assertEqual(self.near()["PARA-A"], ("KES 680.00", "Marked down"))
        self.assertEqual([r["price_list_rate"] for r in self.shop.received], [680])

    def test_w8c_a_row_that_read_marked_down_for_one_customers_price_goes_back_at_the_next_refresh(self):
        self.price(5, customer="Weaverbird Clinic")
        self.press()
        self.shop.get_own("Expiry Worklist", "EXW-00001")["near"][1].update(price="KES 5.00", action="Marked down")
        self.assertEqual(self.near()["PARA-A"], ("", "To check"))

    def test_w8d_only_what_the_worklist_uses_is_asked_for(self):
        self.price(680, customer="", supplier="", note="a person's words")     # an emptied field reads as not set
        self.near()
        self.assertEqual([sorted(r) for r in self.shop.received],
                         [["batch_no", "currency", "packing_unit", "price_list", "price_list_rate", "uom", "valid_from",
                           "valid_upto"]])
        self.assertEqual({f for r in self.shop.item_answers for f in r}, {"name", "stock_uom", "has_expiry_date"})

    def lot_price(self, *rows):
        """The line's price with these price rows on the site, in either writing order."""
        self.shop.items["PARA"]["stock_uom"] = "Tablet"
        said = set()
        for order in (rows, rows[::-1]):
            self.shop.prices = []
            for r in order:
                self.price(**r)
            said.add(self.near()["PARA-A"])
        self.assertEqual(len(said), 1, said)
        return said.pop()

    def test_w9_a_lot_sold_by_the_box_and_by_the_tablet_shows_the_tablets_price(self):
        box, tablet = {"rate": 680, "uom": "Box"}, {"rate": 8, "uom": "Tablet"}
        self.assertEqual(self.lot_price(box, tablet), ("KES 8.00", "Marked down"))
        self.assertEqual(self.lot_price(box), ("KES 680.00 per Box", "Marked down"))        # no tablet price: with its unit
        self.assertEqual(self.lot_price(tablet), ("KES 8.00", "Marked down"))
        self.assertEqual(self.lot_price(tablet, {"rate": 0.5, "uom": "Strip"}), ("KES 8.00", "Marked down"))    # never a lower one
        self.assertEqual(self.lot_price(box, {"rate": 9, "uom": ""}), ("KES 9.00", "Marked down"))      # no unit named: any unit's
        self.assertEqual(self.lot_price({"rate": 7, "uom": "Tablet", "packing_unit": 10}, tablet), ("KES 8.00", "Marked down"))

    def test_w9a_an_item_kept_by_the_box_shows_the_boxs_price(self):
        self.shop.lots["PARA-A"]["item"] = "AMOX"              # its stock unit is Box
        box, tablet = {"rate": 680, "uom": "Box"}, {"rate": 8, "uom": "Tablet"}
        self.assertEqual(self.lot_price(box, tablet), ("KES 680.00", "Marked down"))
        self.assertEqual(self.lot_price(tablet), ("KES 8.00 per Tablet", "Marked down"))

    def test_w9b_of_two_prices_in_force_the_newest_as_the_till_charges(self):
        old, new = {"rate": 3, "frm": -20, "uom": "Tablet"}, {"rate": 5, "frm": -2, "uom": "Tablet"}
        self.assertEqual(self.lot_price(old, new), ("KES 5.00", "Marked down"))
        self.assertEqual(self.lot_price(dict(old, rate=6), dict(new, rate=4)), ("KES 4.00", "Marked down"))
        self.assertEqual(self.lot_price(dict(old, rate=6), dict(new, frm=1)), ("KES 6.00", "Marked down"))      # not yet in force
        self.assertEqual(self.lot_price(dict(new, rate=4), dict(new, rate=2, uom="")), ("KES 4.00", "Marked down"))     # the row naming the unit

    def test_w9c_a_price_with_no_first_day_is_the_oldest(self):
        self.shop.items["PARA"]["stock_uom"] = "Tablet"
        self.price(3, uom="Tablet")
        self.shop.prices[0]["valid_from"] = None
        self.price(5, frm=-300, uom="Tablet")
        self.assertEqual(self.near()["PARA-A"], ("KES 5.00", "Marked down"))

    def test_w9d_the_newest_of_each_list_then_the_lowest_of_the_lists(self):
        new = {"rate": 5, "frm": -2, "uom": "Tablet"}
        self.assertEqual(self.lot_price({"rate": 3, "frm": -20, "uom": "Tablet", "price_list": "Members"}, dict(new, price_list="Members"),
                                        dict(new, rate=6, price_list="Standard Selling")), ("KES 5.00", "Marked down"))

    def test_w7_marked_down_by_hand_with_no_price_goes_back_to_to_check(self):
        """The walk: the Action could be set to *Marked down* with no price changed."""
        self.press()
        self.shop.get_own("Expiry Worklist", "EXW-00001")["near"][1]["action"] = "Marked down"
        self.press()
        self.assertEqual({r["batch"]: r["action"] for r in self.doc()["near"]}["PARA-A"], "To check")
        self.price(680, upto=None)                              # a price with no last day
        self.shop.get_own("Expiry Worklist", "EXW-00001")["near"][1]["action"] = "Moved to quarantine"
        self.press()
        row = {r["batch"]: r for r in self.doc()["near"]}["PARA-A"]
        self.assertEqual((row["price"], row["action"]), ("KES 680.00", "Moved to quarantine"))   # the person's choice

    def test_w4_medicine_lots_with_no_expiry_listed_and_others_not(self):
        self.press()
        self.assertEqual([(r["batch"], r["disabled"]) for r in self.doc()["no_expiry"]], [("AMOX-N", 0)])

    def test_w4b_a_no_expiry_lot_on_a_recall_notice_is_marked(self):
        self.shop.put_own("Recall Notice", "RCL-9", {"lots": [{"batch": "AMOX-N"}]})
        self.press()
        self.assertEqual([(r["batch"], r["recalled"]) for r in self.doc()["no_expiry"]], [("AMOX-N", 1)])

    def test_w5_a_disabled_lot_is_not_on_the_near_list(self):
        self.shop.lots["PARA-A"]["disabled"] = 1
        self.press()
        self.assertNotIn("PARA-A", [r["batch"] for r in self.doc()["near"]])


class TestCall(ReadingPoint, unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py), with the tests every point that reads the site shares."""
    ROUTES = {p: (k, SECRETS[k]) for p, k in app.ROUTES.items()}                    # every signed point route of the service
    ALL, PEOPLE = {"PP RCL Settings", "Batch", "Item", "Serial and Batch Bundle"}, {"PP RCL Recall Notice", "POS Invoice", "Sales Invoice"}
    READS = {"/press/block": ALL | PEOPLE | {"PP RCL Recall Store Progress"}, "/press/quarantine": ALL | PEOPLE | {"PP RCL Recall Store Progress", "Warehouse"},
             "/press/dispose": ALL | PEOPLE | {"PP RCL Disposal Record", "Stock Entry", "Warehouse"},
             "/press/worklist": ALL | {"PP RCL Expiry Worklist", "PP RCL Recall Notice", "Item Price"},
             "/check/receipt": ALL, "/check/count": ALL | {"Item Group"}, "/check/disposal": ALL | {"PP RCL Disposal Record", "Stock Entry", "Retail Save Rule", "Item Group"}}

    def test_a_read_of_items_that_brings_names_alone_is_said(self):
        """*Read* on Item taken away: a site still lists the items' names to every app, with no error."""
        for row, status in (({"name": "PARA"}, 403), ({"name": "PARA", "has_expiry_date": 0}, 200)):
            self.site.data = {"Item": [row]}
            for path, _, secret in self.every_route():
                self.assertEqual(self.call(path, secret)[0], status, path)
        seen, rows = [], app.Tenant.rows
        with mock.patch.object(app.Tenant, "rows", lambda door, dt, fields, filters, most=0: seen.append((dt, filters, most)) or rows(door, dt, fields, filters, most)):
            self.call("/check/receipt", SECRETS["receipt"])
        self.assertIn(("Item", [], 1), seen)            # one item that is there, whichever: a name nobody has brings no row, and no limit brings them all

    def make(self, url):
        return app.Service({f"PP_SECRET_{k.upper()}": v for k, v in SECRETS.items()}, app.tenant_of(url, "k:s"))


if __name__ == "__main__":
    unittest.main()
