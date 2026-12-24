"""S76's delivery slots, the pure core: what a store can still take, the last place, and what each pass makes of the sales and
the slots as they are.

    python3 -m unittest discover -s samples/s76_deliveries/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dlv  # noqa: E402
import slots  # noqa: E402

D = datetime.date
NOW = datetime.datetime(2026, 12, 21, 10, 0)                      # a Monday
THU, FRI, SAT = D(2026, 12, 24), D(2026, 12, 25), D(2026, 12, 26)
PLANS = {"Van": {"mode": "Home Delivery", "no_slot": False}, "Courier": {"mode": "Home Delivery", "no_slot": True},
         "Pickup": {"mode": "Store Pickup", "no_slot": False}}


def window(name="W1", store="Main", every=0, words="09:00 to 13:00", at="9:00:00", n=2, before=1, until="15:00:00", **days):
    return {"name": name, "window": words, "store": store, "every_store": every, "starts_at": at, "days_before": before, "book_until": until,
            **{d: n for d in slots.WEEK}, **days}


def slot(name="DS-00001", day=THU, w="W1", status=slots.BOOKED, store="Main", **more):
    return {"name": name, "day": day.isoformat(), "window": w, "store": store, "status": status, "not_needed": 0, "why": "", "sale_day": None, "till_sale": None,
            "first_day": day.isoformat(), "held_until": None, "sale_ref": "", **more}


def sale(name="S1", number="", plan="Van", day=THU, mode="Sale", replaces="", store="Main", layaway=False, **line):
    ln = {"line": "l1", "idx": 1, "item": "SOFA", "qty": 1.0, "plan": plan, "collect": False, "ship": False, "from": "", "returned": False, "day": day if plan else None, **line}
    return {"name": name, "store": store, "mode": mode, "replaces": replaces, "number": number, "lines": [ln], "layaway": layaway}


def settle(sales, rows, windows=None, now=NOW, asked=None, plans=PLANS):
    by = {s["name"]: s for s in sales}
    return slots.settle(by, {s["name"]: s for s in rows}, plans, [window()] if windows is None else windows, now, set(by) if asked is None else asked)


class Base(unittest.TestCase):
    def setUp(self):
        dlv.use_prefix("PP DLV")


class PlacesTest(Base):
    def test_a_store_with_a_window_of_its_own_uses_only_its_own(self):
        own, shared, empty = window(), window("W2", "", 1), window("W3", "Other", n=0)
        self.assertEqual([w["name"] for w in slots.windows_for([shared, own, empty], "Main")], ["W1"])
        self.assertEqual([w["name"] for w in slots.windows_for([shared, own, empty], "Other")], ["W2"])       # its empty window does not hide the shared one
        self.assertEqual(slots.windows_for([own], "Third"), [])

    def test_windows_come_by_their_start(self):
        late, early = window("W1", at="14:00:00"), window("W2", at="9:00:00")
        self.assertEqual([w["name"] for w in slots.windows_for([late, early], "Main")], ["W2", "W1"])

    def test_a_changed_day_closes_or_opens_and_the_stores_own_row_wins(self):
        w, chain, mine = window(sunday=0), {"day": "2026-12-25", "every_store": 1, "places": 0}, {"day": "2026-12-25", "store": "Main", "every_store": 0, "places": 5}
        self.assertEqual(slots.places(w, FRI, "Main", []), 2)
        self.assertEqual(slots.places(w, FRI, "Main", [chain]), 0)
        self.assertEqual(slots.places(w, FRI, "Main", [chain, mine]), 5)
        self.assertEqual(slots.places(w, FRI, "Other", [chain, mine]), 0)
        self.assertEqual(slots.places(w, D(2026, 12, 27), "Main", [{"day": "2026-12-27", "every_store": 1, "places": 3}]), 3)        # a Sunday that normally has none
        self.assertEqual(slots.places(window(n=0), FRI, "Main", [mine]), 0)                                                         # a window no longer used stays shut

    def test_booking_stops_at_the_hour_the_days_before(self):
        w = window(before=2, until="15:00:00")
        self.assertTrue(slots.can_book(w, THU, datetime.datetime(2026, 12, 22, 14, 59)))
        self.assertFalse(slots.can_book(w, THU, datetime.datetime(2026, 12, 22, 15, 0)))
        self.assertTrue(slots.can_book(window(before=0, until=None), THU, datetime.datetime(2026, 12, 24, 23, 0)))

    def test_what_holds_a_place(self):
        late, soon = "2026-12-21 09:59:00", "2026-12-21 11:00:00"
        rows = [slot(), slot(status=slots.NO_SLOT), slot(status=slots.HELD, held_until=soon), slot(status=slots.HELD, held_until=late),
                slot(status=slots.FREED), slot(not_needed=1)]
        self.assertEqual([slots.takes_place(s, NOW) for s in rows], [True, True, True, False, False, False])

    def test_the_days_leave_out_what_cannot_be_booked_and_say_what_is_full(self):
        windows = [window(before=1), window("W2", words="13:00 to 18:00", at="13:00:00", n=1, friday=0)]
        rows = [slot("DS-00001"), slot("DS-00002", w="W2")]
        changed = [{"day": "2026-12-26", "every_store": 1, "places": 0}]
        now = datetime.datetime(2026, 12, 22, 16, 0)                # Tuesday after 15:00: Wednesday is past booking
        got = slots.days_open(windows, changed, rows, "Main", D(2026, 12, 23), 5, now, now)
        self.assertEqual([(d["words"], [(w["words"], w["left"]) for w in d["windows"]]) for d in got],
                         [("Thu 24 Dec", [("09:00 to 13:00", 1), ("13:00 to 18:00", 0)]), ("Fri 25 Dec", [("09:00 to 13:00", 2)]),
                          ("Sun 27 Dec", [("09:00 to 13:00", 2), ("13:00 to 18:00", 1)])])

    def test_a_second_press_does_not_count_its_own_hold(self):
        mine = slot(status=slots.HELD, sale_ref="abc", held_until="2026-12-21 12:00:00")
        left = lambda ref: slots.days_open([window(n=1)], [], [mine], "Main", THU, 1, NOW, NOW, ref)[0]["windows"][0]["left"]      # noqa: E731
        self.assertEqual((left("abc"), left("xyz")), (1, 0))

    def test_the_last_place_goes_to_the_lower_number(self):
        rows = [slot("DS-99999"), slot("DS-100000", status=slots.HELD, sale_ref="b", held_until="2026-12-21 12:00:00")]
        self.assertEqual((slots.beaten("DS-99999", rows, NOW), slots.beaten("DS-100000", rows, NOW)), (0, 1))       # as numbers, not as words


class WordsTest(Base):
    def test_the_tills_sheet_follows_what_the_till_sent(self):
        body = lambda planned: slots.told(THU, "09:00 to 13:00", planned)["body"]      # noqa: E731
        self.assertEqual(body([]), "Held: Thu 24 Dec, 09:00 to 13:00. Now set the delivery date to Thu 24 Dec in Order & delivery.")
        self.assertEqual(body([THU, FRI]), "Held: Thu 24 Dec, 09:00 to 13:00. The sale is planned for that day.")
        self.assertEqual(body([FRI]), "Held: Thu 24 Dec, 09:00 to 13:00. The sale is planned for Fri 25 Dec. Change it to Thu 24 Dec in Order & delivery.")

    def test_the_sale_detail_carries_the_number_within_the_tills_140(self):
        self.assertEqual(slots.detail(THU, "09:00 to 13:00", "DS-00412"), "Thu 24 Dec, 09:00 to 13:00 · DS-00412")
        long = slots.detail(THU, "x" * 200, "DS-00412")
        self.assertEqual((len(long), slots.number_in(long)), (140, "DS-00412"))
        self.assertEqual(slots.number_in("tomorrow please"), "")


class SaleTest(Base):
    def rows(self, **more):
        return [dict({"name": "S1", "set_warehouse": "Main", "transaction_mode": "Order", "line": "a", "idx": 1, "item_code": "SOFA", "qty": 2, "custom_fulfillment_option": "Van"}, **more)]

    def test_a_sale_is_read_from_its_lists(self):
        s = slots.sales_of(self.rows(), [{"name": "S1", "row_no": 1, "delivery_date": "2026-12-24"}], [{"name": "S1", "value": "Thu 24 Dec, 09:00 to 13:00 · DS-00007"}], [])["S1"]
        self.assertEqual((s["number"], s["lines"][0]["day"], s["lines"][0]["returned"], s["store"]), ("DS-00007", THU, False, "Main"))

    def test_an_orders_line_is_back_only_when_all_of_it_is(self):
        back = lambda q: slots.sales_of(self.rows(), [], [], [{"return_against": "S1", "item_code": "SOFA", "qty": -q}])["S1"]["lines"][0]["returned"]      # noqa: E731
        self.assertEqual((back(1), back(2)), (False, True))

    def test_of_two_alike_the_one_carried_out_and_brought_back_is_not_the_one_to_deliver(self):
        rows = self.rows(transaction_mode="Sale", qty=1) + self.rows(transaction_mode="Sale", qty=1, line="b", idx=2, custom_fulfillment_option="")
        lines = slots.sales_of(rows, [], [], [{"return_against": "S1", "item_code": "SOFA", "qty": -1}])["S1"]["lines"]
        self.assertEqual([ln["returned"] for ln in lines], [False, True])
        rows[0]["custom_is_fulfillment_returned"] = 1                            # the engine's own mark: the one to deliver came back
        lines = slots.sales_of(rows, [], [], [{"return_against": "S1", "item_code": "SOFA", "qty": -1}])["S1"]["lines"]
        self.assertEqual([ln["returned"] for ln in lines], [True, False])

    def test_what_the_van_still_has_to_take(self):
        van = lambda s: len(slots.by_van(s, PLANS))      # noqa: E731
        self.assertEqual(van(sale()), 1)
        self.assertEqual(van(sale(plan="Courier")), 1)
        self.assertEqual(van(sale(plan="", ship=True)), 1)                       # sent from the store with no plan
        self.assertEqual([van(sale(plan="Pickup")), van(sale(collect=True)), van(sale(returned=True)), van(sale(layaway=True)), van(sale(plan=""))], [0] * 5)

    def test_collecting_at_the_store_or_the_kerb_is_not_a_delivery(self):
        for mode in ("Collect at Store", "Curbside"):
            s = slots.sales_of(self.rows(custom_mpos_fulfilment_mode=mode), [], [], [])["S1"]
            self.assertEqual(slots.by_van(s, PLANS), [], mode)


class SettleTest(Base):
    def test_a_paid_sale_takes_its_hold(self):
        _, after = settle([sale(number="DS-00001")], [slot(status=slots.HELD, held_until="2026-12-21 09:00:00")])       # paid after the hold ran out too
        self.assertEqual((after["DS-00001"]["status"], after["DS-00001"]["till_sale"], after["DS-00001"]["sale_day"]), (slots.BOOKED, "S1", "2026-12-24"))

    def test_a_hold_nobody_paid_for_is_freed_and_one_still_running_is_not(self):
        _, after = settle([], [slot(status=slots.HELD, held_until="2026-12-21 09:59:00"), slot("DS-00002", status=slots.HELD, held_until="2026-12-21 10:01:00")])
        self.assertEqual((after["DS-00001"]["status"], after["DS-00002"]["status"]), (slots.FREED, slots.HELD))

    def test_a_forgotten_delivery_stays_booked_and_is_listed(self):
        s = sale(number="DS-00001", plan="")
        for was in (slot(status=slots.HELD, held_until="2026-12-21 09:00:00"), slot(status=slots.FREED), slot(till_sale="S1")):       # first seen, first seen after the hold was freed, seen again
            _, after = settle([s], [was])
            self.assertEqual(after["DS-00001"]["status"], slots.BOOKED)
            self.assertEqual(slots.look(after, [], [window()], [], NOW.date())[0]["DS-00001"], "No delivery planned on the sale")

    def test_returned_or_collected_frees_the_place_and_it_is_not_booked_again(self):
        for s in (sale(number="DS-00001", returned=True), sale(number="DS-00001", plan="Pickup"), sale(number="DS-00001", collect=True), sale(number="DS-00001", plan="", returned=True)):
            _, after = settle([s], [slot(till_sale="S1")])
            self.assertEqual(after["DS-00001"]["status"], slots.FREED)
            _, again = settle([s], [after["DS-00001"]])
            self.assertEqual(again["DS-00001"]["status"], slots.FREED)

    def test_a_slot_freed_by_the_planner_or_a_return_stays_freed_with_no_delivery_planned(self):
        _, after = settle([sale(number="DS-00001", plan="")], [slot(status=slots.FREED, till_sale="S1")])
        self.assertEqual(after["DS-00001"]["status"], slots.FREED)

    def test_the_delivered_line_returned_while_a_carried_out_line_stays(self):
        s = sale(number="DS-00001", returned=True)
        s["lines"].append({**s["lines"][0], "line": "l2", "idx": 2, "item": "LAMP", "plan": "", "returned": False, "day": None})
        _, after = settle([s], [slot(till_sale="S1")])
        self.assertEqual(after["DS-00001"]["status"], slots.FREED)

    def test_a_freed_slot_comes_back_only_for_goods_still_to_deliver_and_never_past_the_planners_tick(self):
        _, after = settle([sale(number="DS-00001")], [slot(status=slots.FREED, till_sale="S1")])
        self.assertEqual(after["DS-00001"]["status"], slots.BOOKED)
        _, after = settle([sale(number="DS-00001")], [slot(till_sale="S1", not_needed=1)])
        self.assertEqual(after["DS-00001"]["status"], slots.FREED)
        new, _ = settle([sale()], [slot(status=slots.FREED, till_sale="S1", not_needed=1)])
        self.assertEqual(new, [])                                                # and no second slot is made for it

    def test_an_order_keeps_one_place_however_often_it_changes(self):
        chain = [sale("O1", "DS-00001", mode="Order"), sale("O2", "DS-00001", mode="Order", replaces="O1"), sale("O3", "DS-00001", mode="Order", replaces="O2")]
        new, after = settle(chain, [slot(till_sale="O1")])                       # two changes between two passes
        self.assertEqual((new, after["DS-00001"]["till_sale"], after["DS-00001"]["status"]), ([], "O3", slots.BOOKED))
        chain[2]["number"] = "DS-00002"                                         # the last change took a slot of its own
        _, after = settle(chain, [slot(till_sale="O1"), slot("DS-00002", FRI, status=slots.HELD, held_until="2026-12-21 12:00:00")], asked={"O3"})
        self.assertEqual((after["DS-00001"]["status"], after["DS-00002"]["status"], after["DS-00002"]["till_sale"]), (slots.FREED, slots.BOOKED, "O3"))

    def test_a_slot_the_planner_filled_by_hand_follows_the_changed_order_with_its_day(self):
        orders = [sale("O1", mode="Order"), sale("O2", mode="Order", replaces="O1", day=SAT)]
        new, after = settle(orders, [slot(day=FRI, till_sale="O1", first_day="2026-12-24")])
        s = after["DS-00001"]
        self.assertEqual((new, s["till_sale"], s["day"], s["status"], s["sale_day"]), ([], "O2", "2026-12-25", slots.BOOKED, "2026-12-26"))
        self.assertEqual(slots.look(after, [], [window()], [], NOW.date())[0]["DS-00001"], "")       # the planner moved it: the sale's day is not a reason

    def test_a_number_on_another_customers_sale_moves_nothing(self):
        new, after = settle([sale("S0", "DS-00001"), sale("S1", "DS-00001")], [slot(till_sale="S1")])
        self.assertEqual((after["DS-00001"]["till_sale"], [n["till_sale"] for n in new]), ("S1", ["S0"]))
        new, after = settle([sale("S1", "DS-00001"), sale("S2", "DS-00001")], [slot(status=slots.HELD)])      # both seen for the first time
        self.assertEqual((after["DS-00001"]["till_sale"], [n["till_sale"] for n in new]), ("S1", ["S2"]))

    def test_a_delivery_sold_with_no_slot_is_listed_once_with_the_sales_day(self):
        new, _ = settle([sale(day=FRI)], [])
        self.assertEqual([(n["status"], n["why"], n["day"], n["store"], n["till_sale"]) for n in new], [(slots.NO_SLOT, "No slot", "2026-12-25", "Main", "S1")])
        new, _ = settle([sale(day=FRI)], [slot(day=FRI, w=None, status=slots.NO_SLOT, till_sale="S1")])
        self.assertEqual(new, [])
        self.assertEqual(settle([sale(day=D(2026, 12, 20))], [])[0], [])          # its day is past

    def test_which_deliveries_are_not_listed(self):
        for s in (sale(plan="Courier"), sale(plan="Pickup"), sale(collect=True), sale(layaway=True), sale(plan="", ship=True), sale(store="Third"), sale(**{"from": "Other"})):
            self.assertEqual(settle([s], [])[0], [], s["lines"])
        self.assertEqual(len(settle([sale(**{"from": "Other"})], [], [window(store="", every=1)])[0]), 1)       # one depot for the chain: its places are used

    def test_a_no_slot_one_takes_its_place_once_the_planner_gives_a_window(self):
        _, after = settle([sale()], [slot(w="W1", status=slots.NO_SLOT, till_sale="S1", why="No slot")])
        self.assertEqual(after["DS-00001"]["status"], slots.BOOKED)

    def test_a_slot_added_by_hand_stays_and_comes_back_when_the_tick_is_taken_off(self):
        self.assertEqual(settle([], [slot()])[1]["DS-00001"]["status"], slots.BOOKED)
        self.assertEqual(settle([], [slot(not_needed=1)])[1]["DS-00001"]["status"], slots.FREED)
        self.assertEqual(settle([], [slot(status=slots.FREED)])[1]["DS-00001"]["status"], slots.BOOKED)
        self.assertEqual(settle([], [slot(status=slots.FREED, sale_ref="abc")])[1]["DS-00001"]["status"], slots.FREED)      # a hold that ran out stays out

    def test_a_new_slot_whose_sale_was_never_written_is_freed_and_stays_so(self):
        left = slot(w=None, status=slots.NO_SLOT, why="No slot", sale_day="2026-12-24")
        _, after = settle([], [left])
        self.assertEqual(after["DS-00001"]["status"], slots.FREED)
        self.assertEqual(settle([], [dict(after["DS-00001"], why="")])[1]["DS-00001"]["status"], slots.FREED)

    def test_a_slot_whose_sale_is_gone_is_freed_only_when_it_was_looked_for(self):
        self.assertEqual(settle([], [slot(till_sale="S1")], asked={"S1"})[1]["DS-00001"]["status"], slots.FREED)
        self.assertEqual(settle([], [slot(till_sale="S1")], asked=set())[1]["DS-00001"]["status"], slots.BOOKED)


class LookTest(Base):
    def why(self, *rows, taken=(), windows=None, changed=(), today=NOW.date()):
        return slots.look({s["name"]: s for s in rows}, list(taken), windows or [window()], list(changed), today)

    def test_each_reason_and_none_once_the_day_is_past(self):
        rows = [slot("DS-00001", status=slots.NO_SLOT, w=None), slot("DS-00002", w=None), slot("DS-00003", no_plan=True), slot("DS-00004", sale_day="2026-12-25"),
                slot("DS-00005", day=FRI, first_day="2026-12-24", sale_day="2026-12-24"), slot("DS-00006", status=slots.FREED, no_plan=True)]
        got, _ = self.why(*rows)
        self.assertEqual([got[s["name"]] for s in rows], ["No slot", "Pick a window", "No delivery planned on the sale", "The sale says Fri 25 Dec", "", ""])
        self.assertEqual(set(self.why(*rows, today=SAT)[0].values()), {""})

    def test_a_delivery_given_a_later_day_once_the_slots_day_is_past_is_listed(self):
        moved = slot("DS-00003", day=FRI, first_day="2026-12-24", sale_day="2026-12-28")      # by the planner
        rows = [slot("DS-00001", sale_day="2026-12-28"), slot("DS-00002", sale_day="2026-12-24"), moved, slot("DS-00004", sale_day="2026-12-28", status=slots.FREED)]
        got, _ = self.why(*rows, today=SAT)
        self.assertEqual([got[s["name"]] for s in rows], ["The sale says Mon 28 Dec", "", "", ""])

    def test_a_window_with_more_than_it_takes_is_shown_on_the_last_ones(self):
        _, full = self.why(taken=[{"window": "W1", "day": "2026-12-24", "store": "Main", "n": 3}])
        self.assertEqual(full, [("W1", THU, None, "3 of 2 in this window", 1)])
        self.assertEqual(slots.last_of([slot("DS-00009"), slot("DS-00010"), slot("DS-00002")], 1), ["DS-00010"])
        self.assertEqual(self.why(taken=[{"window": "W1", "day": "2026-12-24", "store": "Main", "n": 2}])[1], [])

    def test_two_stores_fill_one_depots_window(self):
        shared = window(store="", every=1)
        _, full = self.why(taken=[{"window": "W1", "day": "2026-12-24", "store": s, "n": 2} for s in ("Main", "Other")], windows=[shared])
        self.assertEqual(full, [("W1", THU, None, "4 of 2 in this window", 2)])

    def test_a_day_closed_after_it_was_booked_lists_every_slot_of_it(self):
        _, full = self.why(taken=[{"window": "W1", "day": "2026-12-24", "store": "Main", "n": 1}], changed=[{"day": "2026-12-24", "every_store": 1, "places": 0}])
        self.assertEqual(full, [("W1", THU, "Main", "No deliveries on that day", 0)])
        self.assertEqual(slots.last_of([slot("DS-00001"), slot("DS-00002")], 0), ["DS-00001", "DS-00002"])


if __name__ == "__main__":
    unittest.main()
