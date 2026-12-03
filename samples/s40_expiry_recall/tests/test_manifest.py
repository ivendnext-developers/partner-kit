"""S40's manifest: the fields it adds to the shop's records, the four doors and what each sends, who may press, the
lock on a disposal record, and the one address."""

import json
import os
import unittest
from urllib.parse import urlsplit

MANIFEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json")


class ManifestTest(unittest.TestCase):
    def test_what_a_chain_gets_before_it_chooses(self):
        (st,) = [d for d in self.m["doctypes"] if d["name"] == "PP RCL Settings"]
        field = {f["fieldname"]: f for f in st["fields"]}
        self.assertEqual(field["witness_rule"]["default"], "No disposal")
        self.assertEqual(field["supplier_note_required"]["default"], "0")
        self.assertNotIn("pack_expiry_required", field)          # the lot's own expiry is judged: no tick to set
        for n in (1, 2, 3):
            for k in ("start_hours", "days", "depth"):
                self.assertNotIn("default", field[f"class_{n}_{k}"])

    def setUp(self):
        with open(MANIFEST) as f:
            self.m = json.load(f)

    def test_the_shops_records_get_only_the_apps_eight_fields(self):
        got = {(c["dt"], c["fieldname"], c["fieldtype"]) for c in self.m["custom_fields"]}
        self.assertEqual(got, {("Item", "pp_rcl_min_shelf_days", "Int"), ("Item", "pp_rcl_shelf_life_exempt", "Check"),
                               ("Purchase Receipt Item", "pp_rcl_pack_expiry", "Date"),
                               ("Purchase Receipt Item", "pp_rcl_lou", "Check"),
                               ("Purchase Receipt Item", "pp_rcl_lou_days", "Int"),
                               ("Purchase Receipt", "pp_rcl_short_dated", "Data"),
                               ("Stock Entry", "pp_rcl_disposal_record", "Link"),
                               ("Stock Entry", "pp_rcl_erp_check", "Data")})

    def test_the_checks_answer_on_submit_only_and_fill_one_field(self):
        subs = {s["key"]: s for s in self.m["extension_subscriptions"]}
        rec, dis = subs["receipt"], subs["disposal"]
        self.assertEqual((rec["settings"]["record_type"], rec["settings"]["on_validate"], rec["settings"]["fill_fields"],
                          "down_answer" in rec), ("Purchase Receipt", False, ["pp_rcl_short_dated"], False))
        cnt = subs["count"]
        self.assertEqual((cnt["settings"]["record_type"], "down_answer" in cnt), ("Stock Reconciliation", False))
        self.assertEqual((dis["settings"]["record_type"], dis["settings"]["on_validate"], dis["settings"]["fill_fields"],
                          "down_answer" in dis), ("Stock Entry", False, ["pp_rcl_erp_check"], False))
        self.assertNotIn("customer", rec["settings"]["send_fields"] + dis["settings"]["send_fields"])

    def test_the_recall_button_is_the_recall_officers_and_the_administrators(self):
        """The install makes the Recall Officer role empty: the administrator sees the button at the first recall too."""
        a = {d["label"]: d for d in self.m["desk_actions"]}
        self.assertEqual((a["Block these batches"]["record_type"], a["Block these batches"]["roles"]),
                         ("PP RCL Recall Notice", ["PP RCL Recall Officer", "System Manager"]))
        self.assertLessEqual(len(a["Block these batches"]["confirm_text"]), 140)

    def test_customers_supplied_are_read_by_the_recall_officer_and_system_manager_only(self):
        notice = next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Recall Notice")
        self.assertEqual({p["role"] for p in notice["permissions"] if p["read"]},
                         {"System Manager", "PP RCL Recall Officer", "PP RCL Integration"})

    def test_a_disposal_record_is_locked_once_the_visit_is_recorded(self):
        wf, = self.m["workflows"]
        self.assertEqual({s["state"]: s["allow_edit"] for s in wf["states"]},
                         {"PP RCL Draft": "PP RCL Recall Officer", "PP RCL Visit recorded": "System Manager"})
        self.assertEqual({t["next_state"] for t in wf["transitions"]}, {"PP RCL Visit recorded"})
        lock = next(r for r in self.m["save_rules"] if r["kind"] == "locked_in_state")
        self.assertIn("lines", lock["locked_fields"])
        rec = next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Disposal Record")
        self.assertFalse(any(p["write"] for p in rec["permissions"] if p["role"] == "PP RCL Integration"))

    def test_the_receipt_grid_shows_lot_pack_expiry_and_the_letters_days_beside_the_quantity(self):
        """The walk (PH-AF2B A1 job 1): lot, expiry and the Letter of Undertaking sat deep in the line editor. Desk draws
        a grid's columns while their widths add up to 10: the four the shop shows are narrowed to make room."""
        width = {"item_code": 3, "qty": 2, "rejected_qty": 1, "rate": 2, "amount": 2}   # the shop's own grid, as it ships
        shown = set(width)
        for p in self.m["property_setters"]:
            if p.get("doc_type") == "Purchase Receipt Item" and p["property"] == "columns":
                width[p["field_name"]] = p["value"]
            if p.get("doc_type") == "Purchase Receipt Item" and p["property"] == "in_list_view" and p["value"]:
                self.assertEqual(p["property_type"], "Check")
                shown.add(p["field_name"])
        for c in self.m["custom_fields"]:
            if c["dt"] == "Purchase Receipt Item" and c.get("in_list_view"):
                shown.add(c["fieldname"])
                width[c["fieldname"]] = c["columns"]
        self.assertEqual(shown, {"item_code", "qty", "rejected_qty", "rate", "amount", "batch_no", "pp_rcl_pack_expiry",
                                 "pp_rcl_lou_days"})
        self.assertEqual(sum(width[k] for k in shown), 10)
        lou = next(c for c in self.m["custom_fields"] if c["fieldname"] == "pp_rcl_lou")
        self.assertEqual(lou.get("hidden"), 1)                      # the days are the letter: one box, not a tick then a box

    def test_a_recall_notice_is_found_by_the_regulators_reference(self):
        """The walk: the disposal record's *Recall notice* box found nothing for PPB/RC/2026/0415."""
        n = next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Recall Notice")
        self.assertEqual((n["title_field"], n["show_title_field_in_link"]), ("notice_ref", 1))
        self.assertIn("notice_ref", n["search_fields"].split(","))

    def test_move_to_quarantine_is_on_a_blocked_notice_for_who_blocks_it(self):
        a = {d["label"]: d for d in self.m["desk_actions"]}
        q = a["Move to quarantine"]
        self.assertEqual((q["record_type"], q["service"], q["roles"]),
                         ("PP RCL Recall Notice", "quarantine", a["Block these batches"]["roles"]))
        self.assertEqual(q["conditions"], [{"field": "status", "operator": "=", "value": "Blocked"}])
        self.assertIn("lots(batch)", q["send_fields"])
        rights = {r["doctype"]: set(r["rights"]) for r in self.m["role_rights"]}
        for dt in ("Stock Entry", "Serial and Batch Bundle"):
            self.assertLessEqual({"create", "submit"}, rights[dt])
        self.assertIn("read", rights["Warehouse"])

    def test_the_worklist_rows_name_the_product_and_expiry_and_only_the_action_is_typed(self):
        lot = next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Worklist Lot")
        f = {x["fieldname"]: x for x in lot["fields"]}
        self.assertTrue(f["item_name"].get("in_list_view") and f["expiry_date"].get("in_list_view"))
        self.assertEqual(sorted(k for k, x in f.items() if not x.get("read_only")), ["action"])
        self.assertEqual(sum(x.get("columns", 0) for x in f.values() if x.get("in_list_view")), 10)

    def test_the_one_origin_is_the_services(self):
        subs = self.m["extension_subscriptions"]
        self.assertEqual(sorted(self.m["allowed_urls"]), sorted(s["endpoint_url"] for s in subs))
        self.assertEqual(len({urlsplit(u).netloc for u in self.m["allowed_urls"]}), 1)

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
