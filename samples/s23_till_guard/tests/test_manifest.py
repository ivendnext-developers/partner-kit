"""S23's manifest passes the kit's checker; both services are on from the install and let the sale go on when down; the
scan service is filtered by the item's own tick; the settings record is readable by the integration role only."""
import json
import sys
import os
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "tools" / "manifest"), str(HERE.parent / "service")]
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])

    def test_two_services_switched_off_that_let_the_sale_go_on_when_down(self):
        subs = {s["key"]: s for s in MANIFEST["extension_subscriptions"]}
        self.assertEqual(sorted(subs), ["guard", "on_scan"])
        self.assertEqual((subs["guard"]["point"], subs["on_scan"]["point"]), ("check", "capture"))
        for s in subs.values():
            self.assertEqual(s["down_answer"], "allow_and_flag")
            self.assertFalse(any(k in s for k in ("enabled", "consent_given", "scope", "secret", "may_approve")))
        # an update that changes a check's entry, its label too, takes *May ask for a manager's approval* off it (release 26.12.0)
        self.assertEqual((subs["guard"]["label"], subs["on_scan"]["label"]), ("Till guard rules", "Till guard"))

    def test_the_scan_asks_only_about_items_the_shop_ticked(self):
        (field,) = MANIFEST["custom_fields"]
        scan = next(s for s in MANIFEST["extension_subscriptions"] if s["key"] == "on_scan")
        self.assertEqual(scan["settings"], {"event": "scan", "item_field": field["fieldname"]})
        self.assertEqual((field["dt"], field["fieldtype"]), ("Item", "Check"))

    def test_the_routes_are_the_services_own(self):
        import app
        for s in MANIFEST["extension_subscriptions"]:
            path = "/" + s["endpoint_url"].split("/", 3)[3]
            self.assertEqual(app.ROUTES[path][0], s["key"])
            self.assertIn(s["endpoint_url"], MANIFEST["allowed_urls"])

    def test_the_integration_role_only_reads(self):
        kinds = {d["name"].removeprefix(MANIFEST["prefix"] + " "): d for d in MANIFEST["doctypes"]}
        self.assertEqual(sorted(kinds), ["Customer Limit", "Limited Item", "Settings"])
        for kind in ("Customer Limit", "Settings"):
            row = next(p for p in kinds[kind]["permissions"] if p["role"] != "System Manager")
            self.assertEqual({k for k, v in row.items() if k != "role" and v}, {"read"})
            self.assertTrue(row["role"].startswith(MANIFEST["prefix"] + " "))   # so the install makes it (the product's install rule)
        self.assertEqual({(r["doctype"], tuple(r["rights"])) for r in MANIFEST["role_rights"]},
                         {(d, ("read",)) for d in ("POS Invoice", "Item", "Item Price", "Batch", "Warehouse", "POS Profile")})

    def test_the_checks_own_entry_never_changes(self):
        """An update that changes it takes *May ask for a manager's approval* off the check on release 26.12.0."""
        self.assertEqual(MANIFEST["extension_subscriptions"][0], {
            "key": "guard", "point": "check", "label": "Till guard rules", "endpoint_url": "https://host.docker.internal:8125/tgr/check",
            "timeout_seconds": 3, "down_answer": "allow_and_flag"})

    def test_a_limit_asks_for_three_things_and_a_site_that_has_it_can_be_told(self):
        import app
        import guard
        kinds = {d["name"].removeprefix(MANIFEST["prefix"] + " "): {f["fieldname"]: f for f in d["fields"]} for d in MANIFEST["doctypes"]}
        limit = kinds["Customer Limit"]
        self.assertEqual([k for k, f in limit.items() if f.get("reqd")], ["limit_name", "items", "most"])
        self.assertLessEqual(set(guard.LIMIT_FIELDS) - {"name"}, set(limit))
        self.assertEqual((limit["days"].get("default"), limit["items"]["options"]), (None, MANIFEST["prefix"] + " Limited Item"))
        self.assertEqual((kinds["Settings"]["with_limits"]["fieldtype"], kinds["Settings"]["with_limits"]["hidden"]), ("Check", 1))
        self.assertIn('"with_limits"', Path(app.__file__).read_text())

    def test_the_walk_in_is_read_with_warehouse_and_pos_profile_rights_only(self):
        rights = {(r["doctype"], tuple(r["rights"])) for r in MANIFEST["role_rights"] if r["role"] == MANIFEST["prefix"] + " Integration"}
        self.assertLessEqual({("Warehouse", ("read",)), ("POS Profile", ("read",))}, rights)
        dt = MANIFEST["doctypes"][0]
        (f,) = [f for f in dt["fields"] if f["fieldname"] == "walk_in_question"]
        self.assertEqual((f["fieldtype"], f.get("reqd"), f.get("default")), ("Data", None, None))   # blank: off
        for name in ("walk_in_yes", "walk_in_no"):       # blank: the till's own Yes / No (and no older till is sent them)
            (b,) = [f for f in dt["fields"] if f["fieldname"] == name]
            self.assertEqual((b["fieldtype"], b.get("reqd"), b.get("default"), b.get("length")), ("Data", None, None, 30))
            self.assertIn("2.1.0.749", b["description"])

    def test_each_record_type_opens_its_help(self):
        self.assertEqual([(ps["doc_type"], ps["property"]) for ps in MANIFEST["property_setters"]],
                         [(MANIFEST["prefix"] + kind, "documentation") for kind in (" Settings", " Customer Limit")])
        self.assertTrue(all(ps["value"].startswith("https://") for ps in MANIFEST["property_setters"]))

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
            names |= {p["role"] for p in d.get("permissions", []) if p["role"] != "System Manager"}
        (en,) = [t["words"] for t in m["translations"] if t["language"] == "en"]
        self.assertEqual((en[m["prefix"]], m["title"]), ("Checkout limits",) * 2)
        self.assertEqual([f["fieldname"] for d in m["doctypes"] for f in d["fields"] if m["prefix"] in f.get("description", "")], [])
        self.assertNotIn(m["prefix"], m["description"])
        self.assertEqual(sorted(n for n in names if n.startswith(m["prefix"]) and n not in en), [])
        self.assertTrue(all(w and not w.startswith(m["prefix"]) for w in en.values()))


if __name__ == "__main__":
    unittest.main()
