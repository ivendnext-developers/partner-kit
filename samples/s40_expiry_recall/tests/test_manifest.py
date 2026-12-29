"""S40's manifest: the fields it adds to the shop's records, the four doors and what each sends, who may press, the
lock on a disposal record, and the one address."""

import json
import os
import unittest
from urllib.parse import urlsplit

MANIFEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json")


class ManifestTest(unittest.TestCase):
    def test_1_3_2_the_no_expiry_section_shows_only_with_rows_in_a_supermarkets_words(self):
        m = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json")))
        (w,) = [d for d in m["doctypes"] if d["name"].endswith("Expiry Worklist")]
        gap = {f["fieldname"]: f for f in w["fields"]}["gap_section"]
        self.assertEqual((gap["label"], gap.get("depends_on")), ("Lots with no expiry date", "no_expiry"))

    def test_what_a_chain_gets_before_it_chooses(self):
        (st,) = [d for d in self.m["doctypes"] if d["name"] == "PP RCL Settings"]
        field = {f["fieldname"]: f for f in st["fields"]}
        self.assertEqual(field["witness_rule"]["default"], "No disposal")
        self.assertEqual(field["supplier_note_required"]["default"], "0")
        self.assertEqual(field["pack_expiry_required"].get("hidden"), 1)   # the lot's own expiry is judged: kept, never read
        with open(os.path.join(os.path.dirname(MANIFEST), "recall.py")) as f:
            self.assertNotIn("pack_expiry_required", f.read())
        for n in (1, 2, 3):
            for k in ("start_hours", "days", "depth"):
                self.assertNotIn("default", field[f"class_{n}_{k}"])

    def setUp(self):
        with open(MANIFEST) as f:
            self.m = json.load(f)

    def test_a_report_on_a_record_of_the_shops_shows_only_to_who_may_report_on_it(self):
        """A menu row whose reader has no *Report* right on the record opens the record's plain list (measured on 26.12.0)."""
        own = {d["name"] for d in self.m["doctypes"]}
        self.assertEqual({r["name"]: r.get("roles") for r in self.m["reports"] if r["ref_doctype"] not in own},
                         {"PP RCL Lots with no expiry date": ["Item Manager"]})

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
        """The walk (PH-AF2B A1 job 1): lot, expiry and the Letter of Undertaking sat deep in the line editor. Desk's
        grid (version 15) starts its width count at 1 and draws columns in field order until one would take it past 11;
        the walk saw the first five and lost *Net Amount* that way. The shop's line, as it ships: (field, width, shown),
        in its field order, then the app's fields after the lot."""
        line = [("item_code", 3, 1), ("qty", 2, 1), ("rejected_qty", 1, 1), ("rate", 2, 1), ("amount", 2, 1),
                ("net_amount", 2, 1), ("warehouse", 2, 1), ("batch_no", 2, 0),
                ("pp_rcl_pack_expiry", 2, 0), ("pp_rcl_lou", 2, 0), ("pp_rcl_lou_days", 2, 0)]
        width, shown = {f: w for f, w, _ in line}, {f for f, _, s in line if s}
        for p in self.m["property_setters"]:
            if p.get("doc_type") != "Purchase Receipt Item":
                continue
            if p["property"] == "columns":
                width[p["field_name"]] = p["value"]
            if p["property"] == "in_list_view":
                self.assertEqual(p["property_type"], "Check")
                (shown.add if p["value"] else shown.discard)(p["field_name"])
        for c in self.m["custom_fields"]:
            if c["dt"] == "Purchase Receipt Item" and c.get("in_list_view") and not c.get("hidden"):
                shown.add(c["fieldname"])
                width[c["fieldname"]] = c["columns"]
        drawn, total = [], 1
        for f, _, _ in line:
            if f in shown:
                if total + width[f] > 11:
                    break
                total += width[f]
                drawn.append(f)
        self.assertEqual(drawn, ["item_code", "qty", "rejected_qty", "rate", "amount", "batch_no", "pp_rcl_pack_expiry",
                                 "pp_rcl_lou_days"])
        lou = next(c for c in self.m["custom_fields"] if c["fieldname"] == "pp_rcl_lou")
        self.assertEqual(lou.get("hidden"), 1)                      # the days are the letter: one box, not a tick then a box
        days = next(c for c in self.m["custom_fields"] if c["fieldname"] == "pp_rcl_lou_days")
        # an update keeps a property the new version leaves out: the old depends_on (the now hidden tick) is replaced
        self.assertEqual(days.get("depends_on"), "item_code")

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
        self.assertEqual(a["Block these batches"]["conditions"], [{"field": "lots", "operator": "is set"}])   # no lot, nothing to block
        self.assertIn("lots(batch)", q["send_fields"])
        rights = {r["doctype"]: set(r["rights"]) for r in self.m["role_rights"] if r["role"] == "PP RCL Integration"}
        for dt in ("Stock Entry", "Serial and Batch Bundle"):
            self.assertLessEqual({"create", "submit"}, rights[dt])
        self.assertIn("read", rights["Warehouse"])

    def test_the_worklist_rows_name_the_product_and_expiry_and_only_the_action_is_typed(self):
        lot = next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Worklist Lot")
        f = {x["fieldname"]: x for x in lot["fields"]}
        # the expiry day rides When in the grid (KITAPPSOWED3: the grid was cut at 1440 px); Expires stays on the line
        # a worklist for every store lists a lot once a store, so Store stays; Qty rides the open line (KITAPPSOWED3 review)
        self.assertTrue(f["item_name"].get("in_list_view") and f["when"].get("in_list_view") and f["store"].get("in_list_view")
                        and not f["qty"].get("in_list_view"))
        self.assertEqual(sorted(k for k, x in f.items() if not x.get("read_only")), ["action"])
        self.assertEqual(sum(x.get("columns", 0) for x in f.values() if x.get("in_list_view")), 10)

    def test_the_disposal_is_prepared_from_the_notice_and_issued_from_its_record(self):
        """The walk (PH-AF2C A4): the recalled lot could not be chosen on the record, and nothing took the destroyed
        packs off the stock after *Record the visit*."""
        a = {d["label"]: d for d in self.m["desk_actions"]}
        prep, issue = a["Prepare the disposal"], a["Make stock entry"]
        self.assertEqual((prep["record_type"], prep["service"], prep["conditions"], prep["roles"]),
                         ("PP RCL Recall Notice", "dispose", a["Move to quarantine"]["conditions"],
                          a["Block these batches"]["roles"]))
        self.assertIn("lots(batch)", prep["send_fields"])
        self.assertEqual((issue["record_type"], issue["service"], issue["states"], issue["send_fields"]),
                         ("PP RCL Disposal Record", "dispose", ["PP RCL Visit recorded"], "name"))
        wf, = self.m["workflows"]
        self.assertIn(issue["states"][0], {s["state"] for s in wf["states"]})
        self.assertLessEqual(len(issue["confirm_text"]), 140)
        rec = next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Disposal Record")
        me, = [p for p in rec["permissions"] if p["role"] == "PP RCL Integration"]
        self.assertEqual((me["read"], me["create"], me["write"]), (1, 1, 0))     # it makes the draft, never edits one
        self.assertIn("Recalled", next(f for f in rec["fields"] if f["fieldname"] == "reason")["options"].split("\n"))
        self.assertIn({"doctype": "PP RCL Disposal Record", "link_doctype": "Stock Entry",
                       "link_fieldname": "pp_rcl_disposal_record", "group": "Stock"}, self.m["links"])
        self.assertIn("pp_rcl_disposal_record", {c["fieldname"] for c in self.m["custom_fields"] if c["dt"] == "Stock Entry"})
        form = next(f for f in rec["fields"] if f["fieldname"] == "signed_form")
        self.assertIn("Needed before Record the visit", form["description"])   # said on the form, not at the last press

    def test_move_to_quarantines_question_points_at_the_stock_found_per_store(self):
        """The walk: the question named no store, count or destination; the notice's table names them."""
        q = {d["label"]: d for d in self.m["desk_actions"]}["Move to quarantine"]["confirm_text"]
        notice = next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Recall Notice")
        table = next(f for f in notice["fields"] if f["fieldname"] == "stock")["label"]
        self.assertIn(table, q)
        self.assertLessEqual(len(q), 140)

    def test_a_disposal_starts_from_the_notice_and_counts_what_was_destroyed(self):
        """The review: the prepared count is the store's whole stock; the inspector may see fewer destroyed."""
        a = {d["label"]: d for d in self.m["desk_actions"]}
        self.assertIn("what was destroyed", a["Make stock entry"]["confirm_text"])
        notice = next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Recall Notice")
        rec = next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Disposal Record")
        for d, f in ((notice, "stock"), (rec, "lines")):
            self.assertIn("Prepare the disposal", next(x for x in d["fields"] if x["fieldname"] == f)["description"])
        reason = next(x for x in rec["fields"] if x["fieldname"] == "reason")["options"]
        self.assertEqual(reason, "Expired\nRecalled\nDamaged\nPatient return\nOther")        # left as it was

    def test_the_worklist_reads_each_lots_own_price(self):
        rights = {r["doctype"]: r["rights"] for r in self.m["role_rights"] if r["role"] == "PP RCL Integration"}
        self.assertEqual(rights["Item Price"], ["read"])
        self.assertEqual((rights["Selling Settings"], rights["Price List"]), (["read"], ["read"]))
        hint = next(x for x in next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Expiry Worklist")["fields"]
                    if x["fieldname"] == "near")["description"]
        self.assertIn("if your site has the Expiry markdown app, then come back and press Refresh to see it here; if not,", hint)
        lot = next(d for d in self.m["doctypes"] if d["name"] == "PP RCL Worklist Lot")
        f = {x["fieldname"]: x for x in lot["fields"]}
        self.assertTrue(f["price"].get("in_list_view") and f["price"].get("read_only"))
        self.assertIn("After a Mark down, press Refresh to see the new price here.", f["price"]["description"])
        self.assertEqual(f["days_left"].get("in_list_view"), 0)       # said 0, never left out, so an update drops it

    def test_the_recall_officer_alone_can_choose_what_the_forms_ask_for(self):
        """1.3.12: with this role alone Desk refused the search for a lot, so nobody could put one on a notice."""
        mine = {r["doctype"]: r["rights"] for r in self.m["role_rights"] if r["role"] == "PP RCL Recall Officer"}
        self.assertEqual(mine, {"Batch": ["read"], "Warehouse": ["read"]})
        records = {d["name"]: d for d in self.m["doctypes"]}
        asked = {f["options"] for name in ("Recall Notice", "Recall Store Progress", "Disposal Record", "Expiry Worklist") for d in [records[f"PP RCL {name}"]]
                 for f in [x for x in d["fields"] if x["fieldtype"] == "Link"] + [y for x in d["fields"] if x["fieldtype"] == "Table" for y in records[x["options"]]["fields"] if y["fieldtype"] == "Link"]
                 if not f.get("read_only")}
        # the site lets every Desk user search items and people by name; the customers' table is the app's own to fill
        self.assertEqual({dt for dt in asked if not dt.startswith("PP RCL")} - set(mine), {"Item", "Customer", "User"})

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
        names |= {r["rule_name"] for r in m["save_rules"]} | {m["prefix"]}         # the prefix heads the app's menu in Desk
        for d in m.get("doctypes", []):
            names |= {p["role"] for p in d.get("permissions", []) if not p["role"].endswith(" Integration")}
        (en,) = [t["words"] for t in m["translations"] if t["language"] == "en"]
        self.assertEqual(sorted(n for n in names if n.startswith(m["prefix"]) and n not in en), [])
        self.assertTrue(all(w and not w.startswith(m["prefix"]) for w in en.values()))


if __name__ == "__main__":
    unittest.main()
