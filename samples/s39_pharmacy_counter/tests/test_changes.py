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
from test_service import Base, P, desk_body, till_body  # noqa: E402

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
        for r in self.shop.rows(f"{P} Dispensing"):
            r.setdefault("creation", f"2026-10-22 {self.n:06d}")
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
                      custom_mpos_idempotency_key=key or f"key-{self.n}", custom_pos_opening_entry=self.day,
                      posting_date="2026-10-22", creation=f"2026-10-22 {self.n:06d}", **k)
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
        return self.booked_order(lines)

    def booked_order(self, lines, so=None, **k):
        """An order as the till books it, with the Sales Order the engine makes, or changes, beside it."""
        so = so or f"SO-{self.n}"
        self.shop.tables["Sales Order Item"] = [r for r in self.shop.rows("Sales Order Item") if r["parent"] != so]
        if not any(r["name"] == so for r in self.shop.rows("Sales Order")):
            self.shop.add("Sales Order", name=so, docstatus=1, status="To Deliver and Bill")
        for (c, _), q in lines:
            self.shop.add("Sales Order Item", parent=so, item_code=c, stock_qty=q, delivered_qty=0, conversion_factor=1)
        return self.book(mode="Order", lines=lines, custom_sale_order_reference_number=so, **k)

    def so_of(self, order):
        name = next(r for r in self.shop.rows("POS Invoice") if r["name"] == order)["custom_sale_order_reference_number"]
        return next(r for r in self.shop.rows("Sales Order") if r["name"] == name), [
            r for r in self.shop.rows("Sales Order Item") if r["parent"] == name]

    def hand_over(self, order, *codes):
        """The order's goods (or the named ones) handed over, as the till books it."""
        gone = [r for r in self.so_of(order)[1] if not codes or r["item_code"] in codes]
        for r in gone:
            r["delivered_qty"] = r["stock_qty"]
        return self.book(mode="Delivery", lines=[((r["item_code"], ""), r["stock_qty"]) for r in gone], custom_deliver_against=order)

    def cancel(self, order):
        """What was not handed over, canceled at the till: those rows leave the Sales Order, which closes when none is left."""
        head, rows = self.so_of(order)
        left = [((r["item_code"], ""), -r["stock_qty"]) for r in rows if not r["delivered_qty"]]
        if all(not r["delivered_qty"] for r in rows):
            head["status"] = "Closed"
        else:
            self.shop.tables["Sales Order Item"] = [r for r in self.shop.rows("Sales Order Item") if r not in rows or r["delivered_qty"]]
        self.book(mode="Order", return_against=order, lines=left)
        self.shop.rows("POS Invoice")[-1]["is_return"] = 1

    def change(self, order, *lines, save=True, rx=None, says=True):
        """The change asked under its own key, then booked under it (``says`` False: by a till before release 27.1.0, which
        does not say it is a change). The order as it stands after, or the refusal's words."""
        key = f"foc-{self.n}"
        ok, why = self.ask(*lines, ref=key, changes=order if says else None, rx=rx)
        if not ok or not save:
            return order if ok else why
        return self.booked_order(lines, self.so_of(order)[0]["name"], key=key, custom_pos_recall_reference=order)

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
        dl = self.hand_over(o)
        self.assertTrue(self.swap(dl, [(CAP, 2)], [(("FLU", "Food"), 2)]).startswith("INV"))
        self.assertFalse(self.could((CAP, 1)))
        self.night()
        self.assertFalse(self.could((CAP, 1)))

    def test_a_prescription_order_handed_over_and_swapped_the_same_day_is_not_dispensed_again(self):
        self.shop.prescription("RX1", "Ann", "SYRUP", 7)
        dl = self.hand_over(self.order((FILL, 7), rx="RX1"))
        self.assertTrue(self.swap(dl, [(FILL, 7)], [(FILL, 7)], rx="RX1").startswith("INV"))
        self.night()
        self.assertFalse(self.could((FILL, 7), rx="RX1"))

    def test_a_give_back_of_a_sale_canceled_since_makes_no_room(self):
        s = self.sale((CAP, 2))
        self.assertTrue(self.back(s, (CAP, 1)))
        next(r for r in self.shop.rows("POS Invoice") if r["name"] == s)["docstatus"] = 2
        self.assertTrue(self.could((CAP, 2)))
        self.assertFalse(self.could((CAP, 3)))

    def test_the_same_swap_asked_twice_never_takes_its_own_reservation_for_the_orders(self):
        """The till asks again after a fill: the asking sale's reservation is by now the newest of those quantities."""
        dl = self.hand_over(self.order((CAP, 2)))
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
        dl = self.hand_over(o)
        self.night()
        self.assertFalse(self.could((CAP, 1)))
        self.assertTrue(self.back(dl, (CAP, 1), against=o))
        self.assertTrue(self.could((CAP, 1)))
        self.assertFalse(self.could((CAP, 2)))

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
        o = self.booked_order([(CAP, 2)], ref=ref)
        self.assertTrue(self.change(o, (CAP, 2)).startswith("INV"))
        self.night()
        self.assertFalse(self.could((CAP, 1)))

    def test_another_order_of_the_same_day_stays_counted(self):
        self.order((CAP, 1))
        o = self.order((("FLU", "Food"), 1))
        self.assertIn("uses up the limit", self.change(o, (("FLU", "Food"), 2)))

    def test_the_newest_reservation_is_not_the_orders_when_its_quantities_differ(self):
        """1 ordered, then a basket of 1 more left on another till: the change of the order frees the order's alone."""
        o = self.order((CAP, 1))
        self.ask((("FLU", "Food"), 1), ref="left")
        self.assertIn("has reached the limit", self.change(o, (CAP, 2)))
        self.change(o, (CAP, 1))
        self.svc.sweep_all()
        self.assertEqual([x for x in self.states() if x[0] != "Released"], [("Reserved", "FLU 1"), ("Dispensed", "COLD 1")])

    def test_the_fullest_reservation_that_fits_is_the_orders(self):
        """An order of two medicines, and a basket of one of them left at another till before it was booked."""
        self.shop.prescription("RX1", "Ann", "SYRUP", 7)
        self.ask((CAP, 1), (FILL, 7), rx="RX1", ref="cart")
        self.ask((CAP, 1), ref="left")
        o = self.booked_order([(CAP, 1), (FILL, 7)])
        self.assertTrue(self.change(o, (CAP, 1), (FILL, 7), rx="RX1").startswith("INV"))

    def test_many_orders_are_read_in_one_call_each_way(self):
        for _ in range(3):
            o = self.change(self.order((CAP, 2)), (CAP, 2))
            self.cancel(o)
        self.shop.calls.clear()
        self.assertTrue(self.could((CAP, 2)))
        self.assertEqual(len([c for c in self.shop.calls if c[1] == "POS Invoice Item"]), 1)

    def test_an_order_nobody_can_place_makes_no_room(self):
        """It is of other quantities, or it is not there at all: no reservation is taken for it."""
        self.ask((CAP, 2), ref="left")
        o = self.booked_order([(PLAIN, 1)])
        self.assertIn("has reached the limit", self.change(o, (CAP, 1)))
        self.assertIn("has reached the limit", self.change("INV-GONE", (CAP, 1)))

    def test_a_changed_order_canceled_holds_nothing_and_a_canceled_part_comes_off(self):
        o = self.change(self.order((CAP, 1), (("FLU", "Food"), 1)), (CAP, 1), (("FLU", "Food"), 1))
        self.hand_over(o, "COLD")
        self.cancel(o)
        self.assertTrue(self.could((CAP, 1)))
        self.assertFalse(self.could((CAP, 2)))
        self.assertEqual(self.states(), [("Released", "COLD 1; FLU 1"), ("Dispensed", "COLD 1")])
        o = self.change(self.order((CAP, 1)), (CAP, 1))
        self.cancel(o)
        self.assertTrue(self.could((CAP, 1)))
        self.assertEqual([x[0] for x in self.states()], ["Released", "Dispensed", "Released", "Released"])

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
        dl = self.hand_over(o)
        self.night()
        self.assertTrue(self.swap(dl, [(CAP, 2)], [(("FLU", "Food"), 2)]).startswith("INV"))
        self.assertFalse(self.could((CAP, 1)))

    def test_the_sweep_shows_a_saved_change_on_the_register(self):
        ref = f"cart-{self.n}"
        self.ask((CAP, 2), ref=ref)
        o = self.booked_order([(CAP, 2)], ref=ref)
        self.assertEqual(self.svc.sweep_all(), {"-": 1})
        self.shop.dispensings()[0]["day"] = "2026-10-01"          # ordered weeks ago, changed today
        self.shop.rows("POS Invoice")[-1]["posting_date"] = "2026-10-01"
        self.change(o, (CAP, 1))
        self.assertEqual(self.svc.sweep_all(), {"-": 2})
        self.assertEqual([x[0] for x in self.states()], ["Released", "Dispensed"])


