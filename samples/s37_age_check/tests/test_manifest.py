"""S37's manifest passes the kit's checker; both services are on from the install and let the item or the sale go on when
down; the scan's filter is the app's own age field; the fields, the sale detail and the settings are the ones the service
reads; the integration role only reads the settings, and the settings open their help."""
import json
import sys
import os
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "tools" / "manifest"), str(HERE.parent / "service"), str(HERE.parent)]
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
SUBS = {s["key"]: s for s in MANIFEST["extension_subscriptions"]}
SETTINGS_DT = next(d for d in MANIFEST["doctypes"] if d["name"].endswith(" Settings"))
HOURS_DT = next(d for d in MANIFEST["doctypes"] if d.get("istable"))
# What every retailer on 0.2 has installed. An update compares each service's whole entry and the feed registration:
# a changed service is switched off and its consent cleared on every updating site, and a changed registration refuses
# the update. Both stay as they are (the factory's *A version run*, step 4).
LISTED_SUBS = [
    {"key": "scan", "point": "capture", "label": "Age check", "endpoint_url": "https://host.docker.internal:8125/age/scan",
     "timeout_seconds": 3, "down_answer": "allow_and_flag", "settings": {"event": "scan", "item_field": "pp_age_min_age"}},
    {"key": "check", "point": "check", "label": "Age check at Pay", "endpoint_url": "https://host.docker.internal:8125/age/check",
     "timeout_seconds": 4, "down_answer": "allow_and_flag"}]
LISTED_FEED = [{"name": "PP AGE Check", "description": "the age check service reads the store's settings, item groups and items",
                "events": ["PP AGE Settings"], "reads_events": False}]


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])

    def test_two_services_switched_off_that_let_the_sale_go_on_when_down(self):
        self.assertEqual({k: (s["point"], s["down_answer"]) for k, s in SUBS.items()},
                         {"scan": ("capture", "allow_and_flag"), "check": ("check", "allow_and_flag")})
        for s in SUBS.values():
            self.assertFalse(any(k in s for k in ("enabled", "consent_given", "scope", "secret", "may_approve")))
        self.assertLessEqual(SUBS["scan"]["timeout_seconds"], 3)
        self.assertLessEqual(SUBS["check"]["timeout_seconds"], 10)

    def test_the_scan_asks_about_the_items_the_app_gives_an_age(self):
        self.assertEqual(SUBS["scan"]["settings"], {"event": "scan", "item_field": f"{MANIFEST['app']}_min_age"})

    def test_the_routes_are_the_services_own_and_its_only_addresses(self):
        import app
        for key, s in SUBS.items():
            path = "/" + s["endpoint_url"].split("/", 3)[3]
            self.assertEqual(app.ROUTES[path][0], key)
        self.assertEqual(sorted(MANIFEST["allowed_urls"]), sorted(s["endpoint_url"] for s in SUBS.values()))
        self.assertEqual(len({u.split("/")[2] for u in MANIFEST["allowed_urls"]}), 1)   # one origin

    def test_the_sale_detail_is_the_check_the_service_reads_and_is_never_required(self):
        import agecheck
        (sa,) = MANIFEST["sale_attributes"]
        self.assertEqual(sa, {"name": f"{MANIFEST['prefix']} {agecheck.CHECKED}"})

    def test_the_fields_are_the_ones_the_service_reads(self):
        p = MANIFEST["app"]
        got = {(f["dt"], f["fieldname"], f["fieldtype"]) for f in MANIFEST["custom_fields"]}
        self.assertEqual(got, {("Item Group", f"{p}_min_age", "Int"), ("Item", f"{p}_min_age", "Int")})

    def test_the_settings_record_holds_what_the_service_reads(self):
        dt = SETTINGS_DT
        self.assertEqual((dt["name"], dt["autoname"]), (MANIFEST["prefix"] + " Settings", "field:title"))
        self.assertEqual({f["fieldname"] for f in dt["fields"]}, {"title", "hours_from_utc", "look_under", "selling_hours"})
        table = next(f for f in dt["fields"] if f["fieldname"] == "selling_hours")
        self.assertEqual((table["fieldtype"], table["options"]), ("Table", HOURS_DT["name"]))

    def test_the_selling_hours_rows_hold_what_the_service_reads(self):
        import agecheck
        f = {x["fieldname"]: x for x in HOURS_DT["fields"]}
        self.assertEqual(sorted(f), ["day", "item_group", "sell_from", "sell_until", "store"])
        self.assertEqual((f["item_group"]["options"], f["store"]["options"]), ("Item Group", "Warehouse"))
        self.assertEqual(f["day"]["options"].split("\n"), [""] + list(agecheck.DAYS))   # the names hours_of reads
        self.assertEqual({f["sell_from"]["fieldtype"], f["sell_until"]["fieldtype"]}, {"Time"})
        self.assertFalse(any(x.get("reqd") for k, x in f.items() if k != "item_group"))   # blank times: not sold

    def test_the_services_and_the_feed_registration_are_as_listed(self):
        self.assertEqual(MANIFEST["extension_subscriptions"], LISTED_SUBS)
        self.assertEqual(MANIFEST["registered_applications"], LISTED_FEED)

    def test_the_role_reads_what_the_service_reads(self):
        self.assertEqual({(r["doctype"], r["role"], tuple(r["rights"])) for r in MANIFEST["role_rights"]},
                         {(dt, MANIFEST["prefix"] + " Integration", ("read",)) for dt in ("Item Group", "Item", "Warehouse")})

    def test_the_integration_role_only_reads_the_settings(self):
        dt = SETTINGS_DT
        row = next(p for p in dt["permissions"] if p["role"] != "System Manager")
        self.assertEqual({k for k, v in row.items() if k != "role" and v}, {"read"})
        self.assertEqual(row["role"], MANIFEST["prefix"] + " Integration")   # so the install makes it (the product's install rule)

    def test_the_settings_open_their_help(self):
        (ps,) = MANIFEST["property_setters"]
        self.assertEqual((ps["doc_type"], ps["property"]), (MANIFEST["prefix"] + " Settings", "documentation"))
        self.assertTrue(ps["value"].startswith("https://") and ps["value"].endswith("#settings"))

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
        self.assertEqual(en[m["prefix"]], m["title"])        # the heading of the app's left menu in Desk


if __name__ == "__main__":
    unittest.main()
