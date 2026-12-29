"""S46's manifest passes the kit's checker; the check is on from the install and lets the sale go on when down; the rule
record is one per customer group with a table of methods, readable by the integration role only, and opens its help."""
import json
import sys
import os
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "tools" / "manifest"), str(HERE.parent / "service"), str(HERE.parent)]
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
TYPES = {d["name"]: d for d in MANIFEST["doctypes"]}


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])

    def test_one_check_switched_off_that_lets_the_sale_go_on_when_down(self):
        (sub,) = MANIFEST["extension_subscriptions"]
        self.assertEqual((sub["key"], sub["point"], sub["down_answer"], sub["timeout_seconds"]),
                         ("methods", "check", "allow_and_flag", 3))
        self.assertFalse(any(k in sub for k in ("enabled", "consent_given", "scope", "secret", "may_approve")))

    def test_the_route_is_the_services_own_and_its_only_address(self):
        import app
        (sub,) = MANIFEST["extension_subscriptions"]
        self.assertEqual("/" + sub["endpoint_url"].split("/", 3)[3], app.ROUTE)
        self.assertEqual(sub["key"], app.KEY)
        self.assertEqual(MANIFEST["allowed_urls"], [sub["endpoint_url"]])

    def test_one_rule_per_group_with_the_fields_the_service_reads(self):
        import payrules
        rule = TYPES[MANIFEST["prefix"] + " Rule"]
        self.assertEqual(rule["autoname"], "field:customer_group")     # as first listed: see the rename test
        fields = {f["fieldname"]: f for f in rule["fields"]}
        g = fields["customer_group"]
        self.assertEqual((g["options"], g["unique"], g["reqd"]), ("Customer Group", 1, 1))
        self.assertEqual(fields["kind"]["options"].split("\n"), [payrules.ONLY, payrules.BUT])
        self.assertEqual((fields["methods"]["fieldtype"], fields["methods"]["options"], fields["methods"]["reqd"]),
                         ("Table", MANIFEST["prefix"] + " Rule Method", 1))
        table = TYPES[MANIFEST["prefix"] + " Rule Method"]
        self.assertEqual((table["istable"], [(f["fieldname"], f["fieldtype"], f.get("options")) for f in table["fields"]]),
                         (1, [("mode_of_payment", "Link", "Mode of Payment"), ("min_sale", "Currency", None)]))
        self.assertFalse(table["fields"][1].get("reqd"))       # blank: as the rule says
        read = {f.split(".")[0] for f in payrules.RULE_FIELDS} - {"name"}
        self.assertEqual(read, set(fields) - {"enabled"})
        # every method-row field the service reads, and the listed version's read without the new one
        self.assertEqual([f.split(".")[1] for f in payrules.RULE_FIELDS if "." in f], [f["fieldname"] for f in table["fields"]])
        self.assertEqual(payrules.RULE_FIELDS_LISTED, ("name", "customer_group", "kind", "words", "methods.mode_of_payment"))

    def test_the_feed_registration_is_as_listed(self):
        """An update refuses a changed registered application (run pp-20261029T033646Z-26411): frozen as listed in 0.1.0."""
        self.assertEqual(MANIFEST["registered_applications"], [{"name": "PP PMR Rules feed", "description": "the payment method rules service reads the shop's rules and its customer group tree as this user", "events": ["PP PMR Rule"], "reads_events": False}])

    def test_the_words_fit_the_tills_sentence(self):
        rule = TYPES[MANIFEST["prefix"] + " Rule"]
        self.assertLessEqual(next(f for f in rule["fields"] if f["fieldname"] == "words")["length"], 140)

    def test_the_integration_role_only_reads_the_rules(self):
        rule = TYPES[MANIFEST["prefix"] + " Rule"]
        row = next(p for p in rule["permissions"] if p["role"] != "System Manager")
        self.assertEqual({k for k, v in row.items() if k != "role" and v}, {"read"})
        self.assertEqual(row["role"], MANIFEST["prefix"] + " Integration")   # so the install makes it (the product's install rule)

    def test_the_feed_registration_fits_the_shops_140_characters(self):
        (reg,) = MANIFEST["registered_applications"]
        self.assertLessEqual(len(reg["description"]), 140)

    def test_a_group_renamed_in_desk_keeps_its_rule(self):
        """A type named by a field writes the record's own name back over that field at each save: after a rename, the first save would point
        the rule at the old name, and the till would stop asking for it. An update cannot change ``autoname`` on the type, so a property
        setter does. The screen shows the group, never the number."""
        kind = MANIFEST["prefix"] + " Rule"
        (ps,) = [x for x in MANIFEST["property_setters"] if x["doc_type"] == kind and x["property"] == "autoname"]
        self.assertEqual((ps["value"], ps["property_type"], TYPES[kind]["title_field"]), ("format:RULE-{#####}", "Data", "customer_group"))

    def test_the_rule_record_type_opens_its_help(self):
        (ps,) = [x for x in MANIFEST["property_setters"] if x["property"] != "autoname"]
        self.assertEqual((ps["doc_type"], ps["property"]), (MANIFEST["prefix"] + " Rule", "documentation"))
        self.assertTrue(ps["value"].startswith("https://") and ps["value"].endswith("#rules"))

    def test_the_english_words_cover_every_name_the_store_sees(self):   # Desk shows people's words, never the code
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json"), encoding="utf-8") as f:
            m = json.load(f)
        names = {d["name"] for d in m.get("doctypes", [])}
        for key in ("print_formats", "reports", "registered_applications", "sale_attributes", "workspaces",
                    "number_cards", "notifications", "dashboard_charts"):
            names |= {x["name"] for x in m.get(key, [])}
        for wf in m.get("workflows", []):
            names |= {wf["name"]} | {s["state"] for s in wf["states"]} | {t["action"] for t in wf["transitions"]}
        for d in m.get("doctypes", []):
            names |= {p["role"] for p in d.get("permissions", []) if not p["role"].endswith(" Integration")}
        (en,) = [t["words"] for t in m["translations"] if t["language"] == "en"]
        self.assertEqual(sorted(n for n in names if n.startswith(m["prefix"]) and n not in en), [])
        self.assertEqual(en.get(m["prefix"]), m["title"])       # the heading of the app's own menu
        self.assertTrue(all(w and not w.startswith(m["prefix"]) for w in en.values()))


    def test_desks_search_finds_the_cards_title(self):   # the search bar matches a report by its word
        (en,) = [t["words"] for t in MANIFEST["translations"] if t["language"] == "en"]
        (rep,) = MANIFEST["reports"]
        self.assertEqual((rep["ref_doctype"], en[rep["name"]]), (MANIFEST["prefix"] + " Rule", MANIFEST["title"]))
        self.assertFalse(rep.get("filters") or rep.get("roles"))   # every rule; the record's own read decides


if __name__ == "__main__":
    unittest.main()
