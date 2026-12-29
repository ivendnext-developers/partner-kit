"""The change test (a workflow the retailer can change): another role on Confirm; a check of their own before *Confirmed*; a
state of their own after it. Nobody gets round the step they added, no price is written before *Confirmed*, the rate stays in
force after it, and every price equals the unchanged workflow's. (The stand-in does not enforce the steps: the bench does.)"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from standin import condition  # noqa: E402 — it puts the sample on the path
import gold  # noqa: E402
from test_service import LAST, Quiet, shop  # noqa: E402

CHECKED, PUBLISHED = "Area manager checked", "Sent to stores"


def move(w, state, mark=None, offset=0):
    """A step of the retailer's own, saved under their manager's name."""
    rec = w.rec(offset)
    rec.update(workflow_state=state, modified=w.site.tick(), **({} if mark is None else {"confirmed_as": mark}))


class StepsTest(Quiet):
    def unchanged(self):
        w = shop()
        w.morning()
        return {c: w.site.live(c) for c in ("COIN", "RING", "BAR")}

    def test_a_check_before_confirmed(self):
        w = shop(LAST)
        w.site.rate([("24K", 72.5), ("22K", 66.4)])
        w.go()
        self.assertTrue(condition(w.rec()))                                          # their row's condition, copied from Confirm's
        move(w, CHECKED)
        w.go(3)
        self.assertEqual((w.site.rings("COIN"), w.rec()["says"] or "", w.rec()["workflow_state"]), (700, "", CHECKED))
        self.assertTrue(condition(w.rec()))                                          # another person saved it, and Confirm is still offered
        move(w, gold.CONFIRMED, "Confirmed")
        w.go()
        self.assertEqual({c: w.site.live(c) for c in ("COIN", "RING", "BAR")}, self.unchanged())

    def test_a_figure_changed_while_it_waits_there(self):
        w = shop()
        w.morning()
        w.site.tick(86400)
        w.site.rate([("24K", 72.5), ("22K", 66.4)])
        w.go()
        move(w, CHECKED)
        w.rec()["rates"][0]["rate"] = 725
        w.go()
        self.assertFalse(condition(w.rec()))
        self.assertEqual((w.rec()["says"], w.rec()["rates"][0]["checked_rate"], w.rec()["workflow_state"]),
                         (f"This rate stands in {CHECKED}, and its figures are not the ones that were checked. Send it back to Draft and save it there.", 72.5, CHECKED))
        move(w, gold.DRAFT, "")
        w.go()
        self.assertFalse(w.site.offered())
        self.assertIn("24K is about ten times the last confirmed rate", w.rec()["says"])

    def test_the_next_day_while_one_waits(self):
        w = shop()
        w.morning()
        w.site.rate([("24K", 73), ("22K", 66.4)], offset=1)
        w.go()
        move(w, CHECKED, offset=1)
        w.site.tick(86400)
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.rec()["workflow_state"]), (0, CHECKED))
        self.refused(w.pay(("COIN", 1)), "There is no gold rate for 24K today.")
        move(w, gold.CONFIRMED, "Confirmed")
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.pay(("COIN", 1))), (745.0, gold.ALLOW))

    def test_a_state_after_confirmed_leaves_the_rate_in_force(self):
        w = shop(LAST)
        w.morning()
        w.morning((("24K", 73), ("22K", 67)), offset=1)
        for offset in (0, 1):
            move(w, PUBLISHED, offset=offset)
        w.site.item("STUD", 2, "24K")
        w.go(2)
        self.assertEqual((w.site.rings("COIN"), w.site.rings("STUD"), w.site.rings("COIN", on=w.site.day(1))), (740.0, 145.0, 745.0))
        self.assertEqual((w.pay(("COIN", 1)), w.rec()["says"] or "", w.rec()["progress"].split(".")[0]), (gold.ALLOW, "", "4 of 4 items written"))
        w.rec()["rates"][0]["rate"] = 99                                             # and a figure changed there prices nothing
        w.go()
        self.assertEqual(w.site.rings("COIN"), 740.0)
        w.rec()["rates"][0]["rate"] = 72.5
        move(w, gold.DRAFT, "")                                                      # the step back clears the mark: the correction as ever
        w.site.rate([("24K", 74), ("22K", 66.4)])
        w.go()
        self.assertTrue(w.site.offered())
        w.site.press("Confirm")
        w.go()
        self.assertEqual(w.site.rings("COIN"), 755.0)

    def test_a_record_put_back_to_draft_by_an_import_is_not_in_force(self):
        w = shop()
        w.morning()
        w.morning(offset=1)
        move(w, gold.DRAFT, offset=1)                                                # no step was taken, so the mark stays
        w.go()
        self.assertEqual((w.rec(1)["confirmed_as"], w.site.rings("COIN", on=w.site.day(1))), ("Confirmed", 0))

    def test_a_later_rate_sent_back_from_their_own_state_is_taken_back(self):
        w = shop()
        w.morning()
        w.morning(offset=1)
        move(w, PUBLISHED, offset=1)
        w.go()
        self.assertEqual(w.site.rings("COIN", on=w.site.day(1)), 740.0)
        move(w, gold.DRAFT, "", offset=1)
        w.go()
        self.assertEqual(w.site.rings("COIN", on=w.site.day(1)), 0)


if __name__ == "__main__":
    unittest.main()
