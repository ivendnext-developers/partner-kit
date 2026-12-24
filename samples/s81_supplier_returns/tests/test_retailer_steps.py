"""S81 0.2.0: the steps are the retailer's to change (recipes/approvals.md). The workflow is walked by the framework's own rules
(a step's state, role and condition; the next state's Update Field, cleared when its value is empty) with the edits an
administrator makes in the workflow's form: another role on a step; a check before Credited, with Credited starting from it;
a step after Credited or Closed; a way back. The report, the count and the bell are read from the manifest.

    python3 -m unittest discover -s samples/s81_supplier_returns/tests -p 'test_*.py'
"""
import copy
import json
import unittest
from pathlib import Path

MANIFEST = json.loads((Path(__file__).resolve().parents[1] / "manifest.json").read_text())
P = MANIFEST["prefix"]
RAISED, COLLECTED, DISPUTED, CREDITED, CLOSED = (f"{P} {s}" for s in ("Raised", "Collected", "Disputed", "Credited", "Closed"))
BUYER, DESK, FINANCE = f"{P} Buyer", "Desk User", "Finance"
CHECKED, FILED = "Checked by finance", "Filed"


class Doc(dict):
    __getattr__ = dict.get


class Site:
    """A record's workflow and lists, as the retailer has them: the follow-up's (n 0) or the delivery claim's (n 1)."""

    def __init__(self, n=0):
        self.wf = copy.deepcopy(MANIFEST["workflows"][n])

    def step(self, state, action, to, role, condition=None):
        self.wf["transitions"].append({"state": state, "action": action, "next_state": to, "allowed": role, "condition": condition})

    def check_before(self):
        self.wf["states"].append({"state": CHECKED, "allow_edit": FINANCE})
        first, *others = [t for t in self.wf["transitions"] if t["next_state"] == CREDITED]
        for s in [first["state"], *(t["state"] for t in others)]:
            self.step(s, "Approve", CHECKED, FINANCE, first["condition"])
        self.step(CHECKED, "Reject", RAISED, FINANCE)
        first["state"] = CHECKED
        self.wf["transitions"] = [t for t in self.wf["transitions"] if t not in others]

    def step_after(self, state, **mark):
        self.wf["states"].append({"state": FILED, "allow_edit": BUYER, **mark})
        self.step(state, "Review", FILED, BUYER)

    def take(self, doc, action, role):
        for t in self.wf["transitions"]:
            if (t["state"], t["action"], t["allowed"]) == (doc.workflow_state, action, role) and (
                    not t.get("condition") or eval(t["condition"], {}, {"doc": doc})):
                doc["workflow_state"] = t["next_state"]
                s = next(s for s in self.wf["states"] if s["state"] == t["next_state"])
                if s.get("update_field"):
                    doc[s["update_field"]] = s.get("update_value") or None
                return True
        return False


def new(state=RAISED, **values):
    return Doc({"name": "SRT-00001", "workflow_state": state, **values})


def lists(doc, n=0):
    """On the report, in the count, named by the bell: an empty field read as the site reads it."""
    ok = {"!=": lambda have, v: (have or "") != v, "is": lambda have, v: bool(have) == (v == "set")}
    out = [all(ok[op](doc.get(f), v) for f, op, v in x["filters"]) for x in (MANIFEST["reports"][n], MANIFEST["number_cards"][n])]
    return (*out, bool(eval(MANIFEST["notifications"][n]["condition"], {}, {"doc": doc})))


