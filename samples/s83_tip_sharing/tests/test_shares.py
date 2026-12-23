"""S83's arithmetic: who gets what of a week's tips, to the cent. The five worked examples were worked out by hand before the
code was written (Ana and Ben are servers, Cleo the bar, Dev and Eli the kitchen; Maya is a manager who is not in the pool).

    python3 -m unittest discover -s samples/s83_tip_sharing/tests -p 'test_*.py'
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import tip  # noqa: E402

HOURS = {"ana": 30, "ben": 20, "cleo": 25, "dev": 40, "eli": 35, "maya": 12}
POOL = {"ana": "Yes", "ben": "Yes", "cleo": "Yes", "dev": "Yes", "eli": "Yes", "maya": "No"}
ROLE = {"ana": "Server", "ben": "Server", "cleo": "Bar", "dev": "Kitchen", "eli": "Kitchen"}
PARTS = [("Bar", 5), ("Kitchen", 10)]
NO_COOK = {**HOURS, "dev": 0, "eli": 0}


def share(how, taken, hours=HOURS, pool=POOL, role=ROLE, parts=PARTS, lines=(), **kw):
    return tip.share(how, hours=hours, pool=pool, role=role, taken=taken, parts=parts, lines=lines, **kw)


class WorkedExamples(unittest.TestCase):
    def check(self, got, want, left=0.0):
        self.assertEqual({p: v for p, v in got["totals"].items() if v}, {p: v for p, v in want.items() if v})
        self.assertEqual(got["not_shared"], left)
        self.assertAlmostEqual(sum(got["totals"].values()) + got["not_shared"], got["to_share"], 6)

    def test_1_by_hours_1200(self):
        self.check(share(tip.HOURS, {"ana": 1200.0}), {"ana": 240, "ben": 160, "cleo": 200, "dev": 320, "eli": 280})

    def test_2_by_hours_1000_two_cents_left_over_go_to_the_largest_part(self):
        self.check(share(tip.HOURS, {"ana": 600.0, "ben": 400.0}), {"ana": 200.0, "ben": 133.33, "cleo": 166.66, "dev": 266.68, "eli": 233.33})

    def test_3_tip_out_with_a_manager_covering_the_till(self):
        got = share(tip.ROLES, {"ana": 700.0, "ben": 400.0, "maya": 100.0})
        self.check(got, {"ana": 646.0, "ben": 374.0, "cleo": 60.0, "dev": 64.0, "eli": 56.0})
        self.assertEqual(got["outside"], 100.0)

    def test_4_the_same_and_no_cook_clocked_in(self):
        self.check(share(tip.ROLES, {"ana": 700.0, "ben": 400.0, "maya": 100.0}, hours=NO_COOK), {"ana": 646.0, "ben": 374.0, "cleo": 60.0}, 120.0)

    def test_5_a_bartender_who_takes_tips_has_both(self):
        self.check(share(tip.ROLES, {"ana": 701.13, "ben": 399.90, "cleo": 55.55, "maya": 100.01}),
                   {"ana": 646.99, "ben": 373.92, "cleo": 110.03, "dev": 67.02, "eli": 58.63})


if __name__ == "__main__":
    unittest.main()
