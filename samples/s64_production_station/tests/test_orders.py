"""S64 0.7.0: the orders due at a fresh counter, by day (``service/orders.py`` and the reads in ``service/app.py``), against a shop
that keeps an order in its two records as iVendNext does (``ordershop.py``): a change at the till moves the till's order alone and
blanks the Sales Order's words, head office's *Update Items* moves the Sales Order alone. Each order's one right day, quantity and
words; Ready and what takes it back; words changed after a call; an order found by its number; Ordered beside the plan, never in it;
and what is read: never a customer, never an amount.

    python3 -m unittest discover -s samples/s64_production_station/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service"), os.path.dirname(HERE)]
import app  # noqa: E402
import fakeshop as F  # noqa: E402
import orders as O  # noqa: E402
import ordershop as S  # noqa: E402
import pst  # noqa: E402
import test_fresh as FR  # noqa: E402

ANA, ELI = "Vanilla. Happy 40th Ana", "Chocolate. Bon voyage Eli"
TODAY = "2026-11-04"
NOTE = "PP PST Order Note"


class Orders(FR.Fresh):
    V16 = True

    def setUp(self):
        real, FR.FreshShop = FR.FreshShop, S.OrderShop
        try:
            super().setUp()
        finally:
            FR.FreshShop = real

    def cards(self, find=None, fresh=True):
        if fresh:
            self.svc._due.clear()
        a = self.call("/pst/orders", **({"find": find} if find else {}))
        self.assertEqual(a.get("state"), "open", a)
        self.answer = a
        return a["cards"]

    def seen(self, **kw):
        """[(day from today, left, words, time)] of the cards that are still an order."""
        d0 = datetime.date.fromisoformat(TODAY)
        return [((datetime.date.fromisoformat(c["day"]) - d0).days, c["left"], c.get("shown", ""), c.get("time", "")) for c in self.cards(**kw) if not c.get("gone")]

    def tap(self, card, ready=True, worker="Dee"):
        return self.call("/pst/ready", worker=worker, line=card["line"], order=card["order"], v=card["v"], ready=ready, **({"note": card["note"]} if "note" in card else {}))

    def type(self, card, words, worker="Eli"):
        return self.call("/pst/words", worker=worker, line=card["line"], order=card["order"], v=card["v"], words=words)


class TheList(Orders):
    def test_an_order_shows_its_day_time_quantity_words_and_the_number_on_the_receipt(self):
        n = self.shop.place(("CAKE", 2, ANA, 2), time="10:00")
        (c,) = self.cards()
        self.assertEqual((c["day"], c["time"], c["left"], c["shown"], c["number"], c["name"], c["uom"]), ("2026-11-06", "10:00", 2, ANA, n, "Cake", "Nos"))
        self.assertEqual((self.answer["today"], self.answer["read"], self.answer["group"], self.answer["store"]), (TODAY, "14:30", "Bakery", S.BAKERY))

    def test_no_words_and_no_time(self):
        self.shop.place(("CAKE", 1, "", 0))         # the line then carries the item's own text, in markup
        (c,) = self.cards()
        self.assertNotIn("shown", c)
        self.assertNotIn("time", c)

    def test_a_change_at_the_till_moves_it_whatever_the_sales_order_says(self):
        a = self.shop.place(("CAKE", 2, ANA, 2), time="10:00")
        b = self.shop.change(a, day=4)
        self.assertEqual(self.seen(), [(4, 2, ANA, "10:00")])
        self.assertEqual(self.cards()[0]["number"], b)
        self.shop.change(b, day=5)
        self.assertEqual(self.seen(), [(5, 2, ANA, "10:00")])

    def test_an_order_moved_into_the_week_is_on_the_list_and_one_moved_out_is_not(self):
        self.shop.change(self.shop.place(("CAKE", 1, ANA, 12)), day=3)      # its Sales Order still says twelve days
        self.shop.change(self.shop.place(("PLATTER", 1, ELI, 3)), day=15)
        self.assertEqual(self.seen(), [(3, 1, ANA, "")])

    def test_a_quantity_changed_at_the_till_keeps_the_words_the_change_blanked_on_the_sales_order(self):
        self.shop.change(self.shop.place(("CAKE", 2, ANA, 2)), {1: 3})
        self.assertEqual(self.seen(), [(2, 3, ANA, "")])

    def test_head_office_moves_it_alone_and_then_the_till_changes_the_quantity(self):
        a = self.shop.place(("CAKE", 2, ANA, 2))
        self.shop.head_office(a, delivery_date=self.shop.day(4))
        self.assertEqual(self.seen(), [(4, 2, ANA, "")])
        self.shop.change(a, {1: 3})
        self.assertEqual(self.seen(), [(4, 3, ANA, "")])

    def test_both_moved_it_the_earlier_day_with_both_on_the_card(self):
        a = self.shop.place(("CAKE", 1, ANA, 2))
        self.shop.change(a, day=5)
        self.shop.head_office(a, delivery_date=self.shop.day(3))
        (c,) = self.cards()
        self.assertEqual((c["day"], c["days"]), ("2026-11-07", ["2026-11-09", "2026-11-07"]))      # the till's, then head office's
        self.shop.head_office(a, delivery_date=self.shop.day(5))
        self.assertNotIn("days", self.cards()[0])                 # both say the same day now

    def test_head_offices_quantity_and_words(self):
        a = self.shop.place(("CAKE", 2, ANA, 2))
        self.shop.head_office(a, qty=5, stock_qty=5, description=ELI)
        self.assertEqual(self.seen(), [(2, 5, ELI, "")])

    def test_a_line_head_office_added_keeps_its_own_day(self):
        a = self.shop.place(("PLATTER", 1, ELI, 2))
        self.shop.head_office(a, add=("CAKE", 1, 6))
        self.assertEqual(self.seen(), [(2, 1, ELI, ""), (6, 1, "", "")])

    def test_a_line_head_office_added_that_a_later_till_order_carries_on_another_day_keeps_head_offices(self):
        a = self.shop.place(("PLATTER", 1, ELI, 2))
        self.shop.head_office(a, add=("CAKE", 1, 6))
        self.shop.change(a, add=[("CAKE", 1)])      # the till then carries head office's row too, on the order's own day
        self.assertEqual(self.seen(), [(2, 1, ELI, ""), (6, 1, "", "")])

    def test_a_line_the_till_added_after_a_move_has_the_tills_day_not_the_orders_first_one(self):
        b = self.shop.change(self.shop.place(("PLATTER", 1, ELI, 2)), day=5)
        self.shop.change(b, add=[("CAKE", 1)])
        self.assertEqual(self.seen(), [(5, 1, "", ""), (5, 1, ELI, "")])

    def test_two_days_on_one_order_each_line_on_its_own(self):
        self.shop.place(("CAKE", 1, ANA, 2), ("PLATTER", 1, ELI, 3), time="09:00")
        self.assertEqual(self.seen(), [(2, 1, ANA, "09:00"), (3, 1, ELI, "09:00")])

    def test_the_same_item_twice_is_two_lines_and_the_one_left_keeps_its_own_words(self):
        a = self.shop.place(("CAKE", 1, ANA, 2), ("CAKE", 1, ELI, 2))
        self.assertEqual(sorted(self.seen()), sorted([(2, 1, ANA, ""), (2, 1, ELI, "")]))
        self.shop.change(a, {1: 0})
        self.assertEqual(self.seen(), [(2, 1, ELI, "")])

    def test_only_what_is_left_and_nothing_once_it_is_all_handed_over_or_came_back(self):
        a = self.shop.place(("CAKE", 3, ANA, 2))
        self.shop.head_office(a, delivered_qty=1)
        self.assertEqual(self.seen(), [(2, 2, ANA, "")])
        self.shop.head_office(a, delivered_qty=3)
        self.assertEqual(self.seen(), [])
        self.shop.head_office(a, delivered_qty=0, returned_qty=3)       # delivered in Desk and returned there: not work again
        self.assertEqual(self.seen(), [])

    def test_a_canceled_order_and_one_on_hold_are_not_on_it(self):
        a, b = self.shop.place(("CAKE", 1, ANA, 2)), self.shop.place(("CAKE", 1, ELI, 2))
        self.shop.so(a)["status"], self.shop.so(b)["status"] = "Closed", "On Hold"      # the lines stay on both
        self.assertEqual(self.seen(), [])

    def test_an_order_typed_in_desk_and_one_a_connector_sent(self):
        n = self.shop.sales_order([{"item_code": "CAKE", "qty": 2, "description": ANA}], [self.shop.day(2)])
        self.shop.sales_order([{"item_code": "PLATTER", "qty": 1, "description": None}], [self.shop.day(3)])
        self.assertEqual(self.seen(), [(2, 2, ANA, ""), (3, 1, "", "")])
        self.assertEqual(self.cards()[0]["number"], n)

    def test_an_order_made_from_a_quotation_is_its_own_first_copy(self):
        a = self.shop.place(("CAKE", 1, ANA, 2), recall="QUOTE-7")
        self.shop.change(a, day=4)
        self.assertEqual(self.seen(), [(4, 1, ANA, "")])

    def test_the_live_till_order_is_the_one_no_other_names(self):
        a, b, c = ({"name": n, "recall": r, "made": "2026-11-04 10:00:00"} for n, r in (("A", "QUOTE-7"), ("B", "A"), ("C", "B")))
        for copies in ([a, b, c], [c, b, a], [b, c, a]):        # one second for all three: only the names say which came last
            self.assertEqual([x["name"] for x in O.chain(copies)], ["A", "B", "C"])
        self.assertEqual(O.chain([]), [])

    def test_another_stores_orders_and_another_counters_items_are_not_on_it(self):
        self.shop.place(("CAKE", 1, ANA, 2, {"target_warehouse": F.STORE}))         # ordered here, for another store
        self.shop.place(("CAKE", 1, ELI, 2, {"target_warehouse": S.BAKERY, "warehouse": F.STORE}))     # ordered there, for this one
        self.shop.place(("RIBEYE", 1, ANA, 2))
        self.assertEqual(self.seen(), [(2, 1, ELI, "")])

    def test_a_sale_paid_now_and_collected_later(self):
        a = self.shop.paid(("CAKE", 2, ANA, 2), ("PLATTER", 1, "", 3), time="14:00")
        self.assertEqual(self.seen(), [(2, 2, ANA, "14:00"), (3, 1, "", "14:00")])
        self.shop.records["POS Invoice"][a]["items"][0]["custom_is_fulfillment_delivered"] = 1
        self.shop.records["POS Invoice"][a]["items"][1]["custom_is_fulfillment_returned"] = 1
        self.assertEqual(self.seen(), [])

    def test_yesterdays_stay_one_day_and_the_seventh_day_is_the_last(self):
        for d in (-2, -1, 0, 7, 8):
            self.shop.place(("CAKE", 1, str(d), d))
        self.assertEqual([x[0] for x in self.seen()], [-1, 0, 7])

    def test_earliest_first_and_no_time_at_the_top_of_its_day(self):
        for t in ("14:00", "", "9:30", "after lunch", "2 pm", "08.15"):
            self.shop.place(("CAKE", 1, t or "none", 1), time=t)
        self.assertEqual([x[2] for x in self.seen()], ["none", "after lunch", "08.15", "9:30", "14:00", "2 pm"])
        self.assertEqual([O.minutes(t) for t in ("08:00", "12 am", "12:30 pm", "25:00", "7", "10:75", "")], [480, 0, 750, None, 420, None, None])

    def test_a_box_is_said_in_the_counters_own_unit_too(self):
        self.shop.place(("CAKE", 2, ANA, 1, {"uom": "Box", "each": 6}))
        (c,) = self.cards()
        self.assertEqual((c["left"], c["uom"], c["each"], c["stock_uom"]), (2, "Box", 6, "Nos"))

    def test_a_disabled_item_that_was_ordered_still_lists(self):
        self.shop.place(("CAKE", 1, ANA, 1))
        self.shop.db["Item"]["CAKE"]["disabled"] = 1
        self.assertEqual(self.seen(), [(1, 1, ANA, "")])


class WhatIsRead(Orders):
    ALLOWED = {"name", "items.name", "items.item_code", "items.qty", "items.delivered_qty", "items.returned_qty", "items.stock_qty", "items.uom", "items.delivery_date",
               "items.description"}

    def everything(self):
        """Every read the version makes: the list, a mark, words, a search, and the day's Ordered."""
        a = self.shop.place(("CAKE", 2, ANA, 0), time="10:00")
        b = self.shop.change(self.shop.place(("PLATTER", 1, ELI, 2)), day=0)
        self.shop.change(b, add=[("CAKE", 1)])
        self.shop.paid(("CAKE", 1, ANA, 0))
        cards = self.cards()
        self.tap(cards[0])
        self.shop.so(a)["items"] = []
        self.type(cards[1], "Lemon")
        self.cards()
        self.cards(find=a[-4:])
        self.shop.put("PP PST Production Day", "PST-D-00001", counter="Store 12 Bakery", day=None, settings="", requisition="", summary="", lines=[])
        self.press("PST-D-00001")

    def test_of_a_sales_order_only_the_named_fields_are_ever_asked_for(self):
        self.everything()
        asked = {f.partition(" as ")[0] for t, fields in self.shop.asked if t == "Sales Order" for f in fields}
        self.assertEqual(asked, self.ALLOWED)
        self.assertEqual({f.partition(" as ")[0] for f in app.SO_LINE}, self.ALLOWED)
        self.assertFalse([c for c in self.shop.calls if c[0] == "doc" and c[1] in ("Sales Order", "POS Invoice")])        # never opened whole

    def test_no_customer_and_no_amount_is_read_or_answered(self):
        self.everything()
        asked = {f.partition(" as ")[0].rsplit(".", 1)[-1] for t, fields in self.shop.asked if t in ("Sales Order", "POS Invoice") and "consolidated_invoice" not in fields for f in fields}
        self.assertFalse([f for f in asked if any(w in f for w in ("customer", "rate", "amount", "total", "price", "address", "phone", "contact", "paid"))], asked)
        said = json.dumps(self.answer)
        self.assertNotIn("Lovelace", said)
        self.assertNotIn("99", said)
        self.assertNotIn("33", said)

    def test_a_card_answers_the_named_keys_alone(self):
        self.everything()
        for c in self.cards():
            self.assertLessEqual(set(c), set(O.SENT))

    def test_every_read_fits_the_address_a_site_takes(self):
        for i in range(400):
            self.shop.put("Item", f"CAKE-NUMBER-{i:04d}", item_name=f"Cake {i}", item_group="Bakery", stock_uom="Nos", is_stock_item=1, default_bom="", disabled=0, description="")
            self.shop.place((f"CAKE-NUMBER-{i:04d}", 1, ANA, i % 7))
        self.assertEqual(len(self.cards()), 400)       # the stand-in refuses a request line over 4,094 bytes

    def test_the_list_is_shared_for_half_a_minute_and_the_marks_are_read_each_time(self):
        self.shop.place(("CAKE", 1, ANA, 1))
        (c,) = self.cards()
        kept = dict(self.svc._due)
        self.shop.asked.clear()
        self.assertEqual(len(self.cards(fresh=False)), 1)
        self.assertEqual({t for t, _ in self.shop.asked}, {NOTE})
        self.tap(self.cards(fresh=False)[0])                 # a tablet's tap, kept by another copy of the service
        self.svc._due.update({k: v for k, v in kept.items()})
        self.assertTrue(self.cards(fresh=False)[0]["ready"])
        kept = dict(self.svc._due)
        self.tap(self.cards(fresh=False)[0], ready=False)
        self.svc._due.update(kept)
        self.assertFalse(self.cards(fresh=False)[0]["ready"])
        self.clock.t += 31
        self.cards(fresh=False)
        self.assertIn("Sales Order", {t for t, _ in self.shop.asked})


