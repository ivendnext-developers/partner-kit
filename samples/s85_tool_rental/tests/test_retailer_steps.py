"""S85's rental walked through its workflow by the framework's own rules (a step's state, role and condition; the next state's Update
Field, cleared when its value is empty) and through its save rules, read from the manifest; then the same with the edits a retailer's
administrator makes in the workflow's form (recipes/approvals.md): another role on a step, *Workshop check* before Returned, *Deposit
given back* after it. Tools out, the late notice, the lock and the agreement are the manifest's own.

    python3 -m unittest discover -s samples/s85_tool_rental/tests -p 'test_*.py'
"""
import copy
import datetime as dt
import json
import unittest
from pathlib import Path

try:
    from jinja2 import StrictUndefined
    from jinja2.sandbox import SandboxedEnvironment
except ImportError:
    SandboxedEnvironment = None

MANIFEST = json.loads((Path(__file__).resolve().parents[1] / "manifest.json").read_text())
P = MANIFEST["prefix"]
OUT, BACK, LOST, GONE = (f"{P} {s}" for s in ("Out", "Returned", "Not returned", "Cancelled"))
CASHIER, MANAGER, LEAD = "Retail Cashier", "Retail Manager", "Workshop Lead"
CHECK, GIVEN = "Workshop check", "Deposit given back"
LOCKED = ("tool", "customer", "store", "out_at", "due_back", "condition_out", "id_seen", "deposit_note", "returned_at", "condition_back")
(REPORT,), (BELL,), (PF,) = MANIFEST["reports"], MANIFEST["notifications"], MANIFEST["print_formats"]
RULE = {r["kind"]: r for r in MANIFEST["save_rules"]}
NOW = dt.datetime(2026, 12, 24, 9, 30)


def day(n, hour=17):
    return (NOW + dt.timedelta(days=n)).replace(hour=hour, minute=0)


class Doc(dict):
    __getattr__ = dict.get

    def get_formatted(self, f):
        return str(self.get(f))


class Refused(Exception):
    pass


class Site:
    """The rental's workflow and save rules, as the retailer has them."""

    def __init__(self):
        self.wf, self.lock = copy.deepcopy(MANIFEST["workflows"][0]), copy.deepcopy(RULE["locked_in_state"])

    def new(self, **v):
        d = Doc({"name": "RNT-00001", "tool": "T-014", "what": "Floor sander", "customer": "C1", "customer_name": "Dana", "out_at": day(-3),
                 "due_back": day(1), "workflow_state": self.wf["states"][0]["state"], **v})
        return self.save(d, Doc())

    def save(self, d, was):
        if was.workflow_state in self.lock["states"]:
            if [f for f in self.lock["locked_fields"] if d.get(f) != was.get(f)]:
                raise Refused(self.lock["message"])
        r = RULE["required_when"]
        if all(d.get(c["field"]) == c["value"] for c in r["conditions"]) and not d.get(r["field"]):
            raise Refused(r["message"])
        r = RULE["derived"]
        a, b = d.get(r["source"]), d.get(r["source_b"])
        d[r["field"]] = (b.date() - a.date()).days if a and b else 0
        return d

    def type(self, d, **v):
        was = Doc(d)
        now = self.save(Doc(d, **v), was)
        d.clear(), d.update(now)

    def take(self, d, action, role=CASHIER):
        for t in self.wf["transitions"]:
            if t["state"] == d.workflow_state and t["action"] in (action, f"{P} {action}") and t["allowed"] == role and (
                    not t.get("condition") or eval(t["condition"], {"__builtins__": {}}, {"doc": d})):
                s = next(s for s in self.wf["states"] if s["state"] == t["next_state"])
                v = {"workflow_state": s["state"]}
                if s.get("update_field"):
                    v[s["update_field"]] = s.get("update_value") or None
                self.type(d, **v)
                return True
        return False

    def retailers_steps(self):
        """The guide's two examples, as its clicks leave the form."""
        mark = {"update_field": "finished_as"}
        self.wf["states"] += [{"state": CHECK, "allow_edit": LEAD, **mark}, {"state": GIVEN, "allow_edit": CASHIER, **mark, "update_value": "Returned"}]
        next(t for t in self.wf["transitions"] if t["action"] == f"{P} Take back")["state"] = CHECK
        self.wf["transitions"] += [{"state": OUT, "action": "Approve", "next_state": CHECK, "allowed": LEAD, "condition": "doc.returned_at"},
                                   {"state": CHECK, "action": "Reject", "next_state": OUT, "allowed": LEAD},
                                   {"state": BACK, "action": "Review", "next_state": GIVEN, "allowed": CASHIER},
                                   {"state": GIVEN, "action": f"{P} Reopen", "next_state": OUT, "allowed": MANAGER}]
        self.lock["states"].append(GIVEN)
        return self