class RetailerSteps(unittest.TestCase):
    def waits(self, d):
        self.assertEqual((lists(d), d.finished_as), ((True, True, True), None), d)

    def finished(self, d, how):
        self.assertEqual((lists(d), d.finished_as), ((False, False, False), how), d)

    def test_the_steps_as_the_app_ships_them(self):
        s = Site()
        d = new(collected_by="Sam", dispute_note="Two, not three", credit_note_no="CN-1")
        self.waits(d)
        for action, role in (("Collected", DESK), ("Dispute", BUYER), ("Collected", BUYER)):
            self.assertTrue(s.take(d, f"{P} {action}", role))
            self.waits(d)
        self.assertTrue(s.take(d, f"{P} Credited", BUYER))
        self.finished(d, "Credited")
        d = new(closing_note="Too small to chase")
        self.assertTrue(s.take(d, f"{P} Close without credit", BUYER))
        self.finished(d, "Closed")

    def test_another_role_credits(self):
        s = Site()
        for t in s.wf["transitions"]:
            if t["next_state"] == CREDITED:
                t["allowed"] = FINANCE
        d = new(credit_note_no="CN-1")
        self.assertFalse(s.take(d, f"{P} Credited", BUYER))
        self.waits(d)
        self.assertTrue(s.take(d, f"{P} Credited", FINANCE))
        self.finished(d, "Credited")

    def test_a_return_at_the_retailers_check_still_waits_for_its_credit(self):
        s = Site()
        s.check_before()
        for start in (RAISED, COLLECTED, DISPUTED):
            d = new(start)
            self.assertFalse(s.take(d, "Approve", FINANCE))                 # no credit typed: nothing to check
            d["credit_note_no"] = "CN-1"
            self.assertFalse(s.take(d, f"{P} Credited", BUYER))             # nobody goes round the check
            for action in ("Approve", "Reject", "Approve"):
                self.assertTrue(s.take(d, action, FINANCE))
                self.waits(d)
            self.assertTrue(s.take(d, f"{P} Credited", BUYER))
            self.finished(d, "Credited")

    def test_a_credited_return_moved_on_stays_finished(self):
        s = Site()
        s.step_after(CREDITED)                                              # with no Update Field of its own: the mark stays
        d = new(credit_note_no="CN-1")
        for action in (f"{P} Credited", "Review"):
            self.assertTrue(s.take(d, action, BUYER))
            self.finished(d, "Credited")
        self.assertEqual(d.workflow_state, FILED)

    def test_a_closed_return_moved_on_stays_finished(self):
        s = Site()
        s.step_after(CLOSED)
        d = new(closing_note="Too small to chase")
        for action in (f"{P} Close without credit", "Review"):
            self.assertTrue(s.take(d, action, BUYER))
            self.finished(d, "Closed")

    def test_a_step_back_waits_for_credit_again(self):
        for to in (RAISED, COLLECTED, DISPUTED):                            # the supplier credits after all
            s = Site()
            s.step(CLOSED, "Reject", to, BUYER)
            d = new(closing_note="Too small to chase")
            s.take(d, f"{P} Close without credit", BUYER)
            self.assertTrue(s.take(d, "Reject", BUYER))
            self.waits(d)

    def test_a_return_finished_before_this_version_has_no_mark(self):
        s = Site()
        s.step_after(CREDITED, update_field="finished_as", update_value="Credited")     # as the recipe says
        for state in (CREDITED, CLOSED):
            self.finished(new(state), None)
        d = new(CREDITED)
        self.assertTrue(s.take(d, "Review", BUYER))
        self.finished(d, "Credited")
        s = Site()                          # one state that both endings lead to: a value of its own
        s.step_after(CREDITED, update_field="finished_as", update_value="Finished")
        s.step(CLOSED, "Review", FILED, BUYER)
        for state in (CREDITED, CLOSED):
            d = new(state)
            self.assertTrue(s.take(d, "Review", BUYER))
            self.finished(d, "Finished")
        self.waits(new(FILED))              # one the update finds past Credited waits again: the recipe brings it back first

    def test_the_mark(self):
        f = next(f for f in MANIFEST["doctypes"][0]["fields"] if f["fieldname"] == "finished_as")
        self.assertEqual({k: f.get(k) for k in ("fieldtype", "read_only", "hidden", "no_copy")},
                         {"fieldtype": "Data", "read_only": 1, "hidden": 1, "no_copy": 1})
        self.assertEqual({s["state"]: (s.get("update_field"), s.get("update_value")) for s in MANIFEST["workflows"][0]["states"]},
                         {RAISED: ("finished_as", None), COLLECTED: ("finished_as", None), DISPUTED: ("finished_as", None),
                          CREDITED: ("finished_as", "Credited"), CLOSED: ("finished_as", "Closed")})


if __name__ == "__main__":
    unittest.main()
