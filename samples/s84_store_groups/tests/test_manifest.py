"""S84's manifest: the kit's copy of the site's checker takes it whole; the fields hold what the service reads and writes; who
may change a store group; one feed that follows all three record types; no code name is read by a person.

    python3 -m unittest discover -s samples/s84_store_groups/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import store_groups as sg  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        sg.use_prefix("PP GRP")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.types = {d["name"]: {f["fieldname"]: f for f in d["fields"]} for d in self.m["doctypes"]}
        self.added = {(f["dt"], f["fieldname"]): f for f in self.m["custom_fields"]}

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"], sorted(self.types)), ("pp_grp", sg.PREFIX, sorted([sg.GROUP, sg.GROUP_STORE, sg.CHOICE])))

    def test_the_fields_the_service_reads_and_writes(self):
        self.assertEqual(sorted(self.added), sorted([(sg.PROMOTION, sg.GROUPS), (sg.COUPON, sg.GROUPS), *((t, sg.MARK) for t in sg.ROW.values())]))
        for dt in sg.RECORDS:
            f = self.added[(dt, sg.GROUPS)]
            self.assertEqual((f["fieldtype"], f["options"], f["label"]), ("Table MultiSelect", sg.CHOICE, "Store groups"))
            self.assertEqual(f["insert_after"], "applicability_section")          # above the stores: its help says "listed below"
        for t in sg.ROW.values():
            f = self.added[(t, sg.MARK)]
            self.assertEqual((f["fieldtype"], f["options"], f["read_only"], f["in_list_view"], f.get("no_copy")), ("Link", "Warehouse", 1, 1, None))
        g = self.types[sg.GROUP]
        self.assertEqual((g["could_not_update"]["depends_on"], g["could_not_update"].get("in_list_view")), ("eval:doc.could_not_update", None))
        self.assertEqual((g["stores"]["options"], g["stores"]["reqd"], g["could_not_update"]["read_only"]), (sg.GROUP_STORE, 1, 1))

    def test_the_choice_and_the_store_show_in_their_lists(self):
        self.assertTrue(self.types[sg.CHOICE]["store_group"]["in_list_view"] and self.types[sg.GROUP_STORE]["store"]["in_list_view"])

    def test_the_groups_store_keeps_a_managers_fence_and_the_mark_does_not(self):
        self.assertNotIn("ignore_user_permissions", self.types[sg.GROUP_STORE]["store"])
        self.assertEqual({self.added[(t, sg.MARK)].get("ignore_user_permissions") for t in sg.ROW.values()}, {1})

    def test_who_may_change_a_store_group_and_what_the_service_may_write(self):
        d = next(d for d in self.m["doctypes"] if d["name"] == sg.GROUP)
        self.assertEqual({p["role"] for p in d["permissions"] if p.get("write")}, {"System Manager", "Retail Manager", "PP GRP Integration"})
        self.assertEqual([p for p in d["permissions"] if p["role"] == "PP GRP Integration"], [{"role": "PP GRP Integration", "read": 1, "write": 1}])
        self.assertEqual(self.m["role_rights"], [{"doctype": dt, "role": "PP GRP Integration", "rights": ["read", "write"]} for dt in sg.RECORDS])

    def test_one_feed_follows_all_three_record_types(self):
        feed, = self.m["registered_applications"]
        self.assertEqual(feed["events"], [*sg.RECORDS, sg.GROUP])
        self.assertNotIn("reads_events", feed)
        self.assertLessEqual(len(feed["description"]), 140)

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        self.assertEqual(words["PP GRP"], self.m["title"])
        self.assertLessEqual({*self.types, "PP GRP Integration", self.m["registered_applications"][0]["name"]}, set(words))
        self.assertEqual(words[sg.GROUP], "Store Group")
        said = [self.m["description"], *(f.get("description", "") for t in self.types.values() for f in t.values()), *(f["description"] for f in self.added.values()), *words.values()]
        self.assertFalse([s for s in said if "PP GRP" in s])

    def test_the_help_keeps_its_facts(self):
        for dt, start in ((sg.PROMOTION, "The promotion runs at "), (sg.COUPON, "The coupon is taken at ")):
            says = self.added[(dt, sg.GROUPS)]["description"]
            self.assertTrue(says.startswith("Pick the groups here, and add one of their stores to Applicable Source below before the first save"))    # iVendNext refuses a save with no store
            self.assertIn(start, says)
            for fact in ("delete the ones you do not want", "within a few minutes", "comes back",
                         "Take all groups off", "after 15 minutes", "Could not update"):
                self.assertIn(fact, says)


if __name__ == "__main__":
    unittest.main()
