"""S66 0.2.0's laptop tests: certification and findings as workflows. A supervisor certifies a run with the run's own
*Certify* step, offered only while no required item lacks an answer (the step's condition reads the rows: the same rule
as ``tsk.missing``); a finding is resolved or cancelled with its own steps, and the service's pass takes *Resolve* with
the app's role. Each state writes the typed *Status* the service, the Desk action, the report and the overdue e-mail
read. The listed service entries, the feed and the Desk action are unchanged, so an update keeps them on.

    python3 -m unittest discover -s samples/s66_store_tasks/tests -p 'test_*.py'
"""
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import tsk  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
P = MANIFEST["prefix"]
WF = {w["document_type"]: w for w in MANIFEST["workflows"]}
# the listed copy's (0.1.2) services, feed and Desk action: an update compares each whole, and a changed service is
# switched off with its consent cleared for every updating retailer. Never edit these.
LISTED = json.loads('{"desk_actions": [{"conditions": [{"field": "status", "operator": "=", "value": "Open"}], "label": "Answer this checklist", "on_draft": 1, "on_submitted": 0, "placement": "form", "record_type": "PP TSK Run", "roles": ["Desk User"], "send_fields": "name", "service": "door"}], "extension_subscriptions": [{"endpoint_url": "https://host.docker.internal:8125/tsk/run/", "key": "run", "label": "Checklists", "page_placement": "Desk page", "page_returns_message": 0, "page_returns_sale_attributes": 0, "page_roles": ["Desk User"], "page_send_sale": 0, "page_send_user": 1, "point": "page"}, {"endpoint_url": "https://host.docker.internal:8125/tsk/certify/", "key": "certify", "label": "Certify checklists", "page_placement": "Desk page", "page_returns_message": 0, "page_returns_sale_attributes": 0, "page_roles": ["PP TSK Supervisor"], "page_send_sale": 0, "page_send_user": 1, "point": "page"}, {"endpoint_url": "https://host.docker.internal:8125/tsk/door", "key": "door", "label": "Answer this checklist", "point": "desk_action", "timeout_seconds": 5}], "registered_applications": [{"description": "the store tasks service reads the templates and stores and writes the runs and findings as this user", "events": ["PP TSK Template"], "name": "PP TSK Store tasks feed", "reads_events": false}]}')


def condition_holds(cond, rows):
    """The step's condition as the site evaluates it: on the run, its rows as records (Required is 0 or 1 there)."""
    doc = SimpleNamespace(answers=[SimpleNamespace(**r) for r in rows])
    return bool(eval(cond, {"__builtins__": {}}, {"doc": doc}))


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        tsk.use_prefix(P)

    def test_certify_is_offered_only_when_no_required_item_lacks_its_answer(self):
        steps = WF[f"{P} Run"]["transitions"]
        # the supervisor's step, and the same step for the app's role: the pass puts an updated retailer's old certified
        # runs in their state (into_steps); one step, one condition, one box in the Builder
        self.assertEqual({t["allowed"] for t in steps}, {f"{P} Supervisor", f"{P} Integration"})
        for step in steps:
            self.assertEqual((step["state"], step["action"], step["next_state"], step["condition"]),
                             (f"{P} Open", f"{P} Certify", f"{P} Certified", tsk.CERTIFY_CONDITION))
        self.assertEqual(len({t["workflow_builder_id"] for t in steps}), 1)
        step = steps[0]
        cases = [
            [{"required": 1, "result": ""}],
            [{"required": 1, "result": "In order"}],
            [{"required": 1, "result": "Finding"}, {"required": 0, "result": ""}],
            [{"required": 1, "result": "In order"}, {"required": 1, "result": ""}],
            [{"required": 0, "result": ""}, {"required": 0, "result": ""}],
        ]
        for rows in cases:      # the step's rule is the page's rule: a finding answers an item; an optional one may be blank
            self.assertEqual(condition_holds(step["condition"], rows), not tsk.missing(rows), rows)
        self.assertFalse(condition_holds(step["condition"], []))   # a run nobody opened has no rows yet: never certified empty

    def test_each_state_writes_the_typed_status(self):
        run = {s["state"]: (s["update_field"], s["update_value"]) for s in WF[f"{P} Run"]["states"]}
        self.assertEqual(run, {f"{P} Open": ("status", tsk.OPEN), f"{P} Certified": ("status", tsk.CERTIFIED)})
        found = {s["state"]: (s["update_field"], s["update_value"]) for s in WF[f"{P} Finding"]["states"]}
        self.assertEqual(found, {f"{P} Open": ("status", tsk.F_OPEN), f"{P} Resolved": ("status", tsk.F_RESOLVED),
                                 f"{P} Cancelled": ("status", tsk.F_CANCELLED)})
        self.assertEqual(f"{P} Resolved", tsk.FINDING_RESOLVED)
        self.assertEqual(f"{P} Certified", tsk.RUN_CERTIFIED)

    def test_in_desk_a_certified_run_is_edited_by_a_system_manager_only(self):
        st = {s["state"]: s["allow_edit"] for s in WF[f"{P} Run"]["states"]}
        self.assertEqual(st[f"{P} Certified"], "System Manager")   # so its last save is the Certify step: Certified by reads it

    def test_the_pass_may_resolve_and_a_supervisor_resolves_or_cancels(self):
        steps = {(t["action"], t["allowed"]) for t in WF[f"{P} Finding"]["transitions"]}
        self.assertEqual(steps, {(f"{P} Resolve", f"{P} Supervisor"), (f"{P} Resolve", f"{P} Integration"),
                                 (f"{P} Cancel", f"{P} Supervisor"), (f"{P} Cancel", f"{P} Integration")})
        resolve = [t for t in WF[f"{P} Finding"]["transitions"] if t["action"] == f"{P} Resolve"]
        self.assertEqual(len({t["workflow_builder_id"] for t in resolve}), 1)   # one step, two roles: one box in the Builder

    def test_the_services_the_feed_and_the_desk_action_are_as_listed(self):
        # 0.3.0 ADDS one page, Checklists on iVendNext Handheld (`handheld`): a new service asks for consent once, while
        # every listed one stays byte for byte as listed, so an update keeps it on
        added = {"handheld"}
        for k, v in LISTED.items():
            got = MANIFEST[k]
            if k == "extension_subscriptions":
                got = [s for s in got if s["key"] not in added]
                self.assertEqual({s["key"] for s in MANIFEST[k]} - {s["key"] for s in v}, added)
            self.assertEqual(got, v, k)

    def test_the_overdue_mail_and_the_empty_certified_fields(self):
        (n,) = MANIFEST["notifications"]
        self.assertIn("Actions, Resolve", n["message"])
        self.assertEqual(n["condition"], 'doc.status == "Open"')            # the Status the workflow keeps
        run = {f["fieldname"]: f for f in next(d for d in MANIFEST["doctypes"] if d["name"] == f"{P} Run")["fields"]}
        for f in ("certified_by", "certified_at"):
            self.assertEqual(run[f].get("depends_on"), "eval:doc.certified_by")


if __name__ == "__main__":
    unittest.main()
