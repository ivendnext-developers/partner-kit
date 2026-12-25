"""The retailer's own steps in S94's workflow: *Finance checked* before *Approved*, *Filed* after it, another role on a person's step. With a change
waiting there every pass and the button leave it where it is; every level equals the unchanged workflow's."""

import copy
import json
import os
import unittest

from test_service import Case, HERE, TODAY, Door, ahead, app, rng

FINANCE, FILED = "Finance checked", "Filed"


def changed(flow):
    flow = copy.deepcopy(flow)
    flow["states"] += [{"state": FINANCE}, {"state": FILED, "update_field": "decided", "update_value": rng.YES}]
    for t in flow["transitions"]:
        if t["next_state"] == rng.APPROVED:
            t["state"] = FINANCE
    flow["transitions"] += [{"state": rng.WAITING, "action": "Check", "next_state": FINANCE, "allowed": "Finance"}, {"state": FINANCE, "action": "Send back", "next_state": rng.DRAFT, "allowed": "Finance"},
                            {"state": rng.APPROVED, "action": "File", "next_state": FILED, "allowed": "Finance"}]
    return flow


class RetailerStepsTest(Case):
    def setUp(self):
        super().setUp()
        with open(os.path.join(os.path.dirname(HERE), "manifest.json"), encoding="utf-8") as f:
            self.shipped = json.load(f)["workflows"][0]
        self.stock()

    def stock(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        self.d.level("OLD", "Oak Street", 3, 9)

    def ask(self):
        return self.d.change("Swap", ("Add", "NEW", "Main street", {"similar_item": "OLD"}), ("Take out", "OLD", "Main street"))

    def outcome(self, c):
        return ({(i, s): self.d.row(i, s) for i in ("OLD", "NEW") for s in ("Oak Street", "Mill Road", "Pier 9")}, self.results(c), self.c(c)["carried_out"], sorted(self.d.mail))

    def test_a_step_before_approved_holds_everything_and_one_after_it_loses_nothing(self):
        c = self.ask()
        self.approve(c)
        plain = self.outcome(c)
        self.d = Door(rng, app, changed(self.shipped))
        self.svc.tenant = self.d
        for s in ("Oak Street", "Mill Road", "Pier 9"):
            self.d.store(s)
        self.d.cluster("Main street", "Oak Street", "Mill Road", "Pier 9")
        self.stock()
        c = self.ask()
        self.send(c)
        self.d.step(c, "Check")
        before = json.dumps(self.d.t, sort_keys=True, default=str)
        self.run_pass()
        self.run_pass(3)
        self.day = 0
        self.assertIn(f"It stands at {FINANCE}", self.send(c)[0])
        self.assertEqual(json.dumps(self.d.t, sort_keys=True, default=str), before)      # nothing moved while it waits there
        with self.assertRaises(app.TenantError):
            self.d.step(c, "File")
        self.d.step(c, "Approve")
        self.d.step(c, "File")                               # moved on before the app has looked
        self.run_pass(0)
        self.assertEqual(self.c(c)["workflow_state"], FILED)
        self.assertEqual(self.outcome(c), plain)

    def test_sent_back_from_the_retailers_step_its_notices_go_and_it_can_be_sent_again(self):
        self.d.flow = changed(self.shipped)
        c = self.ask()
        self.send(c)
        self.d.step(c, "Check")
        self.d.step(c, "Send back")
        self.run_pass()
        self.assertEqual(self.d.all(rng.NOTICE), [])
        self.send(c)
        self.assertEqual(self.c(c)["workflow_state"], rng.WAITING)

    def test_a_filed_changes_later_days_still_come(self):
        self.d.flow = changed(self.shipped)
        c = self.d.change("Later", ("Take out", "OLD", "Main street", {"stop_on": ahead(5)}))
        self.send(c)
        for a in ("Check", "Approve", "File"):
            self.d.step(c, a)
        self.run_pass()
        self.assertEqual(self.d.row("OLD", "Oak Street"), (3, 9, 0, None))
        self.run_pass(5)
        self.assertEqual((self.d.row("OLD", "Oak Street"), self.c(c)["carried_out"]), ((0, 0, 0, ahead(5)), 1))

    def test_the_sites_workflow_without_the_apps_own_step_is_said_in_words(self):
        self.d.flow = copy.deepcopy(self.shipped)
        self.d.flow["transitions"] = [t for t in self.d.flow["transitions"] if t["action"] != rng.SEND]
        c = self.ask()
        said, level = self.send(c)
        self.assertEqual((level, self.c(c)["workflow_state"]), ("warning", rng.DRAFT))
        self.assertIn("no longer lets the app send it", said)
        self.assertIn("no longer lets the app send it", self.c(c)["needs_look"])

    def test_and_a_change_the_pass_works_out_says_it_too(self):
        self.d.flow = copy.deepcopy(self.shipped)
        self.d.flow["transitions"] = [t for t in self.d.flow["transitions"] if t["action"] != rng.SEND]
        c = self.ask()
        self.d.t[rng.CHANGE][c]["asked"] = 1                 # a change for more stores than a press works out
        self.run_pass()
        self.assertEqual((self.c(c)["workflow_state"], self.c(c)["asked"]), (rng.DRAFT, 0))
        self.assertIn("no longer lets the app send it", self.c(c)["needs_look"])


if __name__ == "__main__":
    unittest.main()