class Ready(Orders):
    def test_one_tap_and_the_same_button_takes_it_back_and_no_stock_moves(self):
        self.shop.place(("CAKE", 2, ANA, 1))
        stock = dict(self.shop.stock)
        a = self.tap(self.cards()[0])
        self.assertEqual((a["state"], a["card"]["ready"], a["card"]["ready_by"]), ("marked", True, "Dee"))
        (c,) = self.cards()
        self.assertEqual((c["ready"], c["ready_by"], c["ready_on"]), (True, "Dee", "2026-11-04 14:30"))
        self.assertEqual(self.tap(c, ready=False)["card"]["ready"], False)
        self.assertFalse(self.cards()[0]["ready"])
        self.assertEqual((self.shop.stock, self.entries(), len(self.shop.db[NOTE])), (stock, [], 1))

    def test_an_order_nobody_touched_leaves_nothing_behind(self):
        self.shop.place(("CAKE", 2, ANA, 1))
        self.cards()
        self.assertEqual(self.shop.db.get(NOTE, {}), {})

    def test_the_second_tablet_finds_it_ready_and_by_whom(self):
        self.shop.place(("CAKE", 1, ANA, 1))
        (c,) = self.cards()
        self.tap(c)
        a = self.tap(c, worker="Eli")
        self.assertEqual((a["state"], a["card"]["ready_by"], len(self.shop.db[NOTE])), ("marked", "Dee", 1))

    def test_two_tablets_at_the_same_moment_keep_one_note(self):
        self.shop.place(("CAKE", 1, ANA, 1))
        (c,) = self.cards()
        real = self.shop.insert

        def twice(doctype, body, timeout=None):         # the other tablet's note is written first: the site refuses a second of one line
            self.shop.insert = real
            real(doctype, dict(body, ready_by="Eli"))
            return real(doctype, body)
        self.shop.insert = twice
        a = self.tap(c)
        self.assertEqual((a["card"]["ready_by"], len(self.shop.db[NOTE])), ("Eli", 1))

    def test_a_change_after_ready_puts_it_back_to_make_and_says_what_changed(self):
        a = self.shop.place(("CAKE", 1, ANA, 2))
        self.tap(self.cards()[0])
        b = self.shop.change(a, {1: 2})
        (c,) = self.cards()
        self.assertEqual((c["ready"], c["changed"]), (False, {"qty": 1}))
        said = self.tap(c)["card"]
        self.assertEqual((said["ready"], "changed" in said), (True, False))         # what the page shows until the next read
        self.assertTrue(self.cards()[0]["ready"])
        self.shop.head_office(b, description=ELI)
        self.assertEqual(self.cards()[0]["changed"], {"shown": ANA})

    def test_collecting_a_part_is_not_a_change(self):
        a = self.shop.place(("CAKE", 3, ANA, 2))
        self.tap(self.cards()[0])
        self.shop.head_office(a, delivered_qty=1)
        (c,) = self.cards()
        self.assertEqual((c["left"], c["ready"]), (2, True))

    def test_moved_after_ready_it_says_so_on_the_old_day_and_is_to_make_on_the_new_one(self):
        a = self.shop.place(("CAKE", 1, ANA, 0))
        self.tap(self.cards()[0])
        self.shop.change(a, day=3)
        old, new = self.cards()
        self.assertEqual((old["day"], old["gone"], old["to"]), (TODAY, "moved", "2026-11-07"))
        self.assertEqual((new["day"], new["ready"], new["changed"]), ("2026-11-07", False, {"day": TODAY}))
        self.shop.change(self.shop.change(a, day=3), day=20)                # out of the week altogether: the finished cake is still explained
        self.assertEqual([c.get("gone") for c in self.cards()], ["moved"])

    def test_canceled_after_ready_it_stays_for_the_day_and_clears_with_a_tap(self):
        for how in ("Closed", "gone", "back"):
            with self.subTest(how):
                if how == "back":
                    a = self.shop.paid(("CAKE", 1, ANA, 0))
                else:
                    a = self.shop.place(("CAKE", 1, ANA, 0))
                self.tap(self.cards()[0])
                if how == "Closed":
                    self.shop.so(a)["status"] = "Closed"
                elif how == "gone":
                    self.shop.so(a)["items"] = []
                else:
                    self.shop.records["POS Invoice"][a]["items"][0]["custom_is_fulfillment_returned"] = 1
                (c,) = self.cards()
                self.assertEqual((c["gone"], c["name"], c["shown"], c["left"]), ("canceled", "Cake", ANA, 1))
                self.assertEqual(self.tap(c, ready=False), {"state": "marked"})
                self.assertEqual(self.cards(), [])

    def test_collected_after_ready_it_leaves_the_list(self):
        a = self.shop.place(("CAKE", 1, ANA, 0))
        self.tap(self.cards()[0])
        self.shop.head_office(a, delivered_qty=1)
        self.assertEqual(self.cards(), [])
        self.shop.so(a)["status"] = "Closed"            # and stays off it when Desk closes the order after
        self.assertEqual(self.cards(), [])

    def test_the_mark_goes_with_the_cake_when_its_twin_is_taken_off(self):
        a = self.shop.place(("CAKE", 1, ANA, 2), ("CAKE", 1, ELI, 2))
        self.tap(next(c for c in self.cards() if c["shown"] == ELI))
        self.shop.change(a, {1: 0})                     # iVendNext gives Eli's cake the row that was Ana's
        (c,) = self.cards()
        self.assertEqual((c["shown"], c["ready"]), (ELI, True))
        self.assertFalse(self.tap(c, ready=False)["card"]["ready"])
        self.assertEqual(len(self.shop.db[NOTE]), 1)

    def test_both_were_ready_and_one_is_taken_off_each_mark_stays_with_its_cake(self):
        a = self.shop.place(("CAKE", 1, ANA, 2), ("CAKE", 1, ELI, 2))
        for c in self.cards():
            self.tap(c)
        self.shop.change(a, {1: 0})                     # Ana's is taken off: Eli's cake has her row, and is still ready
        cards = {c.get("gone", "live"): c for c in self.cards()}
        self.assertEqual({k: (c["shown"], c["ready"]) for k, c in cards.items()}, {"live": (ELI, True), "canceled": (ANA, False)})
        self.assertEqual(self.tap(cards["canceled"], ready=False), {"state": "marked"})         # never the other cake's card
        (c,) = self.cards()
        self.assertEqual((c["shown"], c["ready"]), (ELI, True))
        self.assertFalse(self.tap(c, ready=False)["card"]["ready"])
        self.assertFalse(self.cards()[0]["ready"])
        self.tap(self.cards()[0])
        self.assertEqual([(c["shown"], c["ready"], "changed" in c) for c in self.cards()], [(ELI, True, False)])

    def test_a_tap_on_a_card_that_has_changed_is_not_taken(self):
        a = self.shop.place(("CAKE", 1, ANA, 2))
        (c,) = self.cards()
        self.shop.change(a, {1: 4})
        self.assertEqual(self.tap(c), {"state": "refused", "why": "order_changed"})
        self.shop.so(a)["status"] = "Closed"
        self.assertEqual(self.tap(c), {"state": "refused", "why": "order_gone"})
        self.assertEqual(self.tap(c, worker="Zed"), {"state": "refused", "why": "no_worker"})
        self.assertEqual(self.shop.db.get(NOTE, {}), {})

    def test_after_a_refused_tap_the_list_is_read_again_not_the_one_kept(self):
        a = self.shop.place(("CAKE", 1, ANA, 2))
        (c,) = self.cards()
        self.shop.change(a, {1: 4})
        self.assertEqual(self.tap(c)["why"], "order_changed")
        self.assertEqual(self.call("/pst/orders")["cards"][0]["left"], 1)       # the list its tablets share, up to half a minute old
        (c,) = self.call("/pst/orders", again=True)["cards"]
        self.assertEqual((c["left"], self.tap(c)["card"]["ready"]), (4, True))

    def test_a_counter_with_a_new_name_keeps_its_marks(self):
        self.shop.place(("CAKE", 1, ANA, 2))
        self.tap(self.cards()[0])
        self.shop.db["PP PST Settings"][F.COMPANY]["counters"][0]["counter"] = "Fourways Bakery"
        self.shop.db["PP PST Station"]["PST-S-00003"]["counter"] = "Fourways Bakery"
        self.svc._stations.clear()
        (c,) = self.cards()
        self.assertTrue(c["ready"])
        self.assertFalse(self.tap(c, ready=False)["card"]["ready"])
        self.assertTrue(self.tap(self.cards()[0])["card"]["ready"])
        self.assertEqual(len(self.shop.db[NOTE]), 1)

    def test_a_change_booked_between_two_reads_does_not_stop_the_list(self):
        self.shop.place(("CAKE", 1, ANA, 2))
        real = self.shop.rows

        def late(doctype, fields, filters, *a, **k):
            return [] if any("recall" in f for f in fields) else real(doctype, fields, filters, *a, **k)
        self.shop.rows = late
        self.assertEqual(self.seen(), [(2, 1, ANA, "")])

    def test_another_counters_order_is_not_marked_here(self):
        n = self.shop.place(("RIBEYE", 1, ANA, 0))
        row = self.shop.so(n)["items"][0]["name"]
        self.assertEqual(self.tap({"line": row, "order": self.shop.so(n)["name"], "v": "x"}), {"state": "refused", "why": "order_gone"})


