"""S40: which packs of a recalled lot are still in the store, and the class's clock on the notice (1.3.6). Each case is
worked by hand to the pack; the lot rows are the ones the shop keeps for that kind of sale, as read on our test bench and
on release 26.12.0.

    python3 -m unittest discover -s samples/s40_expiry_recall/tests -p 'test_*.py'
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakeshop import DISP, FRONT, QUAR, FakeTenant, call, day, lots, press_body, service  # noqa: E402

import app  # noqa: E402
import recall  # noqa: E402

NOTICE, LOT = "PP RCL Recall Notice", "LOT-1"


class Shop(unittest.TestCase):
    def setUp(self):
        self.shop = FakeTenant()
        self.shop.lots[LOT] = dict(lots()["AMOX-A"], modified="2026-10-20 10:00:00.000001")
        self.shop.bundles = []
        self.shop.sales = {"POS Invoice": {}, "Sales Invoice": {}, "Delivery Note": {}}
        self.svc = service(self.shop)
        self.notice_of([LOT])
        self.moves("Purchase Receipt", "PR-1", 10)

    def notice_of(self, lots_, **kw):
        self.shop.put_own("Recall Notice", "RCL-00001", dict({
            "notice_ref": "R/1", "recall_class": "Class I", "status": "Open", "received_on": "2026-10-22 08:00:00",
            "depth": None, "start_by": None, "complete_by": None, "worked_out": None,
            "lots": [{"batch": b} for b in lots_]}, **kw))

    def moves(self, vt, vn, qty, store=DISP, lot=LOT, mode=None, posted=None, **kw):
        self.shop.bundles.append(dict({"name": f"B{len(self.shop.bundles)}", "voucher_type": vt, "voucher_no": vn, "warehouse": store,
                                       "docstatus": 1, "is_cancelled": 0, "entries": [{"batch_no": lot, "qty": qty}]}, **kw))
        if vt in self.shop.sales:
            self.shop.sales[vt][vn] = {"customer": "CUST-1", "customer_name": "Amina Otieno", "posting_date": day(-1),
                                       "transaction_mode": mode, "consolidated_invoice": posted, "update_stock": 1}

    def handed_over(self, n, qty, store=DISP):
        """What the till leaves when an order's packs go out: its own document and the delivery note, one row each."""
        self.moves("POS Invoice", f"POS-{n}", -qty, store, mode="Delivery")
        self.moves("Delivery Note", f"DN-{n}", -qty, store)

    level = None

    def press(self, what, **kw):
        rec = self.notice()
        rec.update(kw)
        fields = {k: rec.get(k) for k in ("name", "notice_ref", "recall_class", "depth", "received_on", "start_by", "complete_by", "lots")}
        code, out = call(self.svc, f"/press/{what}", press_body(NOTICE, "RCL-00001", fields))
        self.assertEqual(code, 200, out)
        self.level = out["message"]["level"]
        return out["message"]["body"]

    def notice(self):
        return self.shop.get_own("Recall Notice", "RCL-00001")

    def held(self, store=DISP, lot=LOT):
        return self.shop.held(store, lot)

    def trace(self):
        return sorted(r["qty"] for r in self.notice()["customers"])

    def both(self, left, moved, trace, store=DISP):
        self.press("block")
        self.assertEqual(self.trace(), sorted(trace))
        said = self.press("quarantine")
        self.assertEqual((self.held(store), self.held(QUAR)), (left, moved), said)
        self.press("block")
        again = self.press("quarantine")
        self.assertEqual((self.held(store), self.held(QUAR)), (left, moved), again)      # pressed twice: nothing more
        self.assertEqual(self.trace(), sorted(trace))
        self.assertEqual(self.shop.lots[LOT]["disabled"], 1)
        return said