def is_out(d):
    ok = {"is": lambda have, v: bool(have) == (v == "set")}
    return all(ok[op](d.get(f), v) for f, op, v in REPORT["filters"])


def rings(d):
    """The late notice's own test, on the day after Due back."""
    return bool(eval(BELL["condition"], {"__builtins__": {}}, {"doc": d}))


class Steps(unittest.TestCase):
    def closed(self, s, d, mark):
        self.assertEqual((is_out(d), rings(d), d.finished_as), (False, False, mark))
        for f in LOCKED:
            with self.assertRaises(Refused, msg=f):
                s.type(d, **{f: "changed"})
        s.type(d, settled_by="SALE-2", paid_by="SALE-1", notes="Given back", customer_name="A new name", charge_item="DAY")   # still open

    def test_out_and_back(self):
        s = Site()
        d = s.new()
        self.assertEqual((d.workflow_state, is_out(d), rings(d)), (OUT, True, True))
        with self.assertRaisesRegex(Refused, "Fill in Came back, save, then press Take back"):
            s.take(d, "Take back")
        s.type(d, returned_at=day(3, 9), condition_back="Clean")
        self.assertEqual((is_out(d), rings(d), d.pp_rnt_days_late), (True, False, 2))        # typed, not closed: seen, and nobody rings the customer
        self.assertTrue(s.take(d, "Take back"))
        self.closed(s, d, "Returned")

    def test_days_late_counts_dates(self):
        s = Site()
        for back, want in ((day(3, 9), 2), (day(1, 23), 0), (day(0), -1), (day(2, 0), 1)):
            d = s.new()
            s.type(d, returned_at=back)
            self.assertEqual(d.pp_rnt_days_late, want)

    def test_a_manager_closes_cancels_and_reopens(self):
        for action, mark in (("Close as not returned", "Not returned"), ("Cancel", "Cancelled")):
            s = Site()
            d = s.new()
            self.assertFalse(s.take(d, action))
            self.assertTrue(s.take(d, action, MANAGER))
            self.closed(s, d, mark)
            self.assertFalse(s.take(d, "Reopen"))
            self.assertTrue(s.take(d, "Reopen", MANAGER))
            self.assertEqual((d.workflow_state, d.finished_as, is_out(d)), (OUT, None, True))
            s.type(d, returned_at=day(4))
            self.assertTrue(s.take(d, "Take back"))                                          # it turned up after all

    def test_the_wrong_one_taken_back(self):
        s = Site()
        d = s.new(returned_at=day(0))
        self.assertTrue(s.take(d, "Take back") and s.take(d, "Reopen", MANAGER))
        self.assertEqual((d.returned_at, is_out(d), rings(d)), (day(0), True, False))        # the old return stays until the manager empties it
        s.type(d, returned_at=None, condition_back=None)
        self.assertTrue(rings(d))
        s.type(d, returned_at=day(3))
        self.assertTrue(s.take(d, "Take back"))
        self.assertEqual(d.pp_rnt_days_late, 2)

    def test_another_role_takes_back(self):
        s = Site()
        next(t for t in s.wf["transitions"] if t["action"] == f"{P} Take back")["allowed"] = LEAD
        d = s.new(returned_at=day(2))
        self.assertFalse(s.take(d, "Take back"))
        self.assertTrue(is_out(d) and s.take(d, "Take back", LEAD))
        self.closed(s, d, "Returned")

    def test_a_check_before_returned(self):
        s = Site().retailers_steps()
        d = s.new()
        self.assertFalse(s.take(d, "Approve", LEAD))                                         # not before Came back is filled
        s.type(d, returned_at=day(2))
        self.assertFalse(s.take(d, "Take back"))                                             # nobody goes round it
        self.assertTrue(s.take(d, "Approve", LEAD))
        self.assertEqual((is_out(d), rings(d), d.finished_as), (True, False, None))
        self.assertTrue(s.take(d, "Reject", LEAD) and s.take(d, "Approve", LEAD) and s.take(d, "Take back"))
        self.closed(s, d, "Returned")

    def test_a_step_after_returned(self):
        s = Site().retailers_steps()
        d = s.new(returned_at=day(2))
        self.assertTrue(s.take(d, "Approve", LEAD) and s.take(d, "Take back") and s.take(d, "Review"))
        self.assertEqual(d.workflow_state, GIVEN)
        self.closed(s, d, "Returned")
        self.assertTrue(s.take(d, "Reopen", MANAGER))
        self.assertEqual((is_out(d), d.finished_as), (True, None))

    def test_every_state_writes_or_clears_the_mark(self):
        self.assertEqual({s["state"]: (s.get("update_field"), s.get("update_value")) for s in MANIFEST["workflows"][0]["states"]},
                         {OUT: ("finished_as", None), BACK: ("finished_as", "Returned"), LOST: ("finished_as", "Not returned"), GONE: ("finished_as", "Cancelled")})
        f = next(f for d in MANIFEST["doctypes"] for f in d["fields"] if f["fieldname"] == "finished_as")
        self.assertEqual({k: f.get(k) for k in ("fieldtype", "hidden", "read_only", "no_copy", "reqd")}, {"fieldtype": "Data", "hidden": 1, "read_only": 1, "no_copy": 1, "reqd": None})


