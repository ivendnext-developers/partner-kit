"""S1's manifest: the install gives the app's own role every right the pass and the Warranty key use, so the retailer's
administrator grants none. Stdlib only:  python3 -m unittest discover -s samples/s1_warranty/tests -p 'test_manifest.py'"""

import json
import os
import unittest

MANIFEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json")


class ManifestTest(unittest.TestCase):
    def test_the_apps_role_gets_the_reads_and_the_comment_it_needs(self):
        m = json.load(open(MANIFEST, encoding="utf-8"))
        role = f"{m['prefix']} Integration"
        got = {(r["doctype"], tuple(sorted(r["rights"]))) for r in m.get("role_rights", []) if r["role"] == role}
        self.assertEqual(got, {("Sales Invoice", ("read",)), ("POS Invoice", ("read",)),
                               ("Serial and Batch Bundle", ("read",)), ("Item", ("read",)),
                               ("Comment", ("create", "read"))})
        self.assertEqual([r for r in m["role_rights"] if r["role"] != role], [])   # no other role is given anything

    def test_one_term_for_each_item_and_each_group_and_none_without(self):
        """0.3.8: a second term was taken without a word, and the row read last won (service/hosted.py, terms_of)."""
        m = json.load(open(MANIFEST, encoding="utf-8"))
        rules = {(r["kind"], r["field"]): r for r in m["save_rules"]}
        self.assertEqual(set(rules), {(k, f) for k in ("unique_across", "required_when") for f in ("item", "item_group")})
        for r in rules.values():
            self.assertEqual((r["record_type"], r["mode"], r.get("message")), ("PP WRC Warranty Term", "refuse", None))   # iVendNext's own words name the item
        for f, value in (("item", "Item"), ("item_group", "Item Group")):
            self.assertEqual(rules["unique_across", f]["scope_fields"], ["applies_to"])
            self.assertEqual(rules["required_when", f]["conditions"], [{"field": "applies_to", "operator": "=", "value": value}])
        fields = {f["fieldname"]: f for f in m["doctypes"][0]["fields"]}
        self.assertIn("Item\nItem Group", fields["applies_to"]["options"])
        self.assertTrue(fields["item"]["search_index"] and fields["item_group"]["search_index"])     # a long list of terms is looked up, never read whole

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