class HandedOver(Shop):
    def test_h1_an_order_handed_over_leaves_nothing_on_the_shelf(self):
        self.handed_over(1, 2)
        said = self.both(0, 8, [2])
        self.assertNotIn("Sold on a till day still open", said)
        progress = self.shop.own[("PP RCL Recall Store Progress", f"RCL-00001--{DISP}")]
        self.assertEqual((progress["qty_found"], progress["qty_quarantined"], progress["status"]), (0, 8, "Done"))

    def test_h2_in_two_parts(self):
        self.handed_over(1, 2)
        self.handed_over(2, 3)
        self.both(0, 5, [2, 3])

    def test_h3_an_order_waiting_and_its_pick_list(self):
        """The order holds no lot; its pick list names two packs, still in the store."""
        self.moves("Pick List", "PICK-1", -2)
        self.both(0, 10, [])

    def test_h4_a_pick_list_delivered_from_desk_counts_once(self):
        self.moves("Pick List", "PICK-1", -2)
        self.moves("Delivery Note", "DN-9", -2)
        self.both(0, 8, [2])

    def test_h5_handed_over_and_given_back(self):
        """The return's row goes onto the credit note, which books it back."""
        self.handed_over(1, 2)
        self.moves("Sales Invoice", "SI-RET", 2)
        self.both(0, 10, [2, -2])

    def test_h6_a_sale_on_a_day_still_open_waits_and_a_hand_over_beside_it_does_not(self):
        self.moves("POS Invoice", "POS-7", -3, mode="Sale")
        self.handed_over(1, 2)
        said = self.both(3, 5, [3, 2])
        self.assertIn(f"left in place: {DISP} 3.", said)

    def test_h7_the_lot_in_two_stores(self):
        self.moves("Stock Entry", "STE-1", 6, FRONT)
        self.handed_over(1, 2)
        self.handed_over(2, 1, FRONT)
        self.press("block")
        self.press("quarantine")
        self.assertEqual((self.held(DISP), self.held(FRONT), self.held(QUAR)), (0, 0, 13))

    def test_h8_another_lots_hand_over_moves_nothing_of_this_one(self):
        self.shop.lots["LOT-2"] = dict(self.shop.lots[LOT])
        self.moves("POS Invoice", "POS-1", -1, mode="Delivery")
        self.shop.bundles[-1]["entries"].append({"batch_no": "LOT-2", "qty": -1})
        self.moves("Delivery Note", "DN-1", -1)
        self.shop.bundles[-1]["entries"].append({"batch_no": "LOT-2", "qty": -1})
        self.both(0, 9, [1])

    def test_h9_the_disposal_counts_what_the_store_holds(self):
        self.handed_over(1, 2)
        self.press("block")
        self.press("quarantine")
        self.press("dispose")
        rec = self.shop.get_own("Disposal Record", "DSP-00001")
        self.assertEqual([(x["batch"], x["qty"]) for x in rec["lines"]], [(LOT, 8)])


    def test_h10_paid_and_not_collected_yet(self):
        """Posted at once with no stock move, so the row stays on the till's sale: the packs are on the shelf, nobody has
        them, and the shop refuses to move them. The answer says to carry them."""
        self.moves("POS Invoice", "POS-1", -2, mode="Sale", posted="SI-1")
        said = self.both(2, 8, [])
        self.assertIn(f"Reserved by a sale to be collected later, so carry them to quarantine by hand: {DISP} 2.", said)
        self.assertNotIn("till day", said)
        self.assertEqual(self.level, "warning")          # someone has to carry them
        self.assertEqual({r["store"]: r["qty"] for r in self.notice()["stock"]}, {DISP: 2, QUAR: 8})
        self.assertEqual(self.shop.own[("PP RCL Recall Store Progress", f"RCL-00001--{DISP}")]["status"], "To do")

    def test_h11_paid_and_collected_later(self):
        """The delivery note takes the sale's row over, and the till's hand-over has one of its own."""
        self.moves("Delivery Note", "DN-1", -2)
        self.moves("POS Invoice", "POS-2", -2, mode="Delivery", posted="SI-1")
        self.both(0, 8, [2])

    def test_h12_paid_and_refunded_before_it_was_collected(self):
        """The refund's invoice moves no stock: it only gives back what the sale reserved."""
        self.moves("POS Invoice", "POS-1", -2, mode="Sale", posted="SI-1")
        self.moves("Sales Invoice", "SI-2", 2)
        self.shop.sales["Sales Invoice"]["SI-2"]["update_stock"] = 0
        said = self.both(0, 10, [])
        self.assertNotIn("by hand", said)

    def test_h14_one_item_taken_now_and_another_collected_later(self):
        """The sale's invoice moves no stock and still names the lot; the delivery note made at once books the packs. The
        shop counts both, so it refuses to move as many as were taken."""
        self.moves("Sales Invoice", "SI-1", -2)
        self.shop.sales["Sales Invoice"]["SI-1"]["update_stock"] = 0
        self.moves("Delivery Note", "DN-1", -2)
        said = self.both(2, 6, [2])
        self.assertIn(f"by hand: {DISP} 2.", said)

    def test_h13_given_back_on_a_day_still_open_is_asked_for_after_the_close(self):
        self.moves("Sales Invoice", "SI-1", -1)
        self.moves("POS Invoice", "POS-2", 1, mode="Sale Return")
        said = self.both(0, 9, [1, -1])
        self.assertIn(f"Given back on a till day still open: {DISP} 1. Press again after the day's close.", said)
        progress = self.shop.own[("PP RCL Recall Store Progress", f"RCL-00001--{DISP}")]
        self.assertEqual((progress["qty_quarantined"], progress["status"]), (9, "To do"))
        self.shop.bundles[2].update(voucher_type="Sales Invoice", voucher_no="SI-2")        # the day closes
        self.shop.sales["Sales Invoice"]["SI-2"] = self.shop.sales["POS Invoice"].pop("POS-2")
        self.press("quarantine")
        self.assertEqual((self.held(), self.held(QUAR), progress["qty_quarantined"], progress["status"]), (0, 10, 10, "Done"))


