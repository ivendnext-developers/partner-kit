"""S66's manifest: the kit's copy of the site's checker takes it whole; the names the service reads and writes are
the manifest's own; the two Desk pages send the user; the rights are what the service needs.

    python3 -m unittest discover -s samples/s66_store_tasks/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import tsk  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.fields = {n: {f["fieldname"]: f for f in d["fields"]} for n, d in self.types.items()}

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_tsk", tsk.PREFIX))

    def test_the_record_types_hold_what_the_service_reads_and_writes(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("svc", os.path.join(SAMPLE, "service", "app.py"))
        svc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(svc)
        answer = set(self.fields[tsk.ANSWER])
        self.assertTrue(set(svc.ROW_FIELDS) - {"name", "idx"} <= answer, set(svc.ROW_FIELDS) - answer)
        run = self.fields[tsk.RUN]
        for f in ("template", "store", "run_date", "due", "status", "score", "findings", "answers", "certified_by",
                  "certified_at", "note", "run_key"):
            self.assertIn(f, run)
        self.assertEqual(run["status"]["options"], "Open\nCertified")
        self.assertEqual(run["run_key"]["unique"], 1)
        self.assertEqual(self.fields[tsk.TEMPLATE]["items"]["options"], f"{tsk.PREFIX} Template Item")
        self.assertEqual(self.fields[tsk.TEMPLATE + " Item"]["kind"]["options"].split("\n"), list(tsk.KINDS))
        self.assertNotIn("reqd", self.fields[tsk.TEMPLATE]["items"])            # a template may be saved empty
        self.assertFalse(any(d.get("is_submittable") for d in self.types.values()))

    def test_the_fields_on_the_retailers_records_are_the_services(self):
        got = {(c["dt"], c["fieldname"]) for c in self.m["custom_fields"]}
        self.assertEqual(got, {("Warehouse", tsk.field("owner"))})
        finding = self.fields[tsk.FINDING_DT]
        for k in ("run", "row", "store", "template", "question", "answer", "photo", "answered_by", "answered_at",
                  "finding_owner", "due", "status", "action"):
            self.assertIn(k, finding)
        self.assertEqual(finding["status"]["options"].split("\n"), [tsk.F_OPEN, tsk.F_RESOLVED, tsk.F_CANCELLED])
        self.assertEqual(self.fields[tsk.ANSWER]["finding"]["fieldtype"], "Data")   # a link back would make a circle the install refuses

    def test_two_desk_pages_send_the_user_and_only_certify_is_limited(self):
        subs = {s["key"]: s for s in self.m["extension_subscriptions"]}
        door = subs.pop("door")              # 0.1.3: *Answer this checklist*, a button with a service of its own
        self.assertEqual((door["point"], door["endpoint_url"] in self.m["allowed_urls"]), ("desk_action", True))
        (a,) = self.m["desk_actions"]
        self.assertEqual((a["record_type"], a["label"], a["service"], a["send_fields"]),
                         (tsk.RUN, "Answer this checklist", "door", "name"))
        hh = subs.pop("handheld")            # 0.3.0: Checklists under Apps on iVendNext Handheld, the same page at /tsk/hh/
        self.assertEqual((hh["point"], hh["page_placement"], hh["page_roles"], hh["page_send_user"], hh["page_send_sale"]),
                         ("page", "Handheld page", [], 1, 0))
        self.assertEqual((hh["label"], hh["endpoint_url"]), (subs["run"]["label"], "https://host.docker.internal:8125/tsk/hh/"))
        self.assertIn(hh["endpoint_url"], self.m["allowed_urls"])     # its own route: one connection point per route
        self.assertEqual(set(subs), {"run", "certify"})
        run = {f["fieldname"]: f for d in self.m["doctypes"] if d["name"] == tsk.RUN for f in d["fields"]}
        self.assertIn("Answer this checklist", run["section_answers"]["description"])     # the re-walk of 14 Dec
        for s in subs.values():
            self.assertEqual((s["point"], s["page_placement"], s["page_send_user"], s["page_send_sale"]),
                             ("page", "Desk page", 1, 0))
            self.assertIn(s["endpoint_url"], self.m["allowed_urls"])
        self.assertEqual((subs["run"]["page_roles"], subs["certify"]["page_roles"]), (["Desk User"], [tsk.SUPERVISOR]))
        self.assertEqual(len({u.split("/tsk/")[0] for u in self.m["allowed_urls"]}), 1)      # one origin

    def test_the_shipped_records_are_three_templates_that_open_nowhere(self):
        recs = self.m["records"]
        self.assertTrue(all(r["doctype"] == tsk.TEMPLATE for r in recs))
        temps = [r for r in recs if r["doctype"] == tsk.TEMPLATE]
        self.assertEqual([t["name"] for t in temps], ["Pre-opening", "Close-down", "Promotion readiness"])
        self.assertTrue(all(t["values"]["every_day"] == 0 for t in temps))    # nothing opens until the retailer says
        kinds = {i["kind"] for t in temps for i in t["values"]["items"]}
        self.assertEqual(kinds, set(tsk.KINDS))

    def test_the_overdue_notice_goes_to_the_findings_owner_while_it_is_open(self):
        n = self.m["notifications"][0]
        self.assertEqual((n["document_type"], n["event"], n["date_changed"], n["days_in_advance"], n["condition"]),
                         (tsk.FINDING_DT, "Days After", "due", 1, 'doc.status == "Open"'))
        self.assertEqual(n["recipients"], [{"receiver_by_document_field": "finding_owner"}])

    def test_every_name_a_person_reads_is_plain_and_the_description_names_no_code(self):
        words = self.m["translations"][0]["words"]
        coded = [tsk.PREFIX, self.m["registered_applications"][0]["name"], *self.types, tsk.SUPERVISOR, f"{tsk.PREFIX} Integration",
                 *(r["name"] for r in self.m["reports"]), *(s["state"] for w in self.m["workflows"] for s in w["states"]),
                 *(t["action"] for w in self.m["workflows"] for t in w["transitions"])]
        self.assertEqual([c for c in coded if not words.get(c) or tsk.PREFIX in words[c]], [])
        self.assertNotIn(tsk.PREFIX, self.m["description"])
        self.assertEqual((self.m["title"], words[tsk.PREFIX], words[tsk.SUPERVISOR]),
                         ("Store checklists", "Store checklists", "Checklist supervisor"))

    def test_the_runs_answers_name_who_answered_not_their_login(self):
        a = self.fields[tsk.ANSWER]
        self.assertEqual((a["answered_by_name"]["label"], a["answered_by_name"]["fetch_from"], a["answered_by_name"]["in_list_view"]),
                         ("Answered by", "answered_by.full_name", 1))
        self.assertEqual(a["answered_by"]["in_list_view"], 0)      # an update takes a column off by a 0, never by a missing line
        f = self.fields[tsk.FINDING_DT]["answered_by_name"]
        self.assertEqual((f["label"], f["fetch_from"]), ("Answered by", "answered_by.full_name"))
        self.assertLessEqual(sum(f.get("columns") or 0 for f in a.values() if f.get("in_list_view")), 10)

    def test_the_rights_are_what_the_service_needs(self):
        rights = {(r["doctype"], r["role"]): set(r["rights"]) for r in self.m["role_rights"]}
        INT = f"{tsk.PREFIX} Integration"
        self.assertEqual(rights[("Warehouse", INT)], {"read"})
        self.assertEqual(rights[("System Settings", INT)], {"read"})
        self.assertNotIn(("Customer", INT), rights)


if __name__ == "__main__":
    unittest.main()