@unittest.skipUnless(SandboxedEnvironment, "jinja2 is not installed: the agreement's rendering tests did not run")
class Agreement(unittest.TestCase):
    def show(self, d, letter_head="<b>Northgate Hardware</b>", footer="<p>Late days are charged.</p>", no_letterhead=0):
        return SandboxedEnvironment(undefined=StrictUndefined).from_string(PF["html"]).render(
            doc=d, _=lambda s: s, letter_head=letter_head, footer=footer, no_letterhead=no_letterhead)

    def test_the_terms_stand_above_the_signature(self):
        d = Site().new(condition_out="Scratched guard", id_seen=1, deposit_note="200.00, slip 8841", customer_mobile="555", notes="A private note")
        html = self.show(d)
        at = [html.find(x) for x in ("Northgate Hardware", "Rental agreement", "Floor sander", "T-014", "Due back", "Dana", "555", "Scratched guard",
                                     "Deposit noted at the counter", "200.00", "ID seen", "Late days are charged", "Customer's signature")]
        self.assertEqual(at, sorted(at))
        self.assertGreaterEqual(at[0], 0)
        self.assertNotIn("private", html)
        self.assertEqual(html.count("white-space: pre-line"), 2)                             # the condition and the deposit, typed line by line
        self.assertNotIn("Cancelled", html)

    def test_a_line_only_when_there_is_something_to_say(self):
        html = self.show(Site().new(), letter_head=None, footer=None)
        for gone in ("Deposit", "ID seen", "Condition", "None"):
            self.assertNotIn(gone, html)
        self.assertNotIn("Late days", self.show(Site().new(), no_letterhead=1))

    def test_a_cancelled_rental_says_so(self):
        s = Site()
        d = s.new()
        s.take(d, "Cancel", MANAGER)
        self.assertIn("Cancelled: this tool was not rented.", self.show(d))


if __name__ == "__main__":
    unittest.main()
