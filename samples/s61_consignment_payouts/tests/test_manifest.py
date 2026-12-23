"""S61's manifest: the consignor, the payout and its lines; the two Item fields; a workflow whose move to Paid only the
app's own service takes, after its check (1.4.0: offered to no person, the Administrator included); a lock on a paid or cancelled payout covering every field the payout's money rests on; two buttons
on a draft payout sending only its name; nobody but a System Manager deletes a payout; the addresses the service's.

    python3 -m unittest discover -s samples/s61_consignment_payouts/tests -p 'test_*.py'
"""

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(os.path.dirname(ROOT))
MANIFEST = os.path.join(ROOT, "manifest.json")
P, INT = "PP CSG", "PP CSG Integration"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(MANIFEST) as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.pay = {f["fieldname"]: f for f in self.types[f"{P} Payout"]["fields"]}
        self.line = {f["fieldname"]: f for f in self.types[f"{P} Payout Line"]["fields"]}

    def test_the_kits_checker_and_the_sites_install_rules_pass_it(self):
        for tool in ("tools/manifest/validate.py", "tools/manifest/site_rules.py"):
            r = subprocess.run([sys.executable, os.path.join(KIT, tool), MANIFEST], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, tool + r.stdout + r.stderr)

    def test_a_consignor_a_payout_and_its_lines(self):
        self.assertEqual(sorted(self.types), [f"{P} Consignor", f"{P} Payout", f"{P} Payout Line"])
        self.assertEqual(self.pay["lines"]["options"], f"{P} Payout Line")
        self.assertEqual(self.pay["consignor"]["options"], f"{P} Consignor")

    def test_the_lines_and_totals_are_the_services_alone(self):
        for f in self.line.values():
            self.assertEqual(f.get("read_only"), 1, f["fieldname"])
        for f in ("lines", "sales_total", "payout_total", "summary", "worked_out_by", "paid_by", "consignor_name",
                  "currency"):
            self.assertEqual(self.pay[f].get("read_only"), 1, f)

    def test_a_copy_of_a_paid_payout_starts_unpaid(self):
        """1.6.0: the service knows a paid payout moved on by these fields, so a copy never carries them."""
        for f in ("paid_by", "lines_paid", "settled_to", "checked_move"):
            self.assertEqual(self.pay[f].get("no_copy"), 1, f)

    def test_the_statement_says_paid_only_for_a_paid_payout(self):
        """1.6.0: the app's own states by their whole names (a retailer's *Not Paid* is not Paid), and a state of the
        retailer's as paid once the service counted its lines."""
        html = self.m["print_formats"][0]["html"]
        self.assertIn('{% set cancelled = state == "PP CSG Cancelled" %}{% set paid = not cancelled and (state == "PP CSG Paid" or '
                      '(doc.lines_paid and not doc.checked_move and state not in ("PP CSG Draft", "PP CSG Paying"))) %}', html)
        for part in ("{% if cancelled %}", "{% elif not paid %}", "{% if paid %}"):
            self.assertEqual(html.count(part), 1, part)

    def test_no_code_name_where_a_person_reads(self):
        """The menu's heading in Desk is the prefix's own word, and the description names no code."""
        self.assertNotIn(P, self.m["description"])
        (en,) = [t["words"] for t in self.m["translations"] if t["language"] == "en"]
        self.assertEqual(en[P], self.m["title"])

    def test_only_the_apps_role_moves_a_payout_to_paid(self):
        wf = self.m["workflows"][0]
        to_paid = [t for t in wf["transitions"] if t["next_state"] == f"{P} Paid"]
        self.assertEqual([(t["state"], t["allowed"]) for t in to_paid], [(f"{P} Draft", INT), (f"{P} Paying", INT)])
        self.assertEqual(sorted((t["state"], t["next_state"], t["allowed"]) for t in wf["transitions"]),
                         sorted([(f"{P} Draft", f"{P} Cancelled", "Accounts User"), (f"{P} Draft", f"{P} Paid", INT),
                          (f"{P} Draft", f"{P} Paying", "Accounts Manager"),
                          (f"{P} Paid", f"{P} Cancelled", "Accounts Manager"),
                          (f"{P} Paying", f"{P} Draft", "Accounts Manager"), (f"{P} Paying", f"{P} Draft", INT),
                          (f"{P} Paying", f"{P} Paid", INT)]))     # sorted: another prefix sorts its role elsewhere

    def test_the_apps_own_steps_are_offered_to_no_person(self):
        """1.4.0 (the walk of 19 Dec): a step allowed to the app's role is offered to every person holding it, the
        Administrator included. Each of the app's steps needs the service's checked mark and the payout last saved by an
        installed app's own user (the product's two address marks), read on the payout as it was before the save."""
        wf = self.m["workflows"][0]
        mine = [t for t in wf["transitions"] if t["allowed"] == INT]
        self.assertEqual(len(mine), 3)
        app_user = '(doc.modified_by or "").lower().endswith(("@integration.example", "@integration.invalid"))'
        for t in mine:
            move = "Paid" if t["next_state"] == f"{P} Paid" else "Not paid"
            self.assertEqual(t["condition"], f'doc.checked_move == "{move}" and {app_user}', t["action"])
        f = self.pay["checked_move"]
        self.assertEqual((f["fieldtype"], f.get("hidden"), f.get("read_only"), f.get("no_copy")), ("Data", 1, 1, 1))
        for t in wf["transitions"]:                 # no other step reaches Paid
            if t["next_state"] == f"{P} Paid":
                self.assertEqual(t["allowed"], INT)

    def test_paying_says_what_to_do_where_desk_shows_it_and_the_reason_sits_by_the_summary(self):
        """Desk shows no state's message: the Pay step writes the words into Being paid, shown only while Paying; an
        update adds a field at the bottom, so the record type's field order puts both beside the summary."""
        (paying,) = [s for s in self.m["workflows"][0]["states"] if s["state"] == f"{P} Paying"]
        self.assertEqual(paying["update_field"], "paying_note")
        self.assertLessEqual(len(paying["update_value"]), 140)            # the step's value is a 140-character field
        self.assertIn("Pay this payout", paying["update_value"])
        note = self.pay["paying_note"]
        self.assertEqual((note.get("read_only"), note["depends_on"]), (1, f'eval:doc.workflow_state=="{P} Paying"'))
        order = {p["doc_type"]: json.loads(p["value"]) for p in self.m["property_setters"] if p["property"] == "field_order"}
        fields = [f["fieldname"] for f in self.types[f"{P} Payout"]["fields"]]
        self.assertEqual(order[f"{P} Payout"], fields)      # 1.5.0: an updated site shows a fresh install's order, every field
        self.assertEqual(fields[fields.index("summary") + 1:fields.index("summary") + 3], ["paying_note", "pay_refused"])

    def test_a_line_shows_its_sale_in_the_list_after_the_date(self):
        order = {p["doc_type"]: json.loads(p["value"]) for p in self.m["property_setters"] if p["property"] == "field_order"}
        fields = {f["fieldname"]: f for f in self.types[f"{P} Payout Line"]["fields"]}
        self.assertEqual(sorted(order[f"{P} Payout Line"]), sorted(fields))
        self.assertEqual(order[f"{P} Payout Line"][:4], ["posting_date", "kind", "sale", "item_code"])
        self.assertEqual(fields["sale"].get("in_list_view"), 1)

    def test_no_two_steps_leave_one_state_by_one_action(self):
        """A user holding both roles would land on the last one (the step's own lookup): never the app's own Pay."""
        steps = [(t["state"], t["action"]) for t in self.m["workflows"][0]["transitions"]]
        self.assertEqual(len(steps), len(set(steps)), steps)
        paying = [s for s in self.m["workflows"][0]["states"] if s["state"] == f"{P} Paying"][0]
        self.assertIn("Pay this payout", paying["message"])

    def test_the_accounts_managers_pay_step_asks_the_service_to_check_it(self):
        """1.3.0: paying is a person's workflow step; the money check stays the service's, after it."""
        wf = self.m["workflows"][0]
        (pay,) = [t for t in wf["transitions"] if t["next_state"] == f"{P} Paying"]
        self.assertEqual((pay["state"], pay["action"], pay["allowed"], pay["tasks"]),
                         (f"{P} Draft", f"{P} Pay", "Accounts Manager", [{"webhook": f"{P} Pay check"}]))
        self.assertEqual(pay["condition"], "doc.worked_out_by and doc.paid_with and doc.paid_on")
        self.assertLessEqual(len(pay["condition_words"]), 140)
        paying = [s for s in wf["states"] if s["state"] == f"{P} Paying"]
        self.assertEqual([s["allow_edit"] for s in paying], [INT])     # nobody types on a payout being checked

    def test_a_paid_or_cancelled_payout_is_locked_on_every_field_its_money_rests_on(self):
        rule = self.m["save_rules"][0]
        self.assertEqual((rule["kind"], rule["mode"], rule["states"]),
                         ("locked_in_state", "refuse", [f"{P} Paid", f"{P} Cancelled"]))
        self.assertEqual(set(rule["locked_fields"]),
                         {"consignor", "company", "up_to", "lines", "sales_total", "payout_total", "summary",
                          "worked_out_by", "paid_with", "paid_on", "payment_reference", "paid_by", "lines_paid"})

    def test_the_buttons_are_on_a_draft_payout_and_send_only_its_name(self):
        work, pay, owe = self.m["desk_actions"]
        self.assertEqual((owe["record_type"], owe["label"], owe["service"], owe["send_fields"], owe.get("conditions")),
                         (f"{P} Consignor", "Work out a payout", "owe", "name", None))   # its own service: no consent lost
        self.assertLessEqual(len(owe["confirm_text"]), 140)
        self.assertEqual((work["label"], work["service"], work["roles"]),
                         ("Work out the payout", "work", ["Accounts User", "Accounts Manager"]))
        self.assertEqual((pay["label"], pay["service"], pay["roles"]), ("Pay this payout", "pay", ["Accounts Manager"]))
        self.assertEqual(work["conditions"], [{"field": "workflow_state", "operator": "=", "value": f"{P} Draft"}])
        self.assertEqual(pay["conditions"], [{"field": "workflow_state", "operator": "!=", "value": f"{P} Paid"},
                                             {"field": "workflow_state", "operator": "!=", "value": f"{P} Cancelled"}])
        for a in (work, pay):                     # Pay this payout also finishes a Paying payout (1.3.0)
            self.assertEqual((a["record_type"], a["placement"], a["send_fields"]), (f"{P} Payout", "form", "name"))
            self.assertLessEqual(len(a["confirm_text"]), 140)

    def test_nobody_but_a_system_manager_deletes_a_payout(self):
        perms = {p["role"]: p for p in self.types[f"{P} Payout"]["permissions"]}
        self.assertEqual(sorted(r for r, p in perms.items() if p["delete"]), ["System Manager"])
        self.assertEqual(sorted(k for k, v in perms[INT].items() if v == 1), ["create", "read", "write"])   # owe makes a draft
        self.assertEqual(sorted(k for k, v in {p["role"]: p for p in self.types[f"{P} Consignor"]["permissions"]}[INT]
                                .items() if v == 1), ["read", "write"])          # owe writes the owed figures

    def test_a_payouts_consignor_and_company_are_set_once_and_pay_counts_its_lines(self):
        self.assertEqual((self.pay["consignor"].get("set_only_once"), self.pay["company"].get("set_only_once")), (1, 1))
        self.assertEqual((self.pay["lines_paid"]["fieldtype"], self.pay["lines_paid"].get("read_only")), ("Int", 1))
        self.assertIn("lines_paid", self.m["save_rules"][0]["locked_fields"])

    def test_the_item_fields_name_the_consignor_and_its_own_share(self):
        f = {c["fieldname"]: c for c in self.m["custom_fields"]}
        self.assertEqual((f["pp_csg_consignor"]["dt"], f["pp_csg_consignor"]["options"]), ("Item", f"{P} Consignor"))
        self.assertEqual((f["pp_csg_share"]["dt"], f["pp_csg_share"]["fieldtype"]), ("Item", "Percent"))

    def test_the_list_shows_the_share_as_a_number_copied_on_save(self):
        c = {f["fieldname"]: f for f in self.types[f"{P} Consignor"]["fields"]}
        self.assertEqual((c["share"].get("in_list_view"), c["share_shown"].get("in_list_view")), (1, 1))
        (rule,) = [r for r in self.m["save_rules"] if r["kind"] == "derived"]
        self.assertEqual((rule["record_type"], rule["field"], rule["formula"], rule["source"]),
                         (f"{P} Consignor", "share_shown", "scale", "share"))

    def test_the_addresses_are_the_services(self):
        self.assertEqual(self.m["allowed_urls"], [s["endpoint_url"] for s in self.m["extension_subscriptions"]]
                         + [w["url"] for w in self.m["webhooks"]])
        (hook,) = self.m["webhooks"]               # 1.3.0: the Pay step's webhook, on its own address
        self.assertEqual((hook["doctype"], hook["event"], hook["url"].rsplit("/", 1)[1]),
                         (f"{P} Payout", "workflow_transition", "paying"))
        self.assertEqual({s["key"]: s["point"] for s in self.m["extension_subscriptions"]},
                         {"work": "desk_action", "pay": "desk_action", "owe": "desk_action"})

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