class Words(Orders):
    def test_the_customer_calls_the_new_words_show_with_the_first_ones_beside_them(self):
        self.shop.place(("CAKE", 1, ANA, 2))
        a = self.type(self.cards()[0], "Vanilla. Happy 41st Ana")
        self.assertEqual((a["card"]["shown"], a["card"]["was"], a["card"]["by"], a["card"]["on"]), ("Vanilla. Happy 41st Ana", ANA, "Eli", "2026-11-04 14:30"))
        (c,) = self.cards()
        self.assertEqual((c["shown"], c["was"]), ("Vanilla. Happy 41st Ana", ANA))
        self.type(c, "Vanilla. Happy 42nd Ana")                 # changed again: the order's own words stay beside them
        self.assertEqual((self.cards()[0]["shown"], self.cards()[0]["was"]), ("Vanilla. Happy 42nd Ana", ANA))
        said = self.type(self.cards()[0], ANA)["card"]          # the order's own typed again: no change is kept
        self.assertEqual((said["shown"], "was" in said, "by" in said), (ANA, False, False))
        self.assertEqual((self.cards()[0]["shown"], "was" in self.cards()[0]), (ANA, False))

    def test_a_change_at_the_till_after_them_keeps_them(self):
        a = self.shop.place(("CAKE", 1, ANA, 2))
        self.type(self.cards()[0], "Lemon")
        self.shop.change(a, day=3)
        self.assertEqual(self.seen(), [(3, 1, "Lemon", "")])

    def test_they_never_land_on_another_cake(self):
        a = self.shop.place(("CAKE", 1, ANA, 2), ("CAKE", 1, ELI, 2))
        self.type(next(c for c in self.cards() if c["shown"] == ANA), "Lemon")
        self.shop.change(a, {1: 0})                             # Ana's cake is taken off: Eli's has its row now
        (c,) = self.cards()
        self.assertEqual((c["shown"], c["other"]), (ELI, "Lemon"))      # Eli's words stand, and the card says to check
        self.assertNotIn("was", c)

    def test_words_changed_after_ready_put_it_back_to_make(self):
        self.shop.place(("CAKE", 1, ANA, 2))
        self.tap(self.cards()[0])
        self.type(self.cards()[0], "Lemon")
        (c,) = self.cards()
        self.assertEqual((c["ready"], c["changed"]), (False, {"shown": ANA}))

    def test_too_long_and_typed_where_there_were_none(self):
        self.shop.place(("CAKE", 1, "", 2))
        self.assertEqual(self.type(self.cards()[0], "x" * 141), {"state": "refused", "why": "words_long"})
        self.assertEqual(self.type(self.cards()[0], "x" * 140)["card"]["shown"], "x" * 140)


