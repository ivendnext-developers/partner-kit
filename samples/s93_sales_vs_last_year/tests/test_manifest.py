"""S93's manifest: the kit's copy of the site's checker takes it whole, and nothing in it stops an install; the records hold what the
service writes; the loaded rows have one key and one rule; the people the card names may compare and nobody else; the app's user reads
what the card says; no code name is read by a person.

    python3 -m unittest discover -s samples/s93_sales_vs_last_year/tests -p 'test_*.py'
"""

import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import svl  # noqa: E402
from site_rules import refusals  # noqa: E402
from validate import validate, warnings  # noqa: E402

APP, STAFF = "PP SVL Integration", ["Purchase User", "Retail Manager", "Accounts User", "Stock Manager"]


class ManifestTest(unittest.TestCase):
    def setUp(self):
        svl.use_prefix("PP SVL")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.d = {d["name"]: d for d in self.m["doctypes"]}
        self.f = {n: {x["fieldname"]: x for x in d["fields"]} for n, d in self.d.items()}
        self.line = f"{svl.PREFIX} Comparison Line"

    def may(self, name):
        return {p["role"]: {k for k, v in p.items() if v == 1} for p in self.d[name]["permissions"]}

    def test_the_kits_copy_of_the_sites_checker_and_the_install_rules_take_it(self):
        self.assertEqual((validate(self.m), warnings(self.m), refusals(self.m)), ([], [], []))
        self.assertEqual((self.m["app"], self.m["prefix"], self.m["title"]), ("pp_svl", svl.PREFIX, "Sales vs last year"))

    def test_the_comparison_holds_what_the_service_writes_and_nobody_types_in_it(self):
        wrote = {"status", "sales", "sales_before", "change", "change_pct", "has_change_pct", "compared", "lines", "currency", "working_until"}
        self.assertTrue(wrote <= set(self.f[svl.COMPARISON]))
        self.assertEqual({k for k, x in self.f[svl.COMPARISON].items() if x.get("read_only")}, wrote)
        self.assertEqual({k for k, x in self.f[svl.COMPARISON].items() if x.get("no_copy")}, wrote | {"first_month", "last_month"})
        row = svl._line("n", "c", [1, 2, 3, 4], item=True)
        self.assertEqual(set(self.f[self.line]), set(row) | {"currency"})
        self.assertEqual(self.f[svl.COMPARISON]["show_by"]["options"].split("\n"), [svl.ITEM, svl.GROUP, svl.STORE, svl.MONTH])
        self.assertEqual(self.f[svl.COMPARISON]["status"]["options"].split("\n"), [svl.DRAFT, svl.WORKING, svl.DONE])

    def test_quantities_show_for_items_alone_and_a_percent_only_with_something_to_compare(self):
        f = self.f[self.line]
        self.assertEqual({k: x["depends_on"] for k, x in f.items() if x.get("depends_on")},
                         {"code": "by_item", "quantity": "by_item", "quantity_before": "by_item", "change_pct": "has_change_pct"})

    def test_a_loaded_row_has_one_key_an_old_code_is_text_and_a_month_has_one_shape(self):
        d, f = self.d[svl.OLD], self.f[svl.OLD]
        self.assertEqual((d["autoname"], d["allow_import"]), ("format:{store}-{item_code}-{month}", 1))
        self.assertEqual([x["label"] for x in f.values() if x.get("reqd")], ["Store code", "Item code", "Month", "Quantity sold", "Net sales"])
        self.assertEqual((f["item_code"]["fieldtype"], f["store"]["options"]), ("Data", "Warehouse"))
        (r,) = self.m["save_rules"]
        self.assertEqual((r["record_type"], r["field"], r["mode"], r["message"]), (svl.OLD, "month", "refuse", "Write the month as 2026-07."))
        good = ["2026-07", "2025-12", "2026-01"]
        self.assertEqual([m for m in [*good, "2026-7", "Jul-26", "2026-13", "2026-00", "2026-07-01", "07-2026", "26-07"] if re.match(r["pattern"], m)], good)

    def test_who_may_do_what(self):
        both = {"read", "write", "create", "delete", "report", "export", "print"}
        self.assertEqual(self.may(svl.COMPARISON), {**{r: both for r in STAFF}, "System Manager": both, APP: {"read", "write"}})
        self.assertEqual(self.may(svl.OLD), {**{r: {"read", "report", "export"} for r in STAFF}, "System Manager": both | {"import"}, APP: {"read"}})
        (a,) = self.m["desk_actions"]
        self.assertEqual((a["label"], a["record_type"], a["roles"]), ("Compare", svl.COMPARISON, [*STAFF, "System Manager"]))

    def test_a_person_kept_to_one_store_is_kept_by_the_store_itself(self):
        for n in (svl.COMPARISON, svl.OLD):
            f = self.f[n]["store"]
            self.assertEqual((f["fieldtype"], f["options"], f["reqd"], f.get("ignore_user_permissions")), ("Link", "Warehouse", 1, None))

    def test_the_apps_user_reads_and_never_a_customer(self):
        self.assertEqual({(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]},
                         {(d, APP): ["read"] for d in ("POS Invoice", "Sales Invoice", "POS Profile", "Warehouse", "Company", "Item", "Item Group")})

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        names = [svl.PREFIX, *self.f, self.m["reports"][0]["name"], self.m["registered_applications"][0]["name"], self.m["save_rules"][0]["rule_name"]]
        self.assertEqual([n for n in names if n not in words or svl.PREFIX in words[n]], [])
        self.assertNotIn(svl.PREFIX, self.m["description"])
        self.assertEqual([words[n] for n in (svl.OLD, svl.COMPARISON, self.m["reports"][0]["name"])], ["Old system sales", "Sales against last year", "Sales vs last year lines"])


if __name__ == "__main__":
    unittest.main()
