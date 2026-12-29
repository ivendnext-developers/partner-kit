"""S78's manifest: the kit's copy of the site's checker takes it whole; the due record holds what the service writes; the
reminder holds no item; the workflow gives the service its moves and the staff one step; the app's user only reads the
retailer's records.

    python3 -m unittest discover -s samples/s78_repeat_reminders/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
from standin import rpt  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        rpt.use_prefix("PP RPT")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.due = {f["fieldname"]: f for f in self.types[rpt.DUE]["fields"]}
        self.rem = {f["fieldname"]: f for f in self.types[rpt.REMINDER]["fields"]}
        self.wf = self.m["workflows"][0]

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_rpt", rpt.PREFIX))
        self.assertEqual([c["fieldname"] for c in self.m["custom_fields"]], [rpt.field()])

    def test_the_due_record_holds_what_the_service_writes_all_read_only(self):
        written = {*rpt.DUE_FIELDS, rpt.SAID_NO} - {"name", "workflow_state"}
        self.assertTrue(written <= set(self.due), written - set(self.due))
        self.assertTrue(all(f.get("read_only") for f in self.due.values() if not f["fieldtype"].endswith(" Break")))
        self.assertEqual(self.due["closed_why"]["options"].split("\n")[1:], [rpt.LAPSED, rpt.RETURNED, rpt.CHANGED, rpt.WALK_IN])
        self.assertEqual(self.due["reminder"]["options"], rpt.REMINDER)

    def test_the_reminder_holds_no_item_so_no_message_can_name_one(self):
        self.assertTrue({"customer", "store", "store_name", "date", "mobile", "email", "channels"} <= set(self.rem))
        self.assertEqual(self.rem["store_name"]["fetch_from"], "store.warehouse_name")
        for f in self.rem.values():
            self.assertNotIn("item", f["fieldname"])
            self.assertNotIn(f.get("options"), ("Item", "Item Group", rpt.DUE, "POS Invoice"))
            self.assertNotIn("item.", f.get("fetch_from") or "")

    def test_the_workflow_gives_the_staff_only_done_and_the_service_every_other_move(self):
        states = {s["state"] for s in self.wf["states"]}
        self.assertEqual(states, {rpt.WAITING, rpt.DUE_STATE, rpt.DONE, rpt.CLOSED})
        staff = [(t["state"], t["next_state"]) for t in self.wf["transitions"] if t["allowed"] == rpt.STAFF]
        self.assertEqual(staff, [(rpt.DUE_STATE, rpt.DONE)])
        svc = {(t["state"], t["next_state"]) for t in self.wf["transitions"] if t["allowed"] == rpt.INTEGRATION}
        self.assertEqual(svc, {(rpt.WAITING, rpt.DUE_STATE), (rpt.DUE_STATE, rpt.WAITING), (rpt.DONE, rpt.WAITING),
                               (rpt.CLOSED, rpt.WAITING), (rpt.WAITING, rpt.CLOSED), (rpt.DUE_STATE, rpt.CLOSED),
                               (rpt.DONE, rpt.CLOSED)})
        for t in self.wf["transitions"]:            # 0.2.0: no person is offered a service step, the Administrator included
            if t["allowed"] == rpt.INTEGRATION:
                self.assertEqual(t.get("condition"), f'doc.checked_move == "{rpt.STEPS[t["next_state"]]}" and '
                                 '(doc.modified_by or "").lower().endswith(("@integration.example", "@integration.invalid"))')
            else:
                self.assertEqual((t["action"], t.get("condition")), ("PP RPT Done", None))
        acts = {(t["state"], t["action"]) for t in self.wf["transitions"]}
        self.assertEqual(len(acts), len(self.wf["transitions"]))          # no two steps leave a state by one action
        ids = {s["workflow_builder_id"] for s in self.wf["states"]} | {t["workflow_builder_id"] for t in self.wf["transitions"]}
        self.assertEqual(ids, {d["id"] for d in self.wf["workflow_data"]})

    def test_the_apps_user_reads_the_retailers_records_and_writes_only_its_own(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        mine = {d for d, r in rights if r == rpt.INTEGRATION}
        self.assertEqual(mine, {"POS Invoice", "POS Profile", "Warehouse", "Customer", "Item", "System Settings"})
        self.assertTrue(all(v == ["read"] for (d, r), v in rights.items() if r == rpt.INTEGRATION))
        self.assertTrue(all(v == ["select"] for (d, r), v in rights.items() if r == rpt.STAFF))
        staff = {p["role"]: p for p in self.types[rpt.REMINDER]["permissions"]}[rpt.STAFF]
        self.assertEqual((staff["read"], staff["write"], staff["create"]), (1, 0, 0))
        reg = self.m["registered_applications"][0]
        self.assertEqual((reg["reads_events"], len(reg["description"]) <= 140), (False, True))


    def test_every_record_type_role_state_and_step_has_a_plain_name_and_the_description_names_no_code(self):
        words = self.m["translations"][0]["words"]
        coded = [rpt.PREFIX, self.m["registered_applications"][0]["name"], *self.types, rpt.STAFF, rpt.INTEGRATION, *(s["state"] for s in self.wf["states"]),
                 *(t["action"] for t in self.wf["transitions"])]
        self.assertEqual([c for c in coded if not words.get(c) or rpt.PREFIX in words[c]], [])
        self.assertNotIn(rpt.PREFIX, self.m["description"])
        self.assertEqual((self.m["title"], words[rpt.DUE], words[rpt.REMINDER]), ("Refill reminders", "Refill due", "Refill reminder"))

    def test_the_mark_is_hidden_last_and_the_list_shows_the_items_name(self):
        f = self.types[rpt.DUE]["fields"]
        mark = f[-1]
        self.assertEqual((mark["fieldname"], mark["fieldtype"], mark["hidden"], mark["read_only"], mark["no_copy"]),
                         (rpt.MARK, "Data", 1, 1, 1))
        listed = [x["fieldname"] for x in f if x.get("in_list_view")]
        self.assertEqual(listed, ["phone", rpt.SAID_NO, "item_name", "due_on"])       # one more is cut off at the edge of a 1440 screen
        self.assertEqual(next(x for x in f if x["fieldname"] == "store")["in_standard_filter"], 1)
        self.assertEqual([x.get("in_list_view") for x in f if x["fieldname"] in ("customer", "item")], [0, 0])


if __name__ == "__main__":
    unittest.main()
