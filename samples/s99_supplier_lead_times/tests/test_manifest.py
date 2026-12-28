"""S99's manifest: the kit's copies of the site's checker and of the install's refusals take it whole; the service reads and writes only fields that are there; the
rights are the ones it uses; a buyer changes one tick and nothing else; and no code name is read by a person."""

import json
import os
import re
import sys
import unittest

import standin  # noqa: I001
from test_work import dairy
import app
import slt

sys.path.insert(0, os.path.join(standin.KIT, "tools", "manifest"))
from site_rules import refusals  # noqa: E402
from validate import validate  # noqa: E402

M = standin.MANIFEST
P = M["prefix"]


class ManifestTest(unittest.TestCase):
    def setUp(self):
        slt.use_prefix(P)
        self.d = {d["name"]: d for d in M["doctypes"]}
        self.f = {n: {x["fieldname"]: x for x in d["fields"] if "Break" not in x["fieldtype"]} for n, d in self.d.items()}

    def test_the_site_takes_it(self):
        self.assertEqual((validate(M), refusals(M)), ([], []))
        self.assertEqual((M["title"], "planning_screens" in M, "workflows" in M), ("Supplier lead times", False, False))

    def test_the_service_writes_only_fields_that_are_there(self):
        s = dairy()
        s.order("Brindle", 30, {"milk": 4})
        standin.look(s).work()
        standin.look(s).for_supplier("Brindle", standin.BUYER)
        for doctype in (slt.SUPPLIER, slt.CHANGE):
            for rec in s.t[doctype].values():
                self.assertLessEqual(set(rec), set(self.f[doctype]) | {"name", "modified"})
        for row in s.line("Brindle")["deliveries"]:
            self.assertEqual(set(row), set(self.f[slt.DELIVERY]))
        self.assertLessEqual(set(app.CHANGE), set(self.f[slt.CHANGE]) | {"name", "modified"})

    def test_the_states_are_the_services_own(self):
        self.assertEqual(self.f[slt.SUPPLIER]["state"]["options"].split("\n"), [slt.FEW, slt.AS, slt.SLOWER, slt.QUICKER])
        self.assertEqual(set(self.f[slt.CHANGE]["state"]["options"].split("\n")), {*slt.OPEN, *slt.ANSWERED})

    def test_the_list_of_items_has_those_that_wait_first(self):
        self.assertEqual((self.d[slt.CHANGE]["sort_field"], self.d[slt.CHANGE]["sort_order"]), ("state", "DESC"))
        self.assertEqual([n for n, x in self.f[slt.SUPPLIER].items() if x.get("in_list_view")], ["to_correct", "on_record", "takes", "late", "short"])      # a sixth is cut off on a laptop

    def test_the_rights_it_asks_for(self):
        rights = {(r["doctype"], r["role"][len(P) + 1:]): r["rights"] for r in M["role_rights"]}
        self.assertEqual(rights, {("Purchase Order", "Integration"): ["read"], ("Purchase Receipt", "Integration"): ["read"], ("Item", "Integration"): ["read", "write"], ("Item Variant Settings", "Integration"): ["read"],
                                  ("System Settings", "Integration"): ["read"], ("Supplier", "Buyer"): ["select"], ("Item", "Buyer"): ["select"]})

    def test_a_buyer_changes_one_tick_and_makes_nothing(self):
        for name in (slt.SUPPLIER, slt.CHANGE):
            of = {p["role"][len(P) + 1:] if p["role"].startswith(P) else p["role"]: {k for k, v in p.items() if v == 1} for p in self.d[name]["permissions"]}
            self.assertEqual("write" in of["Buyer"], name == slt.CHANGE)
            self.assertFalse(of["Buyer"] & {"create", "delete", "share"})
            self.assertEqual({r for r, on in of.items() if "create" in on}, {"Integration"})
        self.assertEqual({(n, x) for n, fs in self.f.items() for x, v in fs.items() if not v.get("read_only")}, {(slt.CHANGE, "keep")})

    def test_the_button_is_for_those_who_may_change_items(self):
        self.assertEqual([(a["record_type"], a["placement"], a["roles"], a["send_fields"]) for a in M["desk_actions"]],
                         [(slt.SUPPLIER, "form", ["Item Manager"], "name"), (slt.CHANGE, "both", ["Item Manager"], "name")])
        self.assertEqual(M["extension_subscriptions"][0]["timeout_seconds"], 10)
        self.assertLess(app.PRESS_S, 10)

    def test_a_buyer_is_told_when_a_supplier_becomes_slower(self):
        for n in M["notifications"]:
            self.assertEqual((n["event"], n["value_changed"], n["condition"], n["recipients"]), ("Value Change", "state", f'doc.state == "{slt.SLOWER}"', [{"receiver_by_role": f"{P} Buyer"}]))
        self.assertEqual({n["channel"] for n in M["notifications"]}, {"Email", "System Notification"})

    def test_no_person_reads_a_code_name(self):
        words = M["translations"][0]["words"]
        names = [P, *self.d, f"{P} Buyer", f"{P} Integration", *(n["name"] for n in M["notifications"])]
        self.assertEqual([n for n in names if n not in words], [])
        self.assertFalse([w for w in words.values() if P in w])
        seen = json.dumps([M["description"], [[x.get("label"), x.get("description")] for d in M["doctypes"] for x in d["fields"]], [d.get("description") for d in M["doctypes"]], [[n["subject"], n["message"]] for n in M["notifications"]]])
        self.assertIsNone(re.search(P, seen))
        for d in (slt.SUPPLIER, slt.CHANGE):
            self.assertTrue(self.d[d]["description"])


if __name__ == "__main__":
    unittest.main()
