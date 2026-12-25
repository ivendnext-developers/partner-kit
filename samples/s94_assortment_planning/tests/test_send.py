"""The sums of goods sent to stores (``send.py``): both of the design's examples cell for cell, and the edges, each worked out by hand."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rng  # noqa: E402
import send  # noqa: E402

#          store: (a week of its sales, has or has coming, what it gets)
SIZE10 = {"Harbour Mall": (62, 2, 10), "Pier 9": (48, 0, 12), "Union Square": (44, 5, 7), "Riverside": (36, 4, 5), "Northgate": (30, 6, 2), "Old Town": (26, 3, 4), "Station Hall": (22, 4, 2), "Airport": (12, 4, 0)}
CASES = {"Harbour Street": (420, 24, 14), "Quay Road": (380, 62, 9), "Dock Lane": (350, 12, 13), "Market Square": (330, 48, 9), "Riverside": (300, 0, 12), "Mill Road": (280, 60, 6), "Canal Side": (260, 12, 9), "Eastgate": (240, 36, 6),
         "Westfield": (220, 24, 7), "Hilltop": (190, 0, 8), "Old Bridge": (170, 84, 0), "Station Road": (140, 36, 3)}


def item(stores, **more):
    """An item ready to be split; ``stores`` {store: (a week, has, …)}."""
    x = {"item": "TR2-10", "item_name": "Trail Runner 2 10", "available": 42, "received": 0, "from_receipt": 0, "send_percent": 100, "send_now": 0, "send_typed": 0, "least": 0, "most": 0, "in_cases": 0, "case_size": 0, "case_unit": "",
         "stores": [{"store": s, "ticked": 1, "a_week": v[0], "has": v[1], "coming": 0, "most": 0, "gets": 0, "typed": 0, "ends_with": 0, "note": ""} for s, v in stores.items()], **more}
    send.set_send(x)
    return send.split(x)


def gets(x):
    return {s["store"]: s["gets"] for s in x["stores"]}


def one(x, store):
    return next(s for s in x["stores"] if s["store"] == store)


class SendTest(unittest.TestCase):
    def setUp(self):
        rng.use_prefix("PP RNG")

    def test_what_a_warehouse_can_send(self):
        self.assertEqual(send.available({"actual_qty": 480}, 288, 0), 192)      # example A
        self.assertEqual(send.available({"actual_qty": 105, "reserved_qty": 4, "reserved_stock": 3}, 63, 10), 28)      # stock held for an order is part of what is kept for orders, not on top of it
        self.assertEqual((send.available({"actual_qty": 5}, 9, 0), send.available({}, 0, 0)), (0, 0))

    def test_the_part_held_back_by_size(self):
        x = item(SIZE10, least=1, most=12)
        self.assertEqual(gets(x), {s: v[2] for s, v in SIZE10.items()})
        self.assertEqual((x["goes_out"], x["stays"], x["wrong"], one(x, "Harbour Mall")["ends_with"], one(x, "Airport")["ends_with"]), (42, "", "", 12, 4))

    def test_a_pallet_in_whole_cases(self):
        x = item(CASES, available=96 * 12, least=48, most=192, in_cases=1, case_size=12, case_unit="Case")
        self.assertEqual({s: q / 12 for s, q in gets(x).items()}, {s: v[2] for s, v in CASES.items()})
        self.assertEqual(sum(1 for q in gets(x).values() if q), 11)

    def test_a_percentage_is_whole_units_and_never_more_than_a_receipt_brought(self):
        x = item(SIZE10, send_percent=60)                    # 25.2
        self.assertEqual((x["send_now"], x["goes_out"], x["stays"]), (25, 25, "17 held back."))
        x = item(SIZE10, available=500, received=96, from_receipt=1)
        self.assertEqual((x["send_now"], x["goes_out"]), (96, 96))
        x = item(SIZE10, available=500, received=96, from_receipt=1, send_typed=1, send_now=120)
        self.assertEqual(x["send_now"], 120)                 # typed: what is there may go
        self.assertEqual(item(SIZE10, send_typed=1, send_now=50)["send_now"], 42)      # and never more

    def test_part_of_a_case_stays(self):
        x = item(CASES, available=100, in_cases=1, case_size=12, case_unit="Case")
        self.assertEqual((x["goes_out"], x["stays"]), (96, "4 not sent: less than a case."))

    def test_the_least_cannot_be_met(self):
        # 8 stores at 12: 96, of which they have 28; Northgate's 6 to 12 is 6 …: 96 - 28 = 68, 26 more than the 42
        x = item(SIZE10, least=12)
        self.assertEqual(x["wrong"], "The least of 12 needs 26 more than the 42 being sent. Lower the least or send more.")
        self.assertEqual(x["goes_out"], 0)

    def test_every_store_at_its_most(self):
        x = item(SIZE10, most=6)                             # 4 + 6 + 1 + 2 + 0 + 3 + 2 + 2 = 20
        self.assertEqual((x["goes_out"], x["stays"]), (20, "22 not sent: every store is at its most. They stay at the warehouse."))

    def test_a_stores_own_maximum_is_its_ceiling(self):
        x = item(SIZE10)
        one(x, "Pier 9")["most"] = 8
        send.split(x)
        # Airport keeps its 4 and Pier 9 is held to 8: 58 by the other 220 is 0.26364 each: 14.35, 6.6, 5.49, 1.91, 3.85 and 1.8
        self.assertEqual(list(gets(x).values()), [14, 8, 7, 5, 2, 4, 2, 0])

    def test_no_store_has_sold_any(self):
        x = item({s: (0, 0) for s in "ABC"}, available=10)
        self.assertEqual((list(gets(x).values()), x["stays"]), ([4, 3, 3], "No store has sold any yet: shared evenly."))

    def test_a_store_that_sold_none_gets_the_least_alone(self):
        x = item({"A": (5, 0), "B": (0, 0)}, available=10, least=2)
        self.assertEqual(gets(x), {"A": 8, "B": 2})

    def test_an_unticked_store_gets_none(self):
        x = item(SIZE10)
        one(x, "Pier 9")["ticked"] = 0
        send.split(x)
        self.assertEqual((gets(x)["Pier 9"], x["goes_out"]), (0, 42))
        for s in x["stores"]:
            s["ticked"] = 0
        self.assertEqual((send.split(x)["goes_out"], x["stays"]), (0, "No store is ticked."))

    def test_a_typed_figure_stays_and_the_others_share_what_it_leaves(self):
        x = item(SIZE10, least=1, most=12)
        self.assertEqual(send.typed(x, "Airport", 2), "")
        self.assertEqual((gets(x)["Airport"], x["goes_out"]), (2, 44))
        self.assertEqual(x["wrong"], "The stores get 44, 2 more than the 42 there. Lower a store's figure.")
        send.split(x)                                        # worked out again: 40 for the seven others
        self.assertEqual((gets(x)["Airport"], x["goes_out"], x["wrong"]), (2, 42, ""))
        send.typed(x, "Airport", None)
        self.assertEqual(gets(x)["Airport"], 0)

    def test_more_than_set_and_less_than_there_is_only_said(self):
        x = item(SIZE10, send_percent=60)
        send.typed(x, "Airport", 2)
        self.assertEqual((x["stays"], x["wrong"]), ("27 of 25: 2 more than set. 17 held back.", ""))

    def test_no_store_is_typed_past_the_maximum_it_keeps(self):
        x = item(SIZE10)
        one(x, "Union Square")["most"] = 9
        self.assertEqual(send.typed(x, "Union Square", 7), "Union Square keeps a maximum of 9 and has 5 with what is coming, so it gets 4.")
        self.assertEqual(gets(x)["Union Square"], 4)

    def test_the_stores_that_sell_it_are_typed_and_the_one_that_does_not_gets_no_more_for_it(self):
        x = item({"A": (5, 0), "B": (5, 0), "C": (0, 0)}, available=30)
        send.typed(x, "A", 5)
        send.typed(x, "B", 5)
        send.split(x)
        self.assertEqual((gets(x), x["stays"]), ({"A": 5, "B": 5, "C": 0}, "20 of the 30 not given to a store."))
        x["least"] = 3
        self.assertEqual(gets(send.split(x)), {"A": 5, "B": 5, "C": 3})

    def test_fewer_are_there_when_it_is_sent(self):
        x = item(SIZE10, least=1, most=12)
        said = send.again(x, 38, {s: (v[1], 0) for s, v in SIZE10.items()})
        self.assertEqual(said, "Trail Runner 2 10: 38 can be sent now, not 42. Shared again: Northgate, Old Town, Station Hall, Union Square get 1 fewer each.")
        self.assertEqual(list(gets(x).values()), [10, 12, 6, 5, 1, 3, 1, 0])
        self.assertEqual(send.again(item(SIZE10), 42, {}), "")

    def test_what_a_person_typed_stays_while_it_fits(self):
        x = item(SIZE10, least=1, most=12)
        send.typed(x, "Harbour Mall", 20)
        send.split(x)
        send.again(x, 38, {})
        self.assertEqual((gets(x)["Harbour Mall"], x["goes_out"]), (20, 38))
        send.again(x, 12, {})
        self.assertEqual(x["goes_out"], 12)
        self.assertLess(gets(x)["Harbour Mall"], 12)

    def test_a_nought_typed_stays_when_the_other_typed_figures_do_not_fit(self):
        x = item({"A": (5, 0), "B": (5, 0), "C": (5, 0)}, available=30)
        send.typed(x, "A", 0)
        send.typed(x, "B", 20)
        said = send.again(x, 12, {})
        self.assertEqual(gets(x), {"A": 0, "B": 6, "C": 6})
        self.assertIn("the figures typed by hand too, since they no longer fit", said)

    def test_who_gets_more_is_said_too(self):
        # B sold its 6 since: 8 by two stores that sell alike, 4 at A: A has 4 of a pool of 12, so 2 and 6
        x = item({"A": (1, 4), "B": (1, 6)}, available=12)      # a pool of 22: 7 and 5
        self.assertEqual(gets(x), {"A": 7, "B": 5})
        said = send.again(x, 8, {"A": (4, 0), "B": (0, 0)})
        self.assertEqual((gets(x), said), ({"A": 2, "B": 6}, "Trail Runner 2 10: 8 can be sent now, not 12. Shared again: A gets 5 fewer; B gets 1 more."))

    def test_a_store_that_asked_for_some_since_gets_what_it_has_room_for(self):
        x = item({"A": (1, 0), "B": (1, 0)}, available=16)
        one(x, "A")["most"] = 8
        send.split(x)
        self.assertEqual(gets(x), {"A": 8, "B": 8})
        said = send.again(x, 16, {"A": (0, 6), "B": (0, 0)})
        self.assertEqual((gets(x), said), ({"A": 2, "B": 8}, "Trail Runner 2 10: A keeps a maximum of 8 and has 6 by now, so it gets 2."))

    def test_the_least_says_what_to_add_when_more_is_typed_than_is_set(self):
        x = item({"A": (1, 0), "B": (1, 0)}, available=42, least=1)
        send.typed(x, "A", 30)
        x["send_percent"] = 50                               # 21: 9 fewer than typed, and 1 for B
        send.set_send(x)
        self.assertIn("needs 10 more than the 21 being sent", send.split(x)["wrong"])
        x.update(send_now=31, send_typed=1)
        self.assertEqual(send.split(x)["wrong"], "")

    def test_so_few_are_left_that_the_least_cannot_be_met(self):
        x = item({s: (1, 0) for s in "ABC"}, available=30, least=4)
        said = send.again(x, 6, {})
        self.assertEqual((list(gets(x).values()), said), ([2, 2, 2], "Trail Runner 2 10: 6 can be sent now, not 30. Shared again, with no least of 4: A, B, C get 8 fewer each."))

    def test_sent_under_actions_with_a_least_that_could_not_be_met_none_goes(self):
        x = item(SIZE10, least=12)
        self.assertEqual(send.again(x, 42, {}), "Trail Runner 2 10: none sent. The least of 12 needs 26 more than the 42 being sent. Lower the least or send more.")
        self.assertEqual(x["goes_out"], 0)


class TransferTest(unittest.TestCase):
    def setUp(self):
        rng.use_prefix("PP RNG")

    def test_a_transfer_a_store_in_parts_of_500(self):
        many = [item({"A": (1, 0), "B": (1, 9)}, item=f"I{i:04}", place=i, available=1) for i in range(501)]
        lots = send.lots(many)
        self.assertEqual(({s: [len(p) for p in ps] for s, ps in lots.items()}, lots["A"][0][0][0]["item"]), ({"A": [500, 1]}, "I0000"))

    def test_what_one_draft_says(self):
        a = item({"A": (1, 0)}, available=24, in_cases=1, case_size=12, case_unit="Case")
        b = send.body({"name": "RNG-A-1", "warehouse": "Depot", "allocation_title": "Pallet"}, "Ace", "A", [(a, 24.0), (item({"A": (1, 0)}, item="LOOSE"), 5.0)])
        self.assertEqual((b["purpose"], b["stock_entry_type"], b["from_warehouse"], b["to_warehouse"], b[rng.SENT_FROM], b[rng.FOR_STORE], b["remarks"]), ("Material Transfer", "Material Transfer", "Depot", "A", "RNG-A-1", "A", "For A: Pallet"))
        self.assertEqual(b["items"], [{"item_code": "TR2-10", "qty": 2, "s_warehouse": "Depot", "t_warehouse": "A", "uom": "Case", "conversion_factor": 12}, {"item_code": "LOOSE", "qty": 5, "s_warehouse": "Depot", "t_warehouse": "A"}])
        self.assertNotIn("docstatus", b)

    def test_what_became_of_it(self):
        e = {"docstatus": 1, "transit": 0, "came": 0, "day": "2027-03-03", "units": 5}
        self.assertEqual([send.became(x)["state"] for x in (None, {**e, "docstatus": 0}, e, {**e, "transit": 1}, {**e, "transit": 1, "came": 40}, {**e, "transit": 1, "came": 100}, {**e, "docstatus": 2})],
                         ["Deleted", "Drafted", "Submitted on 3 Mar 2027", "On its way", "On its way, 40% received", "Received", "Canceled"])
        self.assertEqual([send.became(x)["still"] for x in (None, {**e, "docstatus": 0}, e, {**e, "transit": 1}, {**e, "transit": 1, "came": 100})], [0, 1, 0, 1, 0])

    def test_a_draft_three_days_old_needs_a_look(self):
        rows, day = [{"state": "Drafted", "transfer": "S1", "store": "A", "still": 1}, {"state": "Submitted on 3 Mar 2027", "transfer": "S2", "store": "B", "still": 0}], datetime.date(2027, 3, 1)
        self.assertEqual(send.to_look_at(rows, day, day + datetime.timedelta(days=2)), "")
        self.assertEqual(send.to_look_at(rows, day, day + datetime.timedelta(days=3)), "Still a draft, 3 days on: S1 for A. Ask the warehouse to submit or delete it.")
        self.assertEqual(send.how_far(rows), "2 transfers: 1 draft, 1 submitted or received.")
        self.assertEqual(send.how_far(rows[1:]), "1 transfer: 1 submitted or received. Carried out.")


if __name__ == "__main__":
    unittest.main()
