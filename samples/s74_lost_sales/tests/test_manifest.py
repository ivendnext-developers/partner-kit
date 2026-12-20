"""S74's manifest: the run and its stores, the lines as their own records (a store-fenced user sees only their store's), the
fields only the service writes, no workflow, the button, the report, the help addresses and the app's role's reads.

    python3 -m unittest discover -s samples/s74_lost_sales/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
MANIFEST = os.path.join(SAMPLE, "manifest.json")
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service"), HERE]
import app  # noqa: E402
import lsr  # noqa: E402

sys.path.insert(0, os.path.join(SAMPLE, "..", "..", "tools", "manifest"))
from validate import validate  # noqa: E402

ROLE = "PP LSR Integration"
FEED = {"name": "PP LSR Lost sales feed",
        "description": "the lost sales service reads the till's Not today taps and the stores' stock and writes the run's lines as this user",
        "events": ["PP LSR Run"], "reads_events": False}
DOCS = "https://docs.ivendnext.com/docs/retail-extensions/lost-sales#"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(MANIFEST) as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.run = {f["fieldname"]: f for f in self.types[lsr.RUN]["fields"]}
        self.line = {f["fieldname"]: f for f in self.types[lsr.LINE]["fields"]}

    def test_the_kits_checker_passes_it(self):
        self.assertEqual(validate(self.m), [])

    def test_a_store_fenced_user_sees_only_their_stores_lines_but_opens_any_run(self):
        self.assertNotIn("istable", self.types[lsr.LINE])                     # each line its own record
        self.assertEqual(self.line["store"]["options"], "Warehouse")
        self.assertFalse(self.line["store"].get("ignore_user_permissions"))   # the fence applies to the line
        (store,) = self.types[lsr.STORE]["fields"]
        self.assertEqual((store["options"], store["ignore_user_permissions"]), ("Warehouse", 1))

    def test_every_field_the_service_writes_is_read_only_and_written_by_it_alone(self):
        line = lsr.lines("R", "S", {(datetime.date(2026, 12, 6), "I"): [1, 0]}, [], [])[0]
        self.assertEqual(set(line), {k for k, f in self.line.items() if f["fieldtype"] != "Column Break"})
        self.assertTrue(all(f.get("read_only") for f in self.line.values() if f["fieldtype"] != "Column Break"))
        for k in ("status", "stores_worked", "what_happened", "worked_out_at", "working_until"):
            self.assertTrue(self.run[k].get("read_only") and self.run[k].get("no_copy"), k)
        self.assertTrue(self.run["working_until"].get("hidden"))
        self.assertTrue(self.run["from_date"].get("no_copy") and self.run["to_date"].get("no_copy"))   # a copy: the last four weeks
        self.assertNotIn("Connections", self.run["what_happened"]["description"])
        self.assertFalse(self.run["stores"].get("read_only"))                 # the buyer names the stores
        self.assertFalse(any(self.run[k].get("reqd") for k in ("from_date", "to_date", "stores")))   # blank is a choice

    def test_a_run_being_worked_out_keeps_its_dates_and_stores(self):
        for k in ("from_date", "to_date", "stores"):
            self.assertEqual(self.run[k].get("read_only_depends_on"), "eval:doc.status!='Draft'", k)

    def test_from_says_what_a_named_to_does(self):
        self.assertTrue(self.run["from_date"]["description"].startswith(
            "Blank: the first day of the four whole weeks that end with To's week; with To blank too, the last four whole weeks."))

    def test_the_status_is_the_services_own_three_words_and_no_workflow_moves_it(self):
        self.assertEqual(self.run["status"]["options"].split("\n"), [lsr.DRAFT, lsr.WORKING, lsr.DONE])
        self.assertEqual(self.run["status"]["default"], lsr.DRAFT)
        self.assertNotIn("workflows", self.m)

    def test_buyers_make_runs_and_read_lines_and_the_app_writes_both(self):
        run = {p["role"]: sorted(k for k, v in p.items() if v == 1) for p in self.types[lsr.RUN]["permissions"]}
        line = {p["role"]: sorted(k for k, v in p.items() if v == 1) for p in self.types[lsr.LINE]["permissions"]}
        for buyer in ("Stock Manager", "Stock User"):
            self.assertTrue({"create", "read", "write", "report"} <= set(run[buyer]), buyer)
            self.assertTrue({"read", "report"} <= set(line[buyer]), buyer)
            self.assertFalse({"write", "create"} & set(line[buyer]), buyer)
        # a wrong run, and its lines, are removed by the buyer's manager; a buyer removes nothing
        self.assertTrue("delete" in run["Stock Manager"] and "delete" in line["Stock Manager"])
        self.assertFalse("delete" in run["Stock User"] or "delete" in line["Stock User"])
        self.assertEqual(run[ROLE], ["read", "write"])
        self.assertEqual(line[ROLE], ["create", "delete", "read", "write"])

    def test_the_install_gives_the_role_read_on_the_seven_it_reads_and_nothing_more(self):
        rights = {r["doctype"]: r["rights"] for r in self.m["role_rights"]}
        self.assertTrue(all(r["role"] == ROLE for r in self.m["role_rights"]))
        self.assertEqual(rights, {d: ["read"] for d in ("POS Invoice", "POS Opening Entry", "POS Profile", "Warehouse",
                                                         "Item", "Bin", "System Settings")})

    def test_one_button_for_the_buyers_on_a_run_sending_its_name(self):
        (b,) = self.m["desk_actions"]
        self.assertEqual((b["record_type"], b["label"], b["service"], b["send_fields"]),
                         (lsr.RUN, "Work out lost sales", "work", "name"))
        self.assertEqual(sorted(b["roles"]), ["Stock Manager", "Stock User", "System Manager"])
        self.assertNotIn("conditions", b)            # a Done run's press is answered in words, never hidden

    def test_the_service_entry_is_the_listed_one(self):
        # an update compares the whole entry: a changed one is switched off and its consent cleared for every retailer
        self.assertEqual(self.m["extension_subscriptions"],
                         [{"key": "work", "point": "desk_action", "label": "Lost sales",
                           "endpoint_url": "https://host.docker.internal:8125/lsr/work", "timeout_seconds": 10}])
        self.assertEqual(self.m["allowed_urls"], [self.m["extension_subscriptions"][0]["endpoint_url"]])
        self.assertEqual(app.SUB, "work")

    def test_one_report_on_the_lines(self):
        (r,) = self.m["reports"]
        self.assertEqual((r["name"], r["ref_doctype"], r["report_type"]),
                         ("PP LSR Lost sales by store and week", lsr.LINE, "Report Builder"))
        self.assertTrue(set(r["columns"]) <= set(self.line))
        self.assertEqual(self.m["translations"][0]["words"][r["name"]], "Lost sales by store and week")

    def test_each_record_type_opens_its_help_at_its_heading(self):
        setters = {p["doc_type"]: p for p in self.m["property_setters"]}
        self.assertEqual(set(setters), {lsr.RUN, lsr.LINE})
        for p in setters.values():
            self.assertEqual(p["property"], "documentation")
            self.assertTrue(p["value"].startswith(DOCS), p["value"])

    def test_the_run_is_found_as_lost_sales(self):
        self.assertEqual(self.m["translations"][0]["words"][lsr.RUN], "Lost sales")
        # no Connections link to the lines: the install makes the run before the line type exists (bench, 16 Dec)
        self.assertNotIn("links", self.types[lsr.RUN])

    def test_the_feed_registration_is_frozen(self):
        self.assertEqual(self.m["registered_applications"], [FEED])


if __name__ == "__main__":
    unittest.main()
