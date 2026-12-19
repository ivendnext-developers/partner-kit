"""S71's manifest: the kit's copy of the site's checker takes it whole; the row holds what the service writes; the
notice fires once when a row turns silent; the app's user only reads the till's records.

    python3 -m unittest discover -s samples/s71_till_monitor/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import tem  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.status = self.m["doctypes"][0]
        self.fields = {f["fieldname"]: f for f in self.status["fields"]}

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"], self.status["name"]), ("pp_tem", tem.PREFIX, tem.STATUS))

    def test_the_row_holds_what_the_service_writes_and_is_named_by_its_device(self):
        self.assertTrue(set(tem.ROW_FIELDS) <= set(self.fields), set(tem.ROW_FIELDS) - set(self.fields))
        self.assertEqual(self.status["autoname"], "field:device")
        self.assertEqual((self.fields["device"]["unique"], self.fields["device"]["set_only_once"]), (1, 1))
        self.assertEqual(self.fields["attention"]["options"].split("\n"), list(tem.ATTENTION))
        self.assertEqual((self.status["sort_field"], self.status["sort_order"]), ("severity", "ASC"))
        self.assertFalse(any(f.get("reqd") for n, f in self.fields.items() if n != "device"))
        self.assertEqual(self.fields["kind"]["options"].split("\n"), [tem.TILL, tem.HANDHELD])     # 1.1

    def test_the_list_marks_follow_the_severity(self):
        marks = {m["label"]: m["conditions"][0]["value"] for m in self.m["list_marks"]}
        # five, the most a record type takes on the customers' release; an OK row's Status is blank
        self.assertEqual(marks, {a: str(i + 1) for i, a in enumerate(tem.ATTENTION[:5])})

    def test_the_list_keeps_room_for_unsent(self):
        """0.3: the Status column's mark names every state but OK (blank), so Attention is a filter and a form field,
        not a column."""
        listed = [n for n, f in self.fields.items() if f.get("in_list_view")]
        self.assertNotIn("attention", listed)
        self.assertIn("held_sales", listed)
        self.assertTrue(self.fields["attention"].get("in_standard_filter"))
        # said, not left out: an update keeps a property the new manifest omits, so an updated list kept the column
        self.assertEqual(self.fields["attention"]["in_list_view"], 0)
        # 0.3.1: Desk adds an ID column last and the list's right-hand area covers the last columns at 1440 pixels, so
        # what a person needs comes first and Kind (also a filter) last
        self.assertEqual(listed, ["device_label", "held_sales", "quiet_since", "store", "till", "kind"])

    def test_the_words_fit_a_handheld_row_too(self):
        """0.3: the help a Handheld's row shows is not the till's alone."""
        self.assertIn("Handheld", self.fields["at_risk"]["description"])
        self.assertNotIn("sales", self.fields["at_risk"]["label"].lower())
        self.assertIn("Handheld", self.m["custom_fields"][0]["description"])
        self.assertNotIn("goes silent", self.m["custom_fields"][0]["description"])
        self.assertIn("freed", self.fields["till"]["description"])

    def test_the_notice_fires_when_a_row_turns_at_risk_to_it_and_the_stores_person(self):
        n = self.m["notifications"][0]
        self.assertEqual((n["document_type"], n["event"], n["value_changed"], n["condition"]),
                         (tem.STATUS, "Value Change", "at_risk", "doc.at_risk == 1"))
        for part in ("{% if doc.till %}", "{% if doc.store %}", "{% if doc.day %}"):      # a blank never prints None
            self.assertIn(part, n["message"])
        self.assertIn("{% if doc.store %} at {{ doc.store }}{% endif %}", n["subject"])     # 0.3: a row may have no store
        self.assertEqual(n["recipients"], [{"receiver_by_role": tem.IT}, {"receiver_by_document_field": "alerts_to"}])

    def test_the_field_on_warehouse_is_the_services(self):
        self.assertEqual([(c["dt"], c["fieldname"], c["options"]) for c in self.m["custom_fields"]],
                         [("Warehouse", tem.field("alerts_to"), "User")])

    def test_the_apps_user_only_reads_the_tills_records(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        for d in ("Retail Device Trust", "POS Terminal", "POS Profile", "Warehouse", "POS Opening Entry",
                  "POS Closing Entry", "System Settings"):
            self.assertEqual(rights[(d, tem.INTEGRATION)], ["read"], d)
        self.assertNotIn(("Customer", tem.INTEGRATION), rights)
        perms = {p["role"]: p for p in self.status["permissions"]}
        self.assertEqual([perms[tem.INTEGRATION][k] for k in ("read", "write", "create", "delete")], [1, 1, 1, 1])
        self.assertEqual([perms[r]["write"] for r in (tem.IT, tem.STORE_ROLE)], [0, 0])

    def test_the_feed_registration_only_makes_the_apps_user(self):
        self.assertEqual([(r["events"], r["reads_events"]) for r in self.m["registered_applications"]],
                         [([tem.STATUS], False)])
        self.assertEqual(self.m.get("extension_subscriptions", []), [])


if __name__ == "__main__":
    unittest.main()
