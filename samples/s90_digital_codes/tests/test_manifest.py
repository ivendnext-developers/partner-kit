"""S90's manifest: the kit's copy of the site's checker takes it whole; who may read a code and who may change one; what the
service may write, level by level; the workflow; no code name is read by a person.

    python3 -m unittest discover -s samples/s90_digital_codes/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import digital_codes as dc  # noqa: E402
from validate import validate  # noqa: E402

MAN, REA, SVC, SM = "PP DGC Manager", "PP DGC Reader", "PP DGC Integration", "System Manager"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        dc.use_prefix("PP DGC")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.fields = {n: {f["fieldname"]: f for f in d["fields"]} for n, d in self.types.items()}

    def may(self, dt, role, level=0):
        return {k for p in self.types[dt]["permissions"] if p["role"] == role and p.get("permlevel", 0) == level for k, v in p.items() if v and k not in ("role", "permlevel")}

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual(set(self.types), {dc.BATCH, dc.CODE, dc.SALE, dc.REQUEST, dc.STOCK, dc.CHECK})

    def test_a_person_adds_codes_and_changes_none(self):
        self.assertEqual(self.may(dc.CODE, MAN), {"read", "create", "report", "import"})
        self.assertEqual(self.may(dc.CODE, MAN, 1), {"read"})
        self.assertEqual(self.may(dc.CODE, SM), {"read", "create", "delete", "report", "import"})
        self.assertEqual({p["role"] for p in self.types[dc.CODE]["permissions"] if p.get("write")}, {SVC})
        self.assertEqual({p["role"] for d in self.types.values() for p in d["permissions"] if p.get("export")}, set())
        self.assertTrue(self.types[dc.CODE]["allow_import"])
        for f in ("status", "line_key", "sale", "store", "issued_on"):
            self.assertEqual(self.fields[dc.CODE][f].get("permlevel"), 1)

    def test_finance_sees_no_code_and_no_request(self):
        self.assertEqual((self.may(dc.CODE, REA), self.may(dc.REQUEST, REA)), (set(), set()))
        for dt in (dc.BATCH, dc.STOCK, dc.SALE, dc.CHECK):
            self.assertEqual(self.may(dt, REA), {"read", "report"})
        self.assertNotIn("code", self.fields[dc.SALE])                               # a Code sale never holds a code

    def test_the_service_writes_each_level_it_fills_in_and_never_the_requests_mark(self):
        for dt in self.types:
            levels = {f.get("permlevel", 0) for f in self.fields[dt].values()}
            for level in levels - {0}:
                self.assertLessEqual({"read", "write"}, self.may(dt, SVC, level), dt)
        self.assertEqual(self.may(dc.REQUEST, SVC), {"read", "create"})
        self.assertNotIn("permlevel", self.fields[dc.REQUEST]["finished_as"])
        for dt in (dc.BATCH, dc.STOCK):                                              # where a person writes the record, the service's fields are not theirs
            self.assertEqual(self.may(dt, MAN, 1), {"read"})

    def test_what_the_service_may_read_of_the_retailers(self):
        self.assertEqual([(r["doctype"], r["rights"]) for r in self.m["role_rights"] if r["role"] == SVC], [(d, ["read"]) for d in ("POS Invoice", "Item", "POS Profile", "System Settings")])
        self.assertEqual({(r["doctype"], *r["rights"]) for r in self.m["role_rights"] if r["role"] != SVC}, {("Item", "select")})

    def test_a_line_has_one_code_sale_and_a_code_one_request(self):
        self.assertEqual([self.types[dt]["autoname"] for dt in (dc.SALE, dc.REQUEST, dc.STOCK)], ["format:{line_key}", "format:{digital_code}", "format:{item}"])
        self.assertTrue(self.fields[dc.SALE]["line_key"]["unique"] and self.fields[dc.CODE]["code"]["unique"])
        self.assertEqual({f for f, d in self.fields[dc.SALE].items() if d.get("reqd")}, {"line_key", "state"})       # a cancel may come first, with nothing else

    def test_the_workflow_leaves_its_mark_and_every_step_back_clears_it(self):
        flow, = self.m["workflows"]
        marks = {s["state"]: (s["update_field"], s.get("update_value")) for s in flow["states"]}
        self.assertEqual(marks, {"PP DGC Asked": ("finished_as", None), "PP DGC Blocked with the vendor": ("finished_as", dc.BLOCKED), "PP DGC Not blocked": ("finished_as", dc.NOT_BLOCKED)})
        self.assertEqual({t["next_state"] for t in flow["transitions"] if t["state"] != "PP DGC Asked"}, {"PP DGC Asked"})
        self.assertEqual({t["allowed"] for t in flow["transitions"]}, {MAN})          # none is the service's own, so none is offered to an administrator for it
        f = self.fields[dc.REQUEST]["finished_as"]
        self.assertEqual((f["hidden"], f["read_only"], f["no_copy"]), (1, 1, 1))
        ids = {x["id"] for x in flow["workflow_data"]}
        self.assertTrue({s["workflow_builder_id"] for s in flow["states"]} | {t["workflow_builder_id"] for t in flow["transitions"]} <= ids)

    def test_the_subscription(self):
        sub, = self.m["extension_subscriptions"]
        self.assertEqual((sub["point"], sub["label"], sub["settings"], sub["timeout_seconds"], sub["down_answer"]), ("fulfil", "Head office", {"item_field": "pp_dgc_sold_from_stock"}, 10, "wait"))
        tick, = self.m["custom_fields"]
        self.assertEqual((tick["dt"], tick["fieldname"], tick["fieldtype"], tick.get("read_roles"), tick.get("write_roles")), ("Item", "pp_dgc_sold_from_stock", "Check", None, None))

    def test_the_save_rules_words_and_sizes(self):
        for r in self.m["save_rules"]:
            self.assertLessEqual(len(r["message"]), 140)
        need = next(r for r in self.m["save_rules"] if r["kind"] == "required_when")
        self.assertEqual((need["field"], need["conditions"]), ("vendor_reference", [{"field": "finished_as", "operator": "=", "value": dc.BLOCKED}]))

    def test_no_notification_names_a_code(self):
        for n in self.m["notifications"]:
            self.assertEqual(n["channel"], "System Notification")
            self.assertFalse(any(w in n["subject"] + n["message"] for w in ("doc.code", "doc.serial", "doc.digital_code")))

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        self.assertEqual(words["PP DGC"], self.m["title"])
        flow, = self.m["workflows"]
        named = {*self.types, MAN, REA, SVC, *(n["name"] for n in self.m["notifications"]), *(r["name"] for r in self.m["reports"]), *(r["name"] for r in self.m["registered_applications"]),
                 *(s["state"] for s in flow["states"]), *(t["action"] for t in flow["transitions"])}
        self.assertLessEqual(named, set(words))
        said = [self.m["description"], *words.values(), *(d.get("description", "") for d in self.types.values()), *(f.get("description", "") + f.get("label", "") for t in self.fields.values() for f in t.values()),
                *(r["message"] for r in self.m["save_rules"]), *(n["subject"] + n["message"] for n in self.m["notifications"])]
        self.assertFalse([s for s in said if "PP DGC" in s])
        self.assertLessEqual(len(self.m["registered_applications"][0]["description"]), 140)
        self.assertEqual({p["doc_type"] for p in self.m["property_setters"] if p["property"] == "documentation"}, set(self.types))


if __name__ == "__main__":
    unittest.main()
