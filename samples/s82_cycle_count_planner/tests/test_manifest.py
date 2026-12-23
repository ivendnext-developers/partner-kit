"""S82's manifest: the kit's copy of the site's checker takes it whole, and nothing in it stops an install; the records hold
what the service writes; the workflow writes the mark the service sends by; a copied list carries nothing of its original;
the app's user reads what the card says and never submits; every screen and role has a plain name.

    python3 -m unittest discover -s samples/s82_cycle_count_planner/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import ccp  # noqa: E402
from site_rules import refusals  # noqa: E402
from validate import validate, warnings  # noqa: E402

SR = "Stock Reconciliation"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        ccp.use_prefix("PP CCP")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.f = {d["name"]: {x["fieldname"]: x for x in d["fields"]} for d in self.m["doctypes"]}
        self.custom = {(c["dt"], c["fieldname"]): c for c in self.m["custom_fields"]}

    def test_the_kits_copy_of_the_sites_checker_and_the_install_rules_take_it(self):
        self.assertEqual((validate(self.m), warnings(self.m), refusals(self.m)), ([], [], []))
        self.assertEqual((self.m["app"], self.m["prefix"], self.m["title"]), ("pp_ccp", ccp.PREFIX, "Cycle count planner"))

    def test_the_records_hold_what_the_service_writes(self):
        self.assertTrue({"store", "week_of", "items", "sent_on", "items_sent", "differences", "problem", "weekly", "released"}
                        <= set(self.f[ccp.LIST]))
        self.assertTrue({"item", "why", "stock_value", "last_asked", "result", "difference"} <= set(self.f[ccp.LINE]))
        self.assertEqual(set(self.custom), {("Warehouse", ccp.field("counters")), ("Warehouse", ccp.field("items")),
                                            (SR, ccp.field("list"))})
        self.assertEqual(self.custom[("Warehouse", ccp.field("counters"))]["options"], ccp.COUNTER)

    def test_a_copied_list_carries_only_its_store_and_its_items(self):
        kept = {n for n, x in self.f[ccp.LIST].items() if x["fieldtype"] not in ("Column Break", "Section Break") and not x.get("no_copy")}
        self.assertEqual(kept, {"store", "items"})
        self.assertEqual({n for n, x in self.f[ccp.LINE].items() if not x.get("no_copy")}, {"item", "item_name"})
        self.assertEqual(self.custom[(SR, ccp.field("list"))].get("no_copy"), 1)

    def test_only_the_item_is_asked_of_a_person(self):
        self.assertEqual([n for n, x in self.f[ccp.LINE].items() if x.get("reqd") or not x.get("read_only")], ["item"])

    def test_the_workflow_writes_the_mark_and_a_person_takes_the_one_step(self):
        (w,) = self.m["workflows"]
        self.assertEqual([(s["state"], s["allow_edit"], s.get("update_field"), s.get("update_value")) for s in w["states"]],
                         [(ccp.PROPOSED, ccp.PLANNER, "released", None), (ccp.RELEASED, ccp.INTEGRATION, "released", ccp.RELEASED_MARK)])
        (t,) = w["transitions"]
        self.assertEqual((t["state"], t["next_state"], t["allowed"], t.get("condition"), t.get("tasks"), w["send_email_alert"]),
                         (ccp.PROPOSED, ccp.RELEASED, ccp.PLANNER, None, None, 0))
        self.assertTrue(w["workflow_data"])

    def test_the_apps_user_never_submits_and_reads_no_customer_sale_or_supplier(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        self.assertEqual({d: r for (d, role), r in rights.items() if role == ccp.INTEGRATION},
                         {"Warehouse": ["read"], "Item": ["read"], "Bin": ["read"], "System Settings": ["read"],
                          SR: ["read", "create", "write", "delete"]})

        self.assertEqual({d: r for (d, role), r in rights.items() if role == ccp.PLANNER}, {"Warehouse": ["select"], "Item": ["read", "select"]})
        self.assertNotIn("submit", [x for r in rights.values() for x in r])

    def test_a_list_that_cannot_be_sent_tells_the_count_planners(self):
        (n,) = self.m["notifications"]
        self.assertEqual((n["value_changed"], n["condition"], n["recipients"]), ("problem", "doc.problem", [{"receiver_by_role": ccp.PLANNER}]))

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        (w,) = self.m["workflows"]
        names = [ccp.PREFIX, ccp.PLANNER, w["transitions"][0]["action"], self.m["notifications"][0]["name"],
                 self.m["registered_applications"][0]["name"], *self.f, *(s["state"] for s in w["states"])]
        self.assertEqual([n for n in names if n not in words or ccp.PREFIX in words[n]], [])
        self.assertNotIn(ccp.PREFIX, self.m["description"])


if __name__ == "__main__":
    unittest.main()
