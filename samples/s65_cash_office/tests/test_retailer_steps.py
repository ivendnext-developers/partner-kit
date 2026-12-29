"""The change test (S65 0.4): a retailer changes each of the three workflows as an administrator does in the Workflow
Builder, and every figure stays the unchanged workflow's.

``Flow`` takes a step as the site does: only from the state the record is in, only by the step's role, only while its
condition holds, writing the new state's own field (``update_field``). For each workflow: (a) another role on a person's
step; (b) *Area manager checked* before the app's last state, every step to it moved to start there; (c) a state after it.

    python3 -m unittest discover -s samples/s65_cash_office/tests -p 'test_*.py'
"""

import copy
import json
import os
import unittest

import test_service as T  # noqa: F401  (sets the paths)
import app
import cof

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKED, AFTER = "Area manager checked", "Head office filed"
CLERK, MANAGER, TREASURY, AREA = "Accounts User", "Retail Manager", "Accounts Manager", "Area Manager"


class Row(dict):
    __getattr__ = lambda self, k: self.get(k)


class Flow:
    def __init__(self, shop, doctype):
        with open(os.path.join(ROOT, "manifest.json")) as f:
            (w,) = [w for w in json.load(f)["workflows"] if w["document_type"] == doctype]
        self.shop, self.dt, self.states, self.steps = shop, doctype, copy.deepcopy(w["states"]), copy.deepcopy(w["transitions"])

    def before(self, last, action="Check", back=None):
        """The retailer's state before ``last``: every step that went there starts from the new one; one step to it from
        each state they started from, and one back to the first."""
        came = [t for t in self.steps if t["next_state"] == last]
        self.states.append({"state": CHECKED})
        for s in dict.fromkeys(t["state"] for t in came):
            self.steps.append({"state": s, "action": action, "next_state": CHECKED, "allowed": AREA})
        for t in came:
            t["state"] = CHECKED
        self.steps.append({"state": CHECKED, "action": "Send back", "next_state": self.states[0]["state"], "allowed": AREA})
        return self

    def after(self, last):
        self.states.append({"state": AFTER})
        self.steps.append({"state": last, "action": "File", "next_state": AFTER, "allowed": AREA})
        self.steps.append({"state": AFTER, "action": "Send back", "next_state": self.states[0]["state"], "allowed": AREA})
        return self

    def offered(self, name, role):
        d = self.shop.own[self.dt][name]
        doc = Row(d, lines=[Row(x) for x in d.get("lines") or []], notes=[Row(x) for x in d.get("notes") or []])
        env = {"__builtins__": {}, "round": round, "int": int, "float": float}
        return {t["action"].removeprefix(cof.PREFIX + " "): t for t in self.steps
                if t["state"] == d["workflow_state"] and t["allowed"] == role
                and (not t.get("condition") or eval(t["condition"], env, {"doc": doc}))}

    def take(self, name, action, role):
        t = self.offered(name, role)[action]                     # KeyError: the site offers no such step
        d = self.shop.own[self.dt][name]
        d["workflow_state"] = t["next_state"]
        (s,) = [s for s in self.states if s["state"] == t["next_state"]]
        if s.get("update_field"):
            d[s["update_field"]] = s.get("update_value")


