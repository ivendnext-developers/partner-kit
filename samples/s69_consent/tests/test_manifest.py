"""S69's laptop tests: the manifest passes the kit's checker and nothing the retailer's install refuses; the app calls no
outside address, holds no money and adds no field to the retailer's records; one consent per customer, purpose and
channel, with the date of each status; the status is a choice, never a tick box; the history is kept; the four starting
purposes, only Service messages needing no consent; the reader role reads and never writes; store staff record but
never delete, and a manager deletes (erasure) and imports; the consents show under the customer; the report lists the
given ones; the help pages. Data only: no service.

    python3 -m unittest discover -s samples/s69_consent/tests -p 'test_*.py'
"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools" / "manifest"))
import site_rules  # noqa: E402
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
P = MANIFEST["prefix"]
CONSENT, PURPOSE, READER = f"{P} Consent", f"{P} Purpose", f"{P} Reader"
DT = {d["name"]: d for d in MANIFEST["doctypes"]}
OUTSIDE = ("extension_subscriptions", "webhooks", "registered_applications", "remote_keys", "desk_actions",
           "notifications", "custom_fields")


def fields(dt):
    return {f["fieldname"]: f for f in DT[dt]["fields"]}


def rights(dt, role):
    row = next(p for p in DT[dt]["permissions"] if p["role"] == role)
    return {k for k, v in row.items() if k != "role" and v}


def coded(m):
    """Every name of the app's own that a person reads on a screen."""
    return [m["prefix"], *(d["name"] for d in m["doctypes"]), f"{m['prefix']} Reader", *(r["name"] for r in m["reports"]),
            *(s["state"] for w in m["workflows"] for s in w["states"]), *(t["action"] for w in m["workflows"] for t in w["transitions"])]


def rule(kind, field):
    return next(r for r in MANIFEST["save_rules"] if r["kind"] == kind and r["field"] == field)


