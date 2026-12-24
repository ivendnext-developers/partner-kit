"""S39 on an exchange and a changed order (1.4.1): what a till of release 27.1.0 says of them (``exchange_of``,
``changes_order``), over the stand-in shop, with the documents as that till books them on our test bench (24 Dec 2026): an
order placed for delivery carries no sale reference; a changed order is a new document under its change's own key, naming the
one it replaced, and both stand; a cancel is a return of mode *Order*; a hand-over names its order in
``custom_deliver_against``. A till before that release says neither, and is answered as before."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "service"), str(HERE.parents[2] / "tools" / "contracts")]
import check  # noqa: E402
import rxrules as R  # noqa: E402
from test_service import Base, P, till_body  # noqa: E402

CAP, FILL, ONCE, KEPT, PLAIN = ("COLD", "Food"), ("SYRUP", "Food"), ("PATCH", "Food"), ("DROPS", "Food"), ("BREAD", "Food")


class Till(Base):
    """A till at the counter: each step asks the service, then books what the till books."""

    def setUp(self):
        super().setUp()
        s, both = self.shop, {"returnable": 1, "return_gives_back": 1}
        s.add(f"{P} Drug Schedule", name="CAPPED", axis="Cap", freq_qty=2, freq_days=30, **both)
        s.add(f"{P} Drug Schedule", name="FILLS", axis="Rx", needs_prescription=1, validity_days=90, **both)
        s.add(f"{P} Drug Schedule", name="ONE", axis="Rx", needs_prescription=1, validity_days=90, max_occasions=1, **both)
        s.add(f"{P} Drug Schedule", name="KEEPS", axis="Cap", freq_qty=2, freq_days=30, returnable=1)
        for (code, _), sched in ((CAP, "CAPPED"), (("FLU", ""), "CAPPED"), (FILL, "FILLS"), (ONCE, "ONE"), (KEPT, "KEEPS")):
            s.add("Item", name=code, stock_uom="Nos", variant_of=None)
            s.add(f"{P} Item Schedule", parent=code, schedule=sched, effective_from=None)
        s.add("UOM Conversion Detail", parent="COLD", uom="Pack", conversion_factor=2)
        s.add("POS Opening Entry", name="DAY-1", status="Open")
        self.n, self.day = 0, "DAY-1"

    def ask(self, *lines, ref=None, swap=None, changes=None, rx=None, stage="sale", return_of=None, customer="Ann"):
        self.n += 1
        ref = ref or f"ask-{self.n}"
        body = till_body([(c, g, q) for (c, g), q in lines], rx=rx, sale_ref=ref, stage=stage, return_of=return_of, opening=self.day,
                         customer=customer)
        ctx = body["context"]
        if swap:
            invoice, back = swap
            ctx["exchange_of"] = {"invoice": invoice, "channel": "pos", "paid_by": ["Cash"],
                                  "lines": till_body([(c, g, -q) for (c, g), q in back])["context"]["lines"]}
        if changes:
            ctx["changes_order"] = changes
        if check.available():
            self.assertEqual(check.errors("partner_check", "request", body), [])
        code, out = self.call("/rxc/dispensary", body)
        self.assertEqual(code, 200, out)
        return out["verdict"] == "allow", out.get("reason", "")

    def could(self, *lines, **k):
        """Asked and left: the reservation is taken off again."""
        got, _ = self.ask(*lines, ref="could", **k)
        self.shop.tables[f"{P} Dispensing"] = [r for r in self.shop.rows(f"{P} Dispensing") if r["sale_ref"] != "could"]
        return got

    def book(self, ref="", key="", mode="Sale", lines=(), **k):
        self.n += 1
        name = f"INV-{self.n}"
        self.shop.add("POS Invoice", name=name, docstatus=1, is_return=0, customer="Ann", transaction_mode=mode, custom_mpos_sale_ref=ref or None,
                      custom_mpos_idempotency_key=key or f"key-{self.n}", custom_pos_opening_entry=self.day, **k)
        for (c, _), q in lines:
            self.shop.add("POS Invoice Item", parent=name, item_code=c, stock_qty=q)
        return name

    def sale(self, *lines, rx=None):
        ref = f"sale-{self.n}"
        self.assertEqual(self.ask(*lines, ref=ref, rx=rx), (True, ""))
        return self.book(ref=ref, lines=lines)

    def order(self, *lines, rx=None):
        """An order placed for delivery: its document carries no sale reference."""
        self.assertEqual(self.ask(*lines, ref=f"cart-{self.n}", rx=rx), (True, ""))
        return self.book(mode="Order", lines=lines)

    def change(self, order, *lines, save=True, rx=None):
        """The change asked under its own key, then booked under it. The order as it stands after, or the refusal's words."""
        key = f"foc-{self.n}"
        ok, why = self.ask(*lines, ref=key, changes=order, rx=rx)
        return self.book(key=key, mode="Order", lines=lines, custom_pos_recall_reference=order) if ok and save else order if ok else why

    def back(self, invoice, *lines, key=None, book=True, against=None, mode="Sale Return"):
        key = key or f"ret-{self.n}"
        got = self.ask(*[(i, -q) for i, q in lines], ref=key, stage="return", return_of=invoice)
        if got[0] and book:
            self.book(key=key, mode=mode, return_against=against or invoice, lines=[(i, -q) for i, q in lines])
            self.shop.rows("POS Invoice")[-1]["is_return"] = 1
        return got[0]

    def swap(self, invoice, given, taken, rx=None):
        """The till's exchange: the new goods asked about, then the ones coming back, then both booked."""
        ref = f"swap-{self.n}"
        ok, why = self.ask(*taken, ref=ref, swap=(invoice, given), rx=rx)
        if not ok:
            return why
        self.assertTrue(self.back(invoice, *given))
        return self.book(ref=ref, lines=taken)

    def night(self):
        next(r for r in self.shop.rows("POS Opening Entry") if r["name"] == self.day)["status"] = "Closed"
        self.day = "DAY-2"
        self.shop.add("POS Opening Entry", name="DAY-2", status="Open")

    def states(self):
        return [(r["status"], r["summary"]) for r in self.shop.dispensings()]


