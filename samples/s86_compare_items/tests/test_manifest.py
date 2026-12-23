"""S86's manifest: the kit's copy of the site's checker takes it whole; one till key, sent no user and no sale; one box on
the Item; the app's own role may read what the service reads and no more.

    python3 -m unittest discover -s samples/s86_compare_items/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service"), os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import app  # noqa: E402
import cmp  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        cmp.use_prefix("PP CMP")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"], self.m["title"]), (cmp.APP_ID, cmp.PREFIX, "Compare items"))

    def test_one_till_key_that_is_sent_no_user_and_no_sale(self):
        (page,) = self.m["extension_subscriptions"]
        self.assertEqual((page["key"], page["point"], page["label"], page["page_placement"]), (app.SUB, "page", "Compare", "Till key"))
        for k in ("page_send_user", "page_send_sale", "page_returns_message", "page_returns_sale_attributes"):
            self.assertEqual(page[k], 0, k)                      # so it opens with nothing rung up
        self.assertTrue(page["endpoint_url"].endswith(app.PAGE + "/"))

    def test_one_box_on_the_item_in_a_section_that_opens_with_the_form(self):
        section, box = self.m["custom_fields"]                  # Description, the section after it, opens folded
        self.assertEqual((section["fieldtype"], section["insert_after"], box["insert_after"]), ("Section Break", "allowed_companies", section["fieldname"]))
        self.assertFalse(section.get("collapsible"))
        self.assertEqual((box["dt"], box["fieldname"], box["fieldtype"], box["label"]), ("Item", cmp.DETAILS, "Small Text", "Details to compare"))
        self.assertIn("Screen size: 6.1 in", box["description"])

    def test_the_apps_role_may_read_what_the_service_reads_and_no_more(self):
        rights = {r.get("doctype") or r["report"]: r.get("rights") for r in self.m["role_rights"]}
        self.assertEqual(rights, {"Item": ["read", "report"], "Item Alternative": ["read"], "Bin": ["read"], app.STOCK_REPORT: None})
        self.assertEqual({r["role"] for r in self.m["role_rights"]}, {f"{cmp.PREFIX} Integration"})
        for kind in ("doctypes", "reports", "workflows", "notifications", "workspaces"):
            self.assertFalse(self.m.get(kind), kind)

    def test_no_person_reads_a_code_name(self):
        words = self.m["translations"][0]["words"]
        self.assertEqual(words[cmp.PREFIX], "Compare items")
        for name in [r["name"] for r in self.m["registered_applications"]] + [r["role"] for r in self.m["role_rights"]]:
            self.assertIn(name, words)
        self.assertNotIn(cmp.PREFIX, self.m["description"])


if __name__ == "__main__":
    unittest.main()