class ManifestTest(unittest.TestCase):
    def test_every_name_a_person_reads_is_plain_and_the_description_names_no_code(self):
        words = MANIFEST["translations"][0]["words"]
        self.assertEqual([c for c in coded(MANIFEST) if not words.get(c) or P in words[c]], [])
        self.assertNotIn(P, MANIFEST["description"])
        self.assertIn("A sender asks before it sends", MANIFEST["description"])      # never that every sender does

    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])
        self.assertEqual(site_rules.refusals(MANIFEST), [])   # nor anything the retailer's install refuses

    def test_no_outside_address_no_money_no_field_on_the_retailers_records(self):
        self.assertEqual(MANIFEST["allowed_urls"], [])
        self.assertFalse([k for k in OUTSIDE if MANIFEST.get(k)])     # no service, feed, key, button, mail or field
        money = [(d, f["fieldname"]) for d in DT for f in DT[d]["fields"] if f["fieldtype"] in ("Currency", "Percent")]
        self.assertEqual(money, [])

    def test_one_consent_per_customer_purpose_and_channel(self):
        r = rule("unique_across", "customer")
        self.assertEqual((r["record_type"], r["mode"], sorted(r["scope_fields"])), (CONSENT, "refuse", ["channel", "purpose"]))
        self.assertNotIn("enabled", r)                                  # on from the install
        self.assertEqual(fields(CONSENT)["customer"].get("search_index"), 1)   # the rule's lookup has its index
        self.assertIn("change its status instead", r["message"])

    def test_each_status_has_its_date(self):
        for field, status in (("given_on", "Given"), ("withdrawn_on", "Withdrawn")):
            r = rule("required_when", field)
            self.assertEqual((r["record_type"], r["mode"]), (CONSENT, "refuse"))
            self.assertEqual(r["conditions"], [{"field": "status", "operator": "=", "value": status}])
            self.assertIn(f'doc.status == "{status}"', fields(CONSENT)[field]["mandatory_depends_on"])  # Desk asks first
            label = fields(CONSENT)[field]["label"]
            self.assertEqual(r["message"], f"Fill in {label}, the date the customer {'gave' if status == 'Given' else 'withdrew'} this consent.")

    def test_the_status_is_a_choice_never_a_tick_box_and_no_record_is_not_given(self):
        f = fields(CONSENT)
        self.assertEqual((f["status"]["fieldtype"], f["status"]["options"], f["status"]["reqd"]), ("Select", "\nGiven\nWithdrawn", 1))
        self.assertFalse([n for n, x in f.items() if x["fieldtype"] == "Check"])
        for n in ("customer", "purpose", "channel", "source"):
            self.assertEqual(f[n].get("reqd"), 1, n)
        self.assertIn("A customer with no record has not given it", f["status"]["description"])
        self.assertEqual(f["purpose"]["options"], PURPOSE)
        self.assertIn("Data sharing", f["channel"]["options"].split("\n"))

    def test_the_status_starts_empty_so_an_imported_row_with_none_is_refused_never_a_yes(self):
        s = fields(CONSENT)["status"]
        self.assertEqual(s["options"].split("\n")[0], "")        # a choice with no empty first option starts as its first one
        self.assertEqual(s["default"], "")                        # said, not left out: an update keeps the default a version drops
        self.assertIn("starts empty", s["description"])

    def test_the_history_is_kept_and_the_name_holds_no_personal_data(self):
        for dt in (CONSENT, PURPOSE):
            self.assertEqual(DT[dt].get("track_changes"), 1, dt)
        self.assertEqual(DT[CONSENT]["autoname"], "format:CNS-{#######}")     # never the customer's name in the record's name
        self.assertFalse(DT[CONSENT].get("make_attachments_public"))           # the evidence stays private
        self.assertEqual(fields(CONSENT)["evidence"]["fieldtype"], "Attach")
        self.assertEqual(DT[CONSENT].get("allow_import"), 1)                   # Data Import loads today's consents

    def test_the_starting_purposes_only_service_messages_needs_no_consent(self):
        rows = {r["name"]: r["values"] for r in MANIFEST["records"] if r["doctype"] == PURPOSE}
        self.assertEqual(sorted(rows), ["Feedback requests", "Offers and news", "Service messages", "Sharing with partners"])
        self.assertEqual([n for n, v in rows.items() if v["needs_no_consent"]], ["Service messages"])
        self.assertTrue(all(v["purpose_name"] == n for n, v in rows.items()))
        self.assertEqual(DT[PURPOSE]["autoname"], "field:purpose_name")
        self.assertEqual(fields(PURPOSE)["purpose_name"].get("set_only_once"), 1)   # senders ask by the record's name
        self.assertEqual(fields(PURPOSE)["needs_no_consent"]["default"], "0")

    def test_the_reader_reads_and_never_writes(self):
        self.assertEqual(rights(CONSENT, READER), {"read", "report", "export"})
        self.assertEqual(rights(PURPOSE, READER), {"read", "report"})

    def test_store_staff_record_and_never_delete_a_manager_erases_a_system_manager_imports(self):
        self.assertEqual(rights(CONSENT, "Sales User"), {"read", "write", "create", "report", "print"})
        self.assertEqual(rights(PURPOSE, "Sales User"), {"read", "report"})
        for role in ("Sales Manager", "System Manager"):
            self.assertIn("delete", rights(CONSENT, role), role)          # a manager erases a customer's consents
            self.assertIn("delete", rights(PURPOSE, role))
        # Data Import's own record is a System Manager's alone: the one-time import is theirs, so no other role holds it
        self.assertEqual([p["role"] for p in DT[CONSENT]["permissions"] if p.get("import")], ["System Manager"])

    def test_consents_under_the_customer_and_the_given_report(self):
        ln = MANIFEST["links"][0]
        self.assertEqual((ln["doctype"], ln["link_doctype"], ln["link_fieldname"]), ("Customer", CONSENT, "customer"))
        rep = MANIFEST["reports"][0]
        self.assertEqual((rep["ref_doctype"], rep["filters"]), (CONSENT, [["status", "=", "Given"]]))
        self.assertTrue(set(rep["columns"]) <= set(fields(CONSENT)) | {"name"})

    def test_each_record_type_opens_its_help(self):
        docs = {ps["doc_type"]: ps["value"] for ps in MANIFEST["property_setters"] if ps["property"] == "documentation"}
        self.assertEqual(sorted(docs), sorted([CONSENT, PURPOSE, f"{P} Data Request"]))
        self.assertTrue(all(v.startswith("https://developer.ivendnext.com/recipes/consent.html#") for v in docs.values()))


if __name__ == "__main__":
    unittest.main()
