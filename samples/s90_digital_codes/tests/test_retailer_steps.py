"""The retailer changes the workflow of a *Code refund request*, and no refund goes round a step of theirs, nor stops at one: (a) another
role on the manager's step; (b) a step of their own before *Blocked with the vendor*; (c) one after it. The steps are taken here as
the site takes them: a state's *Update Field* is written on arriving, and a state with none writes nothing. The same changes were
made once on a bench in the workflow's own form.

    python3 -m unittest discover -s samples/s90_digital_codes/tests -p 'test_*.py'
"""

import contextlib
import copy
import io
import unittest

import scenarios
import standin

dc = scenarios.dc
P = "PP DGC "
ASKED, BLOCKED, NOT = P + "Asked", P + "Blocked with the vendor", P + "Not blocked"
MANAGER, FINANCE = P + "Manager", "Accounts Manager"


class Flow:
    def __init__(self, site):
        self.site, flow = site, copy.deepcopy(standin.MANIFEST["workflows"][0])
        self.states, self.steps = {s["state"]: s for s in flow["states"]}, flow["transitions"]

    def step(self, name, action, role) -> bool:
        rec = self.site.kept[dc.REQUEST][name]
        at = rec.get("workflow_state") or ASKED
        for t in self.steps:
            if (t["state"], t["action"], t["allowed"]) == (at, action, role):
                to = self.states[t["next_state"]]
                rec["workflow_state"] = to["state"]
                if to.get("update_field"):
                    rec[to["update_field"]] = to.get("update_value")
                return True
        return False

    def add(self, state, *steps, update=None):
        self.states[state] = {"state": state, **({"update_field": "finished_as", "update_value": update} if update else {})}
        self.steps += [{"state": a, "action": act, "next_state": b, "allowed": who} for a, act, b, who in steps]


class StepsTest(unittest.TestCase):
    def setUp(self):
        held = contextlib.redirect_stdout(io.StringIO())
        held.__enter__()
        self.addCleanup(held.__exit__, None, None, None)
        self.w = scenarios.stand_in(4)
        self.flow = Flow(self.w.site)
        self.line = self.w.line()
        self.ref = self.w.ask(self.line)[1]
        self.assertEqual(self.press(), ("refuse", dc.BLOCK_FIRST))

    def press(self):
        """The cashier's **Cancel code**."""
        return self.w.cancel(self.line, ref=True)

    def take(self, action, role=MANAGER):
        self.assertTrue(self.flow.step(self.ref, action, role), action)
        self.w.quarter()                                    # the pass runs at every state, and moves nothing
        self.assertNotEqual(self.w.codes(line_key=self.line["key"])[0]["status"], dc.AVAILABLE)

    def test_the_workflow_as_it_ships(self):
        self.take(P + "Vendor will not block it")
        self.assertEqual(self.press(), ("refuse", dc.CANNOT_BLOCK))
        self.take(P + "Ask again")
        self.assertEqual(self.press(), ("refuse", dc.BLOCK_FIRST))
        self.take(P + "Vendor blocked it")
        self.take(P + "Put it back")
        self.assertEqual(self.press(), ("refuse", dc.BLOCK_FIRST))
        self.take(P + "Vendor blocked it")
        self.assertEqual(self.press(), ("voided", ""))

    def test_another_role_on_the_managers_step(self):
        self.flow.steps[0]["allowed"] = FINANCE
        self.assertFalse(self.flow.step(self.ref, P + "Vendor blocked it", MANAGER))
        self.take(P + "Vendor blocked it", FINANCE)
        self.assertEqual(self.press(), ("voided", ""))

    def test_a_step_before_the_state_the_app_acts_on(self):
        self.flow.steps[0]["next_state"] = "Finance checked"
        self.flow.add("Finance checked", ("Finance checked", "Approve", BLOCKED, FINANCE), ("Finance checked", "Reject", ASKED, FINANCE))
        self.take(P + "Vendor blocked it")
        self.assertEqual(self.press(), ("refuse", dc.BLOCK_FIRST))
        self.assertFalse(self.flow.step(self.ref, "Approve", MANAGER))
        self.take("Reject", FINANCE)
        self.assertEqual(self.press(), ("refuse", dc.BLOCK_FIRST))
        self.take(P + "Vendor blocked it")
        self.take("Approve", FINANCE)
        self.assertEqual(self.press(), ("voided", ""))

    def test_a_step_after_it_with_the_same_mark_or_with_none(self):
        for update in (dc.BLOCKED, None):
            self.setUp()
            self.flow.add("Filed", (BLOCKED, "File", "Filed", MANAGER), update=update)
            self.take(P + "Vendor blocked it")
            self.take("File")
            self.assertEqual(self.press(), ("voided", ""), update)


if __name__ == "__main__":
    unittest.main()
