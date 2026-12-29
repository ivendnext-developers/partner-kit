"""The retailer changes the workflow of a *Bill payment query*, and no refund goes round a step of theirs, nor stops at one: (a)
another role on the manager's step; (b) a step of their own before *Not with the biller*; (c) one after it. The steps are taken
here as the site takes them: a state's *Update Field* is written on arriving, and a state with none writes nothing. The same
changes were made once on a bench in the workflow's own form. The class ``Flow`` is S90's.

    python3 -m unittest discover -s samples/s96_bill_payments/tests -p 'test_*.py'
"""

import contextlib
import copy
import io
import unittest

import scenarios
import standin

bills = scenarios.bills
P = "PP BIL "
ASKED, BACK, KEPT = P + "Asked", P + "Not with the biller", P + "Kept by the biller"
NOT_THEIRS, KEEPS_IT = P + "Biller does not have it", P + "Biller keeps it"
MANAGER, FINANCE = P + "Manager", "Accounts Manager"


class Flow:
    def __init__(self, site):
        self.site, flow = site, copy.deepcopy(standin.MANIFEST["workflows"][0])
        self.states, self.steps = {s["state"]: s for s in flow["states"]}, flow["transitions"]

    def step(self, name, action, role) -> bool:
        rec = self.site.kept[bills.QUERY][name]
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
        self.w = scenarios.stand_in()
        self.flow = Flow(self.w.site)
        self.line = self.w.line()
        self.w.ask(self.line)
        self.w.partner.mode = "keeps"
        self.assertEqual(self.press(), ("refuse", bills.KEPT_ASK))
        self.name = self.w.query(self.line, bills.REFUND)["name"]

    def press(self):
        """The cashier's **Cancel code**."""
        return self.w.cancel(self.line)

    def take(self, action, role=MANAGER):
        self.assertTrue(self.flow.step(self.name, action, role), action)
        self.w.quarter()                                    # the pass runs at every state, and gives nothing back
        self.assertEqual(self.w.rec(self.line)["state"], bills.PAID)

    def test_the_workflow_as_it_ships(self):
        self.take(KEEPS_IT)
        self.assertEqual(self.press(), ("refuse", bills.KEPT_FOR_GOOD))
        self.take(P + "Ask again")
        self.assertEqual(self.press(), ("refuse", bills.KEPT_ASK))
        self.take(NOT_THEIRS)
        self.take(P + "Put it back")
        self.assertEqual(self.press(), ("refuse", bills.KEPT_ASK))
        self.take(NOT_THEIRS)
        self.assertEqual(self.press(), ("voided", ""))

    def test_another_role_on_the_managers_step(self):
        self.flow.steps[0]["allowed"] = FINANCE
        self.assertFalse(self.flow.step(self.name, NOT_THEIRS, MANAGER))
        self.take(NOT_THEIRS, FINANCE)
        self.assertEqual(self.press(), ("voided", ""))

    def test_a_step_before_the_state_the_app_acts_on(self):
        self.flow.steps[0]["next_state"] = "Finance checked"
        self.flow.add("Finance checked", ("Finance checked", "Approve", BACK, FINANCE), ("Finance checked", "Reject", ASKED, FINANCE))
        self.take(NOT_THEIRS)
        self.assertEqual(self.press(), ("refuse", bills.KEPT_ASK))
        self.assertFalse(self.flow.step(self.name, "Approve", MANAGER))
        self.take("Reject", FINANCE)
        self.assertEqual(self.press(), ("refuse", bills.KEPT_ASK))
        self.take(NOT_THEIRS)
        self.take("Approve", FINANCE)
        self.assertEqual(self.press(), ("voided", ""))

    def test_a_step_after_it_with_the_same_mark_or_with_none(self):
        for update in (bills.MONEY_BACK, None):
            self.setUp()
            self.flow.add("Filed", (BACK, "File", "Filed", MANAGER), update=update)
            self.take(NOT_THEIRS)
            self.take("File")
            self.assertEqual(self.press(), ("voided", ""), update)

    def test_a_sale_cancelled_in_desk_closes_at_the_retailers_last_step(self):
        """The same three changes, with nobody at the till: the pass closes the payment once the mark is there, and not before."""
        def at(action, role=MANAGER):
            self.assertTrue(self.flow.step(self.name, action, role), action)
            self.w.quarter()
            return self.w.rec(self.line)["state"]

        def off():
            self.setUp()
            self.w.site.kept["POS Invoice"][self.line["sale"]]["docstatus"] = 2
        off()
        self.assertEqual([at(KEEPS_IT), at(P + "Ask again"), at(NOT_THEIRS)], [bills.PAID, bills.PAID, bills.CANCELLED])
        off()
        self.flow.steps[0]["next_state"] = "Finance checked"
        self.flow.add("Finance checked", ("Finance checked", "Approve", BACK, FINANCE), ("Finance checked", "Reject", ASKED, FINANCE))
        self.assertEqual([at(NOT_THEIRS), at("Reject", FINANCE), at(NOT_THEIRS), at("Approve", FINANCE)], [bills.PAID] * 3 + [bills.CANCELLED])
        off()
        self.flow.add("Filed", (BACK, "File", "Filed", MANAGER), update=bills.MONEY_BACK)
        self.assertTrue(self.flow.step(self.name, NOT_THEIRS, MANAGER))                    # both steps before the next pass
        self.assertEqual(at("File"), bills.CANCELLED)


if __name__ == "__main__":
    unittest.main()
