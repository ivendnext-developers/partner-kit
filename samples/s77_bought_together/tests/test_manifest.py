"""S77's manifest: the kit's copy of the site's checker takes it whole; the records hold what the service writes; the
workflow gives the merchandiser Accept and Reject and the service its two moves; the merchandisers hear once when a
count made suggestions; the app's user reads the till's sales and writes only an item's companion rows beside its own
records.

    python3 -m unittest discover -s samples/s77_bought_together/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import btg  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        btg.use_prefix("PP BTG")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.fields = {n: {f["fieldname"]: f for f in d["fields"]} for n, d in self.types.items()}
        self.wf = self.m["workflows"][0]

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_btg", btg.PREFIX))
        self.assertEqual(sorted(self.types), sorted([btg.SUGGESTION, btg.TALLY, btg.TALLY_LINE, btg.RUN]))

    def test_the_planning_page_lists_the_suggestions_with_how_many_wait_for_a_decision(self):
        self.assertEqual(self.m["planning_screens"], [{"kind": "doctype", "name": btg.SUGGESTION, "line": {
            "number_card": "PP BTG Suggestions to decide", "text": "Suggestions to decide: {0}"}}])
        self.assertTrue(self.types[btg.SUGGESTION].get("description"))          # what its box says while none waits
        self.assertEqual([(c["name"], c["document_type"], c["function"], c["filters"]) for c in self.m["number_cards"]],
                         [("PP BTG Suggestions to decide", btg.SUGGESTION, "Count", [["workflow_state", "=", btg.SUGGESTED]])])

    def test_the_records_hold_what_the_service_writes(self):
        sugg = set(self.fields[btg.SUGGESTION])
        self.assertTrue({"main_item", "companion", "why_not", *btg.FIGURES} <= sugg)
        self.assertTrue({"main_item", "week", "baskets", "counted_to", "lines"} <= set(self.fields[btg.TALLY]))
        self.assertEqual(self.fields[btg.TALLY]["lines"]["options"], btg.TALLY_LINE)
        self.assertEqual(set(self.fields[btg.TALLY_LINE]), {"companion", "together"})
        self.assertTrue({"started", "read_from", "read_to", "baskets", "tallies", "suggested", "status", "note"}
                        <= set(self.fields[btg.RUN]))
        self.assertEqual(self.fields[btg.RUN]["status"]["options"].split("\n"), [btg.DONE, btg.FAILED])
        for t in self.fields.values():
            self.assertTrue(all(f.get("read_only") for f in t.values() if f["fieldtype"] != "Column Break"))

    def test_the_workflow_gives_the_merchandiser_the_yes_and_the_service_its_two_moves(self):
        self.assertEqual([s["state"] for s in self.wf["states"]],
                         [btg.SUGGESTED, btg.ACCEPTED, btg.OFFERED, btg.REJECTED, btg.NOT_ADDED])
        moves = {(t["state"], t["next_state"]): t["allowed"] for t in self.wf["transitions"]}
        self.assertEqual(moves, {(btg.SUGGESTED, btg.ACCEPTED): btg.MERCHANDISER, (btg.SUGGESTED, btg.REJECTED): btg.MERCHANDISER,
                                 (btg.REJECTED, btg.SUGGESTED): btg.MERCHANDISER, (btg.NOT_ADDED, btg.ACCEPTED): btg.MERCHANDISER,
                                 (btg.ACCEPTED, btg.OFFERED): btg.INTEGRATION, (btg.ACCEPTED, btg.NOT_ADDED): btg.INTEGRATION})
        self.assertTrue(self.wf["workflow_data"] and all(t.get("workflow_builder_id") for t in self.wf["transitions"]))
        self.assertEqual(self.wf["states"][0]["allow_edit"], btg.MERCHANDISER)

    def test_the_services_two_steps_need_its_mark_and_its_own_save(self):
        """0.2.0: the Administrator holds every role, so a step allowed to the app's role with no condition is offered
        to them; each of the service's steps needs the mark it writes and the suggestion last saved by an installed
        app's own user (a person who saves it becomes its last saver). The merchandiser's steps take none."""
        app_user = '(doc.modified_by or "").lower().endswith(("@integration.example", "@integration.invalid"))'
        conds = {t["action"]: t.get("condition") for t in self.wf["transitions"]}
        self.assertEqual(conds, {f"{btg.PREFIX} Accept": None, f"{btg.PREFIX} Reject": None,
                                 f"{btg.PREFIX} Suggest again": None,
                                 f"{btg.PREFIX} Added": f'doc.checked_move == "Added" and {app_user}',
                                 f"{btg.PREFIX} Refused": f'doc.checked_move == "Refused" and {app_user}'})
        f = self.fields[btg.SUGGESTION]["checked_move"]
        self.assertEqual((f["fieldtype"], f.get("hidden"), f.get("read_only"), f.get("no_copy")), ("Data", 1, 1, 1))
        self.assertEqual(list(self.fields[btg.SUGGESTION])[-1], "checked_move")    # last, where an update adds it

    def test_no_two_steps_leave_one_state_by_one_action(self):
        seen = [(t["state"], t["action"]) for t in self.wf["transitions"]]
        self.assertEqual(len(seen), len(set(seen)))

    def test_the_merchandisers_hear_once_when_a_count_made_suggestions(self):
        n, = self.m["notifications"]
        self.assertEqual((n["document_type"], n["event"], n["condition"], n["recipients"]),
                         (btg.RUN, "New", 'doc.status == "Done" and doc.suggested > 0',
                          [{"receiver_by_role": btg.MERCHANDISER}]))
        self.assertLessEqual(len(n["subject"]), 140)
        self.assertIn("the list's Status column", n["message"])              # the column's own name on the list
        self.assertNotIn("Workflow State", n["message"])

    def test_the_field_on_item_group_is_the_services(self):
        self.assertEqual([(c["dt"], c["fieldname"], c["fieldtype"]) for c in self.m["custom_fields"]],
                         [("Item Group", btg.field("main"), "Check")])

    def test_the_apps_user_reads_the_till_and_writes_only_items_beside_its_own_records(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        self.assertEqual(rights, {("POS Invoice", btg.INTEGRATION): ["read"], ("Item", btg.INTEGRATION): ["read", "write"],
                                  ("Item Group", btg.INTEGRATION): ["read"], ("System Settings", btg.INTEGRATION): ["read"],
                                  ("Item", btg.MERCHANDISER): ["select"]})
        perms = {n: {p["role"]: p for p in d.get("permissions") or []} for n, d in self.types.items()}
        crud = ("read", "write", "create", "delete")
        self.assertEqual([perms[btg.SUGGESTION][btg.MERCHANDISER][k] for k in crud], [1, 1, 0, 0])
        self.assertEqual([perms[btg.SUGGESTION][btg.INTEGRATION][k] for k in crud], [1, 1, 1, 0])
        self.assertEqual([perms[btg.TALLY][btg.INTEGRATION][k] for k in crud], [1, 1, 1, 1])
        self.assertNotIn(btg.MERCHANDISER, perms[btg.TALLY])
        self.assertEqual([perms[btg.RUN][btg.MERCHANDISER][k] for k in crud], [1, 0, 0, 0])
        self.assertEqual([perms[btg.RUN][btg.INTEGRATION][k] for k in crud], [1, 0, 1, 1])

    def test_the_feed_registration_only_makes_the_apps_user(self):
        self.assertEqual([(r["events"], r["reads_events"]) for r in self.m["registered_applications"]], [([btg.RUN], False)])
        self.assertLessEqual(len(self.m["registered_applications"][0]["description"]), 140)
        self.assertEqual(self.m.get("extension_subscriptions", []), [])

    def test_each_record_type_a_person_opens_has_its_help(self):
        docs = {p["doc_type"] for p in self.m["property_setters"] if p["property"] == "documentation"}
        self.assertEqual(docs, {btg.SUGGESTION, btg.TALLY, btg.RUN})


if __name__ == "__main__":
    unittest.main()
