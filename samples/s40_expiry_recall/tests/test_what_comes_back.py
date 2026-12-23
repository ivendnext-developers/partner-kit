"""What a press brings to the service beside what it uses: a save answers nothing (``bulk_update``; a ``PUT`` is answered with the
whole record), and the notice is read without its tables, so its customers stay on the site. Then what a press says once
nothing is left, and in a chain of many stores.

    python3 -m unittest discover -s samples/s40_expiry_recall/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakeshop import DISP, FRONT, QUAR, FakeTenant, call, press_body, service  # noqa: E402
from test_recall import DISPOSAL, NOTICE, Disposal, notice_fields  # noqa: E402

import app  # noqa: E402
import recall  # noqa: E402

TRACE = 'Traceback (most recent call last):\n  File "x.py", line 1, in save\n    raise ValueError\n'


class Save(unittest.TestCase):
    """``Tenant.save``: what it sends, and that an answer of 200 that refuses is the refusal a ``PUT`` would have been."""

    def setUp(self):
        self.door, self.sent, self.says = app.Tenant("https://shop.example", "k", "s"), [], {}

        def answer(method, url, body, label, timeout=None):
            self.sent.append((method, url, body))
            return self.says
        self.door._open = answer

    def refused(self, exc, *messages):
        said = {"_server_messages": json.dumps([json.dumps({"message": m}) for m in messages])} if messages else {}
        self.says = {"message": {"failed_docs": [{"doc": {}, "exc": exc}]}, **said}
        with self.assertRaises(app.TenantError) as e:
            self.door.save("Batch", "LOT", {"disabled": 1, "modified": "m"})
        return e.exception.code, e.exception.kind

    def test_s1_a_save_asks_for_nothing_back(self):
        self.says = {"message": {"failed_docs": []}}
        self.assertIsNone(self.door.save("Batch", "LOT/1", {"disabled": 1, "modified": "m"}))
        (method, url, body), = self.sent
        self.assertEqual((method, url), ("POST", "https://shop.example/api/method/ivendnext_mpos.api.v1.bulk_update"))
        self.assertEqual(json.loads(body["docs"]), [{"disabled": 1, "modified": "m", "doctype": "Batch", "docname": "LOT/1"}])

    def test_s2_a_refusal_answered_200_has_the_code_and_kind_of_a_refusal(self):
        self.assertEqual(self.refused(TRACE + "x.exceptions.TimestampMismatchError: Error: modified\nPlease refresh", "Please refresh"), (417, app.STALE))
        self.assertEqual(self.refused(TRACE + "x.exceptions.ValidationError: no", "no"), (417, "ValidationError"))
        chained = "\n\nDuring handling of the above exception, another exception occurred:\n\n"
        self.assertEqual(self.refused(TRACE + "x.exceptions.DoesNotExistError: x" + chained + TRACE + "x.exceptions.ValidationError: no", "no"), (417, "ValidationError"))
        self.assertEqual(self.refused(TRACE + "x.exceptions.PermissionError"), (403, "PermissionError"))
        self.assertEqual(self.refused(TRACE + "x.exceptions.DoesNotExistError: Batch LOT not found", "not found"), (404, "DoesNotExistError"))

    def test_s3_a_record_held_by_another_save_is_no_refusal_of_this_one(self):
        self.assertEqual(self.refused(TRACE + "x.exceptions.QueryDeadlockError: (1213, 'Deadlock')"), (500, "QueryDeadlockError"))
        self.assertEqual(self.refused(TRACE + "x.exceptions.QueryTimeoutError: (1205, 'Lock wait')", "a warning")[0], 500)
        self.assertEqual(self.refused(TRACE + "KeyError: 'x'")[0], 500)
        self.says = {"message": {"failed_docs": [{"doc": {}}]}, "_server_messages": "[]"}       # no reason at all: still not saved
        with self.assertRaises(app.TenantError) as e:
            self.door.save("Batch", "LOT", {})
        self.assertEqual(e.exception.code, 500)

    def test_s4_a_save_with_no_such_answer_is_not_taken_for_saved(self):
        for self.says in ({}, {"message": None}, {"message": {}}, []):
            with self.assertRaises(app.TenantError):
                self.door.save("Batch", "LOT", {})

    def test_s5_the_service_has_no_other_way_to_change_a_record(self):
        with open(app.__file__) as f:
            self.assertNotIn('"PUT"', f.read())


class Notice(Disposal):
    """The same shop, its recall traced at consumer depth: its customers stay on the notice, on the site."""

    def test_n1_no_press_reads_the_notice_with_its_customers(self):
        self.assertTrue(self.shop.get_own("Recall Notice", "RCL-00001")["customers"])
        call(self.svc, "/press/block", press_body(NOTICE, "RCL-00001", notice_fields(["AMOX-A"])))
        self.move()
        self.prepare()
        self.assertEqual([r for r in self.shop.reads if r[:2] == ("doc", NOTICE)], [])
        self.assertTrue(self.shop.get_own("Recall Notice", "RCL-00001")["customers"])

    def test_n1b_the_right_notice_is_read_and_nothing_a_person_wrote_is_lost(self):
        self.shop.put_own("Recall Notice", "RCL-00000", {"status": "Open", "lots": []})      # another recall, first in the list
        self.shop.own = dict(sorted(self.shop.own.items()))
        mine = self.shop.get_own("Recall Notice", "RCL-00001")
        mine.update(status="Closed", start_by="2026-10-24 09:00:00")
        blocked_on = mine["blocked_on"]
        said = call(self.svc, "/press/block", press_body(NOTICE, "RCL-00001", notice_fields(["AMOX-A"])))[1]["message"]["body"]
        self.assertIn("1 already blocked", said)
        now = self.shop.get_own("Recall Notice", "RCL-00001")
        self.assertEqual((now["status"], now["start_by"], now["blocked_on"]), ("Closed", "2026-10-24 09:00:00", blocked_on))
        self.assertEqual(self.shop.get_own("Recall Notice", "RCL-00000")["status"], "Open")

    def test_n2_a_notice_that_is_gone_is_no_answer_of_success(self):
        del self.shop.own[(NOTICE, "RCL-00001")]
        self.assertEqual(self.move()[0], 502)

    # ── Prepare the disposal, once nothing is left ──
    def test_n3_all_destroyed_the_answer_names_the_stock_entry_not_a_move(self):
        self.shop.bundles = [b for b in self.shop.bundles if b["name"] != "B2"]     # no till day open
        self.move()
        self.prepare()
        self.record_visit()
        entry = self.issue()[1]["message"]["body"].split("(")[1].split(")")[0]
        code, out = self.prepare()
        self.assertEqual(out["message"]["body"], f"No stock of these lots is left, so there is nothing to destroy. Taken off the stock by {entry}.")
        self.assertEqual((out["message"]["level"], "open_record" in out, sum(1 for dt, _ in self.shop.own if dt == DISPOSAL)), ("info", False, 1))

    def test_n4_all_sold_before_the_recall_names_no_entry(self):
        self.shop.bundles = [b for b in self.shop.bundles if b["voucher_type"] != "Purchase Receipt" and b["name"] not in ("B5", "B6")]
        self.assertEqual(self.prepare()[1]["message"]["body"], "No stock of these lots is left, so there is nothing to destroy.")

    def test_n4b_given_back_on_an_open_day_waits_for_its_close(self):
        self.shop.bundles = [b for b in self.shop.bundles if b["voucher_type"] != "Purchase Receipt" and b["name"] not in ("B5", "B6")]
        self.shop.bundles.append({"name": "B14", "voucher_type": "POS Invoice", "voucher_no": "POS-RET", "warehouse": FRONT, "docstatus": 1, "is_cancelled": 0,
                                  "entries": [{"batch_no": "AMOX-A", "qty": 2}]})
        out = self.prepare()[1]["message"]
        self.assertEqual((out["body"], out["level"]), (f"Given back on a till day still open: {FRONT} 2. After the day's close press Move to quarantine, "
                                                       "then Prepare the disposal.", "warning"))

    def test_n4c_a_draft_or_cancelled_entry_took_nothing(self):
        self.shop.put_own("Disposal Record", "DSP-00009", {"notice": "RCL-00001", "store": QUAR})
        self.shop.entries.append({"name": "MAT-STE-DRAFT", "pp_rcl_disposal_record": "DSP-00009", "docstatus": 0})
        self.shop.bundles = [b for b in self.shop.bundles if b["voucher_type"] != "Purchase Receipt" and b["name"] not in ("B5", "B6")]
        self.assertNotIn("Taken off", self.prepare()[1]["message"]["body"])

    def test_n5_some_still_in_a_store_after_a_disposal_asks_for_the_move(self):
        self.move()
        self.prepare()
        self.record_visit()
        self.issue()                                    # the open day's 3 packs are still at the dispensary
        self.assertIn("press Move to quarantine first", self.prepare()[1]["message"]["body"])


del Disposal        # its own tests run in test_recall.py; Notice takes its helpers
for _n in [n for n in dir(Notice) if n.startswith("test_") and not n.startswith("test_n")]:
    setattr(Notice, _n, None)


class Chain(unittest.TestCase):
    """*Move to quarantine*'s answer holds 280 characters; a chain has more stores than that."""
    STORES = [f"Westlands branch number {i:02d} - ICG" for i in range(30)]
    ONE, WHY, END = STORES[0], "name a quarantine store on Recall store progress", " Each store is on Recall store progress."

    def body(self, *a, **k):
        said = recall.quarantine_answer(*a, **k)["message"]["body"]
        self.assertLessEqual(len(said), 280)
        return said

    def moved(self, n, into=None):
        return [(s, into or s + " Q", 9, "E") for s in self.STORES[:n]]

    def test_c1_thirty_stores_moved_some_waiting_for_the_close(self):
        self.assertEqual(self.body(self.moved(30, QUAR), [], [], {s: 2 for s in self.STORES[:12]}),
                         f"Sold on a till day still open, so left in place: 24 in 12 stores. Press again after the day's close. Moved 270 from 30 stores into {QUAR} (E)." + self.END)
        self.assertEqual(self.body(self.moved(30), [], [], {}, {s: 2 for s in self.STORES}),
                         "Given back on a till day still open: 60 in 30 stores. Press again after the day's close. Moved 270 from 30 stores into their quarantine stores (E)." + self.END)
        said = self.body(self.moved(30, QUAR), [], [])         # nothing to do but read: the first stores' names, and where the rest are
        self.assertTrue(said.startswith(f"Moved 9 from {self.ONE}") and said.endswith(self.END), said)

    def test_c2_what_a_person_does_by_hand_keeps_its_first_names(self):
        self.assertEqual(self.body([], [(s, self.WHY) for s in self.STORES], []), f"Not moved: {self.ONE}, {self.STORES[1]} and 28 more stores: {self.WHY}." + self.END)
        self.assertEqual(self.body(self.moved(30), [], [], {}, {}, {s: 3 for s in self.STORES[:12]}),
                         f"Reserved by a sale to be collected later, so carry them to quarantine by hand: {self.ONE} 3; {self.STORES[1]} 3 and 10 more stores. "
                         "Moved 270 from 30 stores into their quarantine stores (E)." + self.END)

    def test_c3_two_stores_are_both_named_and_no_other_screen_is(self):
        self.assertEqual(self.body([(DISP, QUAR, 32, "E"), (FRONT, QUAR, 9, "E")], [], [], {DISP: 3}),
                         f"Sold on a till day still open, so left in place: {DISP} 3. Press again after the day's close. Moved 32 from {DISP}, 9 from {FRONT} into {QUAR} (E).")

    def test_c4_a_lot_not_blocked_again_still_comes_first(self):
        said = self.body(self.moved(30), [(self.ONE, "x")], ["L1", "L2"], {s: 2 for s in self.STORES}, {}, {s: 1 for s in self.STORES})
        self.assertTrue(said.startswith("Lot L1, L2 is not blocked again: press Block these batches now."), said)

    def test_c6_many_lots_and_many_stores_never_cut_off_what_to_press(self):
        self.assertIn(" more lots is not blocked again: press Block these batches now.", self.body([], [], [f"LOT-2026-{i:05d}" for i in range(40)]))
        said = recall.nothing_left([], {s: 1 for s in self.STORES})["message"]["body"]
        self.assertEqual(said, f"Given back on a till day still open: {self.ONE} 1; {self.STORES[1]} 1 and 28 more stores. After the day's close press Move to quarantine, "
                               "then Prepare the disposal.")

    def test_c5_long_names_never_cut_what_to_do_next(self):
        a, b = "Ruaraka and Thika Road Hypermarket - MVFSM", "Westlands and Parklands Express - MVFSM"
        self.assertIn("Press again after the day's close.", self.body([(b, "Quarantine Nairobi - MVFSM", 9, "MAT-STE-2026-00001")], [(a, self.WHY)], [], {b: 2}))
        self.assertIn("Press again after the day's close.", self.body(self.moved(30), [(s, self.WHY) for s in self.STORES[:9]], [], {s: 2 for s in self.STORES}))


if __name__ == "__main__":
    unittest.main()
