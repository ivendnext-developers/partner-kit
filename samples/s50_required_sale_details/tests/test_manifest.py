"""S50's manifest passes the kit's checker; the check is on from the install and lets the sale go on when down; the rule
record is one per customer group with a table of sale details and one of POS Profiles, readable by the integration role
only, and opens its help."""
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

    def test_one_check_on_from_the_install_that_lets_the_sale_go_on_when_down(self):
        (sub,) = MANIFEST["extension_subscriptions"]
        self.assertEqual((sub["key"], sub["point"], sub["down_answer"], sub["timeout_seconds"]),
                         ("details", "check", "allow_and_flag", 3))
        self.assertFalse(any(k in sub for k in ("enabled", "consent_given", "scope", "secret", "may_approve")))

    def test_the_route_is_the_services_own_and_its_only_address(self):
        import app
        (sub,) = MANIFEST["extension_subscriptions"]
        self.assertEqual("/" + sub["endpoint_url"].split("/", 3)[3], app.ROUTE)
        self.assertEqual(sub["key"], app.KEY)
        self.assertEqual(MANIFEST["allowed_urls"], [sub["endpoint_url"]])

    def test_one_rule_per_group_with_the_fields_the_service_reads(self):
        import details
        rule = TYPES[MANIFEST["prefix"] + " Rule"]
        self.assertEqual(rule["autoname"], "field:customer_group")     # as first listed: see the rename test
        fields = {f["fieldname"]: f for f in rule["fields"]}
        g = fields["customer_group"]
        self.assertEqual((g["options"], g["unique"], g["reqd"]), ("Customer Group", 1, 1))
        for name, table, link, target in (("details", " Rule Detail", "sale_attribute", "Sale Attribute"),
                                          ("profiles", " Rule Profile", "pos_profile", "POS Profile")):
            f = fields[name]
            self.assertEqual((f["fieldtype"], f["options"], f.get("reqd", 0)), ("Table", MANIFEST["prefix"] + table, 0))
            child = TYPES[MANIFEST["prefix"] + table]          # never reqd: no row is a rule's own meaning (none needed;
            self.assertEqual((child["istable"], [(c["fieldname"], c["options"]) for c in child["fields"]]),   # every till)
                             (1, [(link, target)]))
        read = {f.split(".")[0] for f in details.RULE_FIELDS} - {"name"}
        self.assertEqual(read, set(fields) - {"enabled", details.MARK})
        self.assertEqual(details.RULE_FIELDS[-2:], ("details.sale_attribute", "profiles.pos_profile"))

    def test_the_words_fit_the_tills_sentence(self):
        rule = TYPES[MANIFEST["prefix"] + " Rule"]
        self.assertLessEqual(next(f for f in rule["fields"] if f["fieldname"] == "words")["length"], 140)

    def test_the_integration_role_only_reads_the_rules(self):
        rule = TYPES[MANIFEST["prefix"] + " Rule"]
        row = next(p for p in rule["permissions"] if p["role"] != "System Manager")
        self.assertEqual({k for k, v in row.items() if k != "role" and v}, {"read"})
        self.assertEqual(row["role"], MANIFEST["prefix"] + " Integration")   # so the install makes it (the product's install rule)

    def test_the_feed_registration_fits_the_retailers_140_characters(self):
        (reg,) = MANIFEST["registered_applications"]
        self.assertLessEqual(len(reg["description"]), 140)

    def test_a_group_or_customer_renamed_in_desk_keeps_its_record(self):
        """A type named by a field writes the record's own name back over that field at each save: after a rename, the first save would point
        the record at the old name, and the till would stop asking for it. An update cannot change ``autoname`` on the type, so a property
        setter does. The screen shows the group or the customer, never the number."""
        for kind, field, number in (("Rule", "customer_group", "RULE"), ("Account Buyers", "customer", "BUYERS")):
            kind = f"{MANIFEST['prefix']} {kind}"
            (ps,) = [x for x in MANIFEST["property_setters"] if x["doc_type"] == kind and x["property"] == "autoname"]
            self.assertEqual((ps["value"], ps["property_type"], TYPES[kind]["title_field"]), (f"format:{number}-{{#####}}", "Data", field))

    def test_the_rule_record_type_opens_its_help(self):
        p = MANIFEST["prefix"]
        pages = [ps for ps in MANIFEST["property_setters"] if ps["property"] != "autoname"]
        self.assertEqual([(ps["doc_type"], ps["value"].split("#")[1]) for ps in pages],
                         [(p + " Rule", "rules"), (p + " Account Buyers", "account-buyers"), (p + " Account Buyers Settings", "account-buyers")])
        self.assertTrue(all(ps["property"] == "documentation" and ps["value"].startswith("https://") for ps in pages))

    def test_the_mark_an_older_site_lacks_is_on_the_rule_and_nobody_sees_it(self):
        import details
        f = next(f for f in TYPES[MANIFEST["prefix"] + " Rule"]["fields"] if f["fieldname"] == details.MARK)
        self.assertEqual((f["hidden"], f["read_only"]), (1, 1))

    def test_one_list_for_each_customer_with_the_fields_the_service_reads(self):
        import buyers
        p = MANIFEST["prefix"]
        lists, row = TYPES[p + " Account Buyers"], TYPES[p + " Account Buyer"]
        self.assertEqual((lists["autoname"], lists["track_changes"]), ("field:customer", 1))
        fields = {f["fieldname"]: f for f in lists["fields"]}
        self.assertEqual((fields["customer"]["options"], fields["customer"]["unique"], fields["customer"]["reqd"]), ("Customer", 1, 1))
        self.assertEqual((fields["buyers"]["options"], fields["buyers"].get("reqd", 0)), (row["name"], 0))     # no row: nobody may buy
        columns = {f["fieldname"]: f for f in row["fields"]}
        self.assertEqual(["customer", *(f"buyers.{c} as {c}" for c in columns)], list(buyers.FIELDS))       # the order a pasted list has
        self.assertEqual([c["label"] for c in columns.values()], ["Name", "Number", "Until", "Largest sale"])
        self.assertEqual([c for c in columns.values() if c.get("reqd")], [columns["buyer"]])
        self.assertTrue(all(c.get("in_list_view") for c in columns.values()))                               # a paste fills what the table shows
        self.assertIn("Not a national ID number", columns["number"]["description"])

    def test_the_setting_starts_empty_and_names_a_sale_detail(self):
        d = TYPES[MANIFEST["prefix"] + " Account Buyers Settings"]
        f, site, zone = d["fields"]
        self.assertEqual((site["options"], site["default"], site["hidden"], zone["fieldname"], zone["fetch_from"], zone["read_only"]),
                         ("System Settings", "System Settings", 1, "time_zone", "site.time_zone", 1))        # one field, never the whole record
        self.assertEqual((d["issingle"], f["fieldname"], f["options"], f.get("default")), (1, "buyer_detail", "Sale Attribute", None))

    def test_no_name_and_no_number_twice_on_a_list(self):
        p = MANIFEST["prefix"] + " Account Buyers"
        self.assertEqual([(r["record_type"], r["kind"], r["mode"], r["child_table"], r["field"]) for r in MANIFEST["save_rules"]],
                         [(p, "unique_in_rows", "refuse", "buyers", "buyer"), (p, "unique_in_rows", "refuse", "buyers", "number")])
        self.assertFalse(any("message" in r for r in MANIFEST["save_rules"]))        # the till app's own words name the value on two rows

    def test_the_rights_the_app_and_the_clerk_are_given(self):
        p = MANIFEST["prefix"]
        self.assertEqual({(r["doctype"], r["role"]): r["rights"] for r in MANIFEST["role_rights"]}, {
            **{(d, p + " Integration"): ["read"] for d in ("Customer Group", "Mode of Payment", "Warehouse")},
            ("Customer", p + " Account Buyers"): ["select"]})
        for name in (" Account Buyers", " Account Buyers Settings"):
            row = next(x for x in TYPES[p + name]["permissions"] if x["role"] == p + " Integration")
            self.assertEqual({k for k, v in row.items() if k != "role" and v}, {"read"})
        clerk = next(x for x in TYPES[p + " Account Buyers"]["permissions"] if x["role"] == p + " Account Buyers")
        self.assertTrue(all(clerk[k] for k in ("read", "write", "create", "delete")))
        self.assertNotIn(p + " Account Buyers", [x["role"] for x in TYPES[p + " Account Buyers Settings"]["permissions"]])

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
        self.assertTrue(all(w and not w.startswith(m["prefix"]) for w in en.values()))
        self.assertEqual(en[m["prefix"]], m["title"])                      # the heading of the app's own left menu


if __name__ == "__main__":
    unittest.main()