class Find(Orders):
    def test_an_order_due_later_is_found_by_the_end_of_its_number_and_marked(self):
        a = self.shop.place(("CAKE", 1, ANA, 30))
        self.assertEqual(self.cards(), [])
        (c,) = self.cards(find=a[-4:])
        self.assertEqual((c["number"], c["shown"]), (a, ANA))
        self.assertTrue(self.tap(c)["card"]["ready"])
        self.assertTrue(self.cards(find=a)[0]["ready"])

    def test_a_changed_orders_first_number_finds_it_as_it_is_now(self):
        a = self.shop.place(("CAKE", 1, ANA, 2))
        b = self.shop.change(a, day=20)
        self.assertEqual([(c["number"], c["day"]) for c in self.cards(find=a)], [(b, "2026-11-24")])

    def test_a_paid_sale_and_a_desk_order_are_found_and_nothing_else_is(self):
        p = self.shop.paid(("CAKE", 1, ANA, 20))
        d = self.shop.sales_order([{"item_code": "CAKE", "qty": 1, "description": ELI}], [self.shop.day(20)])
        self.assertEqual([c["number"] for c in self.cards(find=p)], [p])
        self.assertEqual([c["number"] for c in self.cards(find=d)], [d])
        for text in ("12", "%%%", "\\\\%_"):                       # a wildcard is no letter of a number
            self.assertEqual(self.call("/pst/orders", find=text), {"state": "refused", "why": "find_more"})


