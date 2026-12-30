"""S48's manifest passes the kit's checker; the capture on customer select is on from the install and keeps the customer
on the sale when down; the rule record is one per customer group, readable by the integration role only; the code record
is named by the till's code-check id, holds what the shop's Notification texts, and is the integration role's alone; both
open their help."""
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
P = MANIFEST["prefix"]


def fields(dt):
    return {f["fieldname"]: f for f in TYPES[dt]["fields"]}


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])

    def test_one_select_capture_switched_off_that_keeps_the_customer_on_when_down(self):
        (sub,) = MANIFEST["extension_subscriptions"]
        self.assertEqual((sub["key"], sub["point"], sub["down_answer"], sub["timeout_seconds"], sub["settings"]),
                         ("on_select", "capture", "allow_and_flag", 5, {"event": "customer_select"}))
        self.assertFalse(any(k in sub for k in ("enabled", "consent_given", "scope", "secret", "may_approve")))

    def test_the_capture_is_sent_the_phone_it_texts_and_the_cashier_it_keeps(self):   # from 27.1.0 each is sent only when asked for
        (sub,) = MANIFEST["extension_subscriptions"]
        self.assertEqual((sub.get("send_customer_contact"), sub.get("send_cashier")), (1, 1))

    def test_the_route_is_the_services_own_and_its_only_address(self):
        import app
        (sub,) = MANIFEST["extension_subscriptions"]
        self.assertEqual("/" + sub["endpoint_url"].split("/", 3)[3], app.ROUTE)
        self.assertEqual(sub["key"], app.KEY)
        self.assertEqual(MANIFEST["allowed_urls"], [sub["endpoint_url"]])

    def test_one_rule_per_group_with_the_fields_the_service_reads(self):
        import codecheck
        rule = TYPES[P + " Rule"]
        self.assertEqual(rule["autoname"], "field:customer_group")     # as first listed: see the rename test
        f = fields(P + " Rule")
        g = f["customer_group"]
        self.assertEqual((g["options"], g["unique"], g["reqd"]), ("Customer Group", 1, 1))
        self.assertEqual(f["ask"]["options"].split("\n"), [codecheck.ASK, codecheck.NEVER])
        self.assertEqual(f["ask"]["default"], codecheck.ASK)
        self.assertEqual(f["without_mobile"]["options"].split("\n"), [codecheck.TAKE_OFF, codecheck.LET_ON])
        self.assertEqual(f["without_mobile"]["default"], codecheck.TAKE_OFF)
        self.assertEqual(set(codecheck.RULE_FIELDS) - {"name"}, set(f) - {"enabled"})

    def test_a_group_renamed_in_desk_keeps_its_rule(self):
        """A type named by a field writes the record's own name back over that field at each save: after a rename, the first save would point
        the rule at the old name, and the till would stop asking for a code. An update cannot change ``autoname`` on the type, so a property
        setter does. The screen shows the group, never the number."""
        (ps,) = [x for x in MANIFEST["property_setters"] if x["property"] == "autoname"]
        self.assertEqual((ps["doc_type"], ps["value"], ps["property_type"], TYPES[P + " Rule"]["title_field"]), (P + " Rule", "format:RULE-{#####}", "Data", "customer_group"))

    def test_the_code_record_is_named_by_the_code_check_and_holds_what_the_notification_and_the_service_read(self):
        import codecheck
        code = TYPES[P + " Code"]
        self.assertEqual(code["autoname"], "field:challenge")
        f = fields(P + " Code")
        self.assertEqual((f["challenge"]["unique"], f["challenge"]["reqd"]), (1, 1))
        self.assertEqual((f["customer"]["fieldtype"], f["customer"]["options"]), ("Link", "Customer"))
        self.assertEqual((f["mobile"]["fieldtype"], f["mobile"]["options"]), ("Data", "Phone"))
        self.assertEqual(f["status"]["options"].split("\n"), [codecheck.SENT, codecheck.USED])
        self.assertEqual([(f[k]["fieldtype"], f[k]["hidden"]) for k in ("sent_at", "verified_at")], [("Int", 1)] * 2)
        self.assertEqual((f["sent_on"]["fieldtype"], f["sent_on"]["default"], f["given_on"]["fieldtype"]), ("Datetime", "Now", "Datetime"))
        import test_rules
        written = codecheck.code_record(test_rules.context(), "123456", 1)
        self.assertEqual(set(written) | {"verified_at", "sent_on", "given_on"}, set(f))   # every field the service writes exists
        self.assertTrue(set(codecheck.CODE_FIELDS) - {"name"} <= set(f))
        self.assertGreaterEqual(f["code"]["length"], codecheck.LENGTH)

    def test_a_person_reads_a_name_and_a_time_never_the_codes_id(self):
        code, f = TYPES[P + " Code"], fields(P + " Code")
        self.assertEqual(code["title_field"], "customer_name")
        shown = [x for x in f.values() if not x.get("hidden")]
        self.assertFalse(any("UTC" in x["label"] or "seconds" in x["label"] for x in shown))
        self.assertEqual([x["fieldname"] for x in shown if x.get("in_list_view")], ["status", "sent_on"])
        self.assertEqual(f["customer"]["in_list_view"], 0)      # said, so an update takes the column off too

    def test_the_app_is_named_alike_everywhere_and_by_no_code(self):
        (sub,), (en,) = MANIFEST["extension_subscriptions"], [t["words"] for t in MANIFEST["translations"]]
        self.assertEqual({sub["label"], en[P]}, {MANIFEST["title"]})        # the till shows the service's label
        self.assertNotIn(P, MANIFEST["description"])
        self.assertFalse(P in en[P + " Integration"])

    def test_the_words_fit_the_tills_sentence(self):
        self.assertLessEqual(fields(P + " Rule")["words"]["length"], 140)

    def test_the_integration_role_only_reads_the_rules(self):
        row = next(p for p in TYPES[P + " Rule"]["permissions"] if p["role"] != "System Manager")
        self.assertEqual({k for k, v in row.items() if k != "role" and v}, {"read"})
        self.assertEqual(row["role"], P + " Integration")   # so the install makes it (the product's install rule)

    def test_the_code_records_are_the_integration_roles_alone(self):
        (row,) = TYPES[P + " Code"]["permissions"]          # no other role reads a code
        self.assertEqual(row["role"], P + " Integration")
        self.assertEqual({k for k, v in row.items() if k != "role" and v}, {"read", "write", "create"})

    def test_the_feed_registration_fits_the_shops_140_characters(self):
        (reg,) = MANIFEST["registered_applications"]
        self.assertLessEqual(len(reg["description"]), 140)

    def test_both_record_types_open_their_help(self):
        got = {(ps["doc_type"], ps["property"]): ps["value"] for ps in MANIFEST["property_setters"]}
        self.assertTrue(got[(P + " Rule", "documentation")].endswith("#rules"))
        self.assertTrue(got[(P + " Code", "documentation")].endswith("#the-text-message"))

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


if __name__ == "__main__":
    unittest.main()
