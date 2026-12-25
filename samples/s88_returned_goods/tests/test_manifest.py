"""S88's manifest: the kit's copy of the site's checker takes it whole, and nothing in it stops an install; the records hold what the service
writes; a person changes five things on a row; nobody is offered the app's own step; the app can make a stock entry and never change or submit
one; every screen, state and role has a plain name.

    python3 -m unittest discover -s samples/s88_returned_goods/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, HERE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import rgc  # noqa: E402
from site_rules import refusals  # noqa: E402
from validate import validate, warnings  # noqa: E402

MANAGER = "Stock Manager"
LAYOUT = ("Section Break", "Column Break")


class ManifestTest(unittest.TestCase):
    def setUp(self):
        rgc.use_prefix("PP RGC")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.f = {d["name"]: {x["fieldname"]: x for x in d["fields"]} for d in self.m["doctypes"]}
        self.row, self.sheet = self.f[rgc.PIECE], self.f[rgc.SHEET]

    def test_the_kits_copy_of_the_sites_checker_and_the_install_rules_take_it(self):
        self.assertEqual((validate(self.m), warnings(self.m), refusals(self.m)), ([], [], []))
        self.assertEqual((self.m["app"], self.m["prefix"], self.m["title"]), ("pp_rgc", rgc.PREFIX, "Returned goods check"))

    def test_the_records_hold_what_the_service_writes(self):
        self.assertEqual({n for n, x in self.row.items() if x["fieldtype"] not in LAYOUT}, set(rgc.ROW))
        self.assertLessEqual({"store", "sheet_number", "sheet_date", "refreshed_on", "sent_at", "top_line", "more", "pieces", "checked_move"}, set(self.sheet))
        for f, words in (("outcome", (rgc.SHELF, rgc.REPAIR, rgc.SUPPLIER, rgc.WRITE_OFF)), ("result", (rgc.DRAFTED, rgc.MOVED, rgc.NOT_MOVED))):
            self.assertEqual(tuple(self.row[f]["options"].split("\n")), ("", *words))

    def test_a_person_changes_five_things_on_a_row_and_nothing_above_it(self):
        self.assertEqual({n for n, x in self.row.items() if x["fieldtype"] not in LAYOUT and not x.get("read_only")}, {"qty", "outcome", "finding", "goes_to", "note"})
        self.assertEqual({n for n, x in self.sheet.items() if x["fieldtype"] not in LAYOUT and not x.get("read_only")}, {"pieces"})

    def test_the_reason_and_the_serial_are_columns(self):
        shown = {n: x["columns"] for n, x in self.row.items() if x.get("in_list_view")}
        self.assertEqual(list(shown), ["item_name", "qty", "serial_or_lot", "reason", "outcome", "finding"])
        self.assertEqual(sum(shown.values()), 10)                               # the table has ten columns' room: the rest is cut

    def test_the_return_and_the_stock_entry_are_text(self):
        """A link to the draft would stop the person from deleting it."""
        self.assertEqual({self.row[n]["fieldtype"] for n in ("return_no", "draft", "till_line")}, {"Data"})
        self.assertEqual(self.row["goes_to"].get("ignore_user_permissions"), 1)     # or a person limited to one store could not open the sheet

    def test_every_look_up_has_an_index(self):
        (link,) = self.m["custom_fields"]
        self.assertEqual((link["dt"], link["fieldname"], link["search_index"], link["no_copy"], link["read_only"]), ("Stock Entry", rgc.LINK, 1, 1, 1))
        self.assertEqual((self.row["till_line"].get("search_index"), self.sheet["sent_at"].get("search_index")), (1, 1))
        self.assertEqual([(x["link_doctype"], x["link_fieldname"]) for x in self.m["links"]], [("Stock Entry", rgc.LINK)])

    def test_nobody_is_offered_the_apps_step(self):
        (flow,) = self.m["workflows"]
        self.assertEqual([(s["state"], s["allow_edit"]) for s in flow["states"]], [(rgc.OPEN, rgc.CHECKER), (rgc.SENT, rgc.INTEGRATION)])
        (step,) = flow["transitions"]
        self.assertEqual((step["state"], step["next_state"], step["allowed"]), (rgc.OPEN, rgc.SENT, rgc.INTEGRATION))
        self.assertIn(f'doc.checked_move == "{rgc.MOVE}"', step["condition"])
        self.assertIn("@integration.example", step["condition"])
        self.assertTrue(flow["workflow_data"])

    def test_the_buttons_show_until_the_sheet_is_sent_on(self):
        self.assertEqual({b["label"]: (b["service"], b["roles"]) for b in self.m["desk_actions"]}, {"Refresh list": ("refresh", [rgc.CHECKER]), "Send on": ("send", [rgc.CHECKER, MANAGER])})
        self.assertTrue(all(b["conditions"] == [{"field": "sent_at", "operator": "is not set"}] and b["placement"] == "form" for b in self.m["desk_actions"]))

    def test_no_report_hides_a_piece_or_the_exported_file_has_it_in_place_of_one_on_the_screen(self):
        self.assertEqual([[f for f in r["filters"] if "." in f[0]] for r in self.m["reports"]], [[["pieces.item", "is", "set"]]] * 2)       # every piece has an item
        self.assertLessEqual({"pieces.outcome", "pieces.result"}, set(self.m["reports"][1]["columns"]))      # what tells a decided piece from the rest

    def test_the_reports_go_by_the_time_never_by_a_states_name(self):
        said = json.dumps([self.m["reports"], self.m["number_cards"]])
        self.assertNotIn("workflow_state", said)
        self.assertEqual([[f for f in r["filters"] if f[0] == "sent_at"] for r in self.m["reports"]], [[["sent_at", "is", "not set"]], [["sent_at", "is", "set"]]])

    def test_the_apps_user_makes_a_stock_entry_and_never_changes_or_submits_one(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        self.assertEqual(rights.pop(("Stock Entry", rgc.INTEGRATION)), ["read", "create"])
        self.assertEqual({x for r in rights.values() for x in r}, {"read", "select"})
        self.assertEqual({d for d, role in rights if role != rgc.INTEGRATION}, {"Warehouse"})
        self.assertFalse({"Customer", "Sales Invoice", "Item Price", "Stock Ledger Entry"} & {d for d, _ in rights})

    def test_who_may_do_what_on_the_sheet(self):
        may = {p["role"]: {k for k, v in p.items() if v and k != "role"} for d in self.m["doctypes"] if d["name"] == rgc.SHEET for p in d["permissions"]}
        self.assertEqual((may[rgc.CHECKER], may[MANAGER], may[rgc.INTEGRATION]), ({"read", "write", "report"}, {"read", "write", "report", "export"}, {"read", "write", "create"}))

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        (flow,) = self.m["workflows"]
        names = [rgc.PREFIX, rgc.CHECKER, rgc.INTEGRATION, *self.f, *(s["state"] for s in flow["states"]), *(t["action"] for t in flow["transitions"]),
                 *(r["name"] for k in ("reports", "number_cards", "workspaces", "registered_applications") for r in self.m[k])]
        self.assertEqual([n for n in names if n not in words or rgc.PREFIX in words[n]], [])
        shown = [self.m["description"], *(x.get(k) or "" for d in self.f.values() for x in d.values() for k in ("label", "description")),
                 *(b["data"].get("text") or "" for b in self.m["workspaces"][0]["blocks"])]
        self.assertEqual([s for s in shown if rgc.PREFIX in s], [])


if __name__ == "__main__":
    unittest.main()