class Off(Orders):
    def test_a_counter_that_does_not_show_them_reads_none_and_says_nothing(self):
        self.shop.db["PP PST Settings"][F.COMPANY]["counters"][0]["shows_orders"] = 0
        n = self.shop.place(("CAKE", 1, ANA, 0))
        self.assertNotIn("orders", self.call("/pst/board"))
        self.assertEqual(self.call("/pst/orders"), {"state": "refused", "why": "no_counter"})
        row = self.shop.so(n)["items"][0]["name"]
        for path in ("/pst/ready", "/pst/words"):
            self.assertEqual(self.call(path, worker="Dee", line=row, order=n)["why"], "no_counter")
        self.shop.put("PP PST Production Day", "PST-D-00001", counter="Store 12 Bakery", day=None, settings="", requisition="", summary="", lines=[])
        self.press("PST-D-00001")
        self.assertNotIn("Sales Order", {t for t, _ in self.shop.asked})
        self.assertNotIn("Ordered", self.shop.db["PP PST Production Day"]["PST-D-00001"]["summary"])

    def test_the_board_says_the_counter_shows_them(self):
        self.assertIs(self.call("/pst/board")["orders"], True)

    def test_a_tagging_station_has_none(self):
        self.assertEqual(self.call("/pst/orders", station="PST-S-00001"), {"state": "refused", "why": "no_counter"})

    def test_a_site_that_lets_the_app_read_no_order_says_to_ask_the_lead(self):
        self.shop.order_right = False
        self.assertEqual(self.call("/pst/orders"), {"state": "not_set_up"})


