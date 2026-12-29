"""S57 0.3.0: the steps are the retailer's to change (recipes/approvals.md). The workflow is walked by the framework's own rules
(a step's state, role and condition; the next state's Update Field, cleared when its value is empty) with the edits an
administrator makes in the workflow's form: another role on a step; a check before Receipt given, with Give receipt starting
from it; a step after Receipt given. The lists, the receipt and the lock are read from the manifest.

    python3 -m unittest discover -s samples/s57_donation_intake/tests -p 'test_*.py'
"""
import copy
import unittest

from test_door import DONATION, F, HTML, MANIFEST, P, Doc, jinja2, render

(LOCK,) = MANIFEST["save_rules"]
REC, GIVEN, GONE = f"{P} Received", f"{P} Receipt given", f"{P} Cancelled"
CHECKED, FILED, AREA = "Area manager checked", "Filed", "Area Manager"


class Site:
    """The donation's workflow, lists and lock, as the retailer has them."""

    def __init__(self):
        self.wf = copy.deepcopy(MANIFEST["workflows"][0])
        self.locked_states = list(LOCK["states"])

    def step(self, state, action, to, role):
        self.wf["transitions"].append({"state": state, "action": action, "next_state": to, "allowed": role})

    def check_before(self):
        self.wf["states"].append({"state": CHECKED, "allow_edit": AREA})
        next(t for t in self.wf["transitions"] if t["next_state"] == GIVEN)["state"] = CHECKED
        self.wf["transitions"].append({"state": REC, "action": "Approve", "next_state": CHECKED, "allowed": AREA,
                                       "condition": next(t["condition"] for t in self.wf["transitions"] if t["next_state"] == GIVEN)})
        self.step(CHECKED, "Reject", REC, AREA)

    def step_after(self, **mark):
        self.wf["states"].append({"state": FILED, "allow_edit": "Sales User", **mark})
        self.step(GIVEN, "Review", FILED, "Sales User")
        self.step(FILED, f"{P} Cancel", GONE, "Sales Manager")

    def new(self, **values):
        return Doc({"name": "DON-00001", "workflow_state": REC, "receipt": "Wanted", "donor_name": "Ana",
                    "goods": [Doc(category="Books", quantity=1, unit="Boxes")], **values})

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

    def on(self, report, doc):
        """The report's own filters, an empty field read as the site reads it (it is not a name)."""
        ok = {"=": lambda have, v: have == v, "!=": lambda have, v: (have or "") != v, "not in": lambda have, v: (have or "") not in v,
              "is": lambda have, v: bool(have) == (v == "set")}
        r = next(r for r in MANIFEST["reports"] if r["name"] == f"{P} {report}")
        return all(ok[op](doc.get(f), v) for f, op, v in r["filters"])

    def locked(self, doc):
        return doc.workflow_state in self.locked_states

    def form_locked(self, doc):
        got = {F[f].get("read_only_depends_on") for f in LOCK["locked_fields"] if not F[f].get("read_only")}
        assert got == {"eval:doc.finished_as"}, got
        return bool(doc.finished_as)


def prints(doc):
    out = render(doc)
    return "cancelled" if "this is not a receipt" in out else "not yet" if "Not yet a receipt" in out else "receipt"


