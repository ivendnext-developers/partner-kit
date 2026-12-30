"""S100's manifest: the kit's copies of the site's checker and of the install's refusals take it whole; the service writes only fields that are there and asks for
the rights it uses; a person can change one field; and no code name is read by a person."""

import json
import os
import re
import sys
import unittest

import standin  # noqa: I001
import app
import exw

sys.path.insert(0, os.path.join(standin.KIT, "tools", "manifest"))
from site_rules import refusals  # noqa: E402
from validate import validate  # noqa: E402

M = standin.MANIFEST
P = M["prefix"]


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.d = M["doctypes"][0]
        self.f = {x["fieldname"]: x for x in self.d["fields"] if "Break" not in x["fieldtype"]}

    def test_the_site_takes_it(self):
        self.assertEqual((validate(M), refusals(M)), ([], []))
        self.assertEqual((M["title"], "planning_screens" in M, M["allowed_urls"]), ("Extended warranties", False, []))

    def test_the_service_writes_only_fields_that_are_there(self):
        self.assertEqual(self.d["name"], exw.RECORD)
        self.assertEqual(set(self.f) - set(app.KEPT), {"pick", "customer_name", app.NUMBER})
        self.assertLessEqual(set(app.KEPT), set(self.f))
        self.assertEqual({c["dt"]: None for c in M["custom_fields"]}, {"Item": None})
        self.assertEqual([c["fieldname"] for c in M["custom_fields"]], [exw.MONTHS, exw.FROM])
        self.assertEqual(M["custom_fields"][1]["options"].split("\n"), [exw.SALE_DAY, exw.MAKERS_END])

    def test_every_status(self):
        self.assertEqual(set(self.f["status"]["options"].split("\n")), {exw.COVERED, exw.EXPIRED, exw.UNKNOWN, exw.UNIT_BACK, exw.UNDATED, exw.ENDED, exw.CANCELED})
        self.assertEqual(M["reports"][0]["filters"], [["status", "in", [*exw.WAITING, exw.UNDATED]]])
        self.assertEqual(set(re.findall(r"doc.status=='([^']+)'", self.f["pick"]["depends_on"])), {*exw.WAITING, exw.COVERED, exw.UNDATED})
        self.assertTrue(self.f["pick"]["depends_on"].endswith("|| doc.chosen && doc.status=='Covered' || doc.chosen && doc.status=='Last day not known'"))       # a wrong answer can be corrected, while the plan runs

    def test_a_person_changes_one_field_and_the_words_name_it(self):
        self.assertEqual([n for n, f in self.f.items() if not f.get("read_only")], ["pick"])
        for words in (exw.ALONE, exw.NO_SERIAL, exw.UNEVEN, exw.WHICH_NEW):
            self.assertIn(self.f["pick"]["label"], words)

    def test_the_rights(self):
        rights = {p["role"]: {k for k, v in p.items() if v == 1} for p in self.d["permissions"]}
        self.assertEqual({r for r, k in rights.items() if "write" in k}, {"Sales Manager", "Retail Manager", "System Manager", exw.ROLE})
        self.assertEqual({r for r, k in rights.items() if "create" in k}, {exw.ROLE})
        self.assertEqual({(r["doctype"], tuple(r["rights"])) for r in M["role_rights"]}, {(x, ("read",)) for x in (app.SALE, app.ITEM, app.SERIAL)})
        self.assertEqual({r["role"] for r in M["role_rights"]}, {exw.ROLE})

    def test_the_counter_looks_by_a_sales_number_with_no_right_on_till_sales(self):
        boxes = [n for n, f in self.f.items() if f.get("in_standard_filter")]
        self.assertEqual([n for n in boxes if self.f[n].get("options") == app.SALE], [])          # a link's box asks for a right on what it links to
        self.assertEqual(self.f["sale"]["in_standard_filter"], 0)            # said outright: an update leaves a property as it was when the new version is silent
        self.assertEqual((app.NUMBER in boxes, self.f[app.NUMBER]["fieldtype"], self.f[app.NUMBER]["hidden"]), (True, "Data", 1))

    def test_the_counter_reads_and_prints_and_changes_nothing(self):
        clerk = next(p for p in self.d["permissions"] if p["role"] == "Sales User")
        self.assertEqual({k for k, v in clerk.items() if v == 1}, {"read", "report", "print", "email"})

    def test_the_store_fence_stands(self):
        for f in self.f.values():
            self.assertFalse(f.get("ignore_user_permissions"), f["fieldname"])
        self.assertEqual((self.f["store"]["options"], self.f["sale"]["options"]), ("Warehouse", "POS Invoice"))

    def test_the_lists_on_the_retailers_records(self):
        self.assertEqual({(x["doctype"], self.f[x["link_fieldname"]]["options"]) for x in M["links"]}, {(d, d) for d in ("Serial No", "Customer", "POS Invoice")})

    def test_one_record_a_plan(self):
        self.assertEqual((self.f["source"]["unique"], self.f["source"]["hidden"]), (1, 1))

    def test_no_code_name_is_read_by_a_person(self):
        words = M["translations"][0]["words"]
        for kind in ("doctypes", "reports", "print_formats", "registered_applications"):
            for x in M.get(kind) or []:
                self.assertIn(x["name"], words)
        self.assertLessEqual({P, exw.ROLE}, set(words))
        seen = [M["description"], M["print_formats"][0]["html"]] + [str(x.get(k) or "") for x in self.d["fields"] + M["custom_fields"] for k in ("label", "description")] + list(words.values())
        self.assertFalse([s for s in seen if P in s])

    def test_the_certificate_is_what_print_gives(self):
        setters = {(s["doc_type"], s["property"]): s["value"] for s in M["property_setters"]}
        self.assertEqual(setters[(exw.RECORD, "default_print_format")], M["print_formats"][0]["name"])
        html = M["print_formats"][0]["html"]
        self.assertIn('{% if doc.status != "Covered" %}', html[:html.index("This is not a certificate of cover")])
        self.assertNotIn("doc.note", html)                                                       # the customer never reads what is said to the staff
        used = set(re.findall(r"doc\.(?!get_formatted|name\b|doctype\b)(\w+)", M["print_formats"][0]["html"])) | set(re.findall(r'get_formatted\("(\w+)"\)', M["print_formats"][0]["html"]))
        self.assertLessEqual(used, set(self.f))

    def test_the_hosting_file(self):
        with open(os.path.join(standin.SAMPLE, "app.json"), encoding="utf-8") as f:
            conf = json.load(f)
        self.assertEqual((conf["runs"], conf["schedule"], [e["name"] for e in conf["env"]]), ("function", {"pass": "rate(5 minutes)"}, ["IVN_LIBRARY_APP", "EXW_PREFIX"]))
        for p in conf["package"]:
            self.assertTrue(os.path.exists(os.path.join(standin.KIT, p)), p)


if __name__ == "__main__":
    unittest.main()
