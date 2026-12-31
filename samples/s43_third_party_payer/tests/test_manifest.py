"""S43's manifest passes the kit's checker; it installs the payer door's subscription, the claims clerk's seven Desk
buttons (Bill to the customer among them), the records, the barred tick on Customer and the reports; members and claims
are read by the claims clerk and the service only, never a till role; the record types and fields are the ones the
service reads and writes."""
import csv
import json
import sys
import os
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "tools" / "manifest"), str(HERE.parent / "service"), str(HERE.parent)]
import app  # noqa: E402
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
P = MANIFEST["prefix"]
DT = {d["name"]: d for d in MANIFEST["doctypes"]}


def fields(dt):
    return {f["fieldname"] for f in DT[dt]["fields"]}


def roles(dt):
    return {p["role"] for p in DT[dt]["permissions"]}


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])

    def test_the_payer_door_s_subscription_and_seven_desk_buttons(self):
        subs = {s["key"]: s for s in MANIFEST["extension_subscriptions"]}
        self.assertEqual({k: s["point"] for k, s in subs.items()},
                         {"payer": "payer", **{k: "desk_action" for k in ("claims", "file", "remit", "ready", "settle",
                                                                           "billback", "report")}})
        self.assertEqual(sorted(app.NOW), sorted(subs))
        for s in subs.values():
            self.assertEqual(app.ROUTES[s["endpoint_url"].split("8142", 1)[1]][0], s["key"])
            self.assertIn(s["endpoint_url"], MANIFEST["allowed_urls"])
        self.assertEqual(MANIFEST["version"], "0.10.0")
        self.assertEqual(next(t["words"] for t in MANIFEST["translations"] if t["language"] == "en")[P], MANIFEST["title"])   # the menu's heading

    def test_the_payer_service_carries_only_settings_the_door_takes_and_never_a_clearing_mode(self):
        payer = next(s for s in MANIFEST["extension_subscriptions"] if s["point"] == "payer")
        self.assertEqual(set(payer.get("settings") or {}) - {"prescription", "bill_back_role", "line_net"}, set())
        self.assertIs(payer["settings"]["line_net"], True)    # each line's net, so a whole-sale discount bills right
        self.assertNotIn("clearing_mode", payer.get("settings") or {})
        self.assertLessEqual(payer["timeout_seconds"], 5)
        bill = next(a for a in MANIFEST["desk_actions"] if a["service"] == "billback")
        self.assertEqual((bill["record_type"], bill["placement"], bill["roles"]),
                         (f"{P} Claim", "form", [f"{P} Claims Clerk"]))

    def test_members_and_claims_are_never_a_till_roles(self):
        for dt in (f"{P} Member", f"{P} Claim", f"{P} Claim Batch", f"{P} Remittance", f"{P} Sponsor Report", f"{P} Approval"):
            self.assertEqual(roles(dt), {"System Manager", f"{P} Claims Clerk", f"{P} Integration"}, dt)

    def test_the_role_rights_are_the_services_reads_and_the_clerks_customer_list(self):
        """The service's reads beyond the feed's, and the claims clerk's Select on Customer: a new plan member's (and
        payer's) Customer box searches and checks the customer with Select alone, so the clerk enrols members and never
        opens a customer's record."""
        rights = {(r["doctype"], r["role"]): r["rights"] for r in MANIFEST["role_rights"]}
        self.assertEqual(rights, {**{(dt, f"{P} Integration"): ["read"] for dt in
                                     ("Retail Payer Record", "Item", "Item Price", "Price List", "Customer", "System Settings")},
                                  ("Customer", f"{P} Claims Clerk"): ["select"],
                                  (f"{P} Member", f"{P} Member Import"): ["read", "write", "create", "import"],
                                  ("Customer", f"{P} Member Import"): ["select"]})
        for dt in (f"{P} Member", f"{P} Payer"):
            self.assertIn("Customer", {f.get("options") for f in DT[dt]["fields"] if f["fieldtype"] == "Link"}, dt)
            self.assertTrue(next(p for p in DT[dt]["permissions"] if p["role"] == f"{P} Claims Clerk")["create"], dt)

    def test_members_come_in_from_a_file_by_a_role_of_their_own(self):
        """Desk's Data Import takes the member record and no other. A site's update leaves out a record type's *allow import* and
        then stops at an *Import* right on its rows, so the two are a property setter and a ``role_rights`` entry."""
        self.assertEqual([(p["doc_type"], p["value"]) for p in MANIFEST["property_setters"] if p["property"] == "allow_import"], [(f"{P} Member", "1")])
        self.assertEqual([(r["doctype"], r["role"], r["rights"]) for r in MANIFEST["role_rights"] if "import" in r["rights"]],
                         [(f"{P} Member", f"{P} Member Import", ["read", "write", "create", "import"])])
        self.assertEqual([n for n, d in DT.items() if d.get("allow_import") or any(p.get("import") for p in d["permissions"])], [])

    def test_a_list_loaded_twice_enrols_nobody_twice(self):
        """The same customer, plan, number and first day is one member; a renewal from a later day is another. The rule's field has its
        index: the site refuses the rule without one on a list past 10,000 members."""
        (rule,) = MANIFEST["save_rules"]
        self.assertEqual((rule["record_type"], rule["kind"], rule["mode"], rule["field"], rule["scope_fields"]),
                         (f"{P} Member", "unique_across", "refuse", "customer", ["plan", "member_number", "valid_from"]))
        self.assertEqual(next(f for f in DT[f"{P} Member"]["fields"] if f["fieldname"] == "customer")["search_index"], 1)

    def test_the_example_file_has_the_members_own_columns(self):
        with open(HERE.parent / "members_example.csv", encoding="utf-8", newline="") as f:
            head, *rows = csv.reader(f)
        self.assertEqual(head, [f["label"] for f in DT[f"{P} Member"]["fields"] if f.get("label") and not f.get("read_only") and f["fieldname"] != "active"])
        self.assertTrue(rows and all(len(r) == len(head) and all(r[:2]) and r[head.index("Member number")] for r in rows))

    def test_only_the_clerk_and_the_service_write_claims_and_no_one_deletes_one(self):
        for p in DT[f"{P} Claim"]["permissions"]:
            self.assertFalse(p["delete"], p["role"])
        self.assertTrue(next(p for p in DT[f"{P} Claim"]["permissions"] if p["role"] == f"{P} Integration")["create"])

    def test_a_claims_status_is_never_typed(self):
        status = next(f for f in DT[f"{P} Claim"]["fields"] if f["fieldname"] == "status")
        self.assertEqual(status.get("read_only"), 1)
        payer = next(s for s in MANIFEST["extension_subscriptions"] if s["point"] == "payer")
        self.assertEqual(payer["settings"]["bill_back_role"], f"{P} Integration")

    def test_the_claims_sale_is_shown_as_text_which_desks_search_reads(self):
        """The *Claim* box of a remittance line searches a record's text and Link fields and never a Dynamic Link, so the
        claim's *Sale* is shown as text. Its own type stays as installed, which an update may not change, and claims
        made by any earlier version are found too: nothing is copied."""
        claim, line = DT[f"{P} Claim"], DT[f"{P} Remittance Line"]
        shown = {(s["doc_type"], s.get("field_name"), s["property"]): s["value"] for s in MANIFEST["property_setters"]}
        self.assertEqual(shown.get((f"{P} Claim", "sale", "fieldtype")), "Read Only")
        self.assertEqual(next(f for f in claim["fields"] if f["fieldname"] == "sale")["fieldtype"], "Dynamic Link")
        self.assertEqual((claim["title_field"], claim["show_title_field_in_link"], claim["search_fields"].split(",")[0]), ("sale", 1, "sale"))
        self.assertIn("customer", claim["search_fields"].split(","))
        self.assertEqual(next(f for f in line["fields"] if f["fieldname"] == "claim_ref")["options"], f"{P} Claim")

    def test_the_reports_on_claims_name_each_by_its_sale(self):
        for r in MANIFEST["reports"]:
            if r["ref_doctype"] == f"{P} Claim":
                self.assertIn("sale", r["columns"], r["name"])

    def test_a_claims_name_is_its_reference_so_a_second_insert_is_refused(self):
        self.assertEqual(DT[f"{P} Claim"]["autoname"], "field:claim_ref")

    def test_the_fields_the_service_reads_and_writes_exist(self):
        self.assertTrue({"code", "title", "customer", "active", "valid_from", "valid_to", "needs_member_number",
                         "needs_card_serial", "needs_gtin", "needs_prescription", "needs_dose_frequency"}
                        <= fields(f"{P} Payer"))
        self.assertTrue({"payer", "price_list", "formulary", "covers", "copay_percent", "invoice_upper_limit",
                         "max_patient_amount", "allowance", "discount_order", "copay_order", "no_partial_refund", "active"}
                        <= fields(f"{P} Plan"))
        self.assertTrue({"customer", "plan", "member_number", "card_serial", "policy_number", "valid_from",
                         "valid_to", "active"} <= fields(f"{P} Member"))
        self.assertTrue({"claim_ref", "status", "payer_share", "received", "billed_back", "batch", "returns",
                         "rejection_reason", "lines", "submitted_on", "incomplete_reason"} <= fields(f"{P} Claim"))
        self.assertTrue(set(app.FORMULARY_FIELDS) - {"idx"}
                        <= fields(f"{P} Formulary Item"))
        self.assertTrue({"claim_ref", "paid", "rejected", "reason", "expected", "result"}
                        <= fields(f"{P} Remittance Line"))
        cf = {c["fieldname"] for c in MANIFEST["custom_fields"]}
        self.assertEqual(cf, {"pp_icp_insurance_barred"})

    def test_the_records_the_service_writes_back_are_read_with_every_field_of_their_lines(self):
        """A save clears a line's field that is sent without its value."""
        for dt, takes in (("Claim Line", app.CLAIM_LINES), ("Remittance Line", app.REMIT_LINES)):
            self.assertEqual({f["fieldname"] for f in DT[f"{P} {dt}"]["fields"] if not f["fieldtype"].endswith("Break")}, set(takes) - {"idx", "name"}, dt)
        self.assertLessEqual(set(app.CLAIM_FIELDS) - {"name", "creation", "modified"}, fields(f"{P} Claim"))
        self.assertLessEqual(set(app.WRITTEN) | {"billed_back", "incomplete_reason"}, set(app.CLAIM_FIELDS))
        self.assertLessEqual(set(app.REMIT_FIELDS) - {"name", "creation"}, fields(f"{P} Remittance"))

    def test_a_plans_insurer_link_and_a_payers_own_columns(self):
        """Off until filled; the link's key is read by the administrator and the service alone; the words of each list are the code's own."""
        import claims
        import insurers
        f = {dt: {x["fieldname"]: x for x in DT[f"{P} {dt}"]["fields"]} for dt in ("Plan", "Payer", "File Column", "Insurer Link", "Approval", "Claim Batch", "Claim")}
        self.assertEqual((f["Plan"]["link"]["options"], f["Plan"]["link"].get("reqd"), f["Payer"]["file_columns"].get("reqd")), (f"{P} Insurer Link", None, None))
        self.assertEqual(roles(f"{P} Insurer Link"), {"System Manager", f"{P} Integration"})
        self.assertEqual(f["Insurer Link"]["kind"]["options"].split("\n"), [insurers.PRACTICE, insurers.SERVICE])
        self.assertEqual(f["Insurer Link"]["kind"]["set_only_once"], 1)          # a real insurer is never left on a practice one, or the other way
        self.assertEqual(f["File Column"]["shows"]["options"].split("\n"), list(claims.SHOWS))
        self.assertEqual((f["Payer"]["date_format"]["options"].split("\n"), f["Payer"]["date_format"]["default"]), (list(claims.DATES), "YYYY-MM-DD"))
        self.assertEqual(tuple(f["Approval"]["status"]["options"].split("\n")), app.APPROVAL_STATUSES)
        self.assertLessEqual(set(app.APPROVAL_FIELDS) - {"name", "modified"}, set(f["Approval"]))
        self.assertLessEqual({"claim_ref", "payer", "plan", "customer", "said", "sale", "sale_doctype"}, set(f["Approval"]))
        self.assertLessEqual(set(app.LINK_FIELDS) - {"name"}, set(f["Insurer Link"]))
        self.assertEqual((DT[f"{P} Approval"]["autoname"], "held" in f["Claim Batch"], "approval" in f["Claim"]), ("field:claim_ref", True, True))
        self.assertIn("On a plan that asks its insurer, each press of Payer also sends", MANIFEST["description"])

    def test_the_allowance_is_on_the_plan_and_off_until_filled(self):
        f = next(f for f in DT[f"{P} Plan"]["fields"] if f["fieldname"] == "allowance")
        self.assertEqual((f["label"], f["fieldtype"], f.get("default"), f.get("reqd")), ("Monthly allowance per customer", "Currency", None, None))

    def test_a_rows_own_copay_and_the_program_are_off_until_filled(self):
        """A number box keeps an empty value as 0, so 0 is *the plan's*, and *no co-pay* is a tick of its own."""
        row, plan = ({f["fieldname"]: f for f in DT[f"{P} {n}"]["fields"]} for n in ("Formulary Item", "Plan"))
        self.assertEqual([(row[n]["fieldtype"], row[n].get("default")) for n in ("copay_percent", "no_copay")], [("Percent", None), ("Check", None)])
        self.assertTrue(row["copay_percent"]["description"].startswith("0: the plan's own."))
        self.assertLessEqual(set(app.PROGRAM_FIELDS) - {"name"}, set(plan))
        self.assertEqual({(plan[n]["fieldtype"], plan[n].get("default"), plan[n].get("reqd")) for n in app.PROGRAM_FIELDS[1:]}, {("Int", None, None)})
        self.assertEqual((plan["name_patients"]["fieldtype"], plan["name_patients"].get("default")), ("Check", None))      # no patient is named by default
        self.assertNotIn("depends_on", plan["formulary"])       # a plan of every item has rows that differ too

    def test_what_a_program_reads_is_said_in_the_description(self):
        self.assertIn("On a plan with a patient program, it also reads that customer's sales of the items on the sale", MANIFEST["description"])

    def test_the_sponsors_report_names_no_patient(self):
        self.assertEqual(fields(f"{P} Sponsor Report"), {"plan", "payer", "made_on", "csv"})
        self.assertLessEqual({"units", "free_units"}, fields(f"{P} Claim Line"))
        a = next(a for a in MANIFEST["desk_actions"] if a["service"] == "report")
        self.assertEqual((a["record_type"], a["placement"], a["roles"]), (f"{P} Plan", "form", [f"{P} Claims Clerk"]))

    def test_the_plan_selects_carry_the_rules_own_words(self):
        import copay
        opts = {f["fieldname"]: f.get("options", "").split("\n") for f in DT[f"{P} Plan"]["fields"]}
        self.assertEqual(opts["discount_order"], [copay.BEFORE_LIMIT, copay.AFTER_LIMIT])
        self.assertEqual(opts["copay_order"], [copay.BEFORE_DISCOUNT, copay.AFTER_DISCOUNT])
        self.assertEqual(opts["covers"], [copay.FORMULARY_ONLY, copay.EVERY_ITEM])
        import claims
        status = next(f for f in DT[f"{P} Claim"]["fields"] if f["fieldname"] == "status")
        self.assertEqual(tuple(status["options"].split("\n")), claims.STATUSES)

    def test_nothing_is_required_on_the_shops_own_records(self):
        for c in MANIFEST["custom_fields"]:
            self.assertFalse(c.get("reqd"))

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
        names |= {r["role"] for r in m.get("role_rights", []) if not r["role"].endswith(" Integration")}
        (en,) = [t["words"] for t in m["translations"] if t["language"] == "en"]
        self.assertEqual(sorted(n for n in names if n.startswith(m["prefix"]) and n not in en), [])
        self.assertTrue(all(w and not w.startswith(m["prefix"]) for w in en.values()))


if __name__ == "__main__":
    unittest.main()