class Ordered(Orders):
    def setUp(self):
        super().setUp()
        for day, n in (("2026-10-28", 12), ("2026-10-21", 8), ("2026-10-14", 10), ("2026-10-07", 10)):
            self.shop.sales.append((day, S.BAKERY, "LOAF", n))
        self.shop.put("PP PST Production Day", "PST-D-00001", counter="Store 12 Bakery", day=None, settings="", requisition="", summary="", lines=[])

    def lines(self):
        return {r["item"]: r for r in self.shop.db["PP PST Production Day"]["PST-D-00001"]["lines"]}

    def test_what_is_ordered_stands_beside_the_plan_and_the_requisition_is_the_same_without_it(self):
        def asked():
            self.press("PST-D-00001", {"needed_by": TODAY})
            (mr,) = self.shop.db["Material Request"].values()
            self.shop.db["Material Request"].clear()
            return {r["item_code"]: r["qty"] for r in mr["items"]}
        self.shop.stock.clear()
        before = asked()
        self.shop.place(("LOAF", 40, ANA, 0))
        a = self.shop.place(("CAKE", 2, ANA, 0, {"each": 6}))
        self.shop.head_office(a, delivered_qty=2)                       # collected this morning: still ordered for the day
        self.shop.change(self.shop.place(("PLATTER", 3, ELI, 5)), day=0)
        self.shop.place(("CAKE", 9, ANA, 1))
        self.shop.paid(("CAKE", 1, ANA, 0))
        self.assertEqual(asked(), before)
        got = {i: (r["planned"], r["ordered"]) for i, r in self.lines().items()}
        self.assertEqual(got, {"LOAF": (10.0, 40), "CAKE": (0.0, 13), "PLATTER": (0.0, 3)})
        self.assertIn("Ordered is what customers have ordered for this day.", self.shop.db["PP PST Production Day"]["PST-D-00001"]["summary"])

    def test_a_counter_with_orders_and_no_plan_is_not_told_its_plan_is_made(self):
        self.shop.sales.clear()
        self.shop.place(("CAKE", 40, ANA, 0))
        said = json.dumps(self.press("PST-D-00001", {"needed_by": TODAY}))
        self.assertNotIn("the day's plan is made", said)
        words = self.shop.db["PP PST Production Day"]["PST-D-00001"]["summary"]
        self.assertIn("Ordered is what customers have ordered for this day. The requisition does not add it.", words)
        self.assertNotIn("A usual day's orders", words)

    def test_orders_that_cannot_be_read_never_stop_the_plan(self):
        self.shop.order_right = False
        self.press("PST-D-00001")
        self.assertEqual({i: (r["planned"], "ordered" in r) for i, r in self.lines().items()}, {"LOAF": (10.0, False)})
        self.assertIn("could not be read: press again", self.shop.db["PP PST Production Day"]["PST-D-00001"]["summary"])

    def test_a_press_that_is_late_leaves_the_orders_out(self):
        self.shop.place(("LOAF", 40, ANA, 0))
        t0 = self.clock() - (app.BUDGET_S - app.READ_S) - 0.1
        self.assertIsNone(self.svc.promised(self.shop, F.SITE, pst.counters(self.shop.db["PP PST Settings"][F.COMPANY])["Store 12 Bakery"], datetime.date(2026, 11, 4), t0))


if __name__ == "__main__":
    unittest.main()
