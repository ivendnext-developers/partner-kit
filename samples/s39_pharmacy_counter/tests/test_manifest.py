"""S39's manifest passes the kit's checker; five services are on from the install with the down answers the design names
(the dispensary refuses, the front lets the sale through, the Desk refuses); the two till checks fit one POS Profile's
10 seconds beside the age check; the record types, fields and sale details are the ones the service reads; only the
pharmacist-in-charge writes the Pharmacist list, only pharmacists write prescriptions, only the service writes dispensings;
nothing is required and nothing names a role the framework gives by itself."""
import json
import re
import sys
import os
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "tools" / "manifest"), str(HERE.parent / "service"), str(HERE.parent)]
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
SUBS = {s["key"]: s for s in MANIFEST["extension_subscriptions"]}
P, PF = MANIFEST["prefix"], MANIFEST["app"]
DT = {d["name"]: d for d in MANIFEST["doctypes"]}


def perm(dt, role):
    row = next((p for p in DT[dt]["permissions"] if p["role"] == role), None)
    return {k for k, v in (row or {}).items() if k != "role" and v}


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])

    def test_the_pharmacists_print_the_dispensing_label_with_no_step(self):   # KITREADY3b (b)
        rights = {r["role"]: r["rights"] for r in MANIFEST["role_rights"] if r.get("doctype") == "Retail Label Layout"}
        self.assertEqual(rights, {"PP RXC Pharmacist": ["print"], "PP RXC Pharmacist in Charge": ["print"]})

    def test_nine_services_with_the_designs_down_answers(self):
        self.assertEqual({k: (s["point"], s.get("down_answer")) for k, s in SUBS.items()},
                         {"dispensary": ("check", "refuse"), "front": ("check", "allow_and_flag"),
                          "dose": ("capture", "allow_and_flag"), "doses": ("capture", "allow_and_flag"),
                          "desk_order": ("doccheck", "refuse"), "desk_delivery": ("doccheck", "refuse"),
                          "desk_invoice": ("doccheck", "refuse"),
                          "list_due": ("desk_action", None), "erase": ("desk_action", None)})
        for s in SUBS.values():
            self.assertFalse(any(k in s for k in ("enabled", "consent_given", "scope", "secret", "may_approve")))

    def test_each_service_that_asks_who_sells_is_sent_the_cashier_and_no_other(self):   # from 27.1.0 it is sent only when asked for
        self.assertEqual({k for k, s in SUBS.items() if s.get("send_cashier") == 1}, {"dispensary", "front", "dose", "doses"})
        self.assertFalse([k for k, s in SUBS.items() if "send_customer_contact" in s])

    def test_the_two_till_checks_fit_one_profiles_ten_seconds_beside_the_age_check(self):
        disp, front = SUBS["dispensary"]["timeout_seconds"], SUBS["front"]["timeout_seconds"]
        self.assertLessEqual(disp + front, 10)              # the shop's checker counts them as one profile
        self.assertLessEqual(max(disp, front) + 4, 10)      # S37's library copy takes 4 s on the same profile

    def test_the_desk_checks_name_their_record_types_send_stock_qty_and_never_a_draft(self):
        for key, dt in (("desk_order", "Sales Order"), ("desk_delivery", "Delivery Note"), ("desk_invoice", "Sales Invoice")):
            st = SUBS[key]["settings"]
            self.assertEqual((st["record_type"], st["on_validate"]), (dt, False))
            self.assertIn("stock_qty", st["send_fields"])
            self.assertIn(f"{PF}_rx_number", st["send_fields"])
        self.assertIn("against_sales_order", SUBS["desk_delivery"]["settings"]["send_fields"])
        self.assertIn("delivery_note", SUBS["desk_invoice"]["settings"]["send_fields"])

    def test_the_routes_are_the_services_own_and_its_only_addresses_on_one_origin(self):
        import app
        for key, s in SUBS.items():
            path = "/" + s["endpoint_url"].split("/", 3)[3]
            self.assertEqual(app.PRESSES[path] if s["point"] == "desk_action" else
                             app.CAPTURES[path] if s["point"] == "capture" else app.ROUTES[path][0], key)
        self.assertEqual(sorted(MANIFEST["allowed_urls"]), sorted(s["endpoint_url"] for s in SUBS.values()))
        self.assertEqual(len({u.split("/")[2] for u in MANIFEST["allowed_urls"]}), 1)

    def test_the_sale_details_are_the_ones_the_service_reads_and_never_required(self):
        import rxrules
        want = [f"{P} {s}" for s in (rxrules.RX, rxrules.PRESCRIBER, rxrules.LICENCE, rxrules.DIRECTIONS, rxrules.RX_DATE,
                                      rxrules.ADDRESS)]
        self.assertEqual([a for a in MANIFEST["sale_attributes"]], [{"name": n} for n in want])

    def test_the_desk_fields_are_the_ones_the_service_reads_on_each_document(self):
        import rxrules
        for dt in rxrules.DESK_TYPES:
            got = {f["fieldname"] for f in MANIFEST["custom_fields"] if f["dt"] == dt}
            self.assertEqual(got, {f"{PF}_{v}" for v in rxrules.DESK_FIELDS.values()})
        cust = {f["fieldname"]: f["fieldtype"] for f in MANIFEST["custom_fields"] if f["dt"] == "Customer"}
        self.assertEqual(cust[f"{PF}_consent_date"], "Date")       # 0.1.1's types, unchanged: an update may not change one
        self.assertFalse([f for f in MANIFEST["custom_fields"] if f.get("reqd")])

    def test_the_patient_record_holds_every_field_a_schedule_may_need_and_only_the_pharmacists_read_it(self):
        # 0.1.2 (PH-B1d): a record of its own, so the framework's paths that pass a permission level by (the form's
        # change history, the group-by count, the link search) answer only those who read the record at all
        import rxrules
        pat = DT[f"{P} Patient"]
        fields = {f["fieldname"]: f for f in pat["fields"]}
        self.assertTrue({f for _, f, _ in rxrules.IDENTITY} | {"consent_by"} <= set(fields))
        self.assertEqual(fields["consent_date"]["fieldtype"], "Date")
        self.assertIn("parent or guardian", fields["consent_date"]["description"])
        cust = fields["customer"]
        self.assertEqual((cust["fieldtype"], cust["options"], cust.get("reqd"), cust.get("unique")), ("Link", "Customer", 1, 1))
        # named by a hash, never after its customer: the group-by count's assignment branch matches a name, not a type
        self.assertEqual(pat["autoname"], "hash")
        self.assertEqual(pat.get("track_changes"), 1)
        self.assertNotIn("search_fields", pat)
        readers = {p["role"]: {k for k, v in p.items() if v == 1} for p in pat["permissions"]}
        self.assertEqual(set(readers), {f"{P} Pharmacist", f"{P} Pharmacist in Charge", f"{P} Integration",
                                        f"{P} Records Officer", "System Manager"})
        # the shop's installer gives System Manager every right on a record type whose manifest names no System Manager
        # row (PH-B1d run 1), and the framework refuses a row with no right (run 2): read alone is the least (the
        # administrator still reads a patient, run 3, but cannot change or delete one)
        self.assertEqual(readers["System Manager"], {"read"})
        # 0.1.4: the service deletes a patient record only on the Records Officer's press of Erase (``Service.erase``)
        self.assertEqual(readers[f"{P} Integration"], {"read", "delete"})
        self.assertEqual({r for r, k in readers.items() if "delete" in k}, {f"{P} Records Officer", f"{P} Integration"})
        self.assertFalse([r for r, k in readers.items() if k & {"export", "print", "email", "share"}])
        # no Connections link to it: a count there would tell any customer reader the person is a patient
        self.assertFalse([ln for ln in MANIFEST["links"] if ln["link_doctype"] == f"{P} Patient"])

    def test_the_customer_fields_of_0_1_1_stay_empty_and_show_only_while_they_hold_a_value(self):
        # an update may not drop a field (recipes/manifest.md step 6): they stay, shown only until the shop moves them
        cust = {f["fieldname"]: f for f in MANIFEST["custom_fields"] if f["dt"] == "Customer"}
        self.assertEqual(set(cust), {f"{PF}_{f}" for f in ("id_number", "birth_date", "authority", "consent_date", "consent_by")})
        for name, f in cust.items():
            self.assertEqual(f.get("depends_on"), name, name)
            self.assertIn("Not used since version 0.1.2", f["description"], name)
            self.assertTrue(f["label"].endswith("(moved)"), name)
        self.assertFalse([f for f in MANIFEST["custom_fields"] if "permlevel" in f])

    def test_the_prescriptions_date_is_a_date_the_desk_checks_fill_and_never_a_field_the_check_cannot(self):
        for dt in ("Sales Order", "Delivery Note", "Sales Invoice"):
            (f,) = [f for f in MANIFEST["custom_fields"] if f["dt"] == dt and f["fieldname"] == f"{PF}_rx_date"]
            self.assertEqual(f["fieldtype"], "Date")
            # a fill is refused on a field a user does not fill in, and a field the mapping skips would not travel
            self.assertFalse({"read_only", "no_copy", "fetch_from", "permlevel", "hidden"} & set(f), dt)
        for s in SUBS.values():
            if s["point"] == "doccheck":
                self.assertEqual(s["settings"]["fill_fields"], [f"{PF}_rx_date"], s["key"])
                self.assertIn(f"{PF}_rx_date", s["settings"]["send_fields"], s["key"])

    def test_the_prescriptions_register_is_read_only_by_who_reads_the_patient_record(self):
        (rep,) = MANIFEST["reports"]
        self.assertEqual((rep["ref_doctype"], rep["report_type"]), (f"{P} Dispensing", "Report Builder"))
        dts = {d["name"]: d for d in MANIFEST["doctypes"]}
        fields = {f["fieldname"] for f in dts[f"{P} Dispensing"]["fields"]}
        self.assertLessEqual(set(rep["columns"]), fields)
        readers = lambda dt: {p["role"] for p in dts[dt]["permissions"] if p.get("read")}   # noqa: E731
        self.assertLessEqual(set(rep["roles"]), readers(f"{P} Patient"))
        self.assertLessEqual(readers(f"{P} Dispensing"), readers(f"{P} Patient"))
        self.assertIn(["status", "not in", ["Released", "Returned"]], rep["filters"])
        self.assertIn(["give_back", "=", 0], rep["filters"])
        self.assertIn(["prescription", "is", "set"], rep["filters"])
        name = next(f for f in dts[f"{P} Dispensing"]["fields"] if f["fieldname"] == "patient_name")
        self.assertEqual(name["fetch_from"], "customer.customer_name")
        # no age column: a print may not read the patient's birth date yet (README, What the register prints)
        self.assertFalse({c for c in rep["columns"] if "age" in c or "birth" in c or "price" in c})

    def test_the_schedule_holds_every_rule_the_service_reads(self):
        import rxrules
        fields = {f["fieldname"] for f in DT[f"{P} Drug Schedule"]["fields"]}
        for k in ("needs_prescription", "pharmacist_only", "dispensary_only", "validity_days", "max_fills", "qty_cap",
                  "freq_qty", "freq_days", "returnable", "return_gives_back", "needs_directions", "axis",
                  "own_sale_without_rx", "register_books_rx_date"):
            self.assertIn(k, fields)
        self.assertTrue({t for t, _, _ in rxrules.IDENTITY} <= fields)
        self.assertIn("needs_consent", fields)

    def test_the_form_says_that_a_schedule_is_added_exactly_when_the_service_adds_it(self):      # 0.5.0
        import rxrules
        fields = {f["fieldname"]: f for f in DT[f"{P} Drug Schedule"]["fields"]}
        self.assertEqual(fields["substitution_allowed"]["depends_on"], "needs_prescription")     # 1.6.0: it is shown on a class alone
        ticks = {n for n, f in fields.items() if f["fieldtype"] == "Check"} - {"returnable", "return_gives_back", "substitution_allowed"}
        self.assertEqual(ticks, set(rxrules.CLASS_TICKS) | set(rxrules.ADDED_TICKS), "a new tick is a class's or an addition's")
        self.assertEqual({n for n, f in fields.items() if f["fieldtype"] in ("Int", "Float")}, set(rxrules.ADDED_LIMITS))
        self.assertEqual(fields["added_section"]["depends_on"],
                         "eval:" + " || ".join(f"doc.{k}" for k in ("any_cashier", *rxrules.ADDED_TICKS, *rxrules.ADDED_LIMITS)))
        self.assertEqual(fields["any_cashier"]["depends_on"],
                         "eval:" + " && ".join(f"doc.{k} != 1" for k in rxrules.CLASS_TICKS if k != "any_cashier"))

    def test_the_facts_and_the_apps_own_alternatives(self):      # 0.6.0
        import substitutes
        item = {f["fieldname"] for f in MANIFEST["custom_fields"] if f["dt"] == "Item"}
        self.assertTrue({f"{PF}_{f}" for f in substitutes.FACTS} <= item)
        mark, = [f for f in MANIFEST["custom_fields"] if f["dt"] == "Item Alternative"]
        self.assertEqual((mark["fieldname"], mark["read_only"]), (f"{PF}_{substitutes.MATCHED}", 1))
        rights = {r["doctype"]: r["rights"] for r in MANIFEST["role_rights"] if r["role"] == f"{P} Integration"}
        self.assertEqual({d: r for d, r in rights.items() if r != ["read"]},
                         {"Item": ["read", "write"], "Item Alternative": ["read", "write", "create", "delete"]})

    def test_who_writes_what(self):
        self.assertEqual(perm(f"{P} Pharmacist", "System Manager") & {"write", "create", "delete"}, set())
        self.assertIn("write", perm(f"{P} Pharmacist", f"{P} Pharmacist in Charge"))
        self.assertEqual(perm(f"{P} Pharmacist", f"{P} Pharmacist") & {"write", "create"}, set())
        self.assertEqual(perm(f"{P} Prescription", f"{P} Integration"), {"read", "delete"})     # 0.1.4: Erase only
        self.assertIn("create", perm(f"{P} Prescription", f"{P} Pharmacist"))
        self.assertEqual(perm(f"{P} Prescription", "System Manager") & {"write", "create"}, set())
        self.assertEqual(perm(f"{P} Dispensing", f"{P} Integration"), {"read", "write", "create", "delete"})
        for role in ("System Manager", f"{P} Pharmacist"):
            self.assertEqual(perm(f"{P} Dispensing", role) & {"write", "create", "delete"}, set())
        # the pharmacist-in-charge may release a stuck reservation by hand, never make or delete one
        self.assertEqual(perm(f"{P} Dispensing", f"{P} Pharmacist in Charge") & {"write", "create", "delete"}, {"write"})

    def test_only_the_records_officer_destroys_a_prescription_or_a_dispensing(self):
        # a law keeps a prescription for years (AE 25, SA 3 and its register 5, GH 2, KE 2 if not repeatable): a permission
        # row is role-wide, so no role that works the counter may delete one; the shop gives the officer's role for the act,
        # and the officer deletes the patient's record too when the last of their periods ends
        officer = f"{P} Records Officer"
        for dt in (f"{P} Prescription", f"{P} Dispensing"):
            deleters = {p["role"] for p in DT[dt]["permissions"] if p.get("delete")}
            self.assertEqual(deleters, {officer, f"{P} Integration"}, dt)     # 0.1.4: the service, on the officer's press
            self.assertEqual(perm(dt, officer), {"read", "report", "delete"}, dt)
        self.assertEqual(perm(f"{P} Patient", officer), {"read", "report", "delete"})
        for d in MANIFEST["doctypes"]:
            if d["name"] not in (f"{P} Prescription", f"{P} Dispensing", f"{P} Patient", f"{P} Erasure"):
                self.assertFalse([p for p in d.get("permissions") or [] if p["role"] == officer], d["name"])
        self.assertEqual(perm(f"{P} Prescription", f"{P} Pharmacist in Charge") & {"delete"}, set())

    def test_the_dispensarys_check_fills_the_date_at_its_own_address_and_the_front_is_unchanged(self):
        # 0.1.4 (PB-27): a fill only its subscription lists, at an address only 0.1.4 calls (a 0.1.3 shop's list is empty)
        import app
        import rxrules
        disp, front = SUBS["dispensary"], SUBS["front"]
        # 0.1.6 (PH-K5): the prescriber and the licence too, at 0.1.6's own address; its list is the address's exactly
        # 0.2.4 (PH-AF-KIT): and the prescriber's address, at 0.2.4's own address (a shop on 0.1.6 keeps its list)
        listed = [f"{P} {x}" for x in (rxrules.RX_DATE, rxrules.PRESCRIBER, rxrules.LICENCE, rxrules.ADDRESS)]
        self.assertEqual(disp["settings"], {"fill_attributes": listed})
        path = "/" + disp["endpoint_url"].split("/", 3)[3]
        self.assertEqual([f"{P} {x}" for x in app.FILLS[path]], listed)
        self.assertTrue(set(listed) <= {a["name"] for a in MANIFEST["sale_attributes"]})
        self.assertIn(f"{P} {rxrules.RX_DATE}", {a["name"] for a in MANIFEST["sale_attributes"]})
        # the front refuses every prescription line before the date rule, so a fill there could never fire
        self.assertNotIn("settings", front)
        self.assertNotIn("/" + front["endpoint_url"].split("/", 3)[3], app.FILLS)

    def test_the_dispensing_label_prints_three_item_fields_and_the_dose_within_the_doors_limits(self):
        (lay,) = MANIFEST["label_layouts"]
        self.assertTrue(lay["label_name"].startswith(P))
        t = lay["template"]
        items = re.findall(r"\{item\.([a-z0-9_]+)\}", t)
        details = re.findall(r"\{detail\.([^}]+)\}", t)
        self.assertEqual(sorted(items), sorted({f"{PF}_strength", f"{PF}_route", f"{PF}_storage"}))
        own = {c["fieldname"]: c for c in MANIFEST["custom_fields"] if c["dt"] == "Item"}
        for f in items:          # the door prints Data, Select, Int or Check, open to every role
            self.assertEqual((own[f]["fieldtype"], own[f].get("permlevel", 0)), ("Data", 0), f)
        self.assertNotIn(f"{{item.{PF}_directions}}", t)          # Small Text: the door refuses it
        self.assertEqual(details, ["Dose"])                     # the line detail the shop makes before installing
        self.assertIn("{uom}", t)                               # the line's unit, from a basket line
        self.assertNotIn("{barcode", t)                         # a part pack's unit has no barcode of its own
        self.assertNotIn("<style", t)                           # braces in a style block read as placeholders

    def test_the_dose_is_asked_at_the_scan_of_a_medicine_the_label_prints(self):
        # 0.2.5 (RXC-DOSE-FROM-RX): a scan service whose filter is the field every medicine on the dispensing label has
        # (its Strength: an own Item field holding a value, at level 0); the line detail it fills is the label's
        import rxrules
        dose = SUBS["dose"]
        self.assertEqual(dose["settings"], {"event": "scan", "item_field": f"{PF}_strength"})
        own = {c["fieldname"]: c for c in MANIFEST["custom_fields"] if c["dt"] == "Item"}
        self.assertEqual((own[f"{PF}_strength"]["fieldtype"], own[f"{PF}_strength"].get("permlevel", 0)), ("Data", 0))
        self.assertLessEqual(dose["timeout_seconds"], 3)          # a scan's time to answer
        (lay,) = MANIFEST["label_layouts"]
        self.assertIn("{detail.%s}" % rxrules.DOSE, lay["template"])

    def test_the_doses_are_asked_when_the_patient_is_put_on_the_sale(self):
        # 1.3.0 (Partner KE-POS-ASKS H2): a customer-select service, beside the scan's, in a select's time to answer
        doses = SUBS["doses"]
        self.assertEqual(doses["settings"], {"event": "customer_select"})
        self.assertLessEqual(doses["timeout_seconds"], 3)

    def test_the_erasure_is_the_records_officers_act_and_its_record_is_changed_by_nobody(self):
        officer, integ = f"{P} Records Officer", f"{P} Integration"
        self.assertEqual(perm(f"{P} Erasure", officer), {"read", "create", "report", "print"})
        self.assertEqual(perm(f"{P} Erasure", integ), {"read", "write"})
        self.assertEqual(perm(f"{P} Erasure", "System Manager"), {"read", "report", "print"})
        self.assertFalse([p for p in DT[f"{P} Erasure"]["permissions"] if p.get("delete")])
        acts = {a["service"]: a for a in MANIFEST["desk_actions"]}
        self.assertEqual(set(acts), {"list_due", "erase"})
        for a in acts.values():
            self.assertEqual((a["record_type"], a["roles"]), (f"{P} Erasure", [officer]))
        self.assertEqual(acts["erase"]["states"], ["Listed"])
        self.assertTrue(acts["erase"]["confirm_text"])
        for a in acts.values():         # the door refuses a confirm sentence over 140 characters at install (bench run 5)
            self.assertLessEqual(len(a.get("confirm_text") or ""), 140, a["label"])
        self.assertEqual([(i["fieldname"], i.get("reqd")) for i in acts["erase"]["inputs"]], [("reference", 1)])
        # the period is the shop's own number: a default would be wrong in every market but one
        (keep,) = [f for f in DT[f"{P} Settings"]["fields"] if f["fieldname"] == "keep_years"]
        self.assertEqual((keep["fieldtype"], keep.get("default")), ("Int", None))
        # the integration user deletes only the patient's own three record types
        self.assertEqual({d["name"] for d in MANIFEST["doctypes"] for p in d.get("permissions") or []
                          if p["role"] == integ and p.get("delete")},
                         {f"{P} Patient", f"{P} Prescription", f"{P} Dispensing"})

    def test_the_prescription_image_is_said_to_be_private_on_the_desk(self):
        img = next(f for f in DT[f"{P} Prescription"]["fields"] if f["fieldname"] == "image")
        self.assertEqual(img["fieldtype"], "Attach")
        self.assertNotIn("make_attachment_public", img)      # the field's own setting: private when attached on the Desk
        self.assertNotIn("make_attachments_public", DT[f"{P} Prescription"])
        self.assertIn("Private when attached on the Desk", img["description"])

    def test_no_market_in_the_apps_code_or_names(self):
        # a market's rules are its schedules, records the shop loads (README step 4): never a name in code. Its words to a
        # reader may give examples. The trade's own words (Drug Schedule, Pharmacist) are this app's, so only markets are barred
        import tokenize
        names_re = re.compile(r"kenya|nigeria|ghana|egypt|saudi|emirat|dubai|abu_?dhabi|jordan|mexic|nairobi|lagos|accra|"
                              r"cairo|riyadh|amman|sfda|nafdac|mohap|cofepris|tatmeen|nphies|jfda", re.I)
        codes = {"ke", "ng", "gh", "eg", "sa", "ae", "uae", "jo", "mx", "ksa", "dha", "doh", "eda", "ppb", "nhia", "pdpl"}

        def market(n):  # a market's name anywhere in a name, or its code as one part of it (KE_DAYS, pp_rxc_sa_id)
            return names_re.search(n) or any(x.lower() in codes for x in re.split(r"[_\s-]+", n))
        code_word = re.compile(r"\b(KE|NG|GH|EG|SA|AE|UAE|JO|MX|KSA)\b")      # a market's code as a value the code compares
        for py in ("rxrules.py", "service/app.py"):
            with open(HERE.parent / py, encoding="utf-8") as f:
                toks = list(tokenize.generate_tokens(f.readline))
            idents = [t.string for t in toks if t.type == tokenize.NAME]
            self.assertFalse([i for i in idents if market(i)], py)
            # the strings the code holds, its docstrings left out (words to a reader may give examples)
            text = {tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", tokenize.STRING)}   # an f-string's text, 3.12+
            strings = [t.string for t in toks if t.type in text and not t.string.startswith(('"""', 'r"""'))]
            self.assertFalse([x for x in strings if code_word.search(x) or names_re.search(x)], py)
        names = [MANIFEST["app"], MANIFEST["prefix"], MANIFEST["title"]] + [d["name"] for d in MANIFEST["doctypes"]] + \
                [f["fieldname"] for d in MANIFEST["doctypes"] for f in d["fields"]] + \
                [p["role"] for d in MANIFEST["doctypes"] for p in d.get("permissions") or []] + \
                [f["fieldname"] for f in MANIFEST["custom_fields"]] + [a["name"] for a in MANIFEST["sale_attributes"]]
        self.assertFalse([n for n in names if market(n)], names)

    def test_the_dispensing_is_named_by_the_services_key_and_every_record_keeps_its_changes(self):
        self.assertEqual(DT[f"{P} Dispensing"]["autoname"], "field:key")
        for d in MANIFEST["doctypes"]:
            if not d.get("istable"):
                self.assertEqual(d.get("track_changes"), 1, d["name"])

    def test_the_licence_reminders_go_to_the_pharmacist_in_charge(self):
        n = {x["document_type"]: x for x in MANIFEST["notifications"]}
        for dt in (f"{P} Pharmacist", f"{P} Premises Licence"):
            self.assertEqual((n[dt]["event"], n[dt]["date_changed"]), ("Days Before", "valid_until"))
            self.assertEqual(n[dt]["recipients"], [{"receiver_by_role": f"{P} Pharmacist in Charge"}])

    def test_a_user_renamed_in_desk_stays_a_pharmacist(self):
        """A type named by a field writes the record's own name back over that field at each save: after a rename, the first save would point
        the record at the old sign-in, and the till would refuse that pharmacist. An update cannot change ``autoname`` on the type, so a property
        setter does. The screen shows the pharmacist's name, never the number."""
        (ps,) = [p for p in MANIFEST["property_setters"] if p["property"] == "autoname"]
        self.assertEqual((ps["doc_type"], ps["value"], ps["property_type"]), (f"{P} Pharmacist", "format:PHARMACIST-{#####}", "Data"))
        kind = DT[f"{P} Pharmacist"]
        (user,) = [f for f in kind["fields"] if f["fieldname"] == "user"]
        self.assertEqual((kind["autoname"], kind["title_field"], user["unique"]), ("field:user", "full_name", 1))     # the type as first listed; still one record a user
        (name,) = [f for f in kind["fields"] if f["fieldname"] == "full_name"]
        self.assertEqual((name["fetch_from"], name["fetch_if_empty"]), ("user.full_name", 1))                         # never headed by a number

    def test_each_record_type_opens_its_help(self):
        own = {d["name"] for d in MANIFEST["doctypes"] if not d.get("istable")}
        got = {p["doc_type"] for p in MANIFEST["property_setters"] if p["property"] == "documentation"}
        self.assertEqual(got, own - {f"{P} Prescription Item", f"{P} Item Schedule"})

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

    def test_the_prescriptions_quantity_shows_the_items_stock_unit_beside_it(self):   # 1.3.2
        names = [f["fieldname"] for f in DT[f"{P} Prescription Item"]["fields"]]
        self.assertEqual(names[names.index("qty") + 1], "stock_uom")
        f = next(f for f in DT[f"{P} Prescription Item"]["fields"] if f["fieldname"] == "stock_uom")
        self.assertEqual((f["fieldtype"], f["options"], f["fetch_from"], f["read_only"], f["in_list_view"]),
                         ("Link", "UOM", "item_code.stock_uom", 1, 1))

    def test_the_install_makes_the_line_detail_the_label_prints(self):   # 1.3.2
        details = set(re.findall(r"\{detail\.([^}]+)\}", json.dumps(MANIFEST["label_layouts"])))
        made = {r["values"]["attribute_name"] for r in MANIFEST["records"]
                if r["doctype"] == "Transaction Item Attribute" and r["values"].get("active")}
        self.assertIn("Dose", details)
        self.assertEqual(details - made, set(), "each line detail the label prints is made by the install")


if __name__ == "__main__":
    unittest.main()
