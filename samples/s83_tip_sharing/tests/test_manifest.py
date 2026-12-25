"""S83's manifest: the kit's copy of the site's checker takes it whole, and nothing in it stops an install; the records hold what
the service writes; every figure is locked once the sheet is sent; nobody is offered the app's own step; the app's user reads
what the card says; every screen, state and role has a plain name.

    python3 -m unittest discover -s samples/s83_tip_sharing/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, HERE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import tip  # noqa: E402
from fakeshop import KNOWN  # noqa: E402
from site_rules import refusals  # noqa: E402
from validate import validate, warnings  # noqa: E402

APP, APPROVER, MANAGER, PAYROLL = "PP TIP Integration", "PP TIP Approver", "Retail Manager", "iVendNext POS Payroll"
LAYOUT = ("Section Break", "Column Break")


class ManifestTest(unittest.TestCase):
    def setUp(self):
        tip.use_prefix("PP TIP")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.f = {d["name"]: {x["fieldname"]: x for x in d["fields"]} for d in self.m["doctypes"]}
        self.sheet = self.f[tip.SHEET]
        (self.flow,) = self.m["workflows"]

    def test_the_kits_copy_of_the_sites_checker_and_the_install_rules_take_it(self):
        self.assertEqual((validate(self.m), warnings(self.m), refusals(self.m)), ([], [], []))
        self.assertEqual((self.m["app"], self.m["prefix"], self.m["title"]), ("pp_tip", tip.PREFIX, "Tip sharing"))

    def test_the_records_hold_what_the_service_writes(self):
        sheet = {"store": "S", "week_from": "2026-12-28", "week_to": "2027-01-03", "by_hand": [{"person": "a", "amount": 1}]}
        shift = {"name": "x", "person": "a", "store": "", "clock_in": "2026-12-28 09:00:00"}
        day = {"name": "o", "posting_date": "2026-12-28", "status": "Open"}
        body = tip.work(sheet, {"people": [{"person": "a", "in_pool": "Yes"}]}, {"a": {"other": 1.0, "cash": 0.0, "on": {"2026-12-28"}}}, {"2026-12-28": {"other": 1.0, "cash": 0.0}},
                        [shift], [day], tip.day("2027-01-04"), "USD", {})["body"]
        self.assertEqual(set(body), {*tip.FIGURES, *tip.TABLES})
        self.assertLessEqual({*body, "sent_by", "sent_on", "worked_out_at", "checked_move", tip.MARK}, set(self.sheet))
        for table in tip.TABLES:
            self.assertEqual(set(body[table][0]) - set(self.f[self.sheet[table]["options"]]), set(), table)

    def test_every_figure_is_locked_once_the_sheet_is_sent(self):
        lock = self.m["save_rules"][0]
        self.assertEqual((lock["kind"], lock["mode"], lock["states"]), ("locked_in_state", "refuse", [tip.WAITING, tip.APPROVED]))
        self.assertEqual({n for n, x in self.sheet.items() if x["fieldtype"] not in LAYOUT} - set(lock["locked_fields"]), {"checked_move", tip.MARK})

    def test_a_person_types_only_the_lines_added_by_hand(self):
        self.assertEqual([n for n, x in self.sheet.items() if x["fieldtype"] not in LAYOUT and not x.get("read_only")], ["by_hand"])
        rows = self.f["PP TIP Share"]
        self.assertTrue(all(x.get("read_only") for x in rows.values()))
        self.assertEqual(rows["person_name"].get("fetch_if_empty"), 1)          # a name corrected later must not change a locked row

    def test_what_a_person_gets_is_on_the_table(self):
        shown = {n: x["columns"] for n, x in self.f["PP TIP Share"].items() if x.get("in_list_view")}
        self.assertIn("total", shown)
        self.assertEqual(sum(shown.values()), 10)                               # the table has ten columns' room: the rest is cut

    def test_the_workflow_offers_the_apps_step_to_nobody_and_marks_the_end(self):
        self.assertEqual([(s["state"], s["allow_edit"], s.get("update_field"), s.get("update_value")) for s in self.flow["states"]],
                         [(tip.DRAFT, MANAGER, tip.MARK, None), (tip.WAITING, APPROVER, None, None), (tip.APPROVED, APPROVER, tip.MARK, "Approved")])
        steps = [(t["state"], t["next_state"], t["allowed"], t["allow_self_approval"]) for t in self.flow["transitions"]]
        self.assertEqual(steps, [(tip.DRAFT, tip.WAITING, APP, 1), (tip.WAITING, tip.APPROVED, APPROVER, 1), (tip.WAITING, tip.DRAFT, APPROVER, 1)])
        self.assertIn('doc.checked_move == "Send"', self.flow["transitions"][0]["condition"])
        self.assertTrue(self.flow["workflow_data"])
        self.assertFalse(self.flow["send_email_alert"])

    def test_the_button_shows_until_the_sheet_is_approved_and_the_report_goes_by_the_mark(self):
        (button,) = self.m["desk_actions"]
        self.assertEqual((button["roles"], button["conditions"]), ([MANAGER], [{"field": tip.MARK, "operator": "is not set"}]))
        (report,) = self.m["reports"]
        self.assertEqual(report["filters"], [[tip.MARK, "=", "Approved"], ["shares.person", "is", "set"]])      # every line has a person: no line is hidden, or the exported file has it in place of one on the screen
        self.assertIn("shares.total", report["columns"])
        self.assertEqual(set(report["roles"]), {MANAGER, APPROVER, PAYROLL, "System Manager"})

    def test_the_apps_user_reads_what_the_card_says_and_writes_its_own_records_only(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        self.assertEqual({d: r for (d, role), r in rights.items() if role == APP}, {**{d: ["read"] for d in (*KNOWN, "Retail Open Check", "System Settings")}, "Warehouse": ["select"], "User": ["select"]})
        self.assertEqual({d: r for (d, role), r in rights.items() if role != APP}, {"Warehouse": ["select"]})

    def test_who_may_do_what_on_the_sheet(self):
        may = {p["role"]: {k for k, v in p.items() if v and k != "role"} for d in self.m["doctypes"] if d["name"] == tip.SHEET for p in d["permissions"]}
        self.assertEqual((may[MANAGER], may[APPROVER], may[PAYROLL], may[APP]),
                         ({"read", "write", "report", "print"}, {"read", "write", "report", "print"}, {"read", "report", "export"}, {"read", "write", "create"}))

    def test_a_rule_duplicated_for_another_store_takes_neither_its_first_day_nor_its_people(self):
        """The first day copied, the new store's weeks before its rule, paid already, would each get a sheet and be paid again."""
        rule = self.f[tip.RULE]
        self.assertEqual({n for n, x in rule.items() if x.get("no_copy")}, {"first_sheet_from", "people"})

    def test_nobody_is_listed_twice_and_no_role_has_two_parts(self):
        self.assertEqual([(r["child_table"], r["field"]) for r in self.m["save_rules"][1:]], [("people", "person"), ("roles", "tip_role")])

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        names = [tip.PREFIX, APPROVER, APP, *self.f, *(s["state"] for s in self.flow["states"]), *(t["action"] for t in self.flow["transitions"]),
                 *(r["name"] for r in self.m["reports"] + self.m["registered_applications"])]
        self.assertEqual([n for n in names if n not in words or tip.PREFIX in words[n]], [])
        shown = [self.m["description"], *(x.get(k) or "" for d in self.f.values() for x in d.values() for k in ("label", "description")), *(r["message"] for r in self.m["save_rules"])]
        self.assertEqual([s for s in shown if tip.PREFIX in s], [])


if __name__ == "__main__":
    unittest.main()