@unittest.skipUnless(jinja2, "jinja2 is not installed: the receipt's rendering tests did not run")
class RetailerSteps(unittest.TestCase):
    def waiting(self, s, d):
        self.assertEqual((s.on("No receipt yet", d), s.on("Donations", d), prints(d), s.form_locked(d)), (True, True, "not yet", False), d)

    def given(self, s, d):
        self.assertEqual((s.on("No receipt yet", d), s.on("Donations", d), prints(d), s.form_locked(d)), (False, True, "receipt", True), d)

    def cancelled(self, s, d):
        self.assertEqual((s.on("No receipt yet", d), s.on("Donations", d), prints(d), s.form_locked(d)), (False, False, "cancelled", True), d)

    def test_the_steps_as_the_app_ships_them(self):
        s = Site()
        d = s.new()
        self.waiting(s, d)
        self.assertTrue(s.take(d, f"{P} Give receipt", "Sales User"))
        self.given(s, d)
        self.assertTrue(s.locked(d))
        self.assertTrue(s.take(d, f"{P} Cancel", "Sales Manager"))
        self.cancelled(s, d)

    def test_another_role_gives_the_receipt(self):
        s = Site()
        next(t for t in s.wf["transitions"] if t["next_state"] == GIVEN)["allowed"] = AREA
        d = s.new()
        self.assertFalse(s.take(d, f"{P} Give receipt", "Sales User"))
        self.waiting(s, d)
        self.assertTrue(s.take(d, f"{P} Give receipt", AREA))
        self.given(s, d)

    def test_a_donation_at_the_retailers_check_still_waits_for_its_receipt(self):
        s = Site()
        s.check_before()
        d = s.new()
        self.assertFalse(s.take(d, f"{P} Give receipt", "Sales User"))       # nobody goes round the check
        for action in ("Approve", "Reject", "Approve"):
            self.assertTrue(s.take(d, action, AREA))
            self.waiting(s, d)
        self.assertTrue(s.take(d, f"{P} Give receipt", "Sales User"))
        self.given(s, d)
        self.assertFalse(s.take(s.new(goods=[Doc(quantity=1, unit="Items")]), "Approve", AREA))      # nothing listed, nothing to check
        off = s.new(receipt="Not wanted")
        s.take(off, "Approve", AREA)
        self.assertFalse(s.on("No receipt yet", off))

    def test_a_given_receipt_moved_on_stays_a_receipt(self):
        s = Site()
        s.step_after()                                                       # with no Update Field of its own: the mark stays
        s.locked_states.append(FILED)                                        # the guide's line on the lock rule
        d = s.new()
        for action, role in ((f"{P} Give receipt", "Sales User"), ("Review", "Sales User")):
            self.assertTrue(s.take(d, action, role))
            self.given(s, d)
        self.assertEqual((d.workflow_state, s.locked(d)), (FILED, True))
        self.assertTrue(s.take(d, f"{P} Cancel", "Sales Manager"))
        self.cancelled(s, d)

    def test_a_step_back_to_received_waits_again(self):
        s = Site()
        s.step(GIVEN, "Reject", REC, "Sales Manager")
        d = s.new()
        s.take(d, f"{P} Give receipt", "Sales User")
        self.assertTrue(s.take(d, "Reject", "Sales Manager"))
        self.assertIsNone(d.finished_as)
        self.waiting(s, d)

    def test_a_receipt_given_before_this_version_has_no_mark(self):
        s = Site()
        s.step_after(update_field="finished_as", update_value="Receipt given")     # as the guide says
        given, gone = s.new(workflow_state=GIVEN), s.new(workflow_state=GONE)
        self.assertEqual((s.on("No receipt yet", given), s.on("Donations", given), prints(given), s.locked(given)), (False, True, "receipt", True))
        self.assertEqual((s.on("No receipt yet", gone), s.on("Donations", gone), prints(gone), s.locked(gone)), (False, False, "cancelled", True))
        self.assertFalse(s.form_locked(given))               # its form still takes typing; the lock rule refuses the save, as before
        self.assertTrue(s.take(given, "Review", "Sales User"))
        self.given(s, given)
        # one that the update finds past Receipt given reads as waiting: the guide brings it back before the update
        past = s.new(workflow_state=FILED)
        self.assertEqual((s.on("No receipt yet", past), prints(past)), (True, "not yet"))

    def test_the_mark(self):
        f = F["finished_as"]
        self.assertEqual({k: f.get(k) for k in ("fieldtype", "read_only", "hidden", "no_copy")},
                         {"fieldtype": "Data", "read_only": 1, "hidden": 1, "no_copy": 1})     # Duplicate starts a new donation
        self.assertEqual({s["state"]: (s.get("update_field"), s.get("update_value")) for s in MANIFEST["workflows"][0]["states"]},
                         {REC: ("finished_as", None), GIVEN: ("finished_as", "Receipt given"), GONE: ("finished_as", "Cancelled")})
        self.assertFalse([x for d in MANIFEST["doctypes"] for x in d["fields"] if "finished_as" in str(x.get("fetch_from"))])

    def test_todays_count_is_as_every_earlier_version_had_it(self):
        # an update refuses a changed number card: the count goes by the step alone, so no step is added after Cancelled (the guide)
        self.assertEqual(MANIFEST["number_cards"][0]["filters"], [["received_on", "Timespan", "today"], ["workflow_state", "!=", GONE]])
        self.assertEqual(MANIFEST["number_cards"][0]["document_type"], DONATION)


if __name__ == "__main__":
    unittest.main()
