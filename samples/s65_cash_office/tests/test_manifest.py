"""S65's manifest: the four records and their tables; the two fields on the retailer's records (a reason's pick-up tick,
a store's treasury limit); the steps only the app's own role takes (closing a safe day, handing a banking over, a
review straight to treasury); the locks; five buttons each sending only the record's name; the reads the app's role is
given; nobody but a System Manager deletes; the addresses the service's.

    python3 -m unittest discover -s samples/s65_cash_office/tests -p 'test_*.py'
"""

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(os.path.dirname(ROOT))
MANIFEST = os.path.join(ROOT, "manifest.json")
P, INT = "PP COF", "PP COF Integration"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(MANIFEST) as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.flows = {w["document_type"]: w for w in self.m["workflows"]}

    def fields(self, name):
        return {f["fieldname"]: f for f in self.types[f"{P} {name}"]["fields"]}

    def test_the_kits_checker_and_the_sites_install_rules_pass_it(self):
        for tool in ("tools/manifest/validate.py", "tools/manifest/site_rules.py"):
            r = subprocess.run([sys.executable, os.path.join(KIT, tool), MANIFEST], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, tool + r.stdout + r.stderr)

    def test_four_records_and_their_tables(self):
        self.assertEqual(sorted(self.types), sorted(f"{P} {n}" for n in (
            "Safe Day", "Safe Line", "Method Total", "Banking", "Banking Note", "Cash Audit", "Audit Line",
            "Variance Review")))
        self.assertEqual(self.fields("Safe Day")["lines"]["options"], f"{P} Safe Line")
        self.assertEqual(self.fields("Banking")["safe_day"]["options"], f"{P} Safe Day")
        self.assertEqual(self.fields("Variance Review")["close"]["options"], "POS Closing Entry")
        # the schedule is Auto Repeat's, switched on as Customize Form does; the field it fills is the audit's own
        self.assertIn((f"{P} Cash Audit", "allow_auto_repeat", "1"),
                      {(p["doc_type"], p["property"], p["value"]) for p in self.m["property_setters"]})
        self.assertIsNone(self.types[f"{P} Cash Audit"].get("allow_auto_repeat"))     # refused at install: see the manifest
        self.assertEqual(self.fields("Cash Audit")["auto_repeat"]["options"], "Auto Repeat")

    def test_the_two_settings_live_on_the_retailers_own_records(self):
        cf = {(c["dt"], c["fieldname"]): c for c in self.m["custom_fields"]}
        self.assertEqual(sorted(cf), [("Reason Code Master", "pp_cof_pickup"), ("Warehouse", "pp_cof_treasury_above")])
        self.assertFalse(any(d.get("issingle") for d in self.m["doctypes"]))   # no settings record of its own

    def test_what_the_service_works_out_is_read_only(self):
        for name, fields in (("Safe Day", ("total_in", "total_out", "expected", "difference", "to_bank", "summary",
                                           "worked_out_by", "worked_out_at")),
                             ("Banking", ("expected", "prepared", "difference", "summary", "worked_out_by")),
                             ("Variance Review", ("close", "store", "cashier", "difference", "size", "route")),
                             ("Cash Audit", ("safe_expected", "safe_difference", "tills_difference"))):
            for f in fields:
                self.assertEqual(self.fields(name)[f].get("read_only"), 1, (name, f))
        self.assertEqual(self.fields("Variance Review")["explanation"].get("read_only"), None)

    def test_closing_handing_over_and_treasury_routing_are_the_apps_own_steps(self):
        steps = {(w["document_type"], t["state"], t["next_state"]): set() for w in self.m["workflows"]
                 for t in w["transitions"]}
        for w in self.m["workflows"]:
            for t in w["transitions"]:
                steps[(w["document_type"], t["state"], t["next_state"])].add(t["allowed"])
        self.assertEqual(steps[(f"{P} Safe Day", f"{P} Open", f"{P} Closed")], {INT})
        self.assertEqual(steps[(f"{P} Banking", f"{P} Prepared", f"{P} Handed over")], {INT})
        self.assertEqual(steps[(f"{P} Variance Review", f"{P} To review", f"{P} With treasury")],
                         {INT, "Retail Manager"})
        self.assertEqual(steps[(f"{P} Variance Review", f"{P} With treasury", f"{P} Accepted")], {"Accounts Manager"})
        self.assertEqual(self.flows[f"{P} Variance Review"]["states"][0]["state"], f"{P} To review")

    def test_1_0_1_banking_after_the_day_closes_hand_over_when_ready_and_the_receipt_by_default(self):
        """The supermarket walk of 10 Dec (COFDESKWALK 5, 6, 7)."""
        bank = {f["fieldname"]: f for f in self.types[f"{P} Banking"]["fields"]}
        self.assertEqual(bank["safe_day_state"].get("fetch_from"), "safe_day.workflow_state")
        (rule,) = [r for r in self.m["save_rules"] if r["record_type"] == f"{P} Banking" and r["kind"] == "required_when"]
        self.assertEqual((rule["field"], rule["conditions"]), ("close_first", [{"field": "safe_day_state", "operator": "=",
                                                                                  "value": f"{P} Open"}]))   # cof.S_OPEN
        (h,) = [a for a in self.m["desk_actions"] if a["service"] == "handover"]
        self.assertIn({"field": "crew_id", "operator": "is set"}, h["conditions"])
        self.assertIn({"field": "receipt", "operator": "is set"}, h["conditions"])
        self.assertIn({"doc_type": f"{P} Banking", "property": "default_print_format", "property_type": "Data",
                       "value": f"{P} Cash collection receipt"}, self.m["property_setters"])

    def test_1_0_3_a_second_safe_day_for_a_store_and_date_is_refused_in_words(self):
        """The cold re-walk of 14 Dec: a second safe day for a date already made met the framework's Duplicate Name.
        A unique_across rule runs at validate, before the insert, and says what to do."""
        (rule,) = [r for r in self.m["save_rules"] if r["record_type"] == f"{P} Safe Day" and r["kind"] == "unique_across"]
        self.assertEqual((rule["field"], rule["scope_fields"], rule["mode"]), ("date", ["store"], "refuse"))
        self.assertIn("open it from the Safe day list", rule["message"])
        self.assertLessEqual(len(rule["message"]), 140)
        day = {f["fieldname"]: f for f in self.types[f"{P} Safe Day"]["fields"]}
        self.assertIn("One safe day a store and date", day["date"]["description"])

    def test_a_closed_day_a_handed_over_banking_and_an_accepted_review_are_locked(self):
        locks = {r["record_type"]: r for r in self.m["save_rules"] if r["kind"] == "locked_in_state"}
        safe = {f for f in self.fields("Safe Day") if not f.startswith(("cb_", "sb_"))}
        self.assertEqual(set(locks[f"{P} Safe Day"]["locked_fields"]),
                         safe - {"store", "date", "company", "currency"})
        bank = {f for f in self.fields("Banking") if not f.startswith(("cb_", "sb_"))}
        self.assertEqual(set(locks[f"{P} Banking"]["locked_fields"]), bank - {"store", "company", "currency", "safe_day_state", "close_first"})   # 1.0.1: the save rule's helpers, never typed
        self.assertEqual(locks[f"{P} Variance Review"]["states"], [f"{P} Accepted"])

    def test_five_buttons_each_sending_only_the_name_to_its_own_address(self):
        acts = {a["label"]: a for a in self.m["desk_actions"]}
        self.assertEqual(sorted(acts), ["Close the safe day", "Hand over", "Work out the audit", "Work out the banking",
                                        "Work out the safe"])
        self.assertEqual({a["send_fields"] for a in acts.values()}, {"name"})
        subs = {s["key"]: s["endpoint_url"] for s in self.m["extension_subscriptions"]}
        self.assertEqual({a["service"] for a in acts.values()}, set(subs))
        self.assertEqual(sorted(self.m["allowed_urls"]), sorted(subs.values()))
        self.assertEqual(len({u.split("/cof/")[0] for u in subs.values()}), 1)     # one origin (the site's connect)

    def test_the_apps_role_reads_only_the_tills_cash_records(self):
        self.assertEqual(sorted((r["doctype"], tuple(r["rights"])) for r in self.m["role_rights"]),
                         sorted((d, ("read",)) for d in ("POS Opening Entry", "POS Closing Entry", "POS Profile",
                                                         "Reason Code Master", "Mode of Payment",
                                                         "Retail Drawer Spot Count", "Warehouse")))
        self.assertEqual({r["role"] for r in self.m["role_rights"]}, {INT})

    def test_only_a_system_manager_deletes(self):
        for d in self.m["doctypes"]:
            for p in d.get("permissions") or []:
                self.assertEqual(bool(p.get("delete")), p["role"] == "System Manager", (d["name"], p["role"]))

    def test_a_review_is_made_by_the_service_only(self):
        perms = {p["role"]: p for p in self.types[f"{P} Variance Review"]["permissions"]}
        self.assertEqual({r for r, p in perms.items() if p.get("create")}, {INT, "System Manager"})


if __name__ == "__main__":
    unittest.main()
