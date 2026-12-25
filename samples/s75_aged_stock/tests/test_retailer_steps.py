"""S75 0.2.0: the retailer adds steps of its own to both workflows (*Area manager checked* before the app's last state, *Filed*
after it). A record in a state the app does not know is still open: left where it is, never made twice; one moved on after the
last state stays finished; nobody, the app included, goes round the new step; and one record a step stops never stops the pass.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_service import ags, app  # noqa: E402
from test_suggestions import Chain  # noqa: E402

CHECKED, FILED = "Area manager checked", "Filed"


class ReviewStepsTest(Chain):
    def setUp(self):
        super().setUp()
        self.reviewed()
        self.line("Store A")["treatment"] = ags.TRANSFER

    def step(self, state, store="Store A"):
        self.shop.person(ags.REVIEW, self.of(store)["name"], state)

    def test_a_review_waiting_at_the_added_step_over_two_nights_is_left_there_and_none_is_made_beside_it(self):
        self.step(CHECKED)
        self.svc.pass_site(self.shop)                                                   # its blanks are written in: the manager reads them too
        was = dict(self.of("Store A"))
        self.assertEqual((was["lines"][0]["to_store"], was["lines"][0]["qty"]), ("Best", 30))
        for _night in range(2):
            self.assertEqual(self.reviewed()["busy"], 1)
            self.svc.pass_site(self.shop)
            self.assertEqual(self.of("Store A"), was)
        self.assertEqual((self.actions(), self.says("Store B")[:3]), ({}, ("Best", 50, 15)))     # nothing is done; its room is held

    def test_the_actions_wait_for_the_app_s_own_approved(self):
        self.step(CHECKED)
        self.svc.pass_site(self.shop)
        self.step(ags.R_APPROVED)
        self.assertEqual(self.svc.pass_site(self.shop)["actions"], 1)

    def test_a_review_moved_on_at_once_after_approved_still_gets_its_actions_and_then_stays_finished(self):
        self.step(ags.R_APPROVED)
        self.step(FILED)
        self.assertEqual(self.svc.pass_site(self.shop)["actions"], 1)
        self.assertEqual(self.svc.pass_site(self.shop)["actions"], 0)
        self.shop.ageing["Store A"].append({"item_code": "SAW", "item_group": "Tools", "qty": 4, "range2": 3, "earliest": 400})
        out = self.reviewed()
        self.assertEqual((out["busy"], out["made"]), (0, 1))                            # a new review, for the new item alone
        new = [r for r in self.shop.all(ags.REVIEW).values() if r["store"] == "Store A" and r["workflow_state"] == ags.R_DRAFT]
        self.assertEqual([ln["item"] for r in new for ln in r["lines"]], ["SAW"])

    def test_a_step_cancelled_after_the_review_was_brought_back_is_decided_anew(self):
        self.step(ags.R_APPROVED)
        self.svc.pass_site(self.shop)
        self.step(ags.R_SENT_BACK)
        self.shop.person(ags.ACTION, self.actions()["Store A"]["name"], ags.A_CANCELLED)
        self.svc.pass_site(self.shop)
        self.line("Store A").update(treatment=ags.WRITE_OFF, qty=10)
        self.step(ags.R_APPROVED)
        self.svc.pass_site(self.shop)
        open_ = [(a["treatment"], a["qty"]) for a in self.shop.all(ags.ACTION).values() if a["workflow_state"] == ags.A_OPEN]
        self.assertEqual((open_, len(self.shop.all("Stock Entry"))), ([(ags.WRITE_OFF, 10)], 2))

    def test_a_review_brought_back_after_it_was_filed_is_open_again_and_makes_nothing_twice(self):
        self.step(ags.R_APPROVED)
        self.svc.pass_site(self.shop)
        self.step(FILED)
        self.step(ags.R_SENT_BACK)
        self.svc.pass_site(self.shop)
        self.assertEqual((self.of("Store A")["actions_made"], self.reviewed()["busy"]), (0, 1))
        self.step(ags.R_APPROVED)
        self.svc.pass_site(self.shop)
        self.assertEqual((len(self.shop.all(ags.ACTION)), len(self.shop.all("Stock Entry")), self.of("Store A")["actions_made"]), (1, 1, 1))


class ActionStepsTest(Chain):
    def setUp(self):
        super().setUp()
        self.reviewed()
        for s, t in (("Store A", ags.TRANSFER), ("Store B", ags.MARK_DOWN)):
            self.line(s)["treatment"] = t
        self.approve("Store A", "Store B")
        self.svc.pass_site(self.shop)

    def check_before_done(self):
        """*Done* now starts from the added step, for the app too."""
        done = self.shop.steps.pop((ags.ACTION, ags.A_OPEN, ags.A_DONE))
        self.shop.steps[(ags.ACTION, CHECKED, ags.A_DONE)] = done

    def submit(self):
        self.shop.all("Stock Entry")[self.actions()["Store A"]["draft"]]["docstatus"] = 1

    def state(self, store="Store A"):
        return self.actions()[store]["workflow_state"]

    def test_the_app_never_goes_round_the_added_step_and_the_pass_goes_on(self):
        self.check_before_done()
        self.submit()
        todo = next(t for t in self.shop.all("ToDo").values() if t["reference_name"] == self.actions()["Store B"]["name"])
        todo["status"] = "Closed"
        self.shop.stores["Store C"]["pp_ags_reviewer"] = "new@c"
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["done"], self.state(), self.state("Store B")), (0, ags.A_OPEN, ags.A_OPEN))
        self.assertIn("sent_back", out)                                                 # the rest of the pass ran
        self.assertNotIn("finished_as", self.actions()["Store A"])                      # a refused step ends nothing
        seen = self.actions()["Store A"]["modified"]
        self.svc.pass_site(self.shop)
        self.assertEqual(self.actions()["Store A"]["modified"], seen)                    # asked again, nothing written again
        self.shop.person(ags.ACTION, self.actions()["Store A"]["name"], CHECKED)
        self.assertEqual((self.svc.pass_site(self.shop)["done"], self.state()), (1, ags.A_DONE))

    def test_a_step_left_at_a_state_the_workflow_lost_never_stops_the_pass(self):
        """On release 26.12.0 an update writes the app's workflow again: the added state is gone, and the site refuses every save there."""
        self.shop.person(ags.ACTION, self.actions()["Store A"]["name"], CHECKED)
        self.shop.gone.add(CHECKED)
        self.submit()
        self.shop.stores["Store A"]["pp_ags_reviewer"] = "new@a"
        self.shop.stores["Store B"]["pp_ags_reviewer"] = "new@b"
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["done"], out["moved"], self.actions()["Store B"]["action_owner"], self.state()), (0, 1, "new@b", CHECKED))
        self.shop.gone.clear()                                                          # the administrator put the state back
        self.shop.steps[(ags.ACTION, CHECKED, ags.A_DONE)] = self.shop.steps[(ags.ACTION, ags.A_OPEN, ags.A_DONE)]
        self.assertEqual((self.svc.pass_site(self.shop)["done"], self.state()), (1, ags.A_DONE))

    def test_a_step_waiting_at_the_added_state_keeps_its_item_off_the_review_and_its_todo_open(self):
        self.shop.person(ags.ACTION, self.actions()["Store B"]["name"], CHECKED)
        self.svc.pass_site(self.shop)
        self.reviewed()
        self.assertEqual(len([r for r in self.shop.all(ags.REVIEW).values() if r["store"] == "Store B"]), 1)
        todo = next(t for t in self.shop.all("ToDo").values() if t["reference_name"] == self.actions()["Store B"]["name"])
        self.assertEqual(todo["status"], "Open")

    def test_a_done_step_moved_on_stays_done(self):
        self.actions()["Store A"].update(approved_by=None, action_owner="mgr@a")         # as a step of the store's own: it follows the reviewer
        self.submit()
        self.svc.pass_site(self.shop)
        self.shop.person(ags.ACTION, self.actions()["Store A"]["name"], FILED)
        self.shop.stores["Store A"]["pp_ags_reviewer"] = "new@a"                         # open steps follow the store's reviewer
        self.assertEqual(self.svc.pass_site(self.shop)["moved"], 0)
        self.assertEqual((self.state(), self.actions()["Store A"]["action_owner"]), (FILED, "mgr@a"))
        self.shop.ageing["Store A"] = []                                                 # the drills left with the draft
        self.reviewed()
        self.assertEqual(len([r for r in self.shop.all(ags.REVIEW).values() if r["store"] == "Store A"]), 1)     # none left to decide


if __name__ == "__main__":
    unittest.main()