class Steps(T.Base):
    """Westlands' 9 December (``test_service.shop``) on a 0.4 site: by hand, opening 40,000.00 (the 8th's count), in
    11,950 + 9,600 + 3 pick-ups of 10,000, 10,000 and 15,000 = 56,550.00, out floats 5,000 + 5,000 + 2,000, the banking
    of 30,000 and petty cash of 200 = 42,200.00; expected 54,350.00."""

    def setUp(self):
        super().setUp()
        for d in self.s.own[cof.SAFE].values():
            d.update({cof.SINCE_0_2: 0, cof.SINCE_0_4: 0, cof.MARK: None})
        for d in self.s.own[cof.BANK].values():
            d[cof.MARK] = None
        self.days, self.banks, self.revs = (Flow(self.s, x) for x in (cof.SAFE, cof.BANK, cof.REV))
        self.yesterday = self.s.own[cof.SAFE]["SAFE-0"]
        self.yesterday.update(workflow_state=cof.S_OPEN, worked_out_by="clerk", opening=40000.0, total_in=0.0, total_out=0.0,
                              expected=40000.0, difference=0.0, float_kept=10000.0, lines_worked=3)
        for x in self.yesterday["lines"]:
            x["worked"] = 0.0
        self.s.own[cof.BANK]["BANK-0"][cof.MARK] = "Handed over"

    def says(self, *a, **k):
        code, out = self.press(*a, **k)
        self.assertEqual(code, 200, out)
        return out["message"]["body"]

    def right(self):
        d = self.safe()
        self.assertEqual((d["opening"], d["total_in"], d["total_out"], d["expected"]), (40000.0, 56550.0, 42200.0, 54350.0))

    # ── the safe day ──
    def test_d0_the_unchanged_workflow(self):
        self.days.take("SAFE-0", "Close", CLERK)
        self.assertEqual(self.yesterday[cof.MARK], "Closed")
        self.says()
        self.right()

    def test_d1_a_day_waiting_in_the_retailers_state_holds_up_the_next_and_closes_as_before(self):
        self.days.before(cof.S_CLOSED)
        self.assertEqual(sorted(self.days.offered("SAFE-0", CLERK)), [])         # nobody goes round the new step
        self.assertEqual(sorted(self.days.offered("SAFE-0", TREASURY)), [])
        self.days.take("SAFE-0", "Check", AREA)
        writes = len(self.s.writes)
        self.assertEqual(self.says(), "Safe day SAFE-0 of 2026-12-08 is at Area manager checked, not closed yet. Close it "
                                      "first: its count is this day's opening.")
        self.assertEqual((len(self.s.writes), len(self.s.inserts)), (writes, 0))                # nothing written or made
        self.days.take("SAFE-0", "Close", CLERK)
        self.says()
        self.right()

    def test_d2_two_days_waiting_name_the_earlier_one(self):
        self.days.before(cof.S_CLOSED)
        self.days.take("SAFE-0", "Check", AREA)
        self.s.safe_day("SAFE-2", day="2026-12-10", **{cof.SINCE_0_2: 0, cof.SINCE_0_4: 0, cof.MARK: None})
        self.safe()["workflow_state"] = CHECKED
        self.assertIn("Safe day SAFE-0 of 2026-12-08 is at Area manager checked", self.says(name="SAFE-2"))
        self.days.take("SAFE-0", "Close", CLERK)
        self.assertIn("Safe day SAFE-1 of 2026-12-09 is at Area manager checked", self.says(name="SAFE-2"))

    def test_d3_a_count_corrected_while_the_day_waits_goes_back_and_is_worked_out_again(self):
        self.days.before(cof.S_CLOSED)
        self.days.take("SAFE-0", "Check", AREA)
        self.days.take("SAFE-0", "Close", CLERK)
        d = self.safe()
        d["counted"] = 54350.0
        self.says()
        self.days.take("SAFE-1", "Check", AREA)
        writes = len(self.s.writes)
        self.assertEqual(self.says(), "This safe day is at Area manager checked. To work it out again, have it sent back to "
                                      "Open first (a step in Actions).")
        self.assertEqual(len(self.s.writes), writes)
        d["counted"] = 54300.0                                    # corrected there: no longer what was worked out
        self.assertNotIn("Close", self.days.offered("SAFE-1", CLERK))
        self.days.take("SAFE-1", "Send back", AREA)
        self.says()
        self.assertEqual((d["difference"], d["to_bank"]), (-50.0, 54300.0))
        d["difference_reason"] = "a 50 note"
        self.days.take("SAFE-1", "Check", AREA)
        self.days.take("SAFE-1", "Close", CLERK)
        self.assertEqual((d["workflow_state"], d[cof.MARK]), (cof.S_CLOSED, "Closed"))
        self.right()

    def test_d4_a_state_after_closed_leaves_the_day_finished(self):
        self.s.own[cof.BANK].pop("BANK-PREP")
        self.days.after(cof.S_CLOSED)
        self.days.take("SAFE-0", "Close", CLERK)
        self.days.take("SAFE-0", "File", AREA)
        self.assertEqual(self.yesterday["workflow_state"], AFTER)
        self.says()
        self.right()
        self.assertEqual(self.says(name="SAFE-0"), app.NOT_OPEN)
        self.yesterday["to_bank"] = 30500.0       # another banking from it: 30,000 of it is handed over
        self.s.record(cof.BANK, "BANK-N", store=self.s.store, safe_day="SAFE-0", workflow_state=cof.B_PREP, **{cof.MARK: None})
        self.says("banking", name="BANK-N")
        self.assertEqual(self.s.own[cof.BANK]["BANK-N"]["expected"], 500.0)
        self.days.take("SAFE-0", "Send back", AREA)               # taken back: open again, and it holds up the next
        self.assertIsNone(self.yesterday[cof.MARK])
        self.assertIn("SAFE-0 of 2026-12-08 is still open", self.says())

    def test_d5_another_role_closes(self):
        for t in self.days.steps:
            if t["next_state"] == cof.S_CLOSED:
                t["allowed"] = AREA
        self.assertEqual(self.days.offered("SAFE-0", CLERK), {})
        self.days.take("SAFE-0", "Close", AREA)
        self.says()
        self.right()

    def test_d6_a_day_closed_before_the_update_has_no_mark_and_is_finished(self):
        self.yesterday.update(workflow_state=cof.S_CLOSED)
        self.says()
        self.right()

    def test_d7_a_site_not_yet_updated_is_answered_the_same_with_no_read_of_the_new_field(self):
        self.s.own[cof.BANK].pop("BANK-PREP")
        for d in list(self.s.own[cof.SAFE].values()) + list(self.s.own[cof.BANK].values()):
            d.pop(cof.MARK)
            d.pop(cof.SINCE_0_4, None)
        self.s.lacks = {cof.MARK, cof.SINCE_0_4}                 # a read or a filter that names one answers 417
        for state in (CHECKED, AFTER):                            # one after Closed holds the next up until the update
            self.yesterday["workflow_state"] = state
            self.assertIn(f"is at {state}, not closed yet", self.says())
        self.yesterday["workflow_state"] = cof.S_CLOSED
        self.says()
        self.right()
        self.yesterday["to_bank"] = 30500.0
        self.s.record(cof.BANK, "BANK-N", store=self.s.store, safe_day="SAFE-0", workflow_state=cof.B_PREP)
        self.says("banking", name="BANK-N")
        self.assertEqual(self.s.own[cof.BANK]["BANK-N"]["expected"], 500.0)

    def test_d8_a_line_added_after_the_work_out_waits_for_it(self):
        self.days.take("SAFE-0", "Close", CLERK)
        d = self.safe()
        d["counted"] = 54350.0
        self.says()
        self.assertIn("Close", self.days.offered("SAFE-1", CLERK))
        d["lines"].append({"kind": "Petty cash", "note": "tea", "amount_out": 50.0})
        self.assertNotIn("Close", self.days.offered("SAFE-1", CLERK))
        self.says()
        self.assertEqual((d["expected"], d["difference"]), (54300.0, 50.0))
        d["difference_reason"] = "found"
        self.assertIn("Close", self.days.offered("SAFE-1", CLERK))

    def test_d9_a_day_reopened_with_the_mark_left_on_it_holds_up_the_next(self):
        self.yesterday.update(workflow_state=cof.S_OPEN, **{cof.MARK: "Closed"})     # her own workflow never clears it
        self.assertIn("SAFE-0 of 2026-12-08 is still open", self.says())

    def test_d10_the_retailers_own_last_state_can_write_the_mark_for_a_day_closed_before_the_update(self):
        self.yesterday.update(workflow_state=cof.S_CLOSED)                           # closed on 1.2.0: no mark
        self.days.after(cof.S_CLOSED)
        self.days.states[-1].update(update_field=cof.MARK, update_value="Closed")    # as the guide says
        self.days.take("SAFE-0", "File", AREA)
        self.says()
        self.right()

    # ── the banking ──
    def test_b0_another_role_hands_over(self):
        for t in self.banks.steps:
            if t["next_state"] == cof.B_HANDED:
                t["allowed"] = AREA
        self.s.own[cof.BANK]["BANK-PREP"].update(worked_out_by="x", crew_name="J", crew_id="1", handed_over_at="17:00", receipt="r")
        self.assertNotIn("Hand over", self.banks.offered("BANK-PREP", CLERK))
        self.banks.take("BANK-PREP", "Hand over", AREA)
        self.days.take("SAFE-0", "Close", CLERK)
        self.says()
        self.assertEqual(self.safe()["expected"], 54128.0)

    def test_b1_a_state_after_handed_over_leaves_the_banking_out_of_the_safe(self):
        self.days.take("SAFE-0", "Close", CLERK)
        self.banks.after(cof.B_HANDED)
        b = self.s.own[cof.BANK]["BANK-0"]
        self.banks.take("BANK-0", "File", AREA)
        self.assertEqual(b["workflow_state"], AFTER)
        self.says()
        self.right()                                              # 84,350.00 before
        self.assertEqual(self.says("banking", name="BANK-0"), app.NOT_PREPARED)

    def test_b2_a_banking_waiting_in_the_retailers_state_is_still_in_the_safe(self):
        self.days.take("SAFE-0", "Close", CLERK)
        self.banks.before(cof.B_HANDED)
        b = self.s.own[cof.BANK]["BANK-PREP"]                     # 222.00, dated today, not handed over
        self.banks.take("BANK-PREP", "Check", AREA)
        self.says()
        self.right()
        self.assertEqual(self.says("banking", name="BANK-PREP"), "This banking is at Area manager checked. To work it out "
                                                                "again, have it sent back to Prepared first (a step in Actions).")
        self.assertEqual(self.banks.offered("BANK-PREP", CLERK), {})        # Hand over still needs its own checks
        b.update(worked_out_by="x", crew_name="J", crew_id="1", handed_over_at="17:00", receipt="r")
        self.banks.take("BANK-PREP", "Hand over", CLERK)
        self.says()
        self.assertEqual(self.safe()["expected"], 54128.0)        # 54,350 less the 222 handed over now

    def test_b3_a_cancelled_banking_moved_on_is_never_expected(self):
        self.s.own[cof.BANK].pop("BANK-PREP")
        self.yesterday.update(to_bank=30000.0)
        self.days.take("SAFE-0", "Close", CLERK)
        self.banks.after(cof.B_CANC)
        for n, amount in (("BANK-A", 500.0), ("BANK-B", 0.0)):
            self.s.record(cof.BANK, n, store=self.s.store, safe_day="SAFE-0", workflow_state=cof.B_PREP, prepared=amount,
                          **{cof.MARK: None})
        self.s.own[cof.BANK].pop("BANK-0")
        self.banks.take("BANK-A", "Cancel", CLERK)
        self.banks.take("BANK-A", "File", AREA)
        self.says("banking", name="BANK-B")
        self.assertEqual(self.s.own[cof.BANK]["BANK-B"]["expected"], 30000.0)

    def test_b4_a_banking_of_a_day_still_waiting_is_not_worked_out(self):
        self.days.before(cof.S_CLOSED)
        self.days.take("SAFE-0", "Check", AREA)
        self.s.record(cof.BANK, "BANK-N", store=self.s.store, safe_day="SAFE-0", workflow_state=cof.B_PREP, **{cof.MARK: None})
        self.assertEqual(self.says("banking", name="BANK-N"), app.SAFE_OPEN.format("SAFE-0"))

    # ── the review and the audit ──
    def test_r1_a_review_in_a_retailers_state_is_never_made_twice(self):
        self.days.take("SAFE-0", "Close", CLERK)
        self.says()
        made = {r["close"]: n for n, r in self.s.own[cof.REV].items()}
        for state in (CHECKED, AFTER):
            self.s.own[cof.REV][made["OPE-2-CL"]]["workflow_state"] = state
            self.says()
            self.assertEqual(len(self.s.own[cof.REV]), 3)         # yesterday's, and one a close

    def test_r2_treasurys_list_shows_a_review_until_it_is_accepted(self):
        with open(os.path.join(ROOT, "manifest.json")) as f:
            (report,) = [r for r in json.load(f)["reports"] if r["name"] == "PP COF Reviews for treasury"]
        for t in self.revs.steps:                                  # another role accepts, too
            t["allowed"] = AREA if t["allowed"] == TREASURY else t["allowed"]
        self.revs.before(cof.R_ACC).after(cof.R_ACC)
        self.s.record(cof.REV, "R", route="Treasury", workflow_state=cof.R_OPEN, **{cof.MARK: None})
        listed = lambda: bool(self.s.rows(cof.REV, ["name"], report["filters"]))
        self.assertTrue(listed())
        self.revs.take("R", "Send to treasury", MANAGER)
        self.assertTrue(listed())
        self.revs.take("R", "Check", AREA)
        self.assertTrue(listed())                                 # it dropped off the list there before
        self.revs.take("R", "Accept", AREA)
        self.assertFalse(listed())
        self.revs.take("R", "File", AREA)
        self.assertFalse(listed())

    def test_a1_the_audit_of_a_day_moved_on_since_it_closed_keeps_its_figure(self):
        d = self.safe()
        d.update(workflow_state=AFTER, expected=54000.0, **{cof.MARK: "Closed"})     # not what a work-out gives now
        self.days.take("SAFE-0", "Close", CLERK)
        self.s.record(cof.AUDIT, "A", store=self.s.store, date=T.DAY, safe_counted=54000.0)
        self.assertIn("The safe adds up", self.says("audit", name="A"))
        self.assertEqual(self.s.own[cof.AUDIT]["A"]["safe_expected"], 54000.0)


if __name__ == "__main__":
    unittest.main()