class OrderStands(Till):
    """1.4.2: an order counts for as long as it stands, whoever changed it and whichever release the till runs."""

    def test_an_order_nobody_changes_counts_the_next_day_too(self):
        o = self.order((CAP, 2))
        self.assertIn("uses up the limit", self.ask((CAP, 1), ref="same day")[1])
        self.night()
        self.assertEqual(self.ask((CAP, 1), ref="next day"),
                         (False, f"Line 1: COLD: The patient's order {o} uses up the limit: hand that over instead, or cancel it. (CAPPED)"))
        self.assertEqual(self.states(), [("Dispensed", "COLD 2")])
        self.hand_over(o)
        self.assertIn("has reached the limit for CAPPED until", self.ask((CAP, 1), ref="handed over")[1])

    def test_a_one_fill_prescription_on_an_order_is_not_dispensed_again(self):
        self.shop.prescription("RX1", "Ann", "SYRUP", 7)
        o = self.order((FILL, 7), rx="RX1")
        self.night()
        self.assertEqual(self.ask((FILL, 7), rx="RX1"),
                         (False, f"Line 1: SYRUP: Prescription RX1 is on order {o}: hand that over, or cancel it."))
        self.hand_over(o)
        self.assertIn("has nothing left to dispense", self.ask((FILL, 7), rx="RX1")[1])

    def test_a_two_fill_prescription_has_one_left_beside_its_order(self):
        self.shop.prescription("RX1", "Ann", "SYRUP", 7, fills=2)
        self.order((FILL, 7), rx="RX1")
        self.night()
        self.sale((FILL, 7), rx="RX1")
        self.assertFalse(self.could((FILL, 7), rx="RX1"))

    def test_one_the_day_close_released_before_this_version_counts_again(self):
        self.order((CAP, 2))
        self.night()
        self.shop.dispensings()[0]["status"] = "Released"
        self.assertFalse(self.could((CAP, 1)))
        self.assertEqual(self.states(), [("Dispensed", "COLD 2")])

    def test_an_order_canceled_frees_the_patient_at_once_and_the_next_day(self):
        for later in (False, True):
            o = self.order((CAP, 2))
            if later:
                self.night()
            self.cancel(o)
            self.assertTrue(self.could((CAP, 2)))
        self.assertEqual([x[0] for x in self.states()], ["Released"] * 2)

    def test_an_order_canceled_after_a_part_was_collected_counts_that_part(self):
        self.shop.prescription("RX1", "Ann", "SYRUP", 7)
        o = self.order((CAP, 2), (FILL, 7), rx="RX1")
        self.hand_over(o, "COLD")
        self.night()
        self.cancel(o)
        self.assertFalse(self.could((CAP, 1)))
        self.assertTrue(self.could((FILL, 7), rx="RX1"))
        self.assertEqual(self.states(), [("Dispensed", "COLD 2")])          # as the register prints it

    def test_an_order_the_desk_canceled_closed_or_cut_counts_what_is_left(self):
        for what, room in (({"docstatus": 2, "status": "Cancelled"}, 2), ({"status": "Closed"}, 2), ({}, 1)):
            o = self.order((CAP, 2))
            head, rows = self.so_of(o)
            head.update(what)
            if not what:
                rows[0]["stock_qty"] = 1
            self.night()
            self.assertTrue(self.could((CAP, room)))
            self.assertEqual(self.could((CAP, room + 1)), False)
            head["docstatus"] = 2

    def test_an_order_whose_own_document_was_canceled_holds_nothing(self):
        self.order((CAP, 2))
        self.shop.rows("POS Invoice")[-1]["docstatus"] = 2
        self.assertTrue(self.could((CAP, 2)))

    def test_an_order_the_app_may_not_see_the_sales_order_of_still_counts(self):
        self.order((CAP, 2))
        self.night()
        self.shop.refuses["Sales Order"] = 403
        self.assertFalse(self.could((CAP, 1)))
        self.shop.refuses.clear()
        self.shop.tables["Sales Order Item"] = []               # its head shown and not its rows
        self.assertFalse(self.could((CAP, 1)))

    def test_a_layaway_whose_deposit_another_till_takes_counts_too(self):
        """Asked at a till with no drawer; the deposit is paid at the cash till, so the order is booked under that till's POS day."""
        self.shop.prescription("RX1", "Ann", "SYRUP", 7)
        self.assertEqual(self.ask((FILL, 7), rx="RX1", ref="cart"), (True, ""))
        o = self.booked_order([(FILL, 7)])
        self.shop.rows("POS Invoice")[-1]["custom_pos_opening_entry"] = "DAY-CASH"
        self.night()
        self.assertIn(f"on order {o}", self.ask((FILL, 7), rx="RX1", ref="next day")[1])

    def test_a_basket_left_at_another_till_is_not_the_orders(self):
        """The same goods on another prescription, asked at the next till while the order's deposit was being taken."""
        for n in (1, 2):
            self.shop.prescription(f"RX{n}", "Ann", "SYRUP", 7)
        self.ask((FILL, 7), rx="RX1", ref="cart")
        self.shop.add("POS Opening Entry", name="DAY-B", status="Closed")
        self.day = "DAY-B"
        self.ask((FILL, 7), rx="RX2", ref="left")
        self.day = "DAY-1"
        o = self.booked_order([(FILL, 7)])
        self.assertIn(f"on order {o}", self.ask((FILL, 7), rx="RX1", ref="again")[1])
        self.assertTrue(self.could((FILL, 7), rx="RX2"))

    def test_the_rest_of_an_order_partly_collected_still_waits(self):
        """The boxes collected and the prescription not: it says so, and the prescription may still be corrected."""
        self.shop.prescription("RX1", "Ann", "SYRUP", 7)
        o = self.order((CAP, 2), (FILL, 7), rx="RX1")
        self.hand_over(o, "COLD")
        self.assertIn(f"is on order {o}", self.ask((FILL, 7), rx="RX1", ref="again")[1])
        self.assertIn("has reached the limit for CAPPED until", self.ask((CAP, 1), ref="more")[1])
        self.shop.rows(f"{P} Prescription")[-1]["date_written"] = "2026-10-19"
        self.assertIn(f"is on order {o}", self.ask((FILL, 7), rx="RX1", ref="corrected")[1])

    def test_a_patient_who_comes_every_day_is_read_in_lines_a_site_takes(self):
        """200 days of a supervised dose, each its own sale with a reference of the till's own length."""
        for n in range(200):
            ref = f"{n:08d}-aaaa-bbbb-cccc-{n:012d}"
            self.shop.add(f"{P} Dispensing", name=f"day~{n}", seq=n + 1, customer="Ann", status="Dispensed", source="till", sale_ref=ref, pos_opening=f"POS-OPE-2026-{n:05d}",
                          day="2026-09-01", lines_json=json.dumps({"lines": [{"item": "COLD", "qty": 1, "schedules": ["CAPPED"]}]}), summary="COLD 1")
            self.shop.booked(ref, name=f"WLK-{n}")
        self.assertTrue(self.could((CAP, 2)))
        self.ask((CAP, 1), ref="now")
        self.book(ref="now", lines=[(CAP, 1)])
        o = self.order((CAP, 1))
        self.cancel(o)
        self.assertGreater(self.svc.sweep_all()["-"], 0)
        self.assertEqual([x[0] for x in self.states()[-2:]], ["Dispensed", "Released"])

    def test_a_basket_left_unpaid_is_still_released_at_the_close(self):
        self.ask((CAP, 2), ref="left")
        self.assertFalse(self.could((CAP, 1)))
        self.night()
        self.assertTrue(self.could((CAP, 2)))

    def test_a_basket_left_beside_an_order_of_the_same_goods_is_never_the_order(self):
        """One left before the order and one after it: each prescription's own reservation is the order's, or not."""
        for n in (1, 2, 3):
            self.shop.prescription(f"RX{n}", "Ann", "SYRUP", 7)
        self.ask((FILL, 7), rx="RX1", ref="left before")
        self.order((FILL, 7), rx="RX2")
        self.ask((FILL, 7), rx="RX3", ref="left after")
        self.svc.sweep_all()
        self.svc.sweep_all()
        self.assertEqual([x[0] for x in self.states()], ["Reserved", "Dispensed", "Reserved"])
        self.night()
        self.svc.sweep_all()
        self.assertEqual([x[0] for x in self.states()], ["Released", "Dispensed", "Released"])

    def test_a_basket_of_more_left_before_the_order_is_not_the_orders(self):
        self.ask((CAP, 1), ref="cart")
        self.shop.rows(f"{P} Drug Schedule")[-4]["freq_qty"] = 9
        self.svc.kept.clear()
        self.ask((CAP, 3), ref="left")
        self.booked_order([(CAP, 1)])
        self.svc.sweep_all()
        self.assertEqual(self.states(), [("Dispensed", "COLD 1"), ("Reserved", "COLD 3")])

    def test_the_order_of_another_patient_on_the_same_day_is_not_this_ones(self):
        self.ask((CAP, 2), ref="ann's basket")
        self.assertEqual(self.ask((CAP, 2), ref="bob's", customer="Bob"), (True, ""))
        self.booked_order([(CAP, 2)])
        self.shop.rows("POS Invoice")[-1]["customer"] = "Bob"
        self.svc.sweep_all()
        self.assertEqual([(r["customer"], r["status"]) for r in self.shop.rows(f"{P} Dispensing")], [("Ann", "Reserved"), ("Bob", "Dispensed")])

    def test_a_till_before_the_release_changes_its_order_on_any_day(self):
        """It does not say that it asks about a change: refused, the patient's delivery could never be moved."""
        o = self.change(self.order((CAP, 2)), (CAP, 2), says=False)
        self.assertTrue(o.startswith("INV"))
        self.night()
        o = self.change(o, (CAP, 1), says=False)
        self.assertTrue(self.could((CAP, 1)))
        self.assertFalse(self.could((CAP, 2)))
        self.assertIn("COLD", self.change(o, (CAP, 3), says=False))
        self.assertEqual([x[0] for x in self.states()], ["Released", "Released", "Dispensed"])

    def test_such_a_change_is_of_the_order_it_is_closest_to(self):
        """A capped order, and a plain one: the plain one gains a capped box, and the capped one still counts."""
        o = self.order((PLAIN, 3))
        self.order((CAP, 2))
        self.assertIn("uses up the limit", self.change(o, (PLAIN, 3), (CAP, 1), says=False))
        self.assertEqual(self.change(o, (PLAIN, 4), says=False)[:3], "INV")

    def test_such_a_change_is_of_the_order_with_the_fewest_items_that_differ(self):
        o = self.order((CAP, 2))
        self.order((PLAIN, 4))
        self.assertTrue(self.change(o, (CAP, 2), (PLAIN, 10), says=False).startswith("INV"))

    def test_a_prescription_corrected_before_its_order_is_handed_over(self):
        """A typing error found before the delivery: 7 written as 14. Once goods left on it, it is frozen as before."""
        self.shop.prescription("RX1", "Ann", "SYRUP", 7, fills=2)
        o = self.order((FILL, 7), rx="RX1")
        self.svc.sweep_all()
        self.shop.rows(f"{P} Prescription Item")[-1]["qty"] = 14
        o = self.change(o, (FILL, 14), rx="RX1")
        self.assertTrue(o.startswith("INV"), o)
        self.hand_over(o)
        self.shop.rows(f"{P} Prescription Item")[-1]["qty"] = 7
        self.assertIn("was changed after it was dispensed", self.ask((FILL, 7), rx="RX1")[1])

    def test_a_change_no_check_answered_leaves_the_order_as_the_sales_order_has_it(self):
        o = self.order((CAP, 2), (PLAIN, 1))
        self.booked_order([(CAP, 1), (PLAIN, 1)], self.so_of(o)[0]["name"], key="foc-unasked", custom_pos_recall_reference=o)
        self.night()
        self.assertTrue(self.could((CAP, 1)))
        self.assertFalse(self.could((CAP, 2)))
        self.assertEqual(self.states(), [("Dispensed", "COLD 1")])

    def test_an_orders_goods_brought_back_make_room(self):
        dl = self.hand_over(self.order((CAP, 2)))
        self.night()
        self.assertTrue(self.back(dl, (CAP, 2)))
        self.assertTrue(self.could((CAP, 2)))
        self.assertFalse(self.could((CAP, 3)))

    def test_an_order_of_a_medicine_that_never_comes_back_can_be_canceled(self):
        self.shop.rows(f"{P} Drug Schedule")[-4]["returnable"] = 0
        self.assertEqual(self.shop.rows(f"{P} Drug Schedule")[-4]["name"], "CAPPED")
        o = self.order((CAP, 2))
        self.assertEqual(self.ask((CAP, -2), ref="cancel", stage="return", return_of=o), (True, ""))
        self.assertEqual(len(self.states()), 1)                 # nothing is written for it: the Sales Order says it
        self.cancel(o)
        self.assertTrue(self.could((CAP, 2)))
        dl = self.hand_over(self.order((CAP, 2)))
        self.assertIn("cannot be taken back", self.ask((CAP, -2), stage="return", return_of=dl)[1])

    def test_an_order_canceled_is_never_counted_off_twice(self):
        """An order that carries its reference, a part collected and the rest canceled: the Sales Order says it, no give-back does."""
        flu = ("FLU", "Food")
        self.ask((CAP, 1), (flu, 1), ref="cart")
        o = self.booked_order([(CAP, 1), (flu, 1)], ref="cart")
        self.hand_over(o, "COLD")
        self.assertEqual(self.ask((flu, -1), ref="cancel", stage="return", return_of=o), (True, ""))
        self.cancel(o)
        self.shop.rows("POS Invoice")[-1]["custom_mpos_idempotency_key"] = "cancel"
        self.assertTrue(self.could((CAP, 1)))
        self.assertFalse(self.could((CAP, 2)))

    def test_the_register_loses_an_old_order_canceled_today(self):
        o = self.order((CAP, 2))
        self.svc.sweep_all()
        self.assertEqual(self.states(), [("Dispensed", "COLD 2")])
        self.shop.dispensings()[0]["day"] = "2026-10-01"
        self.shop.rows("POS Invoice")[-1]["posting_date"] = "2026-10-01"
        self.cancel(o)
        self.assertEqual(self.svc.sweep_all(), {"-": 1})
        self.assertEqual(self.states(), [("Released", "COLD 2")])
        self.assertEqual(self.svc.sweep_all(), {"-": 0})

    def test_the_register_loses_an_order_closed_on_the_desk(self):
        o = self.order((CAP, 2))
        self.svc.sweep_all()
        self.so_of(o)[0].update(status="Closed", customer="Ann", modified="2026-10-22 11:00:00")
        self.assertEqual(self.svc.sweep_all(), {"-": 1})
        self.assertEqual(self.states(), [("Released", "COLD 2")])

    def test_a_patient_with_no_order_costs_no_read_more_in_a_row(self):
        self.sale((CAP, 1))
        self.shop.calls.clear()
        self.could((CAP, 1))
        self.assertEqual([c[1] for c in self.shop.calls if c[1].startswith("Sales Order") or c[1] == "POS Invoice Item"], [])


