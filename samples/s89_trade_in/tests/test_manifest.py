"""S89's manifest: the kit's checker, the rights asked for, the workflow's shape and the plain names."""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service"), os.path.join(os.path.dirname(os.path.dirname(SAMPLE)), "tools", "manifest")]
import app  # noqa: E402
import trd  # noqa: E402
import validate  # noqa: E402

M = json.load(open(os.path.join(SAMPLE, "manifest.json")))
APP, WF = "PP TRD Integration", M["workflows"][0]
OURS = {d["name"]: {f["fieldname"]: f for f in d["fields"]} for d in M["doctypes"]}


class ManifestTest(unittest.TestCase):
    def setUp(self):
        trd.use_prefix("PP TRD")

    def test_the_kits_checker_takes_it(self):
        self.assertEqual(validate.validate(M), [])

    def test_the_apps_role_and_no_more(self):
        got = {r["doctype"]: sorted(r["rights"]) for r in M["role_rights"]}
        self.assertEqual(got, {**{d: ["read"] for d in ("Serial No", "Item", "Warehouse", "POS Profile", "Payment Template", "Mode of Payment", "Account", "Company", "Stock Settings", "POS Invoice")},
                               "Stock Entry": ["cancel", "create", "read", "submit", "write"], "Serial and Batch Bundle": ["cancel", "create", "submit", "write"], "Gift Card": ["create", "read"], "Gift Card Balance": ["create", "read", "submit"]})
        self.assertEqual({r["role"] for r in M["role_rights"]}, {APP})

    def test_only_the_app_makes_a_trade_in(self):
        trade = M["doctypes"][0]
        self.assertEqual([p["role"] for p in trade["permissions"] if p["create"] or p["delete"]], [APP])
        self.assertTrue(all(f.get("read_only") for f in trade["fields"] if "Break" not in f["fieldtype"]))

    def test_one_open_trade_in_a_serial(self):
        self.assertEqual(OURS[trd.TRADE]["open_serial"].get("unique"), 1)

    def test_a_model_renamed_in_desk_keeps_its_price(self):
        """A type named by a field writes the record's own name back over that field at each save: after a rename, the first save would point
        the price at the old model, and the page would stop offering it. An update cannot change ``autoname`` on the type, so a property
        setter does. The screen shows the model, never the number."""
        (ps,) = [x for x in M["property_setters"] if x["property"] == "autoname"]
        (kind,) = [d for d in M["doctypes"] if d["name"] == trd.PRICE]
        self.assertEqual((ps["doc_type"], ps["value"], ps["property_type"]), (trd.PRICE, "format:PRICE-{#####}", "Data"))
        self.assertEqual((kind["autoname"], kind["title_field"], OURS[trd.PRICE]["item"]["unique"]), ("field:item", "item", 1))     # the type as first listed; still one price a model

    def test_what_the_service_looks_records_up_by_has_an_index(self):
        self.assertEqual({f for f, d in OURS[trd.TRADE].items() if d.get("search_index") or d.get("unique")}, {"serial", "sale_ref", "finished_as", "open_serial"})
        self.assertEqual([c.get("search_index") for c in M["custom_fields"] if c["dt"] == "Stock Entry"], [1])

    def test_every_step_of_the_service_is_kept_from_people(self):
        for t in WF["transitions"]:
            if t["allowed"] == APP:
                self.assertIn(f'doc.checked_move == "{t["action"][7:]}"', t["condition"])
                self.assertIn("@integration.", t["condition"])
            else:
                self.assertEqual((t["allowed"], t.get("condition")), ("Retail Manager", None))
        self.assertEqual({t["action"][7:] for t in WF["transitions"] if t["allowed"] != APP}, {"Approve", "Drop", "Undo"})
        self.assertFalse([t for t in WF["transitions"] if t["next_state"] == "PP TRD Valued"], "there is no way back to Valued")

    def test_each_ending_marks_itself_and_the_first_state_clears_it(self):
        self.assertEqual({s["state"][7:]: s.get("update_value") for s in WF["states"] if s.get("update_field")}, {"Valued": None, "Taken in": trd.TAKEN, "Not taken in": trd.NOT_TAKEN, "Dropped": trd.DROPPED, "Undone": trd.UNDONE})
        self.assertEqual(tuple(s["state"][7:] for s in WF["states"]), trd.STATES)

    def test_what_was_agreed_is_locked_in_every_state(self):
        (rule,) = M["save_rules"]
        self.assertEqual(set(rule["states"]), {s["state"] for s in WF["states"]})
        self.assertEqual(set(rule["locked_fields"]), {"agreed_value", "serial", "store", "customer", "item", "grade"})
        self.assertLessEqual(len(rule["message"]), 140)

    def test_the_services_names_are_the_manifests(self):
        self.assertLessEqual(set(app.FIELDS) - {"name", "creation", "modified", "modified_by", "workflow_state"}, set(OURS[trd.TRADE]))
        self.assertLessEqual({f for f, _, _ in trd.GRADES}, set(OURS[trd.PRICE]))
        self.assertEqual({c["fieldname"] for c in M["custom_fields"] if "section" not in c["fieldname"]}, {trd.LINK, trd.LOCATION, trd.LIMIT})
        self.assertEqual([a["name"] for a in M["sale_attributes"]], [trd.TRADE, trd.CREDIT])
        self.assertEqual({s["key"] for s in M["extension_subscriptions"]}, {app.SUB, app.SETUP})
        self.assertEqual(M["records"][0]["name"], trd.THE_ONE)
        self.assertEqual(OURS[trd.TRADE]["grade"]["options"].split("\n"), [g for _, g, _ in trd.GRADES])

    def test_no_code_name_is_read_by_a_person(self):
        words = M["translations"][0]["words"]
        names = [*OURS, M["prefix"], APP, *(s["state"] for s in WF["states"]), *(t["action"] for t in WF["transitions"]), *(r["name"] for r in M["reports"]), *(c["name"] for c in M["number_cards"]), *(a["name"] for a in M["sale_attributes"])]
        self.assertEqual([n for n in names if n not in words or "TRD" in words[n]], [])

    def test_the_description_says_what_leaves(self):
        for word in ("the customer's id", "the cashier's sign-in name", "the till's own number for it", "sign-in name of whoever approved each", "sign-in name of whoever presses it", "Payment Templates", "whether a sale has used that card and which",
                     "the last week's returned sales", "serial number's record", "the balance of any gift card", "cancel stock entries", "reads no customer"):
            self.assertIn(word, M["description"])


if __name__ == "__main__":
    unittest.main()
