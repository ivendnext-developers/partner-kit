"""S62's manifest: the duty class, the return and its lines; the three Item fields; a workflow whose File step only the
app's service takes, on a return it has just checked; a lock on a filed return covering every figure and what they were worked out from, the filing date
and reference left for the manager; two buttons on a return that has not finished, sending only its name, *Check and file* the Stock Manager's; nobody but a System Manager
deletes a return; the print grouping the lines by class; the address the service's.

    python3 -m unittest discover -s samples/s62_liquor_excise_returns/tests -p 'test_*.py'
"""

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(os.path.dirname(ROOT))
MANIFEST = os.path.join(ROOT, "manifest.json")
P, INT = "PP EXR", "PP EXR Integration"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(MANIFEST) as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.ret = {f["fieldname"]: f for f in self.types[f"{P} Return"]["fields"]}
        self.line = {f["fieldname"]: f for f in self.types[f"{P} Return Line"]["fields"]}

    def test_the_kits_checker_and_the_sites_install_rules_pass_it(self):
        for tool in ("tools/manifest/validate.py", "tools/manifest/site_rules.py"):
            r = subprocess.run([sys.executable, os.path.join(KIT, tool), MANIFEST], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, tool + r.stdout + r.stderr)

    def test_a_duty_class_a_return_and_its_lines(self):
        self.assertEqual(sorted(self.types), [f"{P} Duty Class", f"{P} Return", f"{P} Return Line"])
        self.assertEqual(self.ret["lines"]["options"], f"{P} Return Line")
        self.assertEqual(self.line["duty_class"]["options"], f"{P} Duty Class")
        self.assertEqual((self.types[f"{P} Return"]["autoname"], self.types[f"{P} Duty Class"]["autoname"]),
                         ("format:EXR-R-{#####}", "field:class_name"))
        cls = {f["fieldname"]: f for f in self.types[f"{P} Duty Class"]["fields"]}
        self.assertEqual(cls["class_name"].get("set_only_once"), 1)     # the record keeps its name: a rename would print stale

    def test_the_lines_and_who_worked_them_out_are_the_services_alone(self):
        for f in self.line.values():
            self.assertEqual(f.get("read_only"), 1, f["fieldname"])
        for f in ("lines", "summary", "worked_out_by", "worked_out_at"):
            self.assertEqual(self.ret[f].get("read_only"), 1, f)
        for f in ("units", "volume", "pure_alcohol"):
            self.assertEqual((self.line[f]["fieldtype"], self.line[f].get("precision")), ("Float", "3"), f)

    def test_only_the_service_takes_the_step_to_filed_and_a_stock_user_drops_a_draft(self):
        wf = self.m["workflows"][0]
        self.assertEqual([(t["state"], t["next_state"], t["allowed"]) for t in wf["transitions"]],
                         [(f"{P} Draft", f"{P} Filed", INT), (f"{P} Draft", f"{P} Dropped", "Stock User")])
        file = wf["transitions"][0]
        # the mark the service writes, and an installed app's own user the last saver: a person who holds the app's role
        # (the Administrator does) is not offered the step
        self.assertEqual(file["condition"], 'doc.checked_move == "File" and (doc.modified_by or "").lower().endswith('
                                            '("@integration.example", "@integration.invalid"))')
        self.assertLessEqual(len(file["condition_words"]), 140)
        mark = self.ret["checked_move"]
        self.assertEqual([mark.get(k) for k in ("fieldtype", "hidden", "read_only", "no_copy")], ["Data", 1, 1, 1])
        # what a return finished as: written by the service with its own step, for the site writes a state's Update Field only
        # for a step taken under Actions. So the workflow is as it was, and an update keeps the steps the retailer added
        done = self.ret["finished_as"]
        self.assertEqual([done.get(k) for k in ("fieldtype", "hidden", "read_only", "no_copy")], ["Data", 1, 1, 1])
        self.assertFalse([s for s in wf["states"] if "update_field" in s])
        self.assertEqual({s["state"]: s["allow_edit"] for s in wf["states"]},
                         {f"{P} Draft": "Stock User", f"{P} Filed": "Stock Manager", f"{P} Dropped": "System Manager"})

    def test_a_filed_return_is_locked_on_every_figure_and_its_source_but_not_the_filing(self):
        rule = self.m["save_rules"][0]
        self.assertEqual((rule["kind"], rule["mode"], rule["states"]),
                         ("locked_in_state", "refuse", [f"{P} Filed", f"{P} Dropped"]))
        self.assertEqual(set(rule["locked_fields"]), {"company", "store", "unit", "from_date", "to_date", "lines",
                                                      "summary", "worked_out_by", "worked_out_at"})
        self.assertNotIn("filed_on", rule["locked_fields"])
        # set once: a return's lines are always of its own store, period and unit (the Tier-S review's MAJOR)
        self.assertEqual({f: self.ret[f].get("set_only_once") for f in ("company", "store", "unit", "from_date", "to_date")},
                         {"company": 1, "store": 1, "unit": 1, "from_date": 1, "to_date": 1})

    def test_the_apps_role_only_reads(self):
        self.assertEqual({(r["doctype"], r["role"], *r["rights"]) for r in self.m["role_rights"]},
                         {(d, INT, "read") for d in ("Stock Ledger Entry", "Stock Entry", "Item", "POS Closing Entry", "POS Profile", "Retail Save Rule")})

    def test_the_buttons_are_on_a_return_until_it_has_finished_and_send_only_its_name(self):
        a, b = self.m["desk_actions"]
        self.assertEqual((b["label"], b["service"], b["roles"], b["record_type"], b["placement"], b["send_fields"]),
                         ("Check and file", "file", ["Stock Manager"], f"{P} Return", "form", "name"))
        self.assertEqual(b["conditions"], a["conditions"])
        self.assertEqual((a["label"], a["service"], a["roles"], a["record_type"], a["placement"], a["send_fields"]),
                         ("Work out the return", "work", ["Stock User", "Stock Manager"], f"{P} Return", "form", "name"))
        # until the return has finished: in a step the retailer added too, where a missing button would be a dead end
        self.assertEqual(a["conditions"], [{"field": "workflow_state", "operator": "!=", "value": f"{P} Filed"},
                                           {"field": "workflow_state", "operator": "!=", "value": f"{P} Dropped"},
                                           {"field": "finished_as", "operator": "is not set"}])
        self.assertLessEqual(len(a["confirm_text"]), 140)

    def test_nobody_but_a_system_manager_deletes_and_the_apps_role_reads_and_writes_returns_only(self):
        perms = {p["role"]: p for p in self.types[f"{P} Return"]["permissions"]}
        self.assertEqual(sorted(r for r, p in perms.items() if p["delete"]), ["System Manager"])
        self.assertEqual(sorted(k for k, v in perms[INT].items() if v == 1), ["read", "write"])
        cls = {p["role"]: p for p in self.types[f"{P} Duty Class"]["permissions"]}
        self.assertEqual(sorted(k for k, v in cls[INT].items() if v == 1), ["read"])

    def test_the_item_fields_name_the_class_the_millilitres_and_the_strength(self):
        f = {c["fieldname"]: c for c in self.m["custom_fields"]}
        self.assertEqual({k: (v["dt"], v["fieldtype"]) for k, v in f.items()},
                         {"pp_exr_class": ("Item", "Link"), "pp_exr_ml": ("Item", "Float"), "pp_exr_abv": ("Item", "Percent")})
        self.assertEqual(f["pp_exr_class"]["options"], f"{P} Duty Class")

    def test_the_print_groups_the_lines_by_class_under_the_letter_head(self):
        # every volume at three places: the framework's own number format trims trailing zeros (21, 7.50, 0.938 side by
        # side on the bench's browser pass)
        (pf,) = self.m["print_formats"]
        html = pf["html"]
        self.assertEqual((pf["doc_type"], pf["print_format_type"]), (f"{P} Return", "Jinja"))
        for want in ('groupby("duty_class")', "{% if letter_head and not no_letterhead %}", f'doc.finished_as or {{"{P} Filed": "Filed", "{P} Dropped": "Dropped"}}.get(state, "")',
                     '{% if ended == "Dropped" %}', '{% elif ended != "Filed" %}', '{% if ended == "Filed" and doc.filed_on %}', "Nothing to return.",
                     '"%.3f"|format(r.volume or 0)', '"%.3f"|format(r.pure_alcohol or 0)', 'dir="auto"'):
            self.assertIn(want, html)

    def test_the_address_is_the_services_and_the_feed_says_leave_it_off(self):
        self.assertEqual(self.m["allowed_urls"], [s["endpoint_url"] for s in self.m["extension_subscriptions"]])
        self.assertEqual([(s["key"], s["point"], s["timeout_seconds"]) for s in self.m["extension_subscriptions"]],
                         [("work", "desk_action", 10), ("file", "desk_action", 10)])
        (reg,) = self.m["registered_applications"]
        self.assertLessEqual(len(reg["description"]), 140)

    def test_the_english_words_cover_every_name_the_store_sees(self):
        (en,) = [t for t in self.m["translations"] if t["language"] == "en"]
        words = en["words"]
        names = {d["name"] for d in self.m["doctypes"]} | {self.m["prefix"]}      # the prefix heads Desk's side menu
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
