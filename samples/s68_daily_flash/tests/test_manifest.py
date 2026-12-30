"""S68's manifest: the flash and its four tables, written only by the service (read only in Desk); the targets named by
store and day; the workflow (Accounts Manager approves and reopens); the lock on an approved flash; the notification on
the workflow's state with the print attached, to the reader role; the button; the app's role's reads and its report.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
MANIFEST = os.path.join(SAMPLE, "manifest.json")
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service"), HERE]
import fls  # noqa: E402
import periods  # noqa: E402
import visits  # noqa: E402
from test_core import flash  # noqa: E402

sys.path.insert(0, os.path.join(SAMPLE, "..", "..", "tools", "manifest"))
from validate import validate  # noqa: E402

FEED = {"name": "PP FLS Daily flash feed",
        "description": "the daily flash service reads the day's sales, tills and targets and writes the flash as this user",
        "events": ["PP FLS Report"], "reads_events": False}
ROLE, READER, IMPORTER = "PP FLS Integration", "PP FLS Reader", "PP FLS Target Import"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(MANIFEST) as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.report = {f["fieldname"]: f for f in self.types[fls.REPORT]["fields"]}

    def test_the_kits_checker_passes_it(self):
        self.assertEqual(validate(self.m), [])

    def test_every_figure_the_service_writes_is_a_read_only_field_of_the_flash(self):
        f = flash()
        written = set(f) - {"flash_date", "company"} | {"worked_out_at", "flash_version", "reopened", fls.MARK}
        self.assertTrue(written <= set(self.report), written - set(self.report))
        self.assertTrue(all(self.report[k].get("read_only") for k in written))
        for table in fls.TABLES:
            child = {x["fieldname"]: x for x in self.types[self.report[table]["options"]]["fields"]}
            row = f[table][0]
            self.assertEqual(set(row), set(child), table)
            self.assertTrue(all(x.get("read_only") for x in child.values()))
            self.assertFalse(self.report[table].get("reqd"))       # a child table that may be empty is never reqd

    def test_one_flash_a_company_and_day_and_one_target_a_store_and_day(self):
        self.assertEqual(self.types[fls.REPORT]["autoname"], "format:FLS-{flash_date}-{company}")
        self.assertEqual(self.types[fls.TARGET]["autoname"], "format:{store}-{target_date}")
        self.assertTrue(self.types[fls.REPORT]["track_changes"])     # the earlier version stays in its history

    def test_0_4_what_the_pass_fills_is_read_only_and_only_the_hours_are_asked_for(self):
        for name, fills, table, columns in ((fls.VISITORS, {*visits.FILLED, "counted_at"}, "hours", set(visits.ROW_FILLED)),
                                            (fls.PERIOD, set(periods.HEADS), "lines", set(periods.COLUMNS))):
            head = {x["fieldname"]: x for x in self.types[name]["fields"] if x["fieldtype"] not in ("Section Break", "Column Break")}
            child = {x["fieldname"]: x for x in self.types[head[table]["options"]]["fields"]}
            self.assertEqual({k for k, x in head.items() if x.get("read_only") and k != table}, fills)
            self.assertEqual({k for k, x in child.items() if x.get("read_only")}, columns)
        hours = {x["fieldname"]: x for x in self.types["PP FLS Visitor Hour"]["fields"]}
        self.assertEqual(hours["hour"]["options"].split("\n"), [str(i) for i in range(24)])
        self.assertEqual(self.types[fls.VISITORS]["autoname"], "format:{store}-{day}")          # a second record of a day is refused

    def test_0_4_the_counters_role_and_the_readers_have_the_door_counts_alone(self):
        rights = {(d["name"], p["role"]): {k for k, v in p.items() if v == 1} for d in self.m["doctypes"] for p in d["permissions"]}
        counter, reader = "PP FLS Visitor Counter", "PP FLS Visitor Reader"
        self.assertEqual({k: v for k, v in rights.items() if k[1] in (counter, reader)},
                         {(fls.VISITORS, counter): {"read", "write", "create"}, (fls.VISITORS, reader): {"read", "report", "export", "print"}})
        self.assertNotIn((fls.VISITORS, READER), rights)                         # the flash's mailing list is another role
        self.assertFalse([r for r in self.m["role_rights"] if r["role"] in (counter, reader, READER)])      # no right on the retailer's own records

    def test_0_4_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        roles = {p["role"] for d in self.m["doctypes"] for p in d["permissions"] if p["role"].startswith("PP FLS")} - {ROLE}
        self.assertEqual({n for n in {d["name"] for d in self.m["doctypes"]} | roles if n not in words}, set())

    def test_the_workflow_accounts_manager_approves_and_reopens_and_both_mark_the_flash(self):
        (wf,) = self.m["workflows"]
        self.assertEqual([s["state"] for s in wf["states"]], [fls.DRAFT, fls.APPROVED, fls.REOPENED])
        self.assertEqual(sorted((t["state"], t["next_state"], t["allowed"]) for t in wf["transitions"]),
                         sorted([(fls.DRAFT, fls.APPROVED, "Accounts Manager"), (fls.APPROVED, fls.REOPENED, "Accounts Manager"),
                                 (fls.REOPENED, fls.APPROVED, "Accounts Manager")]))
        self.assertEqual({s["state"]: (s.get("update_field"), s.get("update_value")) for s in wf["states"]},
                         {fls.DRAFT: (None, None), fls.APPROVED: (fls.MARK, fls.WAS_APPROVED), fls.REOPENED: (fls.MARK, fls.WAS_REOPENED)})
        mark = self.report[fls.MARK]
        self.assertEqual((mark["read_only"], mark["hidden"], mark["no_copy"]), (1, 1, 1))     # a duplicate was never approved

    def test_0_1_2_the_flash_says_who_it_is_mailed_to_and_is_found_by_sales_mail(self):
        self.assertEqual(self.report["mailed_to"]["default"], "Everyone with the role Daily flash reader, once approved")
        (n,) = self.m["notifications"]
        self.assertEqual(n["recipients"], [{"receiver_by_role": f"{n['document_type'].rsplit(' ', 1)[0]} Reader"}])
        words = self.m["translations"][0]["words"]
        self.assertIn("sales mail", words[n["document_type"]])
        self.assertIn("Daily flash reader", self.report["section_day"]["description"])   # shown on every flash

    def test_an_approved_flash_is_locked_whole(self):
        rule = self.m["save_rules"][0]
        self.assertEqual((rule["kind"], rule["states"], rule["mode"]), ("locked_in_state", [fls.APPROVED], "refuse"))
        figures = {k for k, x in self.report.items() if x["fieldtype"] not in ("Section Break", "Column Break")} - {"reopened", fls.MARK, "mailed_to"}   # mailed_to: fixed words, not a figure
        self.assertEqual(set(rule["locked_fields"]), figures)

    def test_the_approved_flash_is_mailed_with_its_print_to_the_reader_role(self):
        (n,) = self.m["notifications"]
        self.assertEqual((n["event"], n["value_changed"], n["condition"]),
                         ("Value Change", "workflow_state", f'doc.workflow_state == "{fls.APPROVED}"'))
        self.assertEqual(n["recipients"], [{"receiver_by_role": READER}])
        self.assertEqual((n["attach_print"], n["print_format"]), (1, "PP FLS Daily flash"))
        self.assertIn("{{ doc.flash_version }}", n["subject"])

    def test_the_print_says_a_draft_is_not_approved(self):
        html = self.m["print_formats"][0]["html"]
        # approved stays approved in a state the retailer added after it; sent back to Draft, it may change again
        self.assertIn('{% if not state.endswith(" Approved") and (doc.finished_as != "Approved" or state.endswith(" Draft")) %}', html)
        self.assertIn("letter_head and not no_letterhead", html)

    def test_one_button_for_finance_on_a_flash_not_approved_sending_its_name(self):
        (b,) = self.m["desk_actions"]
        self.assertEqual((b["record_type"], b["label"], b["service"], b["send_fields"]),
                         (fls.REPORT, "Work out again", "work", "name"))
        self.assertEqual(sorted(b["roles"]), ["Accounts Manager", "Accounts User"])
        self.assertEqual(b["conditions"], [{"field": "workflow_state", "operator": "!=", "value": fls.APPROVED}])
        (s,) = self.m["extension_subscriptions"]
        self.assertEqual(self.m["allowed_urls"], [s["endpoint_url"]])

    def test_the_install_gives_the_role_its_reads_and_the_tender_report(self):
        rights = {r.get("doctype") or r.get("report"): r.get("rights") for r in self.m["role_rights"] if r["role"] == ROLE}
        self.assertEqual(rights["Tender Collection Report"], None)
        self.assertEqual(rights["POS Invoice"], ["read", "report"])
        for dt in ("Sales Invoice", "POS Opening Entry", "POS Closing Entry", "POS Profile", "Warehouse", "Company",
                   "System Settings"):
            self.assertEqual(rights[dt], ["read"], dt)
        self.assertEqual((rights["Mode of Payment"], rights["User"]), (["select"], ["select"]))   # the report's filters

    def test_only_finance_and_the_app_write_and_the_reader_reads(self):
        perms = {p["role"]: p for p in self.types[fls.REPORT]["permissions"]}
        self.assertEqual(sorted(k for k, v in perms[ROLE].items() if v == 1), ["create", "read", "write"])
        self.assertEqual(sorted(k for k, v in perms[READER].items() if v == 1), ["export", "print", "read", "report"])
        target = {p["role"]: p for p in self.types[fls.TARGET]["permissions"]}
        self.assertEqual(target["Accounts Manager"].get("import"), 1)
        self.assertEqual(self.types[fls.TARGET].get("allow_import"), 1)
        fields = {f["fieldname"] for f in self.types[fls.TARGET]["fields"]}
        self.assertEqual(fields, {"store", "target_date", "amount", "last_year"})       # what the service reads    # else the site refuses the import right

    def test_0_5_finance_imports_the_targets_with_a_role_of_its_own(self):
        """Desk's Data Import opens for a System Manager alone, and an update cannot put a right on a role that holds a copied row: a new role."""
        rows = {p["role"]: p for p in self.types[fls.TARGET]["permissions"]}
        self.assertEqual(sorted(k for k, v in rows[IMPORTER].items() if v == 1), ["create", "export", "import", "read", "report", "write"])
        self.assertEqual([r for r in self.m["role_rights"] if r["role"] == IMPORTER], [{"doctype": "Data Import", "role": IMPORTER, "rights": ["read", "write", "create"]}])
        self.assertFalse([d["name"] for d in self.m["doctypes"] for p in d["permissions"] if p["role"] == IMPORTER and d["name"] != fls.TARGET])

    def test_0_5_the_planner_takes_the_period_away_and_changes_nothing(self):
        perms = {p["role"]: p for p in self.types[fls.PERIOD]["permissions"]}
        self.assertEqual(sorted(k for k, v in perms[READER].items() if v == 1), ["export", "print", "read", "report"])

    def test_0_5_a_form_reads_the_same_on_a_new_site_and_on_an_updated_one(self):
        # an update puts a new field at the end of the form, the end of its last table included: the setter holds the order
        order = {p["doc_type"]: p["value"] for p in self.m["property_setters"] if p["property"] == "field_order"}
        self.assertEqual(set(order), {fls.PERIOD, "PP FLS Period Store", fls.STORE_LINE, fls.NOTE})
        for dt, value in order.items():
            self.assertEqual(json.loads(value), [f["fieldname"] for f in self.types[dt]["fields"]], dt)
        # Desk gives a column 60 pixels for 1, 100 for 2, 140 for 3, and a form's table about 690 before it scrolls
        for dt in (fls.STORE_LINE, "PP FLS Period Store"):
            self.assertLessEqual(sum({1: 60, 2: 100, 3: 140}[f["columns"]] for f in self.types[dt]["fields"] if f.get("in_list_view")), 690, dt)
            self.assertFalse([f["fieldname"] for f in self.types[dt]["fields"] if f.get("in_list_view") and f["fieldtype"] == "Currency" and f["columns"] < 2], dt)      # a chain's day is cut at 1
        names = json.loads(order[fls.PERIOD])
        self.assertLess(names.index("lines"), names.index("sales"))                      # the stores before the totals

    def test_0_5_every_report_with_money_says_its_currency(self):
        self.assertEqual({r["name"]: r["columns"][-1] for r in self.m["reports"]}, {n: "currency" for n in ("PP FLS Daily flashes", "PP FLS Stores against target", "PP FLS Stores week by week")})
        for dt in (fls.REPORT, fls.PERIOD):      # a hidden field is no column
            self.assertFalse(next(f for f in self.types[dt]["fields"] if f["fieldname"] == "currency").get("hidden"))
        line = {f["fieldname"] for f in self.types["PP FLS Period Store"]["fields"]}
        r, week = [r for r in self.m["reports"] if r["ref_doctype"] == fls.PERIOD]
        self.assertTrue({c.split(".")[1] for c in r["columns"] if "." in c} == line - {"to_sell"})
        self.assertTrue({c.split(".")[1] for c in week["columns"] if "." in c} == line - {"to_sell", "at_rate", "target_whole", "two_weeks"})      # a finished week ends at what it sold; the report is its weeks

    def test_0_6_the_weeks_have_a_report_of_their_own_and_leave_the_months_as_they_were(self):
        against, week = [r for r in self.m["reports"] if r["ref_doctype"] == fls.PERIOD]
        self.assertEqual((against["filters"], week["filters"], week["order_by"]), ([["kind", "!=", periods.WEEK]], [["kind", "=", periods.WEEK]], "from_date desc"))
        self.assertEqual(week["columns"][:3], ["from_date", "days_held", "lines.store"])      # a week still running says how many days it has. Desk cuts a period's name at some 13 letters: the day tells the weeks apart
        kind = next(f for f in self.types[fls.PERIOD]["fields"] if f["fieldname"] == "kind")
        self.assertEqual((kind["options"].split("\n"), kind["in_standard_filter"]), (["", periods.WEEK, periods.MONTH, periods.SEASON], 1))

    def test_0_7_a_reader_writes_a_note_and_only_its_writer_changes_it(self):
        rows = {(p["role"], p.get("if_owner", 0)): {k for k, v in p.items() if v == 1} - {"if_owner"} for p in self.types[fls.NOTE]["permissions"]}
        people = ("System Manager", "Accounts Manager", "Accounts User", READER)
        see = {"read", "report", "export", "print"}
        self.assertEqual(rows, {**{(r, 0): see | {"create"} for r in people}, **{(r, 1): {"read", "write", "delete", "share"} for r in people},
                                ("System Manager", 0): see | {"create", "delete"}, (ROLE, 0): {"read", "write"}})      # the administrator clears up after a leaver; Desk shares a note with whoever its writer assigns it to
        self.assertEqual({p["role"]: {k for k, v in p.items() if v == 1} for p in self.types[fls.STORE]["permissions"]}, {**{r: see for r in people}, ROLE: {"read", "create"}})
        self.assertFalse([p for p in self.types[fls.PERIOD]["permissions"] if p["role"] == READER and p["write"]])      # her note gives her no right to open its dates

    def test_0_7_a_note_asks_for_three_things_and_what_the_app_fills_is_read_only(self):
        f = {x["fieldname"]: x for x in self.types[fls.NOTE]["fields"] if x["fieldtype"] not in ("Section Break", "Column Break")}
        self.assertEqual({k for k, x in f.items() if not x.get("read_only")}, {"period", "store", "note", "done"})
        filled = set(periods.then_of({}, ""))
        self.assertTrue(filled < {k for k, x in f.items() if x.get("read_only")})
        self.assertEqual({k: x["fetch_from"] for k, x in f.items() if x.get("fetch_from")}, {"period_name": "period.period_name", "company": "period.company", "currency": "period.currency", "warehouse": "store.warehouse", "writer_name": "writer.full_name"})
        self.assertEqual({k for k, x in f.items() if x.get("no_copy")}, filled | {"writer", "writer_name", "written_on", "done"})      # Desk's Duplicate starts a new note
        self.assertEqual((f["warehouse"]["options"], f["company"]["options"]), ("Warehouse", "Company"))      # what a User Permission for one store, or one company, is read from
        self.assertEqual((f["period"].get("reqd"), f["period"]["mandatory_depends_on"], f["period"]["read_only_depends_on"], f["store"]["set_only_once"]), (None, "eval:doc.filed==0", "eval:doc.filed==1", 1))      # the app empties it when a week is let go of
        self.assertEqual([(x["doctype"], x["link_doctype"], x["link_fieldname"]) for x in self.m["links"]], [(fls.PERIOD, fls.NOTE, "period"), (fls.STORE, fls.NOTE, "store")])

    def test_0_9_the_planning_page_lists_the_periods_with_their_stores_behind_and_the_targets_as_set_up(self):
        self.assertEqual(self.m["planning_screens"], [
            {"kind": "doctype", "name": fls.PERIOD, "line": {"number_card": "PP FLS Stores behind", "text": "Stores behind this month: {0}"}},
            {"kind": "doctype", "name": fls.TARGET, "set_up": True}])
        self.assertTrue(all(self.types[s["name"]].get("description") for s in self.m["planning_screens"]))          # what its box says while no store is behind
        (c,) = self.m["number_cards"]
        self.assertEqual((c["document_type"], c["function"], c["aggregate_function_based_on"]), (fls.PERIOD, "Sum", "stores_behind"))
        self.assertEqual(c["filters"], [["kind", "=", periods.MONTH], ["to_sell", ">", 0]])         # a month that is over has nothing left to sell

    def test_0_8_a_note_not_filled_in_shows_no_figure_on_the_form_nor_in_the_list(self):
        f = {x["fieldname"]: x for x in self.types[fls.NOTE]["fields"]}
        money = [k for k, x in f.items() if x["fieldtype"] == "Currency"]
        order = list(f)
        self.assertEqual((f["sb_then"]["depends_on"], [k for k in money if f[k].get("in_list_view")]), ("eval:doc.filed==1", []))
        self.assertEqual(set(order[order.index("sb_then") + 1:order.index("sb_about")]) - {"cb_now", "filed"}, set(periods.then_of({}, "")) - {"filed"})      # every figure stands in that section
        self.assertEqual([(f[k]["label"], f[k]["in_list_view"], f[k]["fieldtype"]) for k in ("then_words", "now_words", "done")], [("Then", 1, "Data"), ("Now", 1, "Data"), ("Done", 1, "Check")])

    def test_0_5_the_period_opens_its_own_print(self):
        (p,) = [p for p in self.m["print_formats"] if p["doc_type"] == fls.PERIOD]
        self.assertIn({"doc_type": fls.PERIOD, "property": "default_print_format", "property_type": "Data", "value": p["name"]}, self.m["property_setters"])
        self.assertIn("letter_head and not no_letterhead", p["html"])
        self.assertIn("a day it was shut counts on neither side", p["html"])
        same = next(f for f in self.types[fls.PERIOD]["fields"] if f["fieldname"] == "vs_same")
        self.assertIn("A day it was shut, this year or last, counts on neither side.", same["description"])       # the words under the figure

    def test_the_service_entry_is_the_listed_ones(self):
        # an update compares the whole entry: a changed one is switched off and its consent cleared for every retailer
        self.assertEqual(self.m["extension_subscriptions"],
                         [{"key": "work", "point": "desk_action", "label": "Daily flash",
                           "endpoint_url": "https://host.docker.internal:8125/fls/work", "timeout_seconds": 10}])

    def test_0_2_customers_named_and_till_use_on_the_form_and_the_named_share_in_the_print(self):
        for f in ("capture", "cashier_lines", "hour_lines"):
            self.assertTrue(self.report[f].get("read_only"))
        self.assertEqual(self.report["hour_lines"]["options"], "PP FLS Hour Line")
        html = self.m["print_formats"][0]["html"]
        self.assertIn('{% if r.till_sales > 0 %}{{ r.capture }}%{% endif %}', html)    # a stored blank share is 0
        self.assertIn("capture", self.m["reports"][0]["columns"])     # a week's share, flash by flash

    def test_0_3_no_code_name_where_a_person_reads_and_orders_are_said(self):
        self.assertNotIn(self.m["prefix"], self.m["description"])
        self.assertEqual(self.m["translations"][0]["words"][self.m["prefix"]], self.m["title"])     # the left menu's heading
        for d in self.m["doctypes"]:
            for f in d["fields"]:
                self.assertNotIn(self.m["prefix"], f.get("description") or "", f.get("fieldname"))
        self.assertIn("Till orders", self.report["invoice_sales"]["description"])
        self.assertIn("An order is not here", self.report["till_sales"]["description"])

    def test_the_feed_registration_is_frozen(self):
        self.assertEqual(self.m["registered_applications"], [FEED])

    def test_the_last_year_is_the_same_weekday(self):
        d = datetime.date(2026, 12, 9)
        self.assertEqual(fls.last_year(d).weekday(), d.weekday())


if __name__ == "__main__":
    unittest.main()
