"""S92's manifest: the kit's copy of the site's checker takes it whole; the fields it adds on the customer; the settings
hold what the service reads and writes; the app's user has five rights and no more; each name a person reads is plain.

    python3 -m unittest discover -s samples/s92_loyalty_wallet_card/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
from standin import Shop, manifest, service, wlc  # noqa: E402
from validate import validate  # noqa: E402

SVC = "PP WLC Integration"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        wlc.use_prefix("PP WLC")
        self.m = manifest()
        self.settings = self.m["doctypes"][0]
        self.f = {f["fieldname"]: f for f in self.settings["fields"]}

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"], self.settings["name"], self.settings["issingle"]), ("pp_wlc", wlc.PREFIX, wlc.SETTINGS, 1))

    def test_the_two_fields_on_the_customer(self):
        number, link = self.m["custom_fields"]
        self.assertEqual([(f["dt"], f["fieldname"], f["fieldtype"], f["label"]) for f in (number, link)], [
            ("Customer", wlc.NUMBER, "Data", "Phone wallet card number"), ("Customer", wlc.LINK, "Small Text", "Phone wallet card link")])
        for f in (number, link):
            self.assertEqual((f["read_only"], f["no_copy"]), (1, 1))      # Desk's Duplicate never gives two customers one card
            self.assertFalse({"permlevel", "read_roles", "write_roles"} & set(f))      # the scan drops a field a cashier may not read
        self.assertEqual(number["search_index"], 1)                       # the till looks every unknown code up in it

    def test_the_settings_hold_what_the_service_reads_and_what_it_writes_is_read_only(self):
        shop = Shop()
        self.addCleanup(shop.close)
        shop.customer("Ann")
        read: set = set()

        class Seen(dict):
            def get(self, k, *a):
                read.add(k)
                return super().get(k, *a)

            def __getitem__(self, k):
                read.add(k)
                return super().__getitem__(k)
        svc = service(shop, datetime.datetime(2026, 12, 24, tzinfo=datetime.timezone.utc).timestamp())
        door = svc.tenants(svc.url, svc.key)
        doc = door.doc
        door.doc = lambda dt, name: Seen(doc(dt, name)) if dt == wlc.SETTINGS else doc(dt, name)
        svc.pass_site(door, svc.site, b"k", svc.clock() + 60)
        self.assertEqual(read - set(self.f), set())
        wrote = {k for d in shop.saves if d["doctype"] == wlc.SETTINGS for k in d} - {"doctype", "docname"}
        self.assertTrue({"with_card", "apple_until", "send_mark"} <= wrote, wrote)
        self.assertEqual({k for k in wrote | {"first_opened", "not_saved", "no_email", "waiting", "what_to_fix", "fix_is_new"} if not self.f[k].get("read_only")}, set())
        self.assertEqual({k for k, f in self.f.items() if f.get("hidden")}, {"fix_is_new", "send_mark"})

    def test_a_new_sentence_is_mailed_by_a_save_and_never_by_a_value_change(self):
        note = self.m["notifications"][0]                                  # a Value Change on a settings record breaks its every save
        self.assertEqual((note["document_type"], note["event"], note["condition"]), (wlc.SETTINGS, "Save", "doc.fix_is_new and doc.what_to_fix"))
        self.assertEqual(note["recipients"], [{"receiver_by_role": "System Manager"}])

    def test_the_button_sits_on_a_loyalty_member_and_sends_the_name_alone(self):
        act, sub = self.m["desk_actions"][0], self.m["extension_subscriptions"][0]
        self.assertEqual((act["record_type"], act["label"], act["placement"], act["service"], act["send_fields"]),
                         ("Customer", "Send phone wallet card", "form", sub["key"], "name"))
        self.assertEqual(act["conditions"], [{"field": wlc.MEMBER, "operator": "=", "value": "1"}, {"field": "disabled", "operator": "=", "value": "0"}])
        self.assertEqual(act["roles"], ["System Manager", "Retail Manager"])
        self.assertEqual((self.m["allowed_urls"], sub["point"], sub["timeout_seconds"]), ([sub["endpoint_url"]], "desk_action", 10))

    def test_the_apps_user_has_five_rights_and_only_administrators_open_the_settings(self):
        self.assertEqual({(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}, {
            ("Customer", SVC): ["read", "write"], ("Input Control", SVC): ["read", "write"], ("Retail Setting", SVC): ["read"],
            ("Barcode Mask", SVC): ["read"], ("Notification", SVC): ["read"]})
        self.assertEqual({p["role"] for p in self.settings["permissions"]}, {"System Manager", SVC})

    def test_every_name_a_person_reads_is_plain(self):
        words = self.m["translations"][0]["words"]
        coded = [wlc.PREFIX, wlc.SETTINGS, SVC, self.m["registered_applications"][0]["name"], self.m["notifications"][0]["name"]]
        self.assertEqual([c for c in coded if not words.get(c) or wlc.PREFIX in words[c]], [])
        self.assertNotIn(wlc.PREFIX, self.m["description"])
        self.assertLessEqual(len(self.m["title"]), 20)

    def test_the_package_lists_every_file_the_service_opens(self):
        with open(os.path.join(SAMPLE, "app.json"), encoding="utf-8") as f:
            app = json.load(f)
        here = {p.split("s92_loyalty_wallet_card/")[1] for p in app["package"] if "s92_" in p}
        self.assertEqual(here, {"wlc.py", "wallets.py", "signing.py", "service/app.py", "service/page.html", "service/page.js", "service/page.css"})
        self.assertEqual((app["version"], app["schedule"], app["timeout"]), (self.m["version"], {"pass": "rate(15 minutes)"}, 900))


if __name__ == "__main__":
    unittest.main()
