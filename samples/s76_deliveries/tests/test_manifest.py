"""S76's manifest: the kit's copy of the site's checker takes it whole; the proof holds what the service writes; only the
delivery roles see it (the planner reads it, the driver records through the page and opens no record); the service
takes the proof's first steps and the planner its last; the page opens for the driver's role with their login; the
proofs show under each delivery note and trip; the app's role reads and changes nothing of the engine's.

    python3 -m unittest discover -s samples/s76_deliveries/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import dlv  # noqa: E402
from site_rules import refusals  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        dlv.use_prefix("PP DLV")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.dt = {d["name"]: d for d in self.m["doctypes"]}
        self.f = {n: {x["fieldname"]: x for x in d["fields"]} for n, d in self.dt.items()}
        self.wf = self.m["workflows"][0]

    def test_the_kits_copy_of_the_sites_checker_and_the_install_rules_take_it(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual(refusals(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_dlv", dlv.PREFIX))

    def test_the_proof_holds_what_the_service_writes_one_per_stop(self):
        stop = {"stop": "s", "trip": "T", "delivery_note": "D", "customer": "C",
                "items": [{"row": "r", "item": "I", "item_name": "I", "qty": 1, "uom": "Nos"}]}
        wrote = dlv.proof_of(stop, {"outcome": dlv.NOT, "reason": "Other"}, "D1", "u", "t")
        self.assertTrue(set(wrote) | {"signature", "photo"} <= set(self.f[dlv.PROOF]), set(wrote) - set(self.f[dlv.PROOF]))
        self.assertTrue(set(wrote["refused"][0]) <= set(self.f[dlv.LINE]))
        self.assertEqual(self.f[dlv.PROOF]["stop"].get("unique"), 1)
        self.assertEqual(self.f[dlv.PROOF]["outcome"]["options"].split("\n"), list(dlv.OUTCOMES))
        self.assertEqual(self.f[dlv.PROOF]["reason"]["options"].split("\n")[1:], list(dlv.REASONS))

    def test_only_the_delivery_roles_see_a_proof_and_the_driver_opens_no_record(self):
        roles = {p["role"]: p for p in self.dt[dlv.PROOF]["permissions"]}
        self.assertEqual(set(roles), {"System Manager", dlv.PLANNER, dlv.INTEGRATION})
        self.assertEqual((roles[dlv.PLANNER]["read"], roles[dlv.PLANNER]["create"], roles[dlv.PLANNER]["delete"]), (1, 0, 0))
        self.assertEqual(roles[dlv.INTEGRATION]["delete"], 0)
        self.assertNotIn(dlv.DRIVER_ROLE, json.dumps(self.m["doctypes"]))

    def test_the_service_takes_the_first_steps_and_the_planner_books_back(self):
        by = {(t["state"], t["next_state"]): t["allowed"] for t in self.wf["transitions"]}
        self.assertEqual(by, {(dlv.S_RECORDED, dlv.S_DELIVERED): dlv.INTEGRATION, (dlv.S_RECORDED, dlv.S_BACK): dlv.INTEGRATION,
                              (dlv.S_DELIVERED, dlv.S_BACK): dlv.INTEGRATION, (dlv.S_BACK, dlv.S_DELIVERED): dlv.INTEGRATION,
                              (dlv.S_BACK, dlv.S_BOOKED): dlv.PLANNER})
        self.assertEqual(self.wf["states"][0]["state"], dlv.S_RECORDED)
        self.assertEqual({s["state"]: s["allow_edit"] for s in self.wf["states"]}[dlv.S_BOOKED], dlv.PLANNER)

    def test_the_page_opens_for_the_drivers_role_with_their_login(self):
        p = self.m["extension_subscriptions"][0]
        self.assertEqual((p["key"], p["point"], p["page_roles"], p["page_send_user"], p["page_send_sale"]),
                         ("today", "page", [dlv.DRIVER_ROLE], 1, 0))
        self.assertIn(p["endpoint_url"], self.m["allowed_urls"])

    def test_a_driver_lands_on_their_own_address_and_their_role_opens_nothing_else(self):
        """The install makes a role it names only for a page with a short address with no Desk access: a Limited user."""
        p = self.m["extension_subscriptions"][0]
        self.assertEqual((p["page_route"], p["page_placement"]), ("/delivery", "Desk page"))
        elsewhere = dict(self.m, extension_subscriptions=[], description="")
        self.assertNotIn(dlv.DRIVER_ROLE, json.dumps({k: v for k, v in elsewhere.items() if k != "translations"}))

    def test_the_proofs_show_under_each_delivery_note_and_trip(self):
        self.assertEqual({(x["doctype"], x["link_fieldname"]) for x in self.m["links"]},
                         {("Delivery Note", "delivery_note"), ("Delivery Trip", "delivery_trip")})

    def test_the_apps_role_only_reads_the_engines_records(self):
        self.assertEqual({(r["doctype"], tuple(r["rights"])) for r in self.m["role_rights"]},
                         {(d, ("read",)) for d in ("Driver", "Delivery Trip", "Delivery Note", "System Settings")})


if __name__ == "__main__":
    unittest.main()