class TakenOff(Till):
    """1.4.2: what a sale no longer holds, and what comes back from before the cap's days."""

    def test_a_medicine_asked_about_and_taken_off_uses_nothing_up(self):
        self.ask((CAP, 2), (PLAIN, 1), ref="sale")
        self.ask((PLAIN, 1), ref="sale")
        self.book(ref="sale", lines=[(PLAIN, 1)])
        self.assertTrue(self.could((CAP, 2)))
        self.assertEqual(self.states(), [("Released", "COLD 2")])

    def test_a_medicine_refused_and_then_taken_off_uses_nothing_up(self):
        self.ask((CAP, 2), (PLAIN, 1), ref="sale")
        self.assertFalse(self.ask((CAP, 3), (PLAIN, 1), ref="sale")[0])
        self.ask((PLAIN, 1), ref="sale")
        self.book(ref="sale", lines=[(PLAIN, 1)])
        self.assertTrue(self.could((CAP, 2)))

    def test_put_back_on_it_counts(self):
        self.ask((CAP, 2), (PLAIN, 1), ref="sale")
        self.ask((PLAIN, 1), ref="sale")
        self.ask((CAP, 2), ref="sale")
        self.book(ref="sale", lines=[(CAP, 2)])
        self.assertFalse(self.could((CAP, 1)))

    def test_a_sale_given_to_another_customer_leaves_the_first_ones_limit_alone(self):
        """The cashier picked Ann, and it is Bob: the till keeps the sale's reference."""
        self.ask((CAP, 2), ref="sale")
        self.assertEqual(self.ask((CAP, 2), ref="sale", customer="Bob"), (True, ""))
        self.book(ref="sale", lines=[(CAP, 2)])
        self.assertTrue(self.could((CAP, 2)))
        self.assertFalse(self.could((CAP, 1), customer="Bob"))

    def test_a_refusal_takes_nothing_off(self):
        """Refused, then paid all the same while the service did not answer: what was asked first still counts."""
        self.ask((CAP, 2), ref="sale")
        self.assertFalse(self.ask((CAP, 3), ref="sale")[0])
        self.book(ref="sale", lines=[(CAP, 2)])
        self.assertFalse(self.could((CAP, 1)))

    def test_a_box_from_before_the_caps_days_makes_no_room_when_it_comes_back(self):
        s = self.sale((CAP, 2))
        self.shop.dispensings()[0]["day"] = "2026-09-01"
        self.assertTrue(self.back(s, (CAP, 1)))
        self.assertTrue(self.could((CAP, 2)))
        self.assertFalse(self.could((CAP, 3)))


class Opening(Base):
    def test_an_opening_invoice_sells_nothing(self):
        """Finance's opening invoices (their tool writes a line of words, with no item) are not this app's to stop."""
        for item in ({"item_code": None, "item_group": None, "stock_qty": 1000}, {"item_name": "Opening Invoice Item", "stock_qty": 0}):
            self.assertEqual(self.call("/rxc/desk/invoice", desk_body("Sales Invoice", "SI-1", [item])), (200, {"verdict": "allow"}))
        both = desk_body("Sales Invoice", "SI-2", [{"item_code": "", "stock_qty": 1000}, {"item_code": "AMOX", "item_group": "Rx", "stock_qty": 1000}])
        self.assertIn("Line 2: AMOX", self.call("/rxc/desk/invoice", both)[1]["reason"])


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
