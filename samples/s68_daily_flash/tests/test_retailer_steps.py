"""The change test (S68 0.3): the retailer changes the flash's workflow as an administrator does in its form, and every
figure and version stays the unchanged workflow's.

``Flow`` takes a step as the site does: only from the state the flash is in, only by the step's role, writing the new
state's own field (``update_field``). It is S65's (``samples/s65_cash_office/tests/test_retailer_steps.py``): a defect
there is a defect here. (a) another role on the approval; (b) *Area manager checked* before Approved; (c) a state after it.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import copy
import json
import os
import unittest

import test_service as T  # sets the paths
import app
import fls

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKED, AFTER = "Area manager checked", "Board informed"
FINANCE, CLERK, AREA = "Accounts Manager", "Accounts User", "Area Manager"


class Flow:
    def __init__(self, shop):
        with open(os.path.join(ROOT, "manifest.json")) as f:
            (w,) = json.load(f)["workflows"]
        self.shop, self.states, self.steps = shop, copy.deepcopy(w["states"]), copy.deepcopy(w["transitions"])

    def before(self):
        """The retailer's state before Approved: each step that went there starts from it."""
        came = [t for t in self.steps if t["next_state"] == fls.APPROVED]
        self.states.append({"state": CHECKED})
        for t in came:
            self.steps.append({"state": t["state"], "action": "Check", "next_state": CHECKED, "allowed": AREA})
            t["state"] = CHECKED
        self.steps.append({"state": CHECKED, "action": "Send back", "next_state": fls.DRAFT, "allowed": AREA})

    def after(self):
        self.states.append({"state": AFTER})
        self.steps.append({"state": fls.APPROVED, "action": "Inform", "next_state": AFTER, "allowed": FINANCE})
        self.steps.append({"state": AFTER, "action": "Send back", "next_state": fls.DRAFT, "allowed": FINANCE})

    def offered(self, role):
        state = self.shop.reports["FLS-1"]["workflow_state"]
        return {t["action"].removeprefix(fls.PREFIX + " "): t for t in self.steps if t["state"] == state and t["allowed"] == role}

    def take(self, action, role):
        t = self.offered(role)[action]                     # KeyError: the site offers no such step
        d = self.shop.reports["FLS-1"]
        d["workflow_state"] = t["next_state"]
        (s,) = [s for s in self.states if s["state"] == t["next_state"]]
        if s.get("update_field"):
            d[s["update_field"]] = s.get("update_value")


class RetailerSteps(unittest.TestCase):
    def setUp(self):
        self.s = T.FakeTenant()
        self.svc = app.Service(T.CONF, tenant=self.s, now=lambda: T.NOW, clock=T.Clock())
        self.flow, self.f = Flow(self.s), self.s.reports["FLS-1"]

    def press(self):
        raw = T.body_for()
        code, body, _ = self.svc.handle("POST", "/fls/work", T.signed(raw), raw)
        self.assertEqual(code, 200)
        return json.loads(body)["message"]["body"]

    def late_sale(self):
        """A till that closed late: 100.00 more on the day."""
        self.s.invoices[T.DAY][0]["net"] += 100.0

    def stands(self, state, version, sales, mark=None):
        self.assertEqual((self.f["workflow_state"], self.f["flash_version"], self.f["sales"], self.f.get(fls.MARK) or None),
                         (state, version, sales, mark))

    def test_a_the_unchanged_workflow(self):
        self.press()
        self.flow.take("Approve", FINANCE)
        self.late_sale()
        self.assertIn("is approved", self.press())
        self.stands(fls.APPROVED, 1, 4200.0, "Approved")
        self.flow.take("Reopen", FINANCE)
        self.press()
        self.stands(fls.REOPENED, 2, 4300.0)
        self.press()
        self.stands(fls.REOPENED, 2, 4300.0)

    def test_a2_another_role_on_the_approval_changes_nothing_else(self):
        for t in self.flow.steps:
            t["allowed"] = AREA
        self.press()
        self.assertEqual(self.flow.offered(FINANCE), {})
        self.flow.take("Approve", AREA)
        self.late_sale()
        self.press()
        self.stands(fls.APPROVED, 1, 4200.0, "Approved")

    def test_b_a_flash_waiting_at_the_retailers_step_is_left_alone_and_goes_back_to_be_worked_out(self):
        self.flow.before()
        self.press()
        self.assertEqual((self.flow.offered(FINANCE), self.flow.offered(CLERK)), ({}, {}))       # nobody goes round it
        self.flow.take("Check", AREA)
        self.late_sale()
        writes = len(self.s.writes)
        self.assertEqual(self.press(), app.AT_A_STEP.format("FLS-1", CHECKED))
        self.assertEqual(list(self.svc.pass_all().values())[0], {"made": 0, "worked": 0, "unchanged": 0, "failed": 0, **T.BEFORE_04})
        self.assertEqual((len(self.s.writes), self.s.inserts), (writes, []))        # nothing written, no second flash
        self.flow.take("Send back", AREA)
        self.press()
        self.stands(fls.DRAFT, 1, 4300.0)
        self.flow.take("Check", AREA)
        self.flow.take("Approve", FINANCE)
        self.stands(fls.APPROVED, 1, 4300.0, "Approved")

    def test_c_a_flash_moved_on_after_approved_stays_approved_and_sent_back_it_is_the_next_version(self):
        self.flow.after()
        self.press()
        self.flow.take("Approve", FINANCE)
        self.flow.take("Inform", FINANCE)
        self.late_sale()
        self.assertEqual(self.press(), app.AT_A_STEP.format("FLS-1", AFTER))
        self.svc.pass_all()
        self.stands(AFTER, 1, 4200.0, "Approved")
        self.flow.take("Send back", FINANCE)
        self.svc.pass_all()                                 # Draft again: the hour's pass works it out
        self.stands(fls.DRAFT, 2, 4300.0)                   # never the approved version written over
        self.svc.pass_all()
        self.stands(fls.DRAFT, 2, 4300.0)

    def test_d_reopened_and_sent_through_the_retailers_step_it_is_still_the_next_version(self):
        self.flow.before()
        self.press()
        self.flow.take("Check", AREA)
        self.flow.take("Approve", FINANCE)
        self.flow.take("Reopen", FINANCE)
        self.flow.take("Check", AREA)
        self.assertIn(f"is at {CHECKED}", self.press())
        self.flow.take("Send back", AREA)
        self.press()
        self.stands(fls.DRAFT, 2, 4200.0)

    def test_e_a_site_before_0_3_has_no_mark_reopens_as_before_and_its_added_step_is_left_alone(self):
        self.press()
        self.f.update(workflow_state=AFTER)
        self.late_sale()
        self.assertEqual(self.press(), app.AT_A_STEP.format("FLS-1", AFTER))
        self.stands(AFTER, 1, 4200.0)
        self.f.update(workflow_state=fls.REOPENED, reopened=1)
        self.press()
        self.stands(fls.REOPENED, 2, 4300.0)
        self.assertNotIn(fls.MARK, self.s.writes[-1][1])    # the site has no such field

    def test_f_without_the_mark_a_flash_sent_straight_to_draft_keeps_its_version(self):
        """Why the README tells a site whose workflow writes no mark to go back by Reopened: nothing says it was approved."""
        self.press()
        self.f.update(workflow_state=fls.DRAFT)             # approved, moved on and sent back, by steps that mark nothing
        self.late_sale()
        self.press()
        self.stands(fls.DRAFT, 1, 4300.0)


if __name__ == "__main__":
    unittest.main()
