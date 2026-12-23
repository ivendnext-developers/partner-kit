"""S58 0.2.0: the steps are the retailer's to change (recipes/approvals.md), and a unit goes on to a repair centre and back.
The workflow is walked by the framework's own rules (a step's state, role and condition; the next state's Update Field, cleared
when its value is empty) with the edits an administrator makes in the workflow's form: another role on a step; a check before
Ready to collect; a call between Ready to collect and Collected; a step after Collected or Cancelled; a way back. The report, the bell, the lock and the slip are read from the manifest.

    python3 -m unittest discover -s samples/s58_repairs_by_serial/tests -p 'test_*.py'
"""
import copy
import datetime
import json
import unittest
from pathlib import Path

try:
    import jinja2
except ImportError:
    jinja2 = None

MANIFEST = json.loads((Path(__file__).resolve().parents[1] / "manifest.json").read_text())
P = MANIFEST["prefix"]
RECEIVED, WORK, AWAY, READY, DONE, GONE = (f"{P} {s}" for s in (
    "Received", "In repair", "At the repair centre", "Ready to collect", "Collected", "Cancelled"))
COUNTER, MANAGER, LEAD = "Sales User", "Sales Manager", "Workshop Lead"
CHECKED, CALLED, FILED = "Checked by the lead", "Customer called", "Filed"
(BELL,), (REPORT,), (LOCK,) = MANIFEST["notifications"], MANIFEST["reports"], MANIFEST["save_rules"]
WORDS = ("New screen", "Screen test", "Glass 6.1")


TODAY = datetime.datetime(2026, 12, 24, 9, 30)                 # the repair's last save
day = lambda n: (TODAY + datetime.timedelta(days=n)).date()    # noqa: E731


class Doc(dict):
    __getattr__ = dict.get

    def get_formatted(self, f):
        return str(self.get(f))


def holds(condition, doc):
    """A step's condition as the site works it out: no built-in functions, and the same answer whether the dates are dates (a
    record read back) or text (the record during its own save, where the site asks every step's condition again)."""
    text = Doc({k: str(v) if isinstance(v, (datetime.date, datetime.datetime)) else v for k, v in doc.items()})
    a, b = (bool(eval(condition, {"__builtins__": {}}, {"doc": d})) for d in (doc, text))
    assert a == b, condition
    return a


class Site:
    """The repair's workflow, as the retailer has it."""

    def __init__(self):
        self.wf = copy.deepcopy(MANIFEST["workflows"][0])

    def state(self, name, role=COUNTER, **mark):
        self.wf["states"].append({"state": name, "allow_edit": role, **mark})

    def step(self, state, action, to, role=COUNTER, condition=None):
        self.wf["transitions"].append({"state": state, "action": action, "next_state": to, "allowed": role, "condition": condition})

    def move_start(self, state, to, new_start):
        next(t for t in self.wf["transitions"] if (t["state"], t["next_state"]) == (state, to))["state"] = new_start

    def take(self, doc, action, role=COUNTER):
        for t in self.wf["transitions"]:
            if t["state"] == doc.workflow_state and t["action"] in (action, f"{P} {action}") and t["allowed"] == role and (
                    not t.get("condition") or holds(t["condition"], doc)):
                doc["workflow_state"] = t["next_state"]
                s = next(s for s in self.wf["states"] if s["state"] == t["next_state"])
                if s.get("update_field"):
                    doc[s["update_field"]] = s.get("update_value") or None
                return True
        return False


def new(state=RECEIVED, **values):
    return Doc({"name": "RPR-00001", "workflow_state": state, "kind": "Repair", "serial_no": "SN1", "modified": TODAY, "fault": "Cracked", "work_done": WORDS[0],
                "tests": [Doc(test=WORDS[1], result="Passed")], "parts": [Doc(part=WORDS[2], quantity=1)], **values})


def is_open(doc):
    """On Open repairs: an empty field read as the site reads it."""
    ok = {"not in": lambda have, v: (have or "") not in v, "is": lambda have, v: bool(have) == (v == "set")}
    return all(ok[op](doc.get(f), v) for f, op, v in REPORT["filters"])


def rings(doc):
    """The bell's own test, on the day after Due back."""
    return bool(eval(BELL["condition"], {}, {"doc": doc}))


def form_locked(doc):
    return bool(doc.finished_as)            # read_only_depends_on, pinned in test_manifest


