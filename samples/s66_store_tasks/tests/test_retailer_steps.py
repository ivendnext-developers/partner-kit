"""The change test (S66 0.5): the retailer changes both workflows as an administrator does in their form, and every score,
name, to-do and finding stays the unchanged workflow's.

``Flow`` takes a step as the site does: only from the state the record is in, only by the step's role, only when its
condition holds, writing the new state's own field (``update_field``); the service's own moves go through it too, so one the
workflow does not have is refused as the site refuses it. It is S68's (``samples/s68_daily_flash/tests/test_retailer_steps.py``):
a defect there is a defect here. (a) another role on a person's step; (b) *Area manager checked* before the app's last
state; (c) a state after it.

    python3 -m unittest discover -s samples/s66_store_tasks/tests -p 'test_*.py'
"""

import copy
import json
import os
import unittest
from types import SimpleNamespace

import test_service as T  # sets the paths
import fakeshop as fs
import tsk
from fakeshop import app

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKED, AFTER = "Area manager checked", "Head office filed"
SUPER, AREA, SERVICE = "PP TSK Supervisor", "Area Manager", "PP TSK Integration"
AREA_MANAGER = "area@chain.example.com"
QUIET = {"opened": 0, "resolved": 0, "closed": 0, "signed": 0, "in_step": 0}


class Flow:
    def __init__(self, shop):
        with open(os.path.join(ROOT, "manifest.json")) as f:
            flows = {w["document_type"]: w for w in json.load(f)["workflows"]}
        self.shop = shop
        self.states = {d: copy.deepcopy(w["states"]) for d, w in flows.items()}
        self.steps = {d: copy.deepcopy(w["transitions"]) for d, w in flows.items()}
        self.refused = 0

    def before(self, dt, ends):
        """The retailer's state before ``ends``: a check from the first state, and every step that went there starts from it."""
        first = self.states[dt][0]["state"]
        came = [t for t in self.steps[dt] if t["next_state"] in ends]
        self.states[dt].append({"state": CHECKED})
        self.steps[dt].append({"state": first, "action": "Check", "next_state": CHECKED, "allowed": AREA,
                               "condition": came[0].get("condition")})
        for t in came:
            t["state"] = CHECKED
        self.steps[dt].append({"state": CHECKED, "action": "Send back", "next_state": first, "allowed": AREA})

    def after(self, dt, end):
        """The retailer's state after ``end``, with the same field and value as the state before it, and a way back."""
        (s,) = [s for s in self.states[dt] if s["state"] == end]
        self.states[dt].append(dict(s, state=AFTER))
        self.steps[dt].append({"state": end, "action": "File", "next_state": AFTER, "allowed": AREA})
        self.steps[dt].append({"state": AFTER, "action": "Send back", "next_state": self.states[dt][0]["state"], "allowed": AREA})

    def _holds(self, t, rec):
        doc = SimpleNamespace(answers=[SimpleNamespace(**{"required": 1, "result": "", **r}) for r in rec.get("answers") or []])
        return not t.get("condition") or bool(eval(t["condition"], {"__builtins__": {}}, {"doc": doc}))

    def _writes(self, dt, state):
        (s,) = [s for s in self.states[dt] if s["state"] == state]
        return {"workflow_state": state, **({s["update_field"]: s["update_value"]} if s.get("update_field") else {})}

    def move(self, dt, rec, state):
        """A move of the service's own: refused as the site refuses one its workflow does not have, and in other words when
        the record's own state is no longer in it."""
        if rec["workflow_state"] not in [s["state"] for s in self.states[dt]]:
            self.refused += 1
            raise app.TenantError(f"PUT {dt} -> HTTP 417", 417, "ValidationError")
        if not any(t["state"] == rec["workflow_state"] and t["next_state"] == state and t["allowed"] == SERVICE
                   and self._holds(t, rec) for t in self.steps[dt]):
            self.refused += 1
            raise app.TenantError(f"PUT {dt} -> HTTP 417", 417, "WorkflowPermissionError")
        return self._writes(dt, state)

    def offered(self, dt, name, role):
        rec = self.shop.db[dt][name]
        return {t["action"].removeprefix("PP TSK "): t for t in self.steps[dt]
                if t["state"] == rec["workflow_state"] and t["allowed"] == role and self._holds(t, rec)}

    def take(self, dt, name, action, role, user):
        t = self.offered(dt, name, role)[action]           # KeyError: the site offers no such step
        self.shop.db[dt][name].update(self._writes(dt, t["next_state"]), modified=self.shop.stamp(), modified_by=user)


