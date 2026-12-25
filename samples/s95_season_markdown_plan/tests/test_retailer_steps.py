"""S95 when the retailer changes the workflow: another role on a step, a step of their own before the approver's yes, one after it. The plan is on the tills no
sooner and no later, nothing is set up twice, no button goes round their step, and every figure is the unchanged workflow's."""

import copy
import json
import unittest

from standin import Door
from test_sums import app, mdp
from test_tills import TillsCase

FINANCE, FILED = "Finance checked", "Filed"


def changed(flow: dict, before=True, after=True) -> dict:
    """The workflow as an administrator changes it in its own form: a check by finance before *Approved*, a step to *Filed* after it."""
    f, steps = copy.deepcopy(flow), []
    for t in f["transitions"]:
        act = t["action"].removeprefix("PP MDP ")
        if before and act == "Approve":
            steps += [{**t, "action": "Check", "next_state": FINANCE, "allowed": "Accounts Manager"}, {"state": FINANCE, "action": "Send back", "next_state": mdp.DRAFT, "allowed": "Accounts Manager"}]
            t["state"] = FINANCE
        steps.append(t)
    if after:
        steps += [{"state": mdp.APPROVED, "action": "File", "next_state": FILED, "allowed": "Accounts Manager"}, *({**t, "state": FILED} for t in f["transitions"] if t["state"] == mdp.APPROVED and "Integration" not in t["allowed"])]
    f["transitions"] = steps
    f["states"] += [{"state": s, "allow_edit": "Accounts Manager"} for s in ([FINANCE] if before else []) + ([FILED] if after else [])]
    return f


class RetailerStepsTest(TillsCase):
    def setUp(self):
        super().setUp()
        self.shipped = self.d.flow
        self.goods()

    def goods(self, flow=None):
        self.d = Door(mdp, app, self.today, flow or self.shipped)
        self.svc.tenant = self.d
        for s in ("Duluth", "Fargo"):
            self.d.store(s)
        self.d.item("CAP", "Knit cap", price=20.0)
        for s in ("Duluth", "Fargo"):
            self.d.stock("CAP", s, 10, 5)
        self.name = self.d.plan("Caps", ["Duluth", "Fargo"], [("2027-01-04", 30), ("2027-01-18", 50)], ["CAP"], last="2027-01-31")
        self.at(2026, 12, 28, 9, 31)

    def outcome(self):
        """What the tills, the stores and the plan hold, less the state."""
        p = {k: v for k, v in self.p().items() if k not in ("workflow_state", "modified", "offers_seen", "name", "tills_words", "approved_by", "as_approved")}
        return self.d.offers(), sorted((n["store"], n["headline"], json.dumps(n["lines"], sort_keys=True)) for n in self.notices()), json.dumps(p, sort_keys=True, default=str)

    def season(self, *more):
        """From the yes to the end: ``more`` is what is taken right after the yes."""
        for a in more:
            self.d.step(self.name, a)
        self.run_pass(2026, 12, 28, 9, 32)
        first = self.outcome()
        self.run_pass(2026, 12, 29, 2, 5)
        self.run_pass(2027, 1, 4, 2, 5)
        self.d.rung("CAP", "Duluth", 4, on="2027-01-05", promo=(f"{self.name}-S1-1", 24.0), net_amount=56.0)
        self.run_pass(2027, 1, 18, 2, 5)
        self.run_pass(2027, 2, 1, 2, 5)
        return first, self.outcome()

    def test_a_step_before_the_yes_holds_the_tills_and_one_after_it_loses_nothing(self):
        self.send()
        self.d.step(self.name, "Approve")
        plain = self.season()
        self.assertEqual((self.p()["workflow_state"], self.p()["over"]), (mdp.ENDED, 1))
        self.goods(changed(self.shipped))
        self.send()
        self.d.step(self.name, "Check")
        self.run_pass(2026, 12, 28, 9, 31)
        self.assertEqual((self.d.offers(), self.p()["workflow_state"], self.p()["checked"]), ({}, FINANCE, 1))
        self.svc.work(self.d, self.name, {})
        self.assertIn("Lines are added while the plan is a Draft", self.svc.add(self.d, self.name, {"item_group": "Coats"})[0])
        with self.assertRaises(app.TenantError):
            self.d.step(self.name, "File")
        self.d.step(self.name, "Approve")
        got = self.season("File")                            # moved on before the app has looked
        self.assertEqual(got, plain)
        self.assertEqual((self.p()["workflow_state"], self.p()["over"], self.p()["stage"]), (FILED, 1, mdp.ENDED_AS))          # their workflow does not let the app end it from there: it is over all the same
        self.assertEqual(self.run_pass(2027, 2, 2, 2, 5), {})

    def test_sent_back_from_their_step_it_can_be_sent_again(self):
        self.goods(changed(self.shipped))
        self.send()
        self.d.step(self.name, "Check")
        self.d.step(self.name, "Send back")
        self.assertIn("Sent for approval", self.send())
        self.assertEqual(self.p()["workflow_state"], mdp.WAITING)

    def test_changed_and_stopped_from_their_step_after_the_yes(self):
        self.goods(changed(self.shipped))
        self.send()
        for a in ("Check", "Approve", "File"):
            self.d.step(self.name, a)
        self.run_pass()
        was = self.d.offers()
        self.assertEqual(len(was), 2)
        self.assertEqual(self.send(), "This plan is approved. To change it, take Change the plan under Actions first.")
        self.d.step(self.name, "Change the plan")
        self.assertEqual((self.run_pass(2026, 12, 28, 9, 45), self.d.offers()), ({}, was))
        self.send()
        for a in ("Check", "Approve", "File", "Stop the plan"):
            self.d.step(self.name, a)
        self.run_pass()
        self.assertEqual((self.d.offers(), self.p()["stage"]), ({}, mdp.STOPPED_AS))

    def test_their_step_between_the_draft_and_the_approver(self):
        flow = copy.deepcopy(self.shipped)
        send = next(t for t in flow["transitions"] if t["action"].endswith("Send for approval"))
        flow["transitions"] += [{"state": mdp.DRAFT, "action": "Look", "next_state": "Looked over", "allowed": "Buyer"}]
        send["state"] = "Looked over"
        flow["states"].append({"state": "Looked over", "allow_edit": "Buyer"})
        self.goods(flow)
        self.assertIn("your own workflow has a step before Waiting for approval", self.send())
        self.assertEqual((self.p()["workflow_state"], self.p()["own_step"]), (mdp.DRAFT, ""))
        self.d.step(self.name, "Look")
        self.assertIn("Sent for approval", self.send())
        self.assertEqual(self.p()["workflow_state"], mdp.WAITING)

    def test_another_role_on_the_yes(self):
        flow = copy.deepcopy(self.shipped)
        next(t for t in flow["transitions"] if t["action"].endswith("Approve"))["allowed"] = "Head of Buying"
        self.goods(flow)
        self.approve()
        self.assertEqual(len(self.d.offers()), 2)


if __name__ == "__main__":
    unittest.main()