class TracedOn(Shop):
    def test_t1_move_to_quarantine_leaves_the_traces_time(self):
        self.press("block")
        self.svc.now += 240
        self.moves("Delivery Note", "DN-1", -1)
        self.press("quarantine")
        self.assertEqual((self.notice()["traced_on"], self.trace()), ("2026-10-22 09:00:00", []))
        self.press("block")
        self.assertEqual((self.notice()["traced_on"], self.trace()), ("2026-10-22 09:04:00", [1]))

    def test_t2_a_press_that_traces_no_customer_gives_no_time(self):
        self.press("block", recall_class="Class II")
        self.assertIsNone(self.notice().get("traced_on"))


C1, C2, C3 = (("2026-10-23 08:00:00", "2026-11-05 08:00:00", "Consumer"), ("2026-10-25 08:00:00", "2026-11-12 08:00:00", "Retail"),
              ("2026-10-27 08:00:00", "2026-11-19 08:00:00", "Wholesale"))
TYPED = "2026-10-24 17:30:00"


class Clock(Shop):
    def clock(self):
        n = self.notice()
        return n["start_by"], n["complete_by"], n["depth"]

    def test_k1_a_corrected_class_and_received_time_change_what_the_app_wrote(self):
        self.press("block", recall_class="Class III")
        self.assertEqual(self.clock(), C3)
        self.press("block", recall_class="Class I")
        self.assertEqual(self.clock(), C1)
        self.press("block", received_on="2026-10-21 08:00:00")
        self.assertEqual(self.clock(), ("2026-10-22 08:00:00", "2026-11-04 08:00:00", "Consumer"))
        self.press("block", received_on="2026-10-22 08:00:00", recall_class="Class II")
        self.assertEqual(self.clock(), C2)

    def test_k2_a_date_a_person_typed_stays(self):
        self.press("block")
        self.press("block", start_by=TYPED, recall_class="Class II")
        self.assertEqual(self.clock(), (TYPED, C2[1], "Retail"))
        self.press("block", recall_class="Class III")
        self.assertEqual(self.clock(), (TYPED, C3[1], "Wholesale"))

    def test_k2b_a_corrected_class_that_traces_nobody_keeps_the_earlier_list(self):
        self.moves("Delivery Note", "DN-1", -1)
        self.press("block")
        self.svc.now += 240
        said = self.press("block", recall_class="Class II")
        self.assertIn("customers not traced at retail depth", said)
        self.assertEqual((self.notice()["depth"], self.trace(), self.notice()["traced_on"]), ("Retail", [1], "2026-10-22 09:00:00"))

    def test_k3_a_date_typed_before_the_first_press_stays(self):
        self.press("block", complete_by=TYPED)
        self.press("block", recall_class="Class II")
        self.assertEqual(self.clock(), (C2[0], TYPED, "Retail"))

    def test_k4_a_depth_a_person_chose_stays(self):
        self.press("block", recall_class="Class III", depth="Consumer")
        self.press("block", recall_class="Class II")
        self.assertEqual(self.clock(), C2[:2] + ("Consumer",))

    def test_k5_a_class_with_no_clock_takes_the_old_dates_away(self):
        self.press("block")
        for k in ("start_hours", "days", "depth"):
            self.shop.settings.pop(f"class_3_{k}")
        self.press("block", recall_class="Class III")
        self.assertEqual(self.clock(), (None, None, "Consumer"))

    def test_k6_a_notice_an_earlier_version_pressed(self):
        """Both dates are one class's clock: the app wrote them. One typed by hand: nothing is changed."""
        self.notice_of([LOT], recall_class="Class I", start_by=C3[0], complete_by=C3[1], depth="Wholesale")
        self.press("block")
        self.assertEqual(self.clock(), C1)
        self.notice_of([LOT], recall_class="Class I", start_by=TYPED, complete_by=C3[1], depth="Wholesale")
        self.press("block")
        self.assertEqual(self.clock(), (TYPED, C3[1], "Wholesale"))

        self.notice_of([LOT], recall_class="Class I", start_by=C3[0], complete_by=TYPED, depth="Wholesale")
        self.press("block")
        self.assertEqual(self.clock(), (C3[0], TYPED, "Wholesale"))

    def test_k7_a_site_still_on_an_earlier_version(self):
        """Its notice has no field for what the app wrote, so the site ignores it, and a corrected class still counts."""
        self.shop.lacks = {"worked_out"}
        self.press("block", recall_class="Class III")
        self.press("block", recall_class="Class I")
        self.assertEqual(self.clock(), C1)
        self.assertIsNone(self.notice().get("worked_out"))

    def test_k8_microseconds_are_not_a_persons_date(self):
        self.press("block")
        self.press("block", start_by=C1[0] + ".000000", recall_class="Class II")
        self.assertEqual(self.clock(), C2)