def slip(doc):
    """(says cancelled, shows the work whole or not at all, says to bring the slip)"""
    html = jinja2.Environment(undefined=jinja2.StrictUndefined, autoescape=True).from_string(MANIFEST["print_formats"][0]["html"]).render(
        doc=doc, _=lambda s: s, letter_head="", no_letterhead=1)
    shown = {w in html for w in WORDS}
    assert len(shown) == 1, "a part of the work is printed"
    return "this repair was not done" in html, shown.pop(), "Please bring this slip" in html


EARLY, FOR_PICK_UP, DROPPED = (False, False, True), (False, True, False), (True, False, True)


@unittest.skipUnless(jinja2, "jinja2 is not installed: the slip's rendering tests did not run")
class RetailerSteps(unittest.TestCase):
    def now(self, d, want_open, want_slip, mark=None, bell=False):
        self.assertEqual((is_open(d), slip(d), d.finished_as, form_locked(d), rings(d)),
                         (want_open, want_slip, mark, bool(mark), bell), d)

    def test_a_repair_that_never_leaves_the_store_takes_the_same_presses(self):
        s, d = Site(), new()
        self.now(d, True, EARLY)
        for action, want in (("Start work", EARLY), ("Ready", FOR_PICK_UP), ("Back to work", EARLY), ("Ready", FOR_PICK_UP)):
            self.assertTrue(s.take(d, action))
            self.now(d, True, want)
        self.assertTrue(s.take(d, "Hand over"))
        self.now(d, False, FOR_PICK_UP, "Collected")
        d = new()
        self.assertTrue(s.take(d, "Cancel"))
        self.now(d, False, DROPPED, "Cancelled")
        d = new(WORK)
        self.assertFalse(s.take(d, "Cancel"))                       # work begun: a manager's step
        self.assertTrue(s.take(d, "Cancel", MANAGER))
        self.now(d, False, DROPPED, "Cancelled")

    def test_a_repair_sent_away_and_back(self):
        for start in (RECEIVED, WORK):
            s, d = Site(), new(start)
            for typed in ({}, {"sent_to": "Maker"}, {"due_back": day(-1)}, {"sent_to": None, "due_back": day(6)}):
                d.update(typed)
                self.assertFalse(s.take(d, "Send away"), typed)     # who has it and by when, first
            d["sent_to"] = "Maker"
            self.now(d, True, EARLY)                                # typed, still here: no bell
            self.assertTrue(s.take(d, "Send away"))
            self.now(d, True, EARLY, bell=True)
            self.assertTrue(s.take(d, "Back from repair centre"))
            self.assertEqual(d.workflow_state, WORK)
            self.now(d, True, EARLY)                                # back: no bell, though the date stands
            self.assertTrue(s.take(d, "Ready") and s.take(d, "Hand over"))
            self.now(d, False, FOR_PICK_UP, "Collected")

    def test_a_second_trip_waits_for_its_own_day(self):
        """The first trip's day is still on the repair: with it Send away would go at once, and the bell would never ring."""
        s, d = Site(), new(WORK, sent_to="Maker", due_back=day(0))
        self.assertTrue(s.take(d, "Send away") and s.take(d, "Back from repair centre"))
        d["modified"] = TODAY + datetime.timedelta(days=9)
        self.assertFalse(s.take(d, "Send away"))
        d["due_back"] = day(9)
        self.assertTrue(s.take(d, "Send away"))

    def test_the_bell_says_which_unit_who_has_it_and_what_to_do(self):
        d = new(AWAY, sent_to="Volt", item_name="Phone X2", their_reference="V-88")
        env = jinja2.Environment(undefined=jinja2.StrictUndefined)
        self.assertEqual(env.from_string(BELL["subject"]).render(doc=d),
                         "Repair RPR-00001 was due back from Volt yesterday. Ring them, then change Due back.")
        body = env.from_string(BELL["message"]).render(doc=d)
        for part in ("Phone X2, serial number SN1, their reference V-88.", "choose Back from repair centre"):
            self.assertIn(part, body)

    def test_the_two_texts_of_the_recipe_go_out_once_each(self):
        """The recipe's own conditions, read from its page; the site asks them only when the step changed."""
        page = (Path(__file__).resolve().parents[3] / "recipes" / "repairs_by_serial.md").read_text()
        sent, back = (next(ln for ln in page.splitlines() if ln.startswith(f"   - when it is {w}: `")).split("`")[1] for w in ("sent", "back"))
        s, d, out = Site(), new(sent_to="Volt", due_back=day(6), customer_phone="+1"), []
        for action in ("Start work", "Send away", "Back from repair centre", "Ready", "Back to work"):
            before = Doc(d)
            self.assertTrue(s.take(d, action))
            now = Doc(d, get_doc_before_save=lambda: before)
            out += [(action, w) for w, c in (("sent", sent), ("back", back)) if eval(c, {}, {"doc": now})]
            self.assertFalse(any(eval(c, {}, {"doc": Doc(now, customer_phone=None)}) for c in (sent, back)))       # no number: no text
        self.assertEqual(out, [("Send away", "sent"), ("Back from repair centre", "back")])

    def test_another_role_hands_over(self):
        s, d = Site(), new(READY)
        next(t for t in s.wf["transitions"] if t["next_state"] == DONE)["allowed"] = LEAD
        self.assertFalse(s.take(d, "Hand over"))
        self.now(d, True, FOR_PICK_UP)
        self.assertTrue(s.take(d, "Hand over", LEAD))
        self.now(d, False, FOR_PICK_UP, "Collected")

    def test_a_check_before_ready_to_collect(self):
        s, d = Site(), new(WORK)
        s.state(CHECKED, LEAD)
        s.step(WORK, "Approve", CHECKED, LEAD)
        s.step(CHECKED, "Reject", RECEIVED, LEAD)
        s.move_start(WORK, READY, CHECKED)
        self.assertFalse(s.take(d, "Ready"))                        # nobody goes round the check
        self.assertTrue(s.take(d, "Approve", LEAD))
        self.now(d, True, (False, True, True))                      # and no bell: the unit is here
        self.assertTrue(s.take(d, "Reject", LEAD) and s.take(d, "Start work") and s.take(d, "Approve", LEAD) and s.take(d, "Ready"))
        self.now(d, True, FOR_PICK_UP)

    def test_a_call_between_ready_and_collected_keeps_the_work_on_the_slip(self):
        s, d = Site(), new(READY)
        s.state(CALLED)
        s.step(READY, "Review", CALLED)
        s.move_start(READY, DONE, CALLED)
        self.assertFalse(s.take(d, "Hand over"))
        self.assertTrue(s.take(d, "Review"))
        self.assertTrue(is_open(d) and slip(d)[1])
        self.assertFalse(rings(d))                                  # back days ago, waiting for its customer
        self.assertTrue(s.take(d, "Hand over"))
        self.now(d, False, FOR_PICK_UP, "Collected")

    def test_a_finished_repair_moved_on_stays_finished(self):
        for mark in ({}, {"update_field": "finished_as", "update_value": "Collected"}):
            s, d = Site(), new(READY, due_back=day(6), sent_to="Maker")
            s.state(FILED, **mark)                                  # with no Update Field of its own the mark stays
            s.step(DONE, "Review", FILED)
            self.assertTrue(s.take(d, "Hand over") and s.take(d, "Review"))
            self.assertEqual(d.workflow_state, FILED)
            self.now(d, False, FOR_PICK_UP, "Collected")
        s, d = Site(), new()
        s.state(FILED)
        s.step(GONE, "Review", FILED)
        self.assertTrue(s.take(d, "Cancel") and s.take(d, "Review"))
        self.now(d, False, DROPPED, "Cancelled")

    def test_a_way_back_opens_the_repair_again(self):
        for to, want in ((RECEIVED, EARLY), (WORK, EARLY), (READY, FOR_PICK_UP)):
            s, d = Site(), new(READY)
            s.step(DONE, "Reject", to, MANAGER)
            self.assertTrue(s.take(d, "Hand over") and s.take(d, "Reject", MANAGER))
            self.now(d, True, want)

    def test_a_repair_closed_before_this_version_has_no_mark(self):
        for state, want in ((DONE, FOR_PICK_UP), (GONE, DROPPED)):
            d = new(state)
            self.assertEqual((is_open(d), slip(d), rings(d), state in LOCK["states"]), (False, want, False, True))
        self.assertTrue(is_open(new(FILED)))       # one the update finds past Collected: the recipe brings it back first

    def test_the_mark(self):
        f = next(f for d in MANIFEST["doctypes"] for f in d["fields"] if f["fieldname"] == "finished_as")
        self.assertEqual({k: f.get(k) for k in ("fieldtype", "read_only", "hidden", "no_copy")},
                         {"fieldtype": "Data", "read_only": 1, "hidden": 1, "no_copy": 1})
        self.assertEqual({s["state"]: (s.get("update_field"), s.get("update_value")) for s in MANIFEST["workflows"][0]["states"]},
                         {**{s: ("finished_as", None) for s in (RECEIVED, WORK, AWAY, READY)},
                          DONE: ("finished_as", "Collected"), GONE: ("finished_as", "Cancelled")})


if __name__ == "__main__":
    unittest.main()
