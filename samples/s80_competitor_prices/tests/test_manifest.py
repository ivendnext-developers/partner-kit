"""S80's manifest: the kit's copy of the site's checker takes it whole; the fields hold what the service writes; the two
placements of one page send the user and neither is limited to POS Profiles; the rights are what the service reads.

    python3 -m unittest discover -s samples/s80_competitor_prices/tests -p 'test_*.py'
"""

import importlib.util
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import cpc  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        spec = importlib.util.spec_from_file_location("svc", os.path.join(SAMPLE, "service", "app.py"))
        self.svc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.svc)
        self.fields = {n: {f["fieldname"]: f for f in d["fields"]} for n, d in self.types.items()}

    def test_the_site_fills_in_the_company_and_its_currency_the_store_first(self):
        fields = next(d for d in self.m["doctypes"] if d["name"] == cpc.CHECK)["fields"]
        got = [(f["fieldname"], f["fieldtype"], f.get("options"), f.get("fetch_from"), f.get("hidden"), f.get("read_only")) for f in fields
               if f["fieldname"] in ("store", "cost_company", "cost_currency")]
        self.assertEqual([g[0] for g in got], ["store", "cost_company", "cost_currency"])      # a save fills them in this order
        self.assertEqual(got[1:], [("cost_company", "Link", "Company", "store.company", 1, 1), ("cost_currency", "Data", None, "cost_company.default_currency", 1, 1)])
        self.assertNotIn("company", {f["fieldname"] for f in fields})      # iVendNext refuses a record with a field of that name whose item is kept to other companies
        self.assertNotIn("Company", {r["doctype"] for r in self.m["role_rights"]})

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_cpc", cpc.PREFIX))
        self.assertEqual(list(self.types), [cpc.CHECK, cpc.INDEX])
        self.assertEqual(self.fields[cpc.CHECK]["competitor"]["options"], "Competitor")     # the engine's own list

    def test_the_check_holds_what_the_service_writes(self):
        svc = self.svc
        check = self.fields[cpc.CHECK]
        written = set(svc.CHECK_OUT) | set(cpc.SUMS) | {"store", "competitor", "checked_by", "checked_at", "week",
                                                        "client_key", "source", "price_list", "cost", "our_margin",
                                                        "margin_at_theirs", "margin_known", "worked_out"}
        self.assertTrue(written - {"name"} <= set(check), written - set(check))
        self.assertEqual(check["client_key"]["unique"], 1)
        self.assertEqual(check["source"]["options"].split("\n"), list(cpc.SOURCES))
        self.assertTrue(set(cpc.FIGURES) <= set(self.fields[cpc.INDEX]))
        self.assertEqual(self.types[cpc.INDEX]["autoname"], "field:index_key")
        self.assertNotIn("reqd", check["item"])               # a code with no item is kept with the code
        self.assertFalse(any(d.get("is_submittable") for d in self.types.values()))
        for f in ("counted", "in_index", "their_promotion", "not_stocked"):    # a tick a report filters on stays off the
            self.assertNotIn("in_standard_filter", check[f])                    # standard filters (Desk drops it)

    def test_what_was_checked_is_fixed_once_the_check_is_worked_out(self):
        check = self.fields[cpc.CHECK]
        for f in ("store", "competitor", "item", "scanned", "their_price", "their_promotion", "not_stocked", "source"):
            self.assertEqual(check[f].get("read_only_depends_on"), "eval:doc.worked_out", f)
        people = {n for n, f in check.items() if f["fieldtype"] not in ("Section Break", "Column Break")
                  and not f.get("read_only") and not f.get("read_only_depends_on")}
        self.assertEqual(people, set())                                       # nothing else on it is a person's to type

    def test_the_names_a_person_reads(self):
        words = self.m["translations"][0]["words"]
        self.assertEqual((self.m["title"], words[cpc.PREFIX], words[cpc.PRICING]), ("Competitor prices", "Competitor prices", "Pricing"))
        self.assertNotIn(cpc.PREFIX, self.m["description"])
        self.assertIn("whole_chain", self.m["reports"][0]["columns"])
        self.assertTrue({"margin_known", "note"} <= set(self.m["reports"][1]["columns"]))     # a report shows no margin as 0
        check = self.fields[cpc.CHECK]
        self.assertEqual([check[f]["depends_on"] for f in ("our_margin", "margin_at_theirs")],
                         ["eval:doc.margin_known && doc.our_price", "eval:doc.margin_known && doc.their_price"])

    def test_one_page_in_two_places_neither_limited_to_pos_profiles(self):
        subs = {s["key"]: s for s in self.m["extension_subscriptions"]}
        self.assertEqual(set(subs), {"handheld", "desk"})
        hh, desk = subs["handheld"], subs["desk"]
        self.assertEqual((hh["page_placement"], hh["page_roles"]), ("Handheld page", []))
        self.assertEqual((desk["page_placement"], desk["page_roles"]), ("Desk page", ["Desk User"]))
        for s in subs.values():
            self.assertEqual((s["point"], s["label"], s["page_send_user"], s["page_send_sale"]),
                             ("page", "Competitor prices", 1, 0))
            self.assertNotIn("pos_profiles", s)
            self.assertIn(s["endpoint_url"], self.m["allowed_urls"])
        self.assertEqual(len({u.split("/cpc/")[0] for u in self.m["allowed_urls"]}), 1)      # one origin

    def test_the_rights_are_what_the_service_reads(self):
        rights = {(r["doctype"], r["role"]): set(r["rights"]) for r in self.m["role_rights"]}
        want = {(d, cpc.INTEGRATION): {"read"} for d in ("Competitor", "Item", "POS Profile", "Bin", "System Settings", *self.svc.TAX_READS)}
        want[("Competitor", cpc.PRICING)] = {"read", "write", "create"}       # the pricing team keeps the list
        self.assertEqual(rights, want)
        perms = {p["role"]: p for p in self.types[cpc.CHECK]["permissions"]}
        self.assertEqual((perms[cpc.PRICING]["read"], perms[cpc.PRICING]["write"]), (1, 0))   # the index is the service's
        self.assertEqual(self.m["registered_applications"][0]["reads_events"], False)

    def test_the_reports_and_the_link(self):
        self.assertEqual({r["ref_doctype"] for r in self.m["reports"]}, {cpc.CHECK, cpc.INDEX})
        (link,) = self.m["links"]
        self.assertEqual((link["doctype"], link["link_doctype"], link["link_fieldname"]),
                         (cpc.COMPETITOR, cpc.CHECK, "competitor"))


if __name__ == "__main__":
    unittest.main()
