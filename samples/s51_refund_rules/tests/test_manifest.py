"""S51's manifest passes the kit's checker; its two checks are on from the install and let the refund go on when down; the settings
record is named Default with the fields the service reads and two tables of payment methods, readable by the integration
role only, and opens its help; and a request's steps still count after the retailer changes them."""
import copy
import json
import sys
import os
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "tools" / "manifest"), str(HERE.parent / "service"), str(HERE.parent)]
import refunds  # noqa: E402
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
TYPES = {d["name"]: d for d in MANIFEST["doctypes"]}
SETTINGS, REQUEST = TYPES[MANIFEST["prefix"] + " Settings"], TYPES[MANIFEST["prefix"] + " Refund Approval"]
P = MANIFEST["prefix"] + " "
STORE, HEAD = P + "Store Approver", P + "Head Office"
FIELDS = {f["fieldname"]: f for f in SETTINGS["fields"]}


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])

    def test_two_checks_that_let_the_refund_go_on_when_down(self):
        self.assertEqual([(s["key"], s["point"], s["down_answer"], s["timeout_seconds"]) for s in MANIFEST["extension_subscriptions"]],
                         [("refunds", "check", "allow_and_flag", 3), ("approvals", "check", "allow_and_flag", 3)])
        for sub in MANIFEST["extension_subscriptions"]:
            self.assertFalse(any(k in sub for k in ("enabled", "consent_given", "scope", "secret", "may_approve")))

    def test_the_first_checks_entry_stays_as_every_site_has_it(self):       # a changed entry is switched off by the update, its consent cleared
        self.assertEqual(MANIFEST["extension_subscriptions"][0], {
            "key": "refunds", "point": "check", "label": "Refund rules", "endpoint_url": "https://host.docker.internal:8125/rfr/check",
            "timeout_seconds": 3, "down_answer": "allow_and_flag"})
        self.assertEqual(MANIFEST["registered_applications"], [{
            "name": "PP RFR Settings feed", "description": "the refund rules service reads the retailer's refund settings as this user",
            "events": ["PP RFR Settings"], "reads_events": False}])

    def test_each_route_is_the_services_own_and_there_is_no_other_address(self):
        import app
        self.assertEqual({"/" + s["endpoint_url"].split("/", 3)[3]: s["key"] for s in MANIFEST["extension_subscriptions"]}, app.KEYS)
        self.assertEqual(MANIFEST["allowed_urls"], [s["endpoint_url"] for s in MANIFEST["extension_subscriptions"]])

    def test_the_settings_record_is_named_default_with_the_fields_the_service_reads(self):
        import refunds
        self.assertEqual(SETTINGS["autoname"], "field:title")
        self.assertEqual((FIELDS["title"]["default"], FIELDS["title"]["unique"]), ("Default", 1))
        self.assertEqual(FIELDS["same_methods"]["fieldtype"], "Check")
        self.assertEqual(FIELDS["same_methods"].get("default"), "0")                 # every rule off until the retailer sets it
        self.assertEqual((FIELDS["store_credit"]["options"], FIELDS["store_credit"]["mandatory_depends_on"]),
                         ("Mode of Payment", "same_methods"))
        doc = {"same_methods": 1, "store_credit": "SC", "always_allowed": [{"mode_of_payment": "A"}],
               "without_sale": [{"mode_of_payment": "B"}], "no_discounted": 1, "till_from": 100, "desk_from": 250.5, "limit_currency": "AED"}
        self.assertEqual(set(doc), {n for n, f in FIELDS.items() if f["fieldtype"] != "Section Break"} - {"title"})                           # the service reads every field
        self.assertEqual(refunds.settings_of(doc), {"same_methods": True, "store_credit": "SC", "always": ["A"],
                                                    "without_sale": ["B"], "no_discounted": True, "till_from": 100,
                                                    "desk_from": Decimal("250.5"), "currency": "AED"})

    def test_both_tables_are_payment_methods_never_required(self):
        child = TYPES[MANIFEST["prefix"] + " Method"]
        self.assertEqual((child["istable"], [(c["fieldname"], c["options"]) for c in child["fields"]]),
                         (1, [("mode_of_payment", "Mode of Payment")]))
        for name in ("always_allowed", "without_sale"):
            f = FIELDS[name]
            self.assertEqual((f["fieldtype"], f["options"], f.get("reqd", 0)), ("Table", MANIFEST["prefix"] + " Method", 0))

    def test_the_integration_role_only_reads_the_settings(self):
        row = next(p for p in SETTINGS["permissions"] if p["role"] != "System Manager")
        self.assertEqual({k for k, v in row.items() if k != "role" and v}, {"read"})
        self.assertEqual(row["role"], MANIFEST["prefix"] + " Integration")   # so the install makes it (the product's install rule)

    def test_the_feed_registration_fits_the_retailers_140_characters(self):
        (reg,) = MANIFEST["registered_applications"]
        self.assertLessEqual(len(reg["description"]), 140)

    def test_each_record_type_opens_its_help(self):
        helps = {ps["doc_type"]: ps["value"] for ps in MANIFEST["property_setters"] if ps["property"] == "documentation"}
        self.assertEqual(set(helps), {MANIFEST["prefix"] + " Settings", REQUEST["name"]})
        self.assertTrue(all(v.startswith("https://") and "#" in v for v in helps.values()))

    def test_the_new_settings_are_off_as_shipped(self):          # an update changes nothing for a retailer who sets none
        for name in ("no_discounted", "till_from", "desk_from"):
            self.assertIn(FIELDS[name].get("default", "0"), ("0", ""), name)
            self.assertFalse(FIELDS[name].get("reqd"))
        self.assertIn("till_from", FIELDS["limit_currency"]["mandatory_depends_on"])
        self.assertIn("desk_from", FIELDS["limit_currency"]["mandatory_depends_on"])

    def test_the_service_reads_sales_and_requests_and_writes_nothing(self):
        role = MANIFEST["prefix"] + " Integration"
        self.assertEqual([(r["doctype"], r["rights"]) for r in MANIFEST["role_rights"] if r["role"] == role], [("POS Invoice", ["read"])])
        row = next(p for p in REQUEST["permissions"] if p["role"] == role)
        self.assertEqual({k for k, v in row.items() if k != "role" and v}, {"read"})


    def test_the_people_of_a_request_have_what_the_form_needs(self):
        may = {p["role"]: {k for k, v in p.items() if k != "role" and v} for p in REQUEST["permissions"]}
        self.assertTrue({"read", "write", "create"} <= may[P + "Requester"])
        for role in (STORE, HEAD):
            self.assertTrue({"read", "write"} <= may[role] and "create" not in may[role], role)
        for role in (P + "Requester", STORE, HEAD):
            self.assertEqual({r["doctype"]: r["rights"] for r in MANIFEST["role_rights"] if r["role"] == role},
                             {"POS Invoice": ["read"], "Warehouse": ["select"]}, role)
        copies = {f["fieldname"]: f["fetch_from"] for f in REQUEST["fields"] if f.get("fetch_from")}
        self.assertEqual((copies["store"], copies["currency"]), ("sale.set_warehouse", "sale.currency"))       # a store's people see its own requests

    def test_who_raised_it_is_told(self):
        (n,) = MANIFEST["notifications"]
        self.assertEqual((n["document_type"], n["value_changed"], n["channel"], n["recipients"]),
                         (REQUEST["name"], "finished_as", "System Notification", [{"receiver_by_document_field": "owner"}]))


