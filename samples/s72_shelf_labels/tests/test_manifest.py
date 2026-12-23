"""S72's manifest: the kit's copy of the site's checker takes it whole; the one field and its mark are the service's; the
app's user reads what the pass reads and makes label lists only; the store's role reads and prints them.

    python3 -m unittest discover -s samples/s72_shelf_labels/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import slp  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_slp", slp.PREFIX))
        self.assertNotIn("doctypes", self.m)                  # the lists are the engine's own: no record type added

    def test_the_lists_field_is_the_services_and_never_copied_and_the_store_names_its_label_format(self):
        f, fmt = self.m["custom_fields"]
        self.assertEqual((f["dt"], f["fieldname"], f["fieldtype"], f["read_only"], f["no_copy"]),
                         (slp.LIST, slp.FIELD, "Datetime", 1, 1))
        self.assertEqual((fmt["dt"], fmt["fieldname"], fmt["fieldtype"], fmt["options"]),
                         ("Warehouse", slp.FORMAT_FIELD, "Link", "Thermal Label"))

    def test_the_mark_shows_the_apps_lists(self):
        (mark,) = self.m["list_marks"]
        self.assertEqual((mark["record_type"], mark["label"], mark["conditions"]),
                         (slp.LIST, "Price changes", [{"field": slp.FIELD, "operator": "is set", "value": ""}]))

    def test_the_label_list_shows_each_lists_store(self):
        # the engine's own Store field, not on its list by itself; the app changes nothing else of the retailer's
        self.assertEqual(self.m["property_setters"], [
            {"doc_type": slp.LIST, "field_name": "warehouse", "property": "in_list_view", "value": 1,
             "property_type": "Check"}])

    def test_the_role_people_are_given_has_a_plain_name(self):
        (en,) = self.m["translations"]
        self.assertEqual((en["language"], en["words"][slp.LABELS]), ("en", "Labels"))
        for text in (self.m["title"], self.m["description"]):          # no code name where a person reads
            self.assertNotIn(self.m["prefix"], text)

    def test_the_apps_user_reads_what_the_pass_reads_and_only_makes_label_lists(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        for d in ("Warehouse", "POS Profile", "Item", "Item Price", "Bin", "Thermal Label", "System Settings"):
            self.assertEqual(rights[(d, slp.INTEGRATION)], ["read"], d)
        self.assertEqual(rights[(slp.LIST, slp.INTEGRATION)], ["read", "create"])
        self.assertFalse({d for d, r in rights if r == slp.INTEGRATION} & {"Customer", "POS Invoice", "Sales Invoice"})

    def test_the_stores_role_reads_and_prints_the_lists_and_sees_their_links(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        self.assertEqual(rights[(slp.LIST, slp.LABELS)], ["read", "print"])
        self.assertEqual((rights[("Warehouse", slp.LABELS)], rights[("Thermal Label", slp.LABELS)]),
                         (["select"], ["select"]))

    def test_the_feed_registration_only_makes_the_apps_user(self):
        # it follows a record type saved now and then (label formats), never the busy label list: events nobody reads
        # would pile up on the retailer's site
        self.assertEqual([(r["events"], r["reads_events"]) for r in self.m["registered_applications"]],
                         [(["Thermal Label"], False)])
        self.assertEqual(self.m.get("extension_subscriptions", []), [])

    def test_the_function_runs_every_hour(self):
        with open(os.path.join(SAMPLE, "app.json"), encoding="utf-8") as f:
            a = json.load(f)
        self.assertEqual((a["runs"], a["schedule"]), ("function", {"pass": "rate(1 hour)"}))


if __name__ == "__main__":
    unittest.main()
