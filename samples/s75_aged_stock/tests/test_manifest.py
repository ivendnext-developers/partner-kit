"""S75's manifest: the kit's copy of the site's checker takes it whole; the records hold what the service writes; the
review's workflow is the store's and head office's, never the service's; the action's Done is the owner's and the
service's; the overdue notice goes to the action's owner; the app's user drafts and never submits.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import ags  # noqa: E402
from site_rules import refusals  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        ags.use_prefix("PP AGS")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.dt = {d["name"]: d for d in self.m["doctypes"]}
        self.f = {n: {x["fieldname"]: x for x in d["fields"]} for n, d in self.dt.items()}
        self.wf = {w["document_type"]: w for w in self.m["workflows"]}

    def test_the_kits_copy_of_the_sites_checker_and_the_install_rules_take_it(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual(refusals(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_ags", ags.PREFIX))

    def test_the_records_hold_what_the_service_writes(self):
        self.assertTrue(set(ags.LINE_FIELDS + ags.DECIDED) <= set(self.f[ags.LINE]))
        a = {"store", "review", "line", "item", "treatment", "qty", "to_store", "action_owner", "act_by", "draft", "note",
             "done_note"}
        self.assertTrue(a <= set(self.f[ags.ACTION]), a - set(self.f[ags.ACTION]))
        self.assertEqual(self.f[ags.LINE]["treatment"]["options"].split("\n")[1:], list(ags.TREATMENTS))

    def test_a_transfer_to_another_store_opens_for_a_store_fenced_user(self):
        self.assertEqual([self.f[d]["to_store"].get("ignore_user_permissions") for d in (ags.LINE, ags.ACTION)], [1, 1])

    def test_the_review_is_the_store_and_head_office_not_the_service(self):
        steps = {(t["state"], t["action"]): t for t in self.wf[ags.REVIEW]["transitions"]}
        self.assertEqual({k: t["allowed"] for k, t in steps.items()},
                         {(ags.R_DRAFT, "PP AGS Propose"): ags.REVIEWER, (ags.R_PROPOSED, "PP AGS Approve"): ags.APPROVER,
                          (ags.R_PROPOSED, "PP AGS Send back"): ags.APPROVER, (ags.R_SENT_BACK, "PP AGS Propose"): ags.REVIEWER})
        self.assertEqual(steps[(ags.R_PROPOSED, "PP AGS Approve")]["allow_self_approval"], 0)
        cond = steps[(ags.R_DRAFT, "PP AGS Propose")]["condition"]
        self.assertIn("doc.lines", cond)
        self.assertNotIn(".db.", cond)                      # a condition reads the record's own fields and rows only

    def test_an_action_is_done_by_its_owner_or_the_service(self):
        done = [t["allowed"] for t in self.wf[ags.ACTION]["transitions"] if t["next_state"] == ags.A_DONE]
        self.assertEqual(sorted(done), sorted([ags.REVIEWER, ags.INTEGRATION]))

    def test_the_overdue_notice_goes_to_the_actions_owner_the_day_after(self):
        n = self.m["notifications"][0]
        self.assertEqual((n["document_type"], n["event"], n["date_changed"], n["days_in_advance"], n["recipients"]),
                         (ags.ACTION, "Days After", "act_by", 1, [{"receiver_by_document_field": "action_owner"}]))

    def test_the_apps_user_drafts_and_never_submits(self):
        rights = {(r.get("doctype") or r.get("report"), r["role"]): r.get("rights") for r in self.m["role_rights"]}
        self.assertEqual(rights[("Stock Entry", ags.INTEGRATION)], ["read", "create", "write"])     # no submit
        self.assertIn(("Stock Ageing", ags.INTEGRATION), rights)
        self.assertEqual([c["fieldname"] for c in self.m["custom_fields"]], [ags.field("reviewer"), ags.field("days")])


if __name__ == "__main__":
    unittest.main()
