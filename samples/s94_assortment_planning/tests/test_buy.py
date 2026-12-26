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


class Shoes:
    """Sizes of a style, named style-size: what ``curve_rows`` asks of the items."""
    row = {f"{t}-{z}": {"variant_of": t} for t in ("RUN", "SLOW") for z in ("9", "10", "11")}
    size_of, place, color_of = staticmethod(lambda z: z.split("-")[1]), staticmethod(lambda z: int(z.split("-")[1])), staticmethod(lambda z: "Black")


class TimeTest(unittest.TestCase):
    """A size that was out of stock for a part of the time, over 45 days: each sum worked out by hand."""

    STORES = ("A", "B", "C")

    def rows(self, sold: dict, days: dict | None = None, came=None, yours=None, style="RUN"):
        """sold {size: what each store sold of it}; days {(store, size): the days it had it, where not all}; days None: the report does not say."""
        report = {}
        for z, got in sold.items():
            for s, q in zip(self.STORES, got):
                if q:
                    report.setdefault(s, {})[f"{style}-{z}"] = {"sold": q, "ran_out": bool(days and (s, z) in days), **({"days_in_stock": days.get((s, z), 45)} if days is not None else {})}
        came = {f"{style}-{z}": set(self.STORES) for z in sold} if came is None else came
        return report, came, lambda: buy.Curve(buy.curve_rows(Shoes, [f"{style}-{z}" for z in sold], report, came, self.STORES, 45, yours))

    def curve(self, *a, **k):
        return self.rows(*a, **k)[2]()

    def said(self, c, i):
        return c.rows[i]["there"], round(float(c.counted[i]), 1), c.note(i)

    def test_a_size_out_from_week_two_in_one_store_of_three(self):
        # size 10: A had it 14 of 45 days, B and C all of them. A sold 32 of the style, B and C 34 each: (32 x 14 / 45 + 68) / 100 = 78.0%. 40 / 0.78 = 51.3
        c = self.curve({"9": (10, 10, 10), "10": (12, 14, 14), "11": (10, 10, 10)}, {("A", "10"): 14})
        self.assertEqual(self.said(c, 1), (78.0, 51.3, "In stock 78% of the time, so 40 sold counts as 51.3."))
        self.assertEqual([round(float(x), 1) for x in c.share], [27.0, 46.1, 27.0])      # 51.3 of 111.3; it was 40 of 100
        self.assertEqual((sum(c.share), c.note(0), c.low("10"), c.sold, c.figures()[1]["sold"], c.figures()[1]["from_sales"]), (100, "", False, 100, 40, 46.1))

    def test_one_store_is_the_sum_a_planner_does_herself(self):
        self.STORES = ("A",)
        self.assertEqual(self.said(self.curve({"9": (30,), "10": (18,)}, {("A", "10"): 18}), 1), (40, 45.0, "In stock 40% of the time, so 18 sold counts as 45."))      # 18 of 45 days

    def test_no_size_counts_for_more_than_three_times_what_it_sold(self):
        # gone after 9 of the 45 days: a fifth of the time, which would be five times over. A launch sells most in its first weeks
        self.STORES = ("A",)
        c = self.curve({"9": (40,), "10": (20,)}, {("A", "10"): 9})
        self.assertEqual(self.said(c, 1), (20, 60.0, "In stock 20% of the time, so 20 sold counts as 60: 3 times what it sold, the most it can."))
        self.assertEqual((c.low("10"), [float(x) for x in c.share]), (False, [40, 60]))

    def test_a_flagship_counts_for_more_than_a_kiosk(self):
        # A sold 100 of the style and had both sizes all the time; B sold 10, and size 10 on 9 of the 45 days: (100 + 10 / 5) / 110 = 92.7%. 55 / 0.927 = 59.3. Counted alike they would be 60%, and 91.7
        self.STORES = ("A", "B")
        self.assertEqual(self.said(self.curve({"9": (50, 5), "10": (50, 5)}, {("B", "10"): 9}), 1), (92.7, 59.3, "In stock 92.7% of the time, so 55 sold counts as 59.3."))

    def test_in_stock_every_day_nothing_moves_to_the_last_digit(self):
        sold = {"9": (13, 7, 11), "10": (26, 5, 17), "11": (3, 8, 10)}
        c = self.curve(sold, {})
        self.assertEqual((c.share, [c.note(i) for i in range(3)]), (self.curve(sold, None).share, ["", "", ""]))

    def test_a_style_that_came_half_way_was_short_of_nothing(self):
        sold = {"9": (13, 7, 11), "10": (26, 5, 17), "11": (3, 1, 0)}
        c = self.curve(sold, {(s, z): 23 for s in "ABC" for z in sold})
        self.assertEqual((c.share, [c.note(i) for i in range(3)], c.low("11")), (self.curve(sold, None).share, ["", "", ""], False))

    def test_a_size_that_came_half_way_through_the_dates(self):
        # size 9 was there all 45 days, size 10 the last 23 of them, in every store: 51.1%. It never ran out. 23 / 0.511 = 45
        c = self.curve({"9": (15, 15, 15), "10": (8, 8, 7)}, {(s, "10"): 23 for s in "ABC"})
        self.assertEqual((self.said(c, 1), [round(float(x), 1) for x in c.share]), ((51.1, 45.0, "In stock 51.1% of the time, so 23 sold counts as 45."), [50, 50]))

    def test_a_size_in_stock_on_no_day_is_not_said_to_have_sold_none(self):
        report, came, made = self.rows({"9": (10, 10, 10), "10": (0, 0, 0)}, {})
        for s in ("A", "B", "C"):
            report[s]["RUN-10"] = {"sold": 0, "days_in_stock": 0, "ran_out": True, "level_now": 2}
        self.assertEqual((made().note(1), made().share[1]), ("In stock on none of these days, so nothing is known. Type a share to plan it.", 0))
        report["C"]["RUN-10"]["days_in_stock"] = 9            # there for nine days in one store, and nobody bought it
        self.assertEqual(made().note(1), "Received in 3 stores, sold none. None planned: type a share to keep it.")
        came["RUN-10"] = set()
        self.assertEqual(made().note(1), "Never received here, so nothing is known. Type a share to plan it.")

    def test_a_store_that_had_it_on_no_day_though_others_sold_it(self):
        # A orders size 10 and had none on any day; it sold 20 of the style, B and C 34 each: 68 / 88 = 77.3%. 28 / 0.773 = 36.2
        report, _came, made = self.rows({"9": (10, 10, 10), "10": (0, 14, 14), "11": (10, 10, 10)}, {})
        self.assertEqual(self.said(made(), 1), (100, 28, ""))      # no line for it at A: nothing says it was not there
        report["A"]["RUN-10"] = {"sold": 0, "days_in_stock": 0, "ran_out": True, "level_now": 2}
        self.assertEqual(self.said(made(), 1)[:2], (77.3, 36.2))

    def test_one_sale_on_the_only_day_never_makes_the_largest_size(self):
        self.STORES = ("A",)
        for q, days in ((1, 1), (2, 1), (4, 1), (4, 5)):
            c = self.curve({"9": (30,), "10": (40,), "11": (q,)}, {("A", "11"): days})
            self.assertEqual((float(c.counted[2]), c.low("11"), max(c.share) == c.share[1]), (q, True, True), (q, days))
            self.assertEqual(c.note(2), f"In stock {rng.n(round(100 * days / 45, 1))}% of the time, so this share is too low. Too few of it sold to correct it: raise it yourself.")
            self.assertLessEqual(len(c.note(2)), 140)
        c = self.curve({"9": (30,), "10": (40,), "11": (5,)}, {("A", "11"): 1})      # five sold on one day: three times over, and still the smallest
        self.assertEqual((float(c.counted[2]), min(c.share) == c.share[2]), (15, True))

    def test_too_few_sold_in_all_corrects_nothing(self):
        c = self.curve({"9": (9, 0, 0), "10": (10, 0, 0)}, {("A", "10"): 14})      # 19 of 2 sizes
        self.assertEqual(([float(x) for x in c.counted], c.low("10"), c.note(1)), ([9, 10], True, "In stock 31.1% of the time, so this share is too low. Too few sold of all sizes together to correct it: raise it yourself."))
        self.assertTrue(c.words().startswith("Only 19 sold: too few to trust these sizes."))

    def test_what_is_too_few_to_trust_is_corrected_nowhere(self):
        c = self.curve({"9": (12, 0, 0), "10": (12, 0, 0), "11": (0, 0, 0)}, {("A", "10"): 20})      # 24 of 3 sizes, one of which sold none
        self.assertEqual((c.few(), c.corrected(1), c.low("10")), (True, False, True))

    def test_a_share_typed_for_a_size_it_never_had_takes_no_correction_away(self):
        # 20 sold of two sizes is just enough; a third row, hers, sold none
        c = self.curve({"9": (10, 0, 0), "10": (10, 0, 0)}, {("A", "10"): 15}, yours={"14": "10"})
        self.assertEqual((self.said(c, 1)[:2], [r["size"] for r in c.rows]), ((33.3, 30.0), ["9", "10", "14"]))

    def test_a_return_comes_off_what_was_sold(self):
        # B took two back that another store sold: 12 - 2 + 20 = 30 sold. A had it 15 of 45 days and sold 22 of the style, B 10, C 30: (22 / 3 + 40) / 62 = 76.3%. 30 / 0.763 = 39.3
        c = self.curve({"9": (10, 10, 10), "10": (12, -2, 20)}, {("A", "10"): 15})
        self.assertEqual((c.rows[1]["sold"], *self.said(c, 1)[:2]), (30, 76.3, 39.3))

    def test_a_typed_share_beside_a_corrected_one(self):
        # size 9 typed 40: the others share 60 by 45 and 15
        c = self.curve({"9": (10, 10, 10), "10": (10, 10, 10), "11": (5, 5, 5)}, {(s, "10"): 30 for s in "ABC"}, yours={"9": "40"})
        self.assertEqual(([round(float(x), 1) for x in c.share], c.note(0), c.note(1), sum(c.share)), ([40, 45, 15], "Your share.", "In stock 66.7% of the time, so 30 sold counts as 45.", 100))
        c = self.curve({"9": (10, 10, 10), "10": (10, 10, 10)}, {("A", "10"): 1}, yours={"10": "70"})      # hers, on the size that was out
        self.assertEqual(([float(x) for x in c.share], c.note(1), c.corrected(1), c.low("10")), ([30, 70], "Your share.", False, False))

    def test_a_report_that_does_not_say_the_days_works_as_before(self):
        report, _came, made = self.rows({"9": (10, 10, 10), "10": (12, 14, 14)}, None)
        report["A"]["RUN-10"]["ran_out"] = True
        c = made()
        self.assertEqual(([float(x) for x in c.counted], c.note(1), c.low("10"), c.figures()[1]["days_of"]), ([30, 40], "Ran out in 1 of 3 stores, so this share is too low. Raise it yourself: it is not corrected.", True, 0))
        report["B"]["RUN-10"]["days_in_stock"] = 20           # one store read since the site moved on, the others before: none is corrected
        self.assertEqual([float(x) for x in made().counted], [30, 40])

    def test_a_store_that_never_sold_the_style_says_nothing_of_its_sizes(self):
        c = self.curve({"9": (15, 15, 0), "10": (15, 15, 0)}, {("A", "10"): 15})
        self.assertEqual(self.said(c, 1)[:2], (66.7, 45.0))      # (1 / 3 + 1) / 2, and not over three stores

    def test_in_a_category_a_slow_style_does_not_speak_for_a_fast_one(self):
        # RUN sold 300 at A and had both sizes all the time. SLOW sold 10 at B, its size 10 on 3 of the 45 days: (300 + 10 / 15) / 310 = 97%. 205 / 0.97 = 211.3
        a, _c, _m = self.rows({"9": (100, 0, 0), "10": (200, 0, 0)}, {})
        b, _c, _m = self.rows({"9": (0, 5, 0), "10": (0, 5, 0)}, {("B", "10"): 3}, style="SLOW")
        c = buy.Curve(buy.curve_rows(Shoes, ["RUN-9", "RUN-10", "SLOW-9", "SLOW-10"], {**a, **b}, {}, self.STORES, 45))
        self.assertEqual((c.rows[1]["sold"], *self.said(c, 1)[:2]), (205, 97.0, 211.3))

    def test_a_day_or_two_out_is_not_worth_a_word(self):
        c = self.curve({"9": (30, 30, 30), "10": (30, 30, 30)}, {("A", "10"): 44})      # 99.3%
        self.assertEqual((c.rows[1]["there"], c.note(1), c.share), (100, "", [50, 50]))

    def test_what_the_record_keeps_gives_the_same_curve_again(self):
        c = self.curve({"9": (13, 7, 11), "10": (12, 14, 14), "11": (10, 1, 9)}, {("A", "10"): 14, ("B", "11"): 3})
        again = buy.Curve(buy.of_record(c.figures()))
        self.assertEqual((again.share, again.figures()), (c.share, c.figures()))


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