class Exchange(Till):
    def test_a_swap_at_the_cap_goes_through_and_the_patient_holds_what_they_held(self):
        s = self.sale((CAP, 2))
        self.assertTrue(self.swap(s, [(CAP, 1)], [(("FLU", "Food"), 1)]).startswith("INV"))
        self.assertFalse(self.could((CAP, 1)))
        self.night()
        self.assertFalse(self.could((CAP, 1)))

    def test_a_till_before_the_release_is_answered_as_before(self):
        self.sale((CAP, 2))
        got, why = self.ask((("FLU", "Food"), 1))
        self.assertFalse(got)
        self.assertIn("has reached the limit", why)

    def test_a_swap_up_to_the_cap_and_past_it(self):
        s = self.sale((CAP, 1))
        self.assertIn("has reached the limit", self.swap(s, [(CAP, 1)], [(CAP, 3)]))
        self.assertTrue(self.swap(s, [(CAP, 1)], [(CAP, 2)]).startswith("INV"))
        self.assertFalse(self.could((CAP, 1)))

    def test_a_swap_down_leaves_room(self):
        s = self.sale((CAP, 2))
        self.swap(s, [(CAP, 2)], [(CAP, 1)])
        self.assertTrue(self.could((CAP, 1)))
        self.assertFalse(self.could((CAP, 2)))

    def test_goods_of_no_schedule_coming_back_make_no_room(self):
        s = self.sale((CAP, 2), (PLAIN, 1))
        self.assertIn("has reached the limit", self.swap(s, [(PLAIN, 1)], [(CAP, 1)]))

    def test_a_schedule_whose_returns_give_nothing_back_makes_no_room(self):
        s = self.sale((KEPT, 2))
        self.assertIn("has reached the limit", self.swap(s, [(KEPT, 1)], [(KEPT, 1)]))

    def test_another_patients_sale_makes_no_room(self):
        self.sale((CAP, 2))
        self.assertEqual(self.ask((CAP, 2), ref="bobs", customer="Bob"), (True, ""))
        other = self.book(ref="bobs", lines=[(CAP, 2)])
        self.shop.rows("POS Invoice")[-1]["customer"] = "Bob"
        self.assertIn("has reached the limit", self.swap(other, [(CAP, 1)], [(CAP, 1)]))
        self.assertIn("has reached the limit", self.swap("INV-GONE", [(CAP, 1)], [(CAP, 1)]))

    def test_a_box_bought_before_the_caps_days_makes_no_room(self):
        old = self.sale((CAP, 2))
        self.shop.dispensings()[0]["day"] = "2026-09-01"
        self.sale((CAP, 2))
        self.assertIn("has reached the limit", self.swap(old, [(CAP, 1)], [(CAP, 1)]))

    def test_nothing_comes_back_twice(self):
        s = self.sale((CAP, 2))
        self.assertTrue(self.back(s, (CAP, 2)))
        self.sale((CAP, 2))
        self.assertIn("has reached the limit", self.swap(s, [(CAP, 1)], [(CAP, 1)]))

    def test_pay_pressed_again_after_both_questions_is_answered_the_same(self):
        s = self.sale((CAP, 2))
        for _ in range(2):
            self.assertEqual(self.ask((CAP, 2), ref="swap", swap=(s, [(CAP, 2)])), (True, ""))
            self.assertTrue(self.back(s, (CAP, 2), key="back", book=False))
        self.assertEqual([x[0] for x in self.states()], ["Dispensed", "Reserved", "Reserved"])

    def test_a_pack_coming_back_counts_in_the_stock_unit(self):
        s = self.sale((CAP, 2))
        body = till_body([("FLU", "Food", 2)], sale_ref="swap")
        body["context"]["exchange_of"] = {"invoice": s, "channel": "pos", "paid_by": [], "lines": [dict(
            till_body([("COLD", "Food", -1)])["context"]["lines"][0], uom="Pack")]}
        self.assertEqual(self.call("/rxc/dispensary", body), (200, {"verdict": "allow"}))

    def test_a_prescriptions_last_fill_exchanged(self):
        self.shop.prescription("RX1", "Ann", "SYRUP", 7, fills=2)
        self.sale((FILL, 7), rx="RX1")
        s = self.sale((FILL, 7), rx="RX1")
        self.assertIn("nothing left", self.ask((FILL, 7), rx="RX1")[1])
        self.assertTrue(self.swap(s, [(FILL, 7)], [(FILL, 7)], rx="RX1").startswith("INV"))
        self.assertIn("nothing left", self.ask((FILL, 7), rx="RX1")[1])

    def test_a_one_dispensing_prescription_exchanged_again_and_again_but_never_dispensed_twice(self):
        self.shop.prescription("RX1", "Ann", "PATCH", 7)
        s = self.sale((ONCE, 7), rx="RX1")
        self.assertIn("nothing left", self.swap(s, [(ONCE, 3)], [(ONCE, 3)], rx="RX1"))
        for _ in range(2):
            s = self.swap(s, [(ONCE, 7)], [(ONCE, 7)], rx="RX1")
            self.assertTrue(s.startswith("INV"), s)
            self.assertFalse(self.could((ONCE, 7), rx="RX1"))

    def test_an_exchange_taken_up_again_after_its_return_was_booked(self):
        """Its card was declined: the till asks again, without the return, which is in the shop's records by now."""
        self.shop.prescription("RX1", "Ann", "PATCH", 7)
        s = self.sale((ONCE, 7), rx="RX1")
        self.assertEqual(self.ask((ONCE, 7), ref="swap", swap=(s, [(ONCE, 7)]), rx="RX1"), (True, ""))
        self.assertTrue(self.back(s, (ONCE, 7)))
        self.assertEqual(self.ask((ONCE, 7), ref="swap", rx="RX1"), (True, ""))
        self.assertFalse(self.could((ONCE, 7), rx="RX1"))

    def test_a_one_dispensing_medicine_swapped_for_another_leaves_its_prescription_spent(self):
        self.shop.prescription("RX1", "Ann", "PATCH", 7)
        s = self.sale((ONCE, 7), rx="RX1")
        self.assertTrue(self.swap(s, [(ONCE, 7)], [(CAP, 1)]).startswith("INV"))
        self.assertIn("nothing left", self.ask((ONCE, 7), rx="RX1")[1])

    def test_a_one_dispensing_medicine_brought_back_before_is_not_freed_by_a_swap_of_something_else(self):
        self.shop.prescription("RX1", "Ann", "PATCH", 7)
        s = self.sale((ONCE, 7), (PLAIN, 1), rx="RX1")
        self.assertTrue(self.back(s, (ONCE, 7)))
        self.assertIn("nothing left", self.swap(s, [(PLAIN, 1)], [(ONCE, 7)], rx="RX1"))

    def test_a_return_with_no_exchange_leaves_the_occasion_spent_as_before(self):
        self.shop.prescription("RX1", "Ann", "PATCH", 7)
        s = self.sale((ONCE, 7), rx="RX1")
        self.assertTrue(self.back(s, (ONCE, 7)))
        self.assertIn("nothing left", self.ask((ONCE, 7), rx="RX1")[1])

    def test_goods_paid_for_and_handed_over_later_are_the_sales(self):
        s = self.sale((CAP, 2))
        dl = self.book(mode="Delivery", lines=[(CAP, 2)], custom_deliver_against=s)
        self.assertTrue(self.swap(dl, [(CAP, 2)], [(("FLU", "Food"), 2)]).startswith("INV"))
        self.assertEqual([x[0] for x in self.states()], ["Dispensed", "Reserved", "Reserved"])
        self.assertFalse(self.could((CAP, 1)))
        self.assertEqual([x[0] for x in self.states()], ["Dispensed", "Dispensed", "Returned"])


    def test_an_order_handed_over_and_swapped_the_same_day_leaves_no_room_the_next(self):
        """The order's own reservation is released when its day closes, and what the swap gave back of it with it."""
        o = self.order((CAP, 2))
        dl = self.book(mode="Delivery", lines=[(CAP, 2)], custom_deliver_against=o)
        self.assertTrue(self.swap(dl, [(CAP, 2)], [(("FLU", "Food"), 2)]).startswith("INV"))
        self.assertFalse(self.could((CAP, 1)))
        self.night()
        self.assertFalse(self.could((CAP, 1)))

    def test_a_prescription_order_handed_over_and_swapped_the_same_day_is_not_dispensed_again(self):
        self.shop.prescription("RX1", "Ann", "SYRUP", 7)
        dl = self.book(mode="Delivery", lines=[(FILL, 7)], custom_deliver_against=self.order((FILL, 7), rx="RX1"))
        self.assertTrue(self.swap(dl, [(FILL, 7)], [(FILL, 7)], rx="RX1").startswith("INV"))
        self.night()
        self.assertFalse(self.could((FILL, 7), rx="RX1"))

    def test_the_same_swap_asked_twice_never_takes_its_own_reservation_for_the_orders(self):
        """The till asks again after a fill: the asking sale's reservation is by now the newest of those quantities."""
        dl = self.book(mode="Delivery", lines=[(CAP, 2)], custom_deliver_against=self.order((CAP, 2)))
        for _ in range(3):
            self.assertEqual(self.ask((CAP, 2), ref="swap", swap=(dl, [(CAP, 2)])), (True, ""))


