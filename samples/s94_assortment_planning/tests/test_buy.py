"""S94's first orders on paper (``buy.py``): the design's examples, each figure worked out by hand there. *Trail Runner* sold 1,584
pairs in *Main street* and 951 in *Flagship* last season."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buy  # noqa: E402
import rng  # noqa: E402

SIZES = ("6", "7", "8", "9", "10", "11", "12", "13")
MAIN, FLAGSHIP = (0, 95, 238, 317, 348, 301, 190, 95), (0, 57, 143, 190, 209, 181, 114, 57)
TODAY = datetime.date(2027, 2, 12)


def curve(sold=MAIN, yours=None, **more):
    return buy.Curve([{"size": s, "sold": v, "came": 22, "dry": 0, "yours": (yours or {}).get(s, ""), **more.get(f"s{s}", {})} for s, v in zip(SIZES, sold)])


def sums(rows):
    return [sum(x) for x in zip(*rows)]


class CurveTest(unittest.TestCase):
    def test_a_sizes_share_is_what_it_sold(self):
        self.assertEqual([round(float(x), 1) for x in curve().share], [0, 6.0, 15.0, 20.0, 22.0, 19.0, 12.0, 6.0])      # 95 / 1,584 = 6.0%

    def test_a_typed_share_is_kept_and_the_others_share_what_is_left(self):
        # size 10 from 22% to 30%: the others share 70 by 1,236 sold: size 7 is 70 x 95 / 1,236 = 5.4
        c = curve(yours={"10": "30%"})
        self.assertEqual([round(float(x), 1) for x in c.share], [0, 5.4, 13.5, 18.0, 30.0, 17.0, 10.8, 5.4])
        self.assertEqual((c.note(4), sum(c.share)), ("Your share.", 100))

    def test_typed_shares_pass_no_hundred_and_the_one_cut_says_so(self):
        c = curve(yours={"9": "70", "10": "45,5"})
        self.assertEqual([float(x) for x in c.share], [0, 0, 0, 70, 30, 0, 0, 0])
        self.assertEqual(c.note(4), "Cut to what was left: the shares you typed come to more than 100.")

    def test_a_share_that_is_no_number_is_named(self):
        self.assertEqual(curve(yours={"9": "a lot", "10": "-3"}).words(), "size 9: a lot is no share: write a number from 0 to 100; size 10: -3 is no share: write a number from 0 to 100.")

    def test_nought_typed_plans_none_of_a_size(self):
        self.assertEqual(float(curve(yours={"13": "0"}).share[7]), 0)

    def test_two_different_facts_of_a_size_that_sold_none_and_one_that_ran_out(self):
        c = curve(s6={"came": 18}, s10={"dry": 9})
        self.assertEqual(c.note(0), "Received in 18 stores, sold none. None planned: type a share to keep it.")
        self.assertEqual(curve(s6={"came": 0}).note(0), "Never received here, so nothing is known. Type a share to plan it.")
        self.assertEqual(c.note(4), "Ran out in 9 of 22 stores, so this share is too low. Raise it yourself: it is not corrected.")

    def test_fewer_than_ten_for_each_size_is_too_few(self):
        few = buy.Curve([{"size": s, "sold": v} for s, v in (("7", 10), ("8", 11), ("9", 10), ("10", 0))])      # 31 of 4 sizes
        self.assertTrue(few.words().startswith("Only 31 sold: too few to trust these sizes."))
        self.assertEqual(buy.Curve([{"size": s, "sold": 10} for s in "789"]).words(), "")
        self.assertTrue(buy.Curve([{"size": "7", "sold": 0}]).words().startswith("Nothing was sold"))

    def test_what_the_record_keeps(self):
        got = curve(yours={"10": "30"}).figures()[4]
        self.assertEqual((got["size"], got["sold"], got["from_sales"], got["yours"], got["share"]), ("10", 348, 22.0, "30", 30.0))


class DealTest(unittest.TestCase):
    def test_example_a_the_same_for_each_store(self):
        got = buy.deal(curve().share, [24] * 22)
        self.assertEqual(got[0], [0, 1, 4, 5, 5, 5, 3, 1])
        self.assertEqual(got[1], [0, 2, 3, 5, 5, 4, 3, 2])
        self.assertEqual(sums(got), [0, 32, 79, 106, 116, 100, 63, 32])      # 528; alike in every store it would be 22, 88, 110, 110, 110, 66, 22
        self.assertEqual({sum(x) for x in got}, {24})
        self.assertGreaterEqual(min(min(x) for x in got), 0)

    def test_example_b_eight_stores_and_a_part_held_back(self):
        got = buy.deal(curve(FLAGSHIP).share[1:], [48, 48, 48, 40, 33, 29, 24, 18, 192])
        self.assertEqual(got, [[3, 7, 10, 10, 9, 6, 3], [3, 7, 9, 11, 9, 6, 3], [3, 8, 10, 10, 9, 5, 3], [2, 6, 8, 9, 8, 5, 2], [2, 5, 6, 8, 6, 4, 2], [2, 4, 6, 6, 6, 3, 2],
                               [1, 4, 5, 5, 5, 3, 1], [1, 2, 4, 4, 3, 3, 1], [12, 29, 38, 42, 36, 23, 12]])
        self.assertEqual((sums(got[:8]), sums(got)), ([17, 43, 58, 63, 55, 35, 17], [29, 72, 96, 105, 91, 58, 29]))

    def test_example_d_a_pack_of_twelve(self):
        self.assertEqual(buy.deal(curve().share[1:], [12]), [[1, 2, 2, 3, 2, 1, 1]])

    def test_every_size_comes_within_one_of_its_share_whatever_the_store_gets(self):
        for each in (1, 5, 7, 13, 24):
            for stores in (1, 3, 22, 60):
                c, got = curve(), sums(buy.deal(curve().share, [each] * stores))
                self.assertLessEqual(max(abs(g - float(s) * each * stores / 100) for g, s in zip(got, c.share)), 0.999, (each, stores))
                self.assertEqual(sum(got), each * stores)

    def test_a_tie_goes_to_the_smaller_size(self):
        self.assertEqual(buy.deal(buy.Curve([{"size": s, "sold": 5} for s in "789"]).share, [1, 1, 1, 1]), [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 0, 0]])


class BoughtTest(unittest.TestCase):
    def test_example_c_cases_and_a_least_order(self):
        self.assertEqual([buy.bought(*x) for x in ((900, 0, 12), (930, 0, 12), (30, 0, 12), (30, 48, 12), (30, 50, 12), (30, 50, 0))], [900, 936, 36, 48, 60, 50])

    def test_a_weight_bought_as_it_is_stocked_is_not_rounded(self):
        self.assertEqual((buy.bought(2.5, 0, 0), buy.bought(2.5, 3, 0)), (2.5, 3))


class BecameTest(unittest.TestCase):
    BUY, MOVE = {"first_kind": buy.TO_BUY}, {"first_kind": buy.TO_MOVE}

    def got(self, first, orders=(), came=0.0, **now):
        x = buy.became(first, {"docstatus": 1, "status": "Pending", "transfer_status": "", "asked": 24, "ordered": 0, "received": 0, **now}, [{"docstatus": 1, "status": "To Receive", "asked": 24, "received": 0, **o} for o in orders], came)
        return x["first_state"], x["arrived"], x["first_open"]

    def test_what_is_bought(self):
        self.assertEqual(self.got(self.BUY, docstatus=0), ("Drafted", 0, 1))
        self.assertEqual(self.got(self.BUY), ("Submitted", 0, 1))
        self.assertEqual(self.got(self.BUY, [{"docstatus": 0}]), ("Submitted", 0, 1))
        self.assertEqual(self.got(self.BUY, [{"asked": 12}], ordered=12), ("Ordered 12 of 24", 0, 1))
        self.assertEqual(self.got(self.BUY, [{}], ordered=24), ("Ordered 24", 0, 1))
        self.assertEqual(self.got(self.BUY, [{"received": 18}], ordered=24, received=18), ("Arrived 18 of 24", 18, 1))
        self.assertEqual(self.got(self.BUY, [{"received": 24}], ordered=24, received=24), ("Arrived 24", 24, 0))
        self.assertEqual(buy.became(self.BUY, None, []), {"first_state": "Deleted", "arrived": 0.0, "first_open": 0})
        self.assertEqual(self.got(self.BUY, docstatus=2), ("Canceled", 0, 0))

    def test_an_order_closed_leaves_the_request_as_it_was_so_the_order_is_read(self):
        self.assertEqual(self.got(self.BUY, [{"status": "Closed", "received": 18}], ordered=24, received=18), ("Closed with 6 not delivered", 18, 0))
        self.assertEqual(self.got(self.BUY, [{"status": "Closed"}], ordered=24), ("Closed with 24 not delivered", 0, 0))
        self.assertEqual(self.got(self.BUY, [{"status": "Closed", "asked": 12}], ordered=12), ("Ordered 12 of 24", 0, 1))      # the other 12 may still be ordered
        self.assertEqual(self.got(self.BUY, status="Stopped"), ("Stopped with 24 not delivered", 0, 0))

    def test_what_is_moved_says_what_was_sent_and_never_what_was_received(self):
        self.assertEqual(self.got(self.MOVE, ordered=24, status="Transferred"), ("Arrived 24", 24, 0))
        self.assertEqual(self.got(self.MOVE, ordered=10), ("Arrived 10 of 24", 10, 1))
        self.assertEqual(self.got(self.MOVE, ordered=24, transfer_status="In Transit"), ("On its way: 24", 0, 1))
        self.assertEqual(self.got(self.MOVE, came=10, ordered=24, transfer_status="In Transit"), ("Arrived 10 of 24. On its way: 14", 10, 1))      # another of its lines is on the road
        self.assertEqual(self.got(self.MOVE, came=24, ordered=24, transfer_status="In Transit"), ("Arrived 24", 24, 0))


class RequestTest(unittest.TestCase):
    def pair(self, item, **more):
        return {**rng.NO_FIRST, "item": item, "ranged_item": item, "first_qty": 24, "first_kind": buy.TO_BUY, "first_by": "2027-03-01", "first_submit": "2027-02-22", **more}

    def test_the_header_names_no_store_and_the_title_the_day(self):
        got = buy.body(buy.TO_BUY, "", "Oak Street", "Ace", [self.pair("TR2-9"), self.pair("OAT", first_qty=36, first_unit="Case", first_factor=12, first_submit="2027-02-20")], "Spring launch", "RNG-1", TODAY)
        self.assertNotIn("set_warehouse", got)
        self.assertEqual((got["title"], got["schedule_date"]), ("Submit by 20 Feb 2027: Oak Street, Spring launch", "2027-03-01"))
        self.assertEqual(got["items"][1], {"item_code": "OAT", "qty": 3, "uom": "Case", "conversion_factor": 12, "warehouse": "Oak Street", "schedule_date": "2027-03-01"})

    def test_a_day_that_has_passed_is_today(self):
        got = buy.body(buy.TO_BUY, "", "Oak Street", "Ace", [self.pair("TR2-9", first_by="2027-02-01", first_submit="2027-01-20")], "Late", "RNG-1", TODAY)
        self.assertEqual((got["title"], got["schedule_date"], got["items"][0]["schedule_date"]), ("Submit by 12 Feb 2027: Oak Street, Late", "2027-02-12", "2027-02-12"))

    def test_five_hundred_lines_a_request_and_one_for_each_warehouse_it_is_moved_from(self):
        ps = [self.pair(f"I{i:04}") for i in range(1201)] + [self.pair("MOVED", first_kind=buy.TO_MOVE, first_from="Central")]
        self.assertEqual({k: [len(x) for x in v] for k, v in buy.requests(ps).items()}, {(buy.TO_BUY, ""): [500, 500, 201], (buy.TO_MOVE, "Central"): [1]})


if __name__ == "__main__":
    unittest.main()
