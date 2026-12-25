"""S94's share rule on paper (``share.py``): the two designs' examples, each figure worked out by hand there, its edges, and what holds for
any stores at all."""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import share  # noqa: E402

EIGHT = ("Harbour Mall", "Pier 9", "Union Square", "Riverside", "Northgate", "Old Town", "Station Hall", "Airport")
FLAGSHIP = dict(zip(EIGHT, (62, 48, 44, 36, 30, 26, 22, 12)))
TWELVE = ("Harbour Street", "Quay Road", "Dock Lane", "Market Square", "Riverside", "Mill Road", "Canal Side", "Eastgate", "Westfield", "Hilltop", "Old Bridge", "Station Road")


class ShareTest(unittest.TestCase):
    def gets(self, *a, **k):
        return list(share.out(*a, **k).gets.values())

    def test_a_first_order_with_a_least_and_a_most(self):
        # 288 to eight stores, 18 to 48: the multiple is 1.1053: 68.5, 53.1 and 48.6 are held to 48, 13.3 is raised to 18; 39.79, 33.16, 28.74 and 24.32 between
        got = share.out(288, FLAGSHIP, 18, 48)
        self.assertEqual((list(got.gets.values()), got.left, got.short, got.even), ([48, 48, 48, 40, 33, 29, 24, 18], 0, 0, False))

    def test_by_weight_alone(self):
        # 288 x 62 / 280 = 63.77, 49.37, 45.26, 37.03, 30.86, 26.74, 22.63, 12.34: whole 284, the four left to .86, .77, .74 and .63
        self.assertEqual(self.gets(288, FLAGSHIP), [64, 49, 45, 37, 31, 27, 23, 12])

    def test_a_part_held_back_goes_out_by_what_each_store_has(self):
        # size 10: 42 to send, 28 there: 70 to share, 1 to 12 a store; the multiple is 0.2658
        has = dict(zip(EIGHT, (2, 0, 5, 4, 6, 3, 4, 4)))
        self.assertEqual(self.gets(42, FLAGSHIP, 1, 12, has), [10, 12, 7, 5, 2, 4, 2, 0])

    def test_a_pallet_in_cases(self):
        # 96 cases of 12 and 34 there, a part case counted as one: Quay Road holds 62 boxes, 6 cases; 4 to 16 cases a store; the multiple is 0.03978
        weights = dict(zip(TWELVE, (420, 380, 350, 330, 300, 280, 260, 240, 220, 190, 170, 140)))
        has = dict(zip(TWELVE, (24, 62, 12, 48, 0, 60, 12, 36, 24, 0, 84, 36)))
        got = share.out(96 * 12, weights, 48, 192, has, unit=12)
        self.assertEqual([v / 12 for v in got.gets.values()], [14, 9, 13, 9, 12, 6, 9, 6, 7, 8, 0, 3])

    def test_a_least_that_cannot_be_met_sends_nothing_and_says_how_short_it_is(self):
        # 22 stores x 18 = 396, 108 more than 288
        self.assertEqual(share.out(288, {f"S{i:02}": i for i in range(22)}, 18), share.Shared({}, 0, 108, False))

    def test_every_store_at_its_most_leaves_the_rest(self):
        got = share.out(480, FLAGSHIP, 0, 36)
        self.assertEqual((set(got.gets.values()), got.left), ({36}, 192))      # 8 x 36 = 288

    def test_a_store_that_sold_none_gets_the_least_alone(self):
        self.assertEqual(self.gets(100, {"A": 6, "B": 4, "C": 0}, 10), [54, 36, 10])      # 90 by 6 and 4
        self.assertEqual(share.out(100, {"A": 6, "B": 4, "C": 0}, 0, 30), share.Shared({"A": 30, "B": 30, "C": 0}, 40, 0, False))

    def test_no_store_sold_any_all_count_the_same(self):
        self.assertEqual(share.out(10, {"A": 0, "B": 0, "C": 0}), share.Shared({"A": 4, "B": 3, "C": 3}, 0, 0, True))      # a tie: by the store's name

    def test_a_tie_goes_to_the_larger_store_then_to_its_name(self):
        self.assertEqual(self.gets(6, {"B": 3, "A": 1}), [5, 1])           # 4.5 and 1.5
        self.assertEqual(self.gets(5, {"B": 1, "A": 1}), [2, 3])

    def test_whole_cases_of_a_least_and_a_most(self):
        # a least of 18 is 2 cases, a most of 40 is 3; 100 is 8 cases: 3, 3 and 2
        got = share.out(100, {"A": 50, "B": 30, "C": 1}, 18, 40, unit=12)
        self.assertEqual((list(got.gets.values()), got.left), ([36, 36, 24], 0))

    def test_a_stores_own_maximum_is_its_ceiling_and_one_over_it_keeps_what_it_has(self):
        self.assertEqual(self.gets(20, {"A": 5, "B": 5, "C": 5}, has={"C": 9}, tops={"A": 4, "C": 6}), [4, 16, 0])

    def test_nothing_to_send(self):
        self.assertEqual(share.out(0, {"A": 1, "B": 2}), share.Shared({"A": 0, "B": 0}, 0, 0, False))

    def test_whatever_the_stores_it_adds_up_and_the_stores_between_get_one_multiple(self):
        r = random.Random(105)
        for _ in range(400):
            n = r.randint(1, 40)
            w = {f"S{i:02}": r.choice((0, r.randint(1, 900) / 10)) for i in range(n)}
            has = {s: r.randint(0, 15) for s in w if r.random() < .5}
            send, least, most = r.randint(0, 900), r.choice((0, r.randint(1, 9))), r.choice((0, r.randint(9, 60)))
            got = share.out(send, w, least, most, has)
            if got.short:
                self.assertEqual(got.short, sum(max(least, has.get(s, 0)) for s in w) - send - sum(has.values()))
                continue
            self.assertEqual(sum(got.gets.values()) + got.left, send)
            ends = {s: v + has.get(s, 0) for s, v in got.gets.items()}
            for s, v in ends.items():
                self.assertGreaterEqual(got.gets[s], 0)
                self.assertGreaterEqual(v, least)
                self.assertLessEqual(v, max(most or 10**9, has.get(s, 0)))
            free = [s for s, v in ends.items() if w[s] and max(least, has.get(s, 0)) < v < (most or 10**9)]
            if len(free) > 1:                                # the same multiple, to one whole unit
                low, high = max((ends[s] - 1) / w[s] for s in free), min((ends[s] + 1) / w[s] for s in free)
                self.assertLess(low, high)
            if got.left:
                self.assertTrue(all(ends[s] >= most for s in w if w[s]))


if __name__ == "__main__":
    unittest.main()
