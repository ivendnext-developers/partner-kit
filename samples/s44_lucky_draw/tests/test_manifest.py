"""S44's manifest: one campaign record type and its three tables, two buttons on the campaign's form for the app's
manager role, sending no more than the campaign's name, the draw hidden once drawn, the rule locked once drawn, the
results' customer details fetched by the shop, and the two addresses the services'.

    python3 -m unittest discover -s samples/s44_lucky_draw/tests -p 'test_*.py'
"""

import json
import os
import unittest

MANIFEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json")
RULE = ["company", "hours_from_utc", "from_date", "to_date", "spend_per_entry", "most_entries_per_sale", "winners",
        "reserves", "tills", "customer_groups"]


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(MANIFEST) as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.c = {f["fieldname"]: f for f in self.types["PP LDW Campaign"]["fields"]}

    def test_the_install_text_puts_the_rule_on_the_registers_receipt_footer(self):
        # PH-AF2B A3: a walk-in's entries are lost unseen and the till never says how many a sale earned
        self.assertIn("each register's Receipt Footer (on its POS Profile)", self.m["description"])

    def test_one_campaign_and_three_tables(self):
        self.assertEqual(sorted(self.types), ["PP LDW Campaign", "PP LDW Campaign Group", "PP LDW Campaign Till",
                                              "PP LDW Result"])
        self.assertEqual(sorted(n for n, d in self.types.items() if d.get("istable")),
                         ["PP LDW Campaign Group", "PP LDW Campaign Till", "PP LDW Result"])
        self.assertEqual((self.c["tills"]["options"], self.c["customer_groups"]["options"], self.c["results"]["options"]),
                         ("PP LDW Campaign Till", "PP LDW Campaign Group", "PP LDW Result"))

    def test_the_buttons_are_on_the_campaigns_form_for_its_manager_and_send_only_its_name(self):
        count, drawn = self.m["desk_actions"]
        for a, label, service in ((count, "Count entries", "count"), (drawn, "Draw winners", "draw")):
            self.assertEqual((a["record_type"], a["label"], a["placement"], a["service"], a["roles"], a["send_fields"]),
                             ("PP LDW Campaign", label, "form", service, ["PP LDW Manager"], "name"))
        self.assertEqual(drawn["conditions"], [{"field": "status", "operator": "!=", "value": "Drawn"}])
        self.assertNotIn("conditions", count)
        self.assertLessEqual(len(drawn["confirm_text"]), 140)
        # Desk opens this confirm before the service is asked, and no condition reads today's date: the confirm itself
        # says the draw runs only after the last day (PH-AF2B A3: "it asked me to confirm something it then refused")
        self.assertIn("Only after the campaign's last day.", drawn["confirm_text"])
        subs = {s["key"]: s for s in self.m["extension_subscriptions"]}
        self.assertEqual({k: (s["point"], s["timeout_seconds"]) for k, s in subs.items()},
                         {"count": ("desk_action", 10), "draw": ("desk_action", 10)})

    def test_the_rule_is_locked_once_drawn_and_the_service_alone_writes_the_record(self):
        for f in RULE:
            self.assertEqual(self.c[f].get("read_only_depends_on"), "eval:doc.status=='Drawn'", f)
        for f in ("status", "counted_on", "sales_counted", "customers_counted", "entries_counted", "count_fingerprint",
                  "drawn_on", "drawn_by", "draw_entries", "draw_fingerprint", "drawn_numbers"):
            self.assertEqual(self.c[f].get("read_only"), 1, f)
        res = {f["fieldname"]: f for f in self.types["PP LDW Result"]["fields"]}
        self.assertEqual(sorted(k for k, f in res.items() if not f.get("read_only")), ["handed_over", "handed_over_on"])

    def test_the_results_customer_details_are_the_shops_own_fetched_on_save(self):
        res = {f["fieldname"]: f for f in self.types["PP LDW Result"]["fields"]}
        self.assertEqual({k: res[k]["fetch_from"] for k in ("customer_name", "mobile_no", "email_id", "till_phone", "till_email")},
                         {"customer_name": "customer.customer_name", "mobile_no": "customer.mobile_no",
                          "email_id": "customer.email_id",
                          # a customer added at the till holds its phone and e-mail here, never in mobile_no (POS customer.py)
                          "till_phone": "customer.custom_phone_no", "till_email": "customer.custom_email"})

    def test_the_manager_runs_campaigns_and_the_apps_role_reads_and_writes_them_only(self):
        perms = {p["role"]: p for p in self.types["PP LDW Campaign"]["permissions"]}
        self.assertEqual(sorted(perms), sorted(["PP LDW Integration", "PP LDW Manager", "System Manager"]))
        self.assertEqual(sorted(k for k, v in perms["PP LDW Integration"].items() if v == 1), ["read", "write"])
        self.assertEqual((perms["PP LDW Manager"]["create"], perms["PP LDW Manager"]["delete"]), (1, 0))   # no delete-and-redraw

    def test_the_apps_role_looks_a_customer_up_and_reads_no_phone(self):
        # 1.4.0: Select answers a customer's name alone, and lets the sales be asked for by their customer's Disabled
        rights = {r["doctype"]: r["rights"] for r in self.m["role_rights"] if r["role"] == "PP LDW Integration"}
        self.assertEqual(rights, {"POS Invoice": ["read"], "POS Profile": ["read"], "Warehouse": ["read"], "Customer Group": ["read"], "Customer": ["select"]})
        self.assertIn("may look up a Customer (Select: names, no phone or e-mail)", self.m["description"])

    def test_the_customers_left_out_are_said_on_the_campaign_and_only_by_the_service(self):
        f = self.c["customers_left_out"]
        self.assertEqual((f["fieldtype"], f["read_only"], f["no_copy"]), ("Int", 1, 1))
        self.assertIn("marked Disabled when the entries were counted", f["description"])

    def test_the_addresses_are_the_services(self):
        self.assertEqual(self.m["allowed_urls"], [s["endpoint_url"] for s in self.m["extension_subscriptions"]])

    def test_the_english_words_cover_every_name_the_store_sees(self):
        (en,) = [t for t in self.m["translations"] if t["language"] == "en"]
        words = en["words"]
        names = {d["name"] for d in self.m["doctypes"]}
        for key in ("print_formats", "reports", "registered_applications", "sale_attributes", "workspaces",
                    "number_cards", "notifications"):
            names |= {x["name"] for x in self.m.get(key, [])}
        for wf in self.m.get("workflows", []):
            names |= {s["state"] for s in wf["states"]} | {t["action"] for t in wf["transitions"]}
        for d in self.m["doctypes"]:
            names |= {p["role"] for p in d.get("permissions", []) if p["role"].endswith(" Manager") and p["role"].startswith(self.m["prefix"])}
        self.assertEqual(sorted(names - set(words)), [])
        self.assertTrue(all(w and not w.startswith(self.m["prefix"]) for w in words.values()))


if __name__ == "__main__":
    unittest.main()