class EveryAddress(Shop):
    """A customer's site refuses a request line over 4,094 bytes; the stand-in shop does too (``rows``)."""

    def test_a1_a_wide_recall(self):
        many = [f"LOT-{'X' * 20}-{i:04d}" for i in range(recall.MOST_LOTS)]
        for i, lot in enumerate(many):
            self.shop.lots[lot] = dict(lots()["AMOX-A"], item="AMOX", modified="2026-10-20 10:00:00.000001")
            self.shop.warehouses[f"The Harbour Road store number {i:03d} - ICG"] = "iStore"
            self.moves("Purchase Receipt", f"PR-{i}", 5, f"The Harbour Road store number {i:03d} - ICG", lot)
        for i in range(400):
            self.moves("POS Invoice", f"ACC-PSINV-2026-{i:05d}", -1, "The Harbour Road store number 000 - ICG", many[0], mode="Delivery")
            self.moves("Delivery Note", f"MAT-DN-2026-{i:05d}", -1, "The Harbour Road store number 000 - ICG", many[0])
        self.shop.bundles[1]["entries"][0]["qty"] = 405
        self.notice_of(many)
        self.press("block")
        self.assertEqual(len(self.notice()["customers"]), 400)
        self.assertEqual(sum(r["qty"] for r in self.notice()["stock"]), 500)
        self.press("quarantine")
        self.assertEqual(sum(self.held(QUAR, lot) for lot in many), 500)

    def test_a2_the_cut_loses_nothing(self):
        names = [f"{i} é & {'n' * (i % 60)}" for i in range(500)]
        parts = app._chunks(names)
        self.assertEqual([n for p in parts for n in p], names)
        self.assertGreater(len(parts), 5)


if __name__ == "__main__":
    unittest.main()