class Steps(T.Base):
    def setUp(self):
        super().setUp()
        self.flow = self.shop.flow = Flow(self.shop)
        self.shop.put("User", AREA_MANAGER, full_name="Amina Yusuf")
        self.run = self.first_run()
        self.t = self.open()["t"]
        self.rows = [r["name"] for r in self.page()["rows"]]

    def page(self):
        return self.call("run", t=self.t, run=self.run)["run"]

    def say(self, i, answer):
        return self.call("answer", t=self.t, run=self.run, row=self.rows[i], answer=answer)

    def snap(self):
        return self.call("photo", t=self.t, run=self.run, row=self.rows[2], image=T.base64.b64encode(T.JPEG).decode())

    def answer_all(self):
        self.say(0, "Yes"), self.say(1, "9"), self.snap()

    def rec(self, dt=tsk.RUN, name=None):
        return self.shop.db[dt][name or self.run]

    def pass_(self):
        out = self.svc.pass_all()[fs.SITE]
        self.assertNotIn("error", out)
        return out

    def findings(self):
        return sorted(self.shop.db.get(tsk.FINDING_DT, {}))

    def todo(self, finding):
        (t,) = [t for t in self.shop.db["ToDo"].values() if t["reference_name"] == finding]
        return t


class RunSteps(Steps):
    def test_the_unchanged_workflow(self):
        self.assertEqual(self.flow.offered(tsk.RUN, self.run, SUPER), {})          # nothing answered: no Certify
        self.answer_all()
        self.flow.take(tsk.RUN, self.run, "Certify", SUPER, fs.SUPER)
        self.assertEqual(self.pass_()["signed"], 1)
        self.assertEqual((self.rec()["certified_by"], self.rec()["score"], self.rec()["findings"]), (fs.SUPER, 66.7, 1))
        self.assertEqual(self.pass_(), QUIET)

    def test_a_another_role_certifies_and_is_named(self):
        for t in self.flow.steps[tsk.RUN]:
            t["allowed"] = AREA if t["allowed"] == SUPER else t["allowed"]
        self.answer_all()
        self.assertEqual(self.flow.offered(tsk.RUN, self.run, SUPER), {})
        self.flow.take(tsk.RUN, self.run, "Certify", AREA, AREA_MANAGER)
        self.pass_()
        self.assertEqual((self.rec()["certified_by"], self.rec()["score"]), (AREA_MANAGER, 66.7))

    def test_b_a_run_at_the_retailers_step_takes_no_answers_and_goes_on_to_the_end(self):
        self.flow.before(tsk.RUN, [tsk.RUN_CERTIFIED])
        self.answer_all()
        self.assertEqual(self.flow.offered(tsk.RUN, self.run, SUPER), {})          # nobody goes round it
        self.flow.take(tsk.RUN, self.run, "Check", AREA, AREA_MANAGER)
        p = self.page()
        self.assertEqual((p["step"], p["status"], p["score"]), (CHECKED, "Open", 66.7))
        self.assertEqual(p["rows"][1]["closed"], "")                               # its finding is still at Open
        kept, files = copy.deepcopy(self.rec()), len(self.shop.db["File"])
        for a in (self.say(1, "4"), self.snap()):
            self.assertEqual((a["state"], a["why"]), ("refused", app.AT_A_STEP.format(CHECKED)))
        self.assertEqual((self.pass_(), self.rec(), len(self.shop.db["File"])), (QUIET, kept, files))
        self.assertEqual(len(self.shop.db[tsk.RUN]), 1)                            # never opened twice
        self.flow.take(tsk.RUN, self.run, "Send back", AREA, AREA_MANAGER)
        self.assertEqual((self.page()["step"], self.say(1, "4")["run"]["score"]), ("", 100.0))
        self.flow.take(tsk.RUN, self.run, "Check", AREA, AREA_MANAGER)
        self.flow.take(tsk.RUN, self.run, "Certify", SUPER, fs.SUPER)
        self.pass_()
        self.assertEqual((self.rec()["status"], self.rec()["certified_by"]), ("Certified", fs.SUPER))
        self.assertEqual(self.flow.refused, 0)

    def test_c_a_run_moved_on_after_certified_stays_certified_and_is_asked_nothing(self):
        self.flow.after(tsk.RUN, tsk.RUN_CERTIFIED)
        self.answer_all()
        self.flow.take(tsk.RUN, self.run, "Certify", SUPER, fs.SUPER)
        self.pass_()
        self.flow.take(tsk.RUN, self.run, "File", AREA, AREA_MANAGER)
        self.assertEqual((self.pass_(), self.flow.refused), (QUIET, 0))            # not put back a step, not signed again
        p = self.page()
        self.assertEqual((p["status"], p["certified_by_name"], p["step"]), ("Certified", "Sam Kariuki", ""))
        self.assertEqual(self.say(1, "4")["why"], app.SIGNED_OFF)
        self.flow.take(tsk.RUN, self.run, "Send back", AREA, AREA_MANAGER)         # and round again: signed afresh
        self.pass_()
        self.assertIsNone(self.rec()["certified_by"])
        self.say(1, "4")
        self.flow.take(tsk.RUN, self.run, "Certify", SUPER, fs.MANAGER)
        self.pass_()
        self.assertEqual((self.rec()["certified_by"], self.rec()["score"]), (fs.MANAGER, 100.0))

    def test_c3_sent_back_and_certified_again_within_one_pass_is_signed_by_the_second(self):
        self.flow.after(tsk.RUN, tsk.RUN_CERTIFIED)
        self.flow.steps[tsk.RUN].append({"state": AFTER, "action": "Check again", "next_state": CHECKED, "allowed": AREA})
        self.flow.states[tsk.RUN].append({"state": CHECKED, "update_field": "status", "update_value": "Open"})
        self.answer_all()
        for back in ("Send back", "Check again"):
            self.rec().update(workflow_state=tsk.RUN_OPEN, status="Open", certified_by=None)
            self.flow.take(tsk.RUN, self.run, "Certify", SUPER, fs.SUPER)
            self.pass_()
            self.flow.take(tsk.RUN, self.run, "File", AREA, AREA_MANAGER)
            self.flow.take(tsk.RUN, self.run, back, AREA, AREA_MANAGER)
            if back == "Send back":                                                # corrected at once: no pass in between
                self.say(1, "4")
                self.flow.take(tsk.RUN, self.run, "Certify", SUPER, fs.MANAGER)
                self.pass_()
                self.assertEqual(self.rec()["certified_by"], fs.MANAGER)
            else:                                                                  # sent back to the retailer's own state
                self.pass_()
                self.assertIsNone(self.rec()["certified_by"])

    def test_c2_a_run_moved_on_before_the_pass_is_never_signed_by_whoever_moved_it(self):
        self.flow.after(tsk.RUN, tsk.RUN_CERTIFIED)
        self.answer_all()
        self.flow.take(tsk.RUN, self.run, "Certify", SUPER, fs.SUPER)
        self.flow.take(tsk.RUN, self.run, "File", AREA, AREA_MANAGER)
        self.assertEqual(self.pass_()["signed"], 0)
        self.assertIsNone(self.rec().get("certified_by"))


