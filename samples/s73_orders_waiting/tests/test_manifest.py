"""S73's manifest: the kit's copy of the site's checker takes it whole; the line holds what the service writes; the
workflow gives the service its moves and the staff one step; the notice fires once a line comes in stock; the app's
user only reads the till's records.

    python3 -m unittest discover -s samples/s73_orders_waiting/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import wfs  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        wfs.use_prefix("PP WFS")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.line = self.m["doctypes"][0]
        self.fields = {f["fieldname"]: f for f in self.line["fields"]}
        self.wf = self.m["workflows"][0]

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"], self.line["name"]), ("pp_wfs", wfs.PREFIX, wfs.LINE))

    def test_the_line_holds_what_the_service_writes_and_follows_one_order_line(self):
        written = set(wfs.LINE_FIELDS) - {"name", "workflow_state"} | {"selling_store", "till_order", "customer",
                                                                       "closed_why"}
        self.assertTrue(written <= set(self.fields), written - set(self.fields))
        self.assertEqual((self.fields["order_line"]["unique"], self.fields["order_line"]["set_only_once"]), (1, 1))
        self.assertTrue(all(f.get("read_only") for f in self.fields.values() if f["fieldtype"] != "Column Break"))
        self.assertEqual(self.fields["closed_why"]["options"].split("\n")[1:], [wfs.DELIVERED, wfs.CANCELLED, wfs.ORDER_CLOSED])

    def test_the_customers_phone_is_the_tills_with_the_mobile_beside_it(self):
        self.assertEqual((self.fields["phone"]["fetch_from"], self.fields["mobile"]["fetch_from"]),
                         ("customer.custom_phone_no", "customer.mobile_no"))

    def test_a_store_fenced_user_opens_a_line_taken_at_another_store(self):
        self.assertEqual(self.fields["selling_store"].get("ignore_user_permissions"), 1)
        self.assertFalse(self.fields["store"].get("ignore_user_permissions"))

    def test_the_workflow_gives_the_service_its_moves_and_the_staff_one_step(self):
        self.assertEqual([s["state"] for s in self.wf["states"]], [wfs.WAITING, wfs.HAD, wfs.IN_STOCK, wfs.TOLD, wfs.CLOSED])
        moves = {(t["state"], t["next_state"]): t["allowed"] for t in self.wf["transitions"]}
        for a, b in ((wfs.WAITING, wfs.IN_STOCK), (wfs.WAITING, wfs.HAD), (wfs.IN_STOCK, wfs.WAITING),
                     (wfs.HAD, wfs.WAITING)) + tuple((s, wfs.CLOSED) for s in wfs.OPEN):
            self.assertEqual(moves[(a, b)], wfs.INTEGRATION, (a, b))
        self.assertEqual(moves[(wfs.IN_STOCK, wfs.TOLD)], wfs.STAFF)
        self.assertEqual(len(moves), len(self.wf["transitions"]))
        self.assertTrue(self.wf["workflow_data"] and all(t.get("workflow_builder_id") for t in self.wf["transitions"]))

    def test_no_two_steps_leave_one_state_by_one_action(self):
        seen = [(t["state"], t["action"]) for t in self.wf["transitions"]]
        self.assertEqual(len(seen), len(set(seen)))

    def test_the_notice_fires_when_a_line_comes_in_stock_to_the_stores_person(self):
        n, late = self.m["notifications"]
        self.assertEqual((n["document_type"], n["event"], n["value_changed"], n["condition"]),
                         (wfs.LINE, "Value Change", "workflow_state", f'doc.workflow_state == "{wfs.IN_STOCK}"'))
        self.assertEqual(n["recipients"], [{"receiver_by_document_field": "tell"}])
        self.assertLessEqual(len(n["subject"]), 140)
        for part in ("{% elif doc.mobile %}", "no phone is kept", "doc.sales_order", "doc.uom"):
            self.assertIn(part, n["message"])
        # a person named on the store after the line came in stock is told then
        self.assertEqual((late["value_changed"], late["condition"], late["recipients"]),
                         ("tell", f'doc.workflow_state == "{wfs.IN_STOCK}" and doc.tell', n["recipients"]))

    def test_0_2_0_the_mark_is_hidden_and_the_row_id_and_item_code_are_off_screen(self):
        mark = self.fields[wfs.MARK]
        self.assertEqual([mark.get(k) for k in ("fieldtype", "hidden", "read_only", "no_copy")], ["Data", 1, 1, 1])
        self.assertEqual(self.fields["order_line"].get("hidden"), 1)
        self.assertEqual(self.fields["item"].get("in_list_view"), 0)       # said, so an update takes it off the list
        self.assertEqual((self.fields["store_name"]["fetch_from"], self.fields["store_name"]["hidden"]),
                         ("store.warehouse_name", 1))
        names = [f["fieldname"] for f in self.line["fields"]]
        self.assertEqual(names[-2:], ["store_name", wfs.MARK])             # an update adds them last: new installs too

    def test_0_2_0_the_email_reads_as_the_site_writes_figures_and_names_the_store(self):
        for n in self.m["notifications"]:
            for part in ('doc.get_formatted("qty")', 'doc.get_formatted("ordered_on")', "doc.store_name or doc.store",
                         "take Customer told from its Actions"):
                self.assertIn(part, n["message"])
            self.assertNotIn("<b>", n["message"])                           # plain text showed two spaces around it
            self.assertNotIn("{{ doc.selling_store }}", n["message"])           # a record name, never the store's own

    def test_0_2_0_open_orders_leaves_out_the_closed_lines(self):
        r, = self.m["reports"]
        self.assertEqual((r["ref_doctype"], r["filters"], r["order_by"]),
                         (wfs.LINE, [["workflow_state", "!=", wfs.CLOSED], ["closed_why", "is", "not set"]], "ordered_on asc"))
        w, = self.m["workspaces"]
        self.assertEqual([(s["type"], s["link_to"], s["label"]) for s in w["shortcuts"]],
                         [("Report", r["name"], "Open customer orders"), ("DocType", wfs.LINE, "Every line")])
        self.assertEqual(self.m["translations"][0]["words"][r["name"]], "Open customer orders")

    def test_0_3_0_a_person_reads_the_apps_name_and_never_its_code(self):
        words = self.m["translations"][0]["words"]
        self.assertEqual(self.m["title"], "Customer back orders")
        self.assertEqual([words.get(k) for k in (wfs.PREFIX, "PP WFS Customer orders waiting", wfs.LINE, wfs.STAFF)],
                         [self.m["title"], self.m["title"], "Customer back order", "Staff"])
        self.assertNotIn(wfs.PREFIX, self.m["description"])

    def test_0_3_0_a_retailers_steps_outlive_this_update(self):
        """The workflow is 0.2.0's word for word: release 26.12.0 writes a changed one over the retailer's own steps."""
        import hashlib
        self.assertEqual(hashlib.sha256(json.dumps(self.m["workflows"], sort_keys=True).encode()).hexdigest(), "abd381bc7bfd1ec875666f7eed5f12a613a6f8d54dd6fde7b3e336cac2502244")

    def test_the_field_on_warehouse_is_the_services(self):
        self.assertEqual([(c["dt"], c["fieldname"], c["options"]) for c in self.m["custom_fields"]],
                         [("Warehouse", wfs.field("tell"), "User")])

    def test_the_apps_user_only_reads_the_tills_records(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        for d in ("POS Invoice", "Sales Order", "Item", "Bin", "Warehouse"):
            self.assertEqual(rights[(d, wfs.INTEGRATION)], ["read"], d)
        self.assertNotIn(("Customer", wfs.INTEGRATION), rights)
        perms = {p["role"]: p for p in self.line["permissions"]}
        self.assertEqual([perms[wfs.INTEGRATION][k] for k in ("read", "write", "create", "delete")], [1, 1, 1, 0])
        self.assertEqual([perms[wfs.STAFF][k] for k in ("read", "write", "create", "delete")], [1, 1, 0, 0])

    def test_the_feed_registration_only_makes_the_apps_user(self):
        self.assertEqual([(r["events"], r["reads_events"]) for r in self.m["registered_applications"]], [([wfs.LINE], False)])
        self.assertEqual(self.m.get("extension_subscriptions", []), [])


if __name__ == "__main__":
    unittest.main()
