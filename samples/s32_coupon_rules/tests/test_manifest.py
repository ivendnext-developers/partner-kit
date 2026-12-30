"""S32's manifest passes the kit's checker; the check is on from the install and lets the sale go on when down; the rule
record is one per coupon, readable by the integration role only, and opens its help."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "tools" / "manifest"), str(HERE.parent / "service"), str(HERE.parent)]
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])

    def test_one_check_switched_off_that_lets_the_sale_go_on_when_down(self):
        sub = MANIFEST["extension_subscriptions"][0]
        self.assertEqual((sub["key"], sub["point"], sub["down_answer"]), ("coupons", "check", "allow_and_flag"))
        self.assertFalse(any(k in sub for k in ("enabled", "consent_given", "scope", "secret", "may_approve")))

    def test_the_checks_entry_never_changes(self):
        """An update that changes a service's entry switches it off and clears the retailer's consent."""
        self.assertEqual(MANIFEST["extension_subscriptions"][0], {"key": "coupons", "point": "check", "label": "Coupon rules", "endpoint_url": "https://host.docker.internal:8125/cpn/check",
                                                                  "timeout_seconds": 3, "down_answer": "allow_and_flag"})
        self.assertEqual(MANIFEST["registered_applications"], [{"name": "PP CPN Rules", "description": "the coupon rules service reads your rule records and counts a customer's sales",
                                                                "events": ["PP CPN Rule"], "reads_events": False}])

    def test_the_routes_are_the_services_own_and_its_only_addresses(self):
        import app
        subs = MANIFEST["extension_subscriptions"]
        self.assertEqual({"/" + s["endpoint_url"].split("/", 3)[3]: s["key"] for s in subs}, app.ROUTES)
        self.assertEqual(MANIFEST["allowed_urls"], [s["endpoint_url"] for s in subs])

    def test_the_button_sends_the_rules_name_and_its_segment_alone(self):
        self.assertEqual(MANIFEST["desk_actions"], [{"record_type": "PP CPN Rule", "label": "Check the list", "placement": "form", "service": "list", "roles": ["System Manager", "Sales Manager"],
                                                     "on_draft": 1, "on_submitted": 0, "send_fields": "name, segment", "conditions": [{"field": "segment", "operator": "is set"}]}])

    def test_no_new_right_is_asked_for(self):
        self.assertEqual({r["doctype"]: r["rights"] for r in MANIFEST["role_rights"]}, {"POS Invoice": ["read"], "Sales Invoice": ["read"]})

    def test_every_name_a_person_meets_is_plain(self):
        (en,) = MANIFEST["translations"]
        self.assertEqual({k: en["words"].get(k) for k in ("PP CPN", "PP CPN Rule", "PP CPN Rules", "PP CPN Integration")},
                         {"PP CPN": "Coupon rules", "PP CPN Rule": "Coupon rule", "PP CPN Rules": "Coupon rules feed", "PP CPN Integration": "Coupon rules service"})
        import coupons
        self.assertIn(en["words"]["PP CPN Integration"], coupons.NOT_READ)

    def test_one_rule_per_coupon_with_the_fields_the_service_reads(self):
        import coupons
        (dt,) = MANIFEST["doctypes"]
        self.assertEqual((dt["name"], dt["autoname"]), (MANIFEST["prefix"] + " Rule", "field:coupon"))     # as first listed: see the rename test
        fields = {f["fieldname"]: f for f in dt["fields"]}
        self.assertEqual((fields["coupon"]["options"], fields["coupon"]["unique"], fields["coupon"]["reqd"]), ("Coupon", 1, 1))
        self.assertEqual(fields["customer_group"]["options"], "Customer Group")
        self.assertEqual(set(coupons.RULE_FIELDS) - {"name"}, set(fields))

    def test_a_coupon_renamed_in_desk_keeps_its_rule(self):
        """A type named by a field writes the record's own name back over that field at each save: after a rename, the first save would point
        the rule at the old coupon, and anybody could use it. An update cannot change ``autoname`` on the type, so a property
        setter does. The screen shows the coupon, never the number."""
        (ps,) = [x for x in MANIFEST["property_setters"] if x["property"] == "autoname"]
        (dt,) = MANIFEST["doctypes"]
        self.assertEqual((ps["doc_type"], ps["value"], ps["property_type"], dt["title_field"]), (dt["name"], "format:RULE-{#####}", "Data", "coupon"))

    def test_the_sale_needed_is_an_optional_amount(self):
        (dt,) = MANIFEST["doctypes"]
        f = next(f for f in dt["fields"] if f["fieldname"] == "spend_per_use")
        self.assertEqual(f["fieldtype"], "Currency")
        self.assertFalse(f.get("reqd") or f.get("default") or f.get("mandatory_depends_on"))   # blank: no cap, so 1.0.1's rules stand

    def test_the_two_boxes_are_optional_and_the_segment_is_text(self):
        """Text, not a link: the install refuses a link to a record type that the site does not have."""
        (dt,) = MANIFEST["doctypes"]
        fields = {f["fieldname"]: f for f in dt["fields"]}
        self.assertEqual((fields["segment"]["fieldtype"], fields["once_per_customer"]["fieldtype"]), ("Data", "Check"))
        for f in ("segment", "once_per_customer"):
            self.assertFalse(fields[f].get("reqd") or fields[f].get("default") or fields[f].get("mandatory_depends_on"))

    def test_the_integration_role_only_reads_the_rules(self):
        (dt,) = MANIFEST["doctypes"]
        row = next(p for p in dt["permissions"] if p["role"] != "System Manager")
        self.assertEqual({k for k, v in row.items() if k != "role" and v}, {"read"})
        self.assertEqual(row["role"], MANIFEST["prefix"] + " Integration")   # so the install makes it (the product's install rule)

    def test_the_rule_record_type_opens_its_help(self):
        (ps,) = [x for x in MANIFEST["property_setters"] if x["property"] != "autoname"]
        self.assertEqual((ps["doc_type"], ps["property"]), (MANIFEST["prefix"] + " Rule", "documentation"))
        self.assertTrue(ps["value"].startswith("https://") and ps["value"].endswith("#rules"))


if __name__ == "__main__":
    unittest.main()