class ChangedOrder(Till):
    def test_an_order_changed_twice_then_handed_over_counts_once_as_it_stands(self):
        o = self.order((CAP, 2))
        o = self.change(o, (CAP, 1))
        self.assertTrue(self.could((CAP, 1)))
        self.assertFalse(self.could((CAP, 2)))
        o = self.change(o, (CAP, 2))
        self.assertFalse(self.could((CAP, 1)))
        self.assertEqual([x[0] for x in self.states()], ["Released", "Released", "Dispensed"])
        dl = self.book(mode="Delivery", lines=[(CAP, 2)], custom_deliver_against=o)
        self.night()
        self.assertFalse(self.could((CAP, 1)))
        self.assertTrue(self.back(dl, (CAP, 1), against=o))
        self.assertTrue(self.could((CAP, 1)))
        self.assertFalse(self.could((CAP, 2)))

    def test_a_till_before_the_release_is_answered_as_before(self):
        self.order((CAP, 2))
        self.assertIn("has reached the limit", self.ask((CAP, 2), ref="foc-1")[1])

    def test_a_change_past_the_cap_is_refused(self):
        self.sale((CAP, 1))
        o = self.order((CAP, 1))
        self.assertIn("has reached the limit", self.change(o, (CAP, 2)))
        self.assertTrue(self.change(o, (CAP, 1)).startswith("INV"))
        self.assertFalse(self.could((CAP, 1)))

    def test_a_change_nobody_saved_is_released_by_the_one_that_is(self):
        o = self.order((CAP, 1))
        self.assertEqual(self.change(o, (CAP, 2), save=False), o)
        o = self.change(o, (CAP, 2))
        self.assertTrue(self.could((CAP, 1), changes=o))
        self.assertFalse(self.could((CAP, 1)))
        self.assertEqual([x[0] for x in self.states()], ["Released", "Released", "Dispensed"])

    def test_the_order_still_counts_until_its_change_is_saved(self):
        o = self.order((CAP, 2))
        self.change(o, (CAP, 1), save=False)
        self.assertFalse(self.could((CAP, 1)))

    def test_an_order_rung_with_its_reference_is_found_by_it(self):
        ref = f"cart-{self.n}"
        self.ask((CAP, 2), ref=ref)
        o = self.book(ref=ref, mode="Order", lines=[(CAP, 2)])
        self.assertTrue(self.change(o, (CAP, 2)).startswith("INV"))
        self.night()
        self.assertFalse(self.could((CAP, 1)))

    def test_another_order_of_the_same_day_stays_counted(self):
        self.order((CAP, 1))
        o = self.order((("FLU", "Food"), 1))
        self.assertIn("has reached the limit", self.change(o, (("FLU", "Food"), 2)))

    def test_the_newest_reservation_is_not_the_orders_when_its_quantities_differ(self):
        """1 ordered, then a basket of 1 more left on another till: the change of the order frees the order's alone."""
        o = self.order((CAP, 1))
        self.ask((("FLU", "Food"), 1), ref="left")
        self.assertIn("has reached the limit", self.change(o, (CAP, 2)))
        self.change(o, (CAP, 1))
        self.svc.sweep_all()
        self.assertEqual([x for x in self.states() if x[0] != "Released"], [("Reserved", "FLU 1"), ("Dispensed", "COLD 1")])

    def test_the_fullest_reservation_that_fits_is_the_orders(self):
        """An order of two medicines, then a basket of one of them left at another till."""
        self.shop.prescription("RX1", "Ann", "SYRUP", 7)
        o = self.order((CAP, 1), (FILL, 7), rx="RX1")
        self.ask((CAP, 1), ref="left")
        self.assertTrue(self.change(o, (CAP, 1), (FILL, 7), rx="RX1").startswith("INV"))

    def test_the_cancels_of_many_orders_are_read_in_two_calls(self):
        for _ in range(3):
            o = self.change(self.order((CAP, 2)), (CAP, 2))
            self.book(mode="Order", return_against=o, lines=[(CAP, -2)])
            self.shop.rows("POS Invoice")[-1]["is_return"] = 1
        self.shop.calls.clear()
        self.assertTrue(self.could((CAP, 2)))
        self.assertEqual(len([c for c in self.shop.calls if c[1] == "POS Invoice Item"]), 1)

    def test_an_order_nobody_can_place_makes_no_room(self):
        """Its day is another, or its quantities: no reservation is taken for it."""
        o = self.order((CAP, 2))
        self.shop.rows("POS Invoice")[-1]["custom_pos_opening_entry"] = "DAY-9"
        self.assertIn("has reached the limit", self.change(o, (CAP, 1)))
        self.assertIn("has reached the limit", self.change("INV-GONE", (CAP, 1)))

    def test_a_changed_order_canceled_holds_nothing_and_a_canceled_part_comes_off(self):
        o = self.change(self.order((CAP, 2)), (CAP, 2))
        self.book(mode="Order", return_against=o, lines=[(CAP, -1)])
        self.shop.rows("POS Invoice")[-1]["is_return"] = 1
        self.assertTrue(self.could((CAP, 1)))
        self.assertFalse(self.could((CAP, 2)))
        self.book(mode="Order", return_against=o, lines=[(CAP, -1)])
        self.shop.rows("POS Invoice")[-1]["is_return"] = 1
        self.assertTrue(self.could((CAP, 2)))
        self.assertEqual([x[0] for x in self.states()], ["Released", "Released"])

    def test_the_medicine_taken_off_a_changed_order_no_longer_counts(self):
        o = self.change(self.order((CAP, 2), (PLAIN, 1)), (CAP, 2), (PLAIN, 1))
        self.change(o, (PLAIN, 1))
        self.night()
        self.assertTrue(self.could((CAP, 2)))
        self.assertEqual([x[0] for x in self.states()], ["Released"] * 3)

    def test_a_plain_orders_change_writes_nothing(self):
        o = self.order((PLAIN, 1))
        self.assertTrue(self.change(o, (PLAIN, 2)).startswith("INV"))
        self.assertEqual(self.states(), [])

    def test_a_prescription_order_changed_spends_its_fill_once(self):
        self.shop.prescription("RX1", "Ann", "SYRUP", 7)
        o = self.order((FILL, 7), rx="RX1")
        self.assertTrue(self.change(o, (FILL, 7), rx="RX1").startswith("INV"))
        self.assertFalse(self.could((FILL, 7), rx="RX1"))
        self.night()
        self.assertFalse(self.could((FILL, 7), rx="RX1"))

    def test_a_changed_orders_goods_handed_over_and_swapped(self):
        o = self.change(self.order((CAP, 1)), (CAP, 2))
        dl = self.book(mode="Delivery", lines=[(CAP, 2)], custom_deliver_against=o)
        self.night()
        self.assertTrue(self.swap(dl, [(CAP, 2)], [(("FLU", "Food"), 2)]).startswith("INV"))
        self.assertFalse(self.could((CAP, 1)))

    def test_the_sweep_shows_a_saved_change_on_the_register(self):
        ref = f"cart-{self.n}"
        self.ask((CAP, 2), ref=ref)
        o = self.book(ref=ref, mode="Order", lines=[(CAP, 2)])
        self.assertEqual(self.svc.sweep_all(), {"-": 1})
        self.change(o, (CAP, 1))
        self.assertEqual(self.svc.sweep_all(), {"-": 2})
        self.assertEqual([x[0] for x in self.states()], ["Released", "Dispensed"])


class Shapes(unittest.TestCase):
    def test_a_bad_shape_is_refused_before_any_decision(self):
        for key, bad in (("exchange_of", "INV-1"), ("exchange_of", {"invoice": "INV-1", "lines": "x"}), ("exchange_of", {"lines": []}),
                         ("exchange_of", {"invoice": "I", "lines": [{"item_code": "A", "item_group": "G", "qty_milli": "1"}]}), ("changes_order", 7)):
            body = till_body([("COLD", "Food", 1)])
            body["context"][key] = bad
            with self.assertRaises(ValueError):
                R.sale_context(body)

    def test_what_a_dispensing_says_of_a_change_is_read_with_care(self):
        (d,) = R.dispensings_of([{"name": "a", "lines_json": json.dumps({"lines": [], "order": 3, "instead_of": "x", "swap_from": [1, "b"]})}])
        self.assertEqual((d["order"], d["instead_of"], d["swap_of"], d["swap_from"]), ("", [], "", ["b"]))


if __name__ == "__main__":
    unittest.main()