class FindingSteps(Steps):
    def setUp(self):
        super().setUp()
        self.say(1, "9")
        (self.f,) = self.findings()

    def row(self):
        return self.page()["rows"][1]

    def test_b_a_finding_waits_for_the_retailers_step_and_the_pass_goes_on(self):
        self.flow.before(tsk.FINDING_DT, [tsk.FINDING_RESOLVED, tsk.FINDING_CANCELLED])
        self.say(0, "No")
        other = next(f for f in self.findings() if f != self.f)
        self.todo(self.f).update(status="Closed", modified_by=fs.MANAGER)          # the owner says it is fixed
        self.flow.take(tsk.FINDING_DT, other, "Check", AREA, AREA_MANAGER)
        self.flow.take(tsk.FINDING_DT, other, "Cancel", SUPER, fs.MANAGER)
        self.assertEqual(self.pass_(), dict(QUIET, closed=1))                      # refused, and the other's to-do still closes
        self.assertEqual((self.rec(tsk.FINDING_DT, self.f)["status"], self.flow.refused, self.row()["closed"]), ("Open", 1, "Marked fixed"))
        self.flow.take(tsk.FINDING_DT, self.f, "Check", AREA, AREA_MANAGER)
        self.assertEqual(self.row()["closed"], f"At {CHECKED}")                    # the page names the step
        self.assertEqual(self.pass_()["resolved"], 1)                              # the check done, the pass finishes it
        self.assertEqual((self.row()["closed"], self.row()["closed_by_name"]), ("Resolved", "Mary Mwangi"))
        self.assertEqual(self.pass_(), QUIET)

    def test_b2_a_finding_left_at_a_state_an_update_took_away_never_stops_the_pass(self):
        self.say(0, "No")
        other = next(f for f in self.findings() if f != self.f)
        self.rec(tsk.FINDING_DT, self.f)["workflow_state"] = CHECKED               # 26.12.0 wrote the workflow again
        self.todo(self.f).update(status="Closed", modified_by=fs.MANAGER)
        self.flow.take(tsk.FINDING_DT, other, "Resolve", SUPER, fs.MANAGER)
        self.assertEqual((self.pass_(), self.flow.refused), (dict(QUIET, closed=1), 1))

    def test_c_a_finding_moved_on_after_resolved_or_cancelled_stays_closed_and_is_asked_nothing(self):
        for end, action, word in ((tsk.FINDING_RESOLVED, "Resolve", "Resolved"), (tsk.FINDING_CANCELLED, "Cancel", "Cancelled")):
            self.flow = self.shop.flow = Flow(self.shop)
            self.flow.after(tsk.FINDING_DT, end)
            f = self.findings()[-1]
            self.flow.take(tsk.FINDING_DT, f, action, SUPER, fs.MANAGER)
            self.assertEqual(self.pass_()["closed"], 1)
            self.flow.take(tsk.FINDING_DT, f, "File", AREA, AREA_MANAGER)
            self.assertEqual((self.pass_(), self.flow.refused), (QUIET, 0))
            self.assertEqual((self.row()["closed"], self.row()["closed_by_name"]), (word, ""))    # not whoever filed it
            self.say(1, "8")                                                       # out of order again: a new finding

    def test_a_finding_the_retailer_sent_back_stays_open_and_its_to_do_opens_again(self):
        self.flow.after(tsk.FINDING_DT, tsk.FINDING_RESOLVED)
        for by_its_to_do in (False, True):
            if by_its_to_do:
                self.todo(self.f).update(status="Closed", modified_by=fs.MANAGER)
            else:
                self.flow.take(tsk.FINDING_DT, self.f, "Resolve", SUPER, fs.MANAGER)
            self.pass_()
            self.assertEqual((self.rec(tsk.FINDING_DT, self.f)["status"], self.todo(self.f)["status"]), ("Resolved", "Closed"))
            self.flow.take(tsk.FINDING_DT, self.f, "File", AREA, AREA_MANAGER)
            self.flow.take(tsk.FINDING_DT, self.f, "Send back", AREA, AREA_MANAGER)
            self.assertEqual(self.pass_()["resolved"], 0)
            self.assertEqual((self.rec(tsk.FINDING_DT, self.f)["status"], self.todo(self.f)["status"]), ("Open", "Open"))
            self.assertEqual(self.pass_(), QUIET)

    def test_out_of_order_again_with_the_to_do_ticked_off_opens_it_again(self):
        self.todo(self.f).update(status="Closed", modified_by=fs.MANAGER)          # and the pass has not run yet
        self.say(1, "8")
        self.assertEqual((self.findings(), self.todo(self.f)["status"]), ([self.f], "Open"))
        self.assertEqual(self.pass_()["resolved"], 0)

    def test_the_page_says_who_closed_a_finding(self):
        self.assertEqual((self.row()["closed"], self.row()["closed_by"]), ("", ""))
        self.flow.take(tsk.FINDING_DT, self.f, "Cancel", SUPER, fs.SUPER)
        self.assertEqual((self.row()["closed"], self.row()["closed_by_name"]), ("Cancelled", "Sam Kariuki"))

    def test_a_lost_read_of_the_findings_never_refuses_the_page(self):
        self.flow.take(tsk.FINDING_DT, self.f, "Resolve", SUPER, fs.MANAGER)
        self.shop.fail[("rows", tsk.FINDING_DT)] = "lose"
        r = self.row()
        self.assertEqual((r["result"], r["closed"], self.row()["closed"]), ("Finding", "", "Resolved"))      # and read again next time

    def test_a_lost_read_of_the_to_dos_never_refuses_the_page(self):
        self.shop.fail[("rows", tsk.TODO)] = "lose"
        self.assertEqual((self.row()["result"], self.row()["closed"]), ("Finding", ""))

    def test_out_of_order_again_after_the_finding_was_closed_makes_a_new_one_with_its_to_do(self):
        self.say(1, "8")
        self.assertEqual(self.findings(), [self.f])                                # still open: the same finding
        self.flow.take(tsk.FINDING_DT, self.f, "Resolve", SUPER, fs.MANAGER)
        self.say(1, "4")
        self.assertEqual((self.findings(), self.row()["result"], self.row()["closed"]), ([self.f], "In order", "Resolved"))
        self.say(1, "7")
        new = self.findings()[-1]
        self.assertEqual((len(self.findings()), self.row()["finding"], self.row()["closed"]), (2, new, ""))
        self.assertEqual((self.todo(new)["allocated_to"], self.todo(new)["status"]), (fs.MANAGER, "Open"))
        self.assertEqual(self.page()["findings"], 1)                               # the item counts once


if __name__ == "__main__":
    unittest.main()