class WorkflowTest(unittest.TestCase):
    """The steps as they ship, and after the retailer's own changes: another role on a step, a state before *Approved*, a
    state after it. The service counts a request by the mark the workflow writes, never by a state's name."""

    def setUp(self):
        self.steps = copy.deepcopy(MANIFEST["workflows"][0])

    def raised(self, amount):
        return {"workflow_state": P + "Requested", "amount": amount, "finished_as": None}

    def offered(self, doc, role):
        return [t for t in self.steps["transitions"] if (t["state"], t["allowed"]) == (doc["workflow_state"], role)
                and (not t.get("condition") or eval(t["condition"], {}, {"doc": SimpleNamespace(**doc)}))]

    def take(self, doc, role, action):
        """The site's own rule: the state moves, and its *Update Field* is written, cleared when it has no value."""
        (step,) = [t for t in self.offered(doc, role) if t["action"] == action]
        doc["workflow_state"] = step["next_state"]
        state = next(s for s in self.steps["states"] if s["state"] == step["next_state"])
        if state.get("update_field"):
            doc[state["update_field"]] = state.get("update_value")
        return doc

    @staticmethod
    def counts(doc):
        return doc["finished_as"] == refunds.APPROVED

    def test_the_amount_decides_who_may_approve(self):
        for amount, store in ((999.99, True), (1000, True), (1000.01, False)):
            doc = self.raised(amount)
            self.assertEqual([t["action"] for t in self.offered(doc, STORE)], [P + "Approve"] * store + [P + "Reject"], amount)
            self.assertEqual([t["action"] for t in self.offered(doc, HEAD)], [P + "Approve", P + "Reject"])
            self.assertEqual(self.offered(doc, P + "Requester"), [])
        self.assertTrue(all(t["allow_self_approval"] == 0 for t in self.steps["transitions"] if t["action"] == P + "Approve"))

    def test_only_an_approved_request_counts(self):
        doc = self.raised(500)
        self.assertFalse(self.counts(doc))
        self.assertTrue(self.counts(self.take(doc, STORE, P + "Approve")))
        self.assertFalse(self.counts(self.take(self.raised(500), HEAD, P + "Reject")))

    def test_a_copy_or_a_step_back_never_carries_the_yes(self):
        mark = next(f for f in REQUEST["fields"] if f["fieldname"] == "finished_as")
        self.assertEqual((mark.get("no_copy"), mark["hidden"], mark["read_only"]), (1, 1, 1))       # Duplicate leaves it out
        self.steps["transitions"].append({"state": P + "Approved", "action": "Back", "next_state": P + "Requested", "allowed": HEAD})
        self.assertFalse(self.counts(self.take(self.take(self.raised(500), HEAD, P + "Approve"), HEAD, "Back")))

    def test_head_office_takes_a_wrong_yes_back(self):
        doc = self.take(self.raised(500), STORE, P + "Approve")
        self.assertEqual(self.offered(doc, STORE), [])
        self.assertFalse(self.counts(self.take(doc, HEAD, P + "Reject")))

    def test_another_role_on_a_step(self):
        self.steps["transitions"][1]["allowed"] = "Regional manager"            # head office's Approve
        self.assertTrue(self.counts(self.take(self.raised(5000), "Regional manager", P + "Approve")))
        self.assertEqual([t["action"] for t in self.offered(self.raised(5000), HEAD)], [P + "Reject"])

    def test_a_state_of_the_retailers_own_before_approved_waits(self):
        self.steps["states"].append({"state": "Area manager checked"})
        for t in self.steps["transitions"]:
            if t["action"] == P + "Approve":
                t["state"] = "Area manager checked"
        self.steps["transitions"].append({"state": P + "Requested", "action": "Check", "next_state": "Area manager checked", "allowed": "Area manager"})
        doc = self.take(self.raised(500), "Area manager", "Check")
        self.assertFalse(self.counts(doc))
        self.assertTrue(self.counts(self.take(doc, HEAD, P + "Approve")))
        self.assertEqual([t["action"] for t in self.offered(self.raised(500), HEAD)], [P + "Reject"])      # no way round it

    def test_a_state_of_the_retailers_own_after_approved_keeps_the_yes(self):
        self.steps["states"].append({"state": "Filed"})
        self.steps["transitions"].append({"state": P + "Approved", "action": "File", "next_state": "Filed", "allowed": HEAD})
        doc = self.take(self.take(self.raised(500), HEAD, P + "Approve"), HEAD, "File")
        self.assertTrue(self.counts(doc))

    def test_a_decided_request_keeps_its_sale_and_amount(self):
        (rule,) = MANIFEST["save_rules"]
        self.assertEqual((rule["record_type"], rule["kind"], rule["mode"], sorted(rule["locked_fields"])), (REQUEST["name"], "locked_in_state", "refuse", ["amount", "sale"]))
        self.assertEqual(sorted(rule["states"]), sorted(s["state"] for s in self.steps["states"] if s.get("update_value")))


class WordsTest(unittest.TestCase):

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
