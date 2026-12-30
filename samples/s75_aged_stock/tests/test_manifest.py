"""S75's manifest: the kit's copy of the site's checker takes it whole; the records hold what the service writes; the
review's workflow is the store's and head office's, never the service's; the action's Done is the owner's and the
service's; the overdue notice goes to the action's owner; the app's user drafts and never submits.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import json
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import ags  # noqa: E402
from site_rules import refusals  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        ags.use_prefix("PP AGS")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.dt = {d["name"]: d for d in self.m["doctypes"]}
        self.f = {n: {x["fieldname"]: x for x in d["fields"]} for n, d in self.dt.items()}
        self.wf = {w["document_type"]: w for w in self.m["workflows"]}

    def test_the_kits_copy_of_the_sites_checker_and_the_install_rules_take_it(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual(refusals(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_ags", ags.PREFIX))

    def test_the_records_hold_what_the_service_writes(self):
        self.assertTrue(set(ags.LINE_FIELDS + ags.DECIDED) <= set(self.f[ags.LINE]))
        self.assertTrue({"quantity_rule", "finished_as", "actions_made", "company", "currency", "value", "open_actions"} <= set(self.f[ags.REVIEW]))
        self.assertTrue({"company", "currency", "total", *ags.WORTH.values()} <= set(self.f[ags.VALUE]))
        a = {"store", "review", "line", "item", "treatment", "qty", "to_store", "action_owner", "act_by", "draft", "note",
             "done_note", "finished_as", "checked_move", "late", "approved_by"}
        self.assertTrue(a <= set(self.f[ags.ACTION]), a - set(self.f[ags.ACTION]))
        self.assertEqual(self.f[ags.LINE]["treatment"]["options"].split("\n")[1:], list(ags.TREATMENTS))

    def test_a_transfer_to_another_store_opens_for_a_store_fenced_user(self):
        self.assertEqual([self.f[d]["to_store"].get("ignore_user_permissions") for d in (ags.LINE, ags.ACTION)], [1, 1])

    def test_the_review_is_the_store_and_head_office_not_the_service(self):
        steps = {(t["state"], t["action"]): t for t in self.wf[ags.REVIEW]["transitions"]}
        self.assertEqual({k: t["allowed"] for k, t in steps.items()},
                         {(ags.R_DRAFT, "PP AGS Propose"): ags.REVIEWER, (ags.R_PROPOSED, "PP AGS Approve"): ags.APPROVER,
                          (ags.R_PROPOSED, "PP AGS Send back"): ags.APPROVER, (ags.R_SENT_BACK, "PP AGS Propose"): ags.REVIEWER})
        self.assertEqual(steps[(ags.R_PROPOSED, "PP AGS Approve")]["allow_self_approval"], 0)
        cond = steps[(ags.R_DRAFT, "PP AGS Propose")]["condition"]
        self.assertIn("doc.lines", cond)
        self.assertNotIn(".db.", cond)                      # a condition reads the record's own fields and rows only

    def test_an_action_is_done_by_its_owner_or_the_service(self):
        done = [t["allowed"] for t in self.wf[ags.ACTION]["transitions"] if t["next_state"] == ags.A_DONE]
        self.assertEqual(sorted(done), sorted([ags.REVIEWER, ags.INTEGRATION]))

    def test_the_overdue_notice_goes_to_the_actions_owner_the_day_after(self):
        n = self.m["notifications"][0]
        self.assertEqual((n["document_type"], n["event"], n["date_changed"], n["days_in_advance"], n["recipients"]),
                         (ags.ACTION, "Days After", "act_by", 1, [{"receiver_by_document_field": "action_owner"}]))

    def test_the_apps_user_drafts_and_never_submits(self):
        rights = {(r.get("doctype") or r.get("report"), r["role"]): r.get("rights") for r in self.m["role_rights"]}
        self.assertEqual(rights[("Stock Entry", ags.INTEGRATION)], ["read", "create", "write"])     # no submit
        self.assertIn(("Stock Ageing", ags.INTEGRATION), rights)
        for dt in ("POS Profile", "Bin", "Stock Ledger Entry", "Item Price"):
            self.assertEqual(rights[(dt, ags.INTEGRATION)], ["read"])

    def test_the_suggestion_stands_after_the_age_and_opens_for_a_store_fenced_user(self):
        got = [c for c in self.m["custom_fields"] if c["dt"] == ags.LINE]          # a field added to a listed table goes where it is told
        self.assertEqual([(c["fieldname"], c["insert_after"]) for c in got],
                         [("sold_here", "oldest_days"), ("weeks_left", "sold_here"), ("suggested_store", "weeks_left"), ("sold_there", "suggested_store"),
                          ("last_sold_there", "sold_there"), ("could_send", "last_sold_there"), ("price", "to_store"), ("value", "price"), ("no_value", "value")])
        self.assertTrue(all(c["read_only"] for c in got))
        self.assertEqual({c["fieldname"] for c in got}, set(ags.SUGGESTED + ags.FIGURES))
        self.assertEqual(next(c for c in got if c["fieldname"] == "suggested_store")["ignore_user_permissions"], 1)
        self.assertEqual([c["fieldname"] for c in self.m["custom_fields"] if c not in got], [ags.field("reviewer"), ags.field("days"), ags.field("note")])

    def test_an_updated_site_shows_the_form_a_new_one_does(self):
        """Release 26.12.0 keeps a property an update leaves out, and puts an update's new fields after the old ones."""
        fields = self.dt[ags.LINE]["fields"] + [c for c in self.m["custom_fields"] if c["dt"] == ags.LINE]
        self.assertEqual({f["fieldname"]: f.get("in_list_view") for f in fields if f["fieldname"] in ("stock", "oldest_days", "sold_there")}, {"stock": 0, "oldest_days": 0, "sold_there": 0})
        self.assertEqual([f["fieldname"] for f in self.dt[ags.REVIEW]["fields"]], ["store", "review_date", "actions_made", "finished_as", "quantity_rule", "head_office_note", "lines", "value", "company", "currency", "open_actions"])
        order = json.loads(next(p["value"] for p in self.m["property_setters"] if p["property"] == "field_order"))      # and the count stands by *Actions made* on both
        self.assertEqual((set(order), order.index("open_actions") - order.index("actions_made")), (set(self.f[ags.REVIEW]), 1))
        self.assertEqual([f["fieldname"] for f in self.dt[ags.ACTION]["fields"]][-6:], ["late", "approved_by", "company", *ags.SINCE])
        acts = json.loads(next(p["value"] for p in self.m["property_setters"] if p["property"] == "field_order" and p["doc_type"] == ags.ACTION))
        i = acts.index("done_note")
        self.assertEqual((set(acts), acts[i:i + 4]), (set(self.f[ags.ACTION]), ["done_note", "since_then", "sold_since", "counted_from"]))
        self.assertEqual(self.f[ags.ACTION]["item"]["in_list_view"], 0)
        self.assertNotIn("in_list_view", self.f[ags.REVIEW]["open_actions"])              # 0 on a review not approved yet would read as nothing left to do

    def test_the_table_fits_a_normal_window_with_whole_heads(self):
        """Pixels as the site gives them for one, two and three columns; about 720 are there at 1440 wide, and a head of six letters fits 60."""
        px = {1: 60, 2: 100, 3: 140}
        shown = [f for f in [*self.dt[ags.LINE]["fields"], *(c for c in self.m["custom_fields"] if c["dt"] == ags.LINE)] if f.get("in_list_view")]
        self.assertLessEqual(sum(px[f["columns"]] for f in shown), 720)
        self.assertEqual([f["label"] for f in shown if len(f["label"]) * 8 + 16 > px[f["columns"]]], [])

    def test_the_report_lists_every_stores_lines_in_each_stores_money(self):
        r = self.m["reports"][0]
        self.assertEqual((r["ref_doctype"], r["filters"]), (ags.REVIEW, [["actions_made", "=", 0], ["lines.item", "is", "set"]]))
        have = set(self.f[ags.LINE]) | {c["fieldname"] for c in self.m["custom_fields"] if c["dt"] == ags.LINE}
        self.assertTrue({c.split(".")[1] for c in r["columns"] if "." in c} <= have)
        self.assertLessEqual({"store", *(f"lines.{f}" for f in ["item_name", "item_group", "oldest_days", "stock", "aged_qty", "treatment", "qty", "value", "to_store", "sold_there", "sold_here", "weeks_left",
                                                               "last_sold_there", "suggested_store", "could_send", "no_value"])}, set(r["columns"]))
        self.assertIn("currency", r["columns"])                                         # the money of each line's own store
        self.assertNotIn("add_total_row", r)                                            # two companies' money is never added up: ags.VALUE does it
        self.assertFalse([p for p in self.dt[ags.VALUE]["permissions"] if p["role"] == ags.REVIEWER])

    def test_the_second_report_lists_what_sold_since_in_words_beside_the_figure(self):
        r = self.m["reports"][1]
        self.assertEqual((r["ref_doctype"], r["filters"], r["order_by"]), (ags.ACTION, [["since_then", "is", "set"]], "counted_from desc"))
        self.assertLessEqual({"store", "item_name", "treatment", "qty", "to_store", "company", *ags.SINCE}, set(r["columns"]))
        self.assertEqual(r["columns"][:5], ["store", "item_name", "treatment", "since_then", "sold_since"])        # Desk puts three of its own first: the answer is in sight at 1440 wide; and a 0 stands beside *Too early to say*
        self.assertLessEqual(len(self.m["translations"][0]["words"][r["name"]]), 24)                 # the left menu cuts a longer name
        self.assertTrue(all(self.f[ags.ACTION][k]["read_only"] and self.f[ags.ACTION][k]["no_copy"] and self.f[ags.ACTION][k]["depends_on"] for k in ags.SINCE))

    def ask(self, doctype, state, action, allowed, **doc):
        t = next(t for t in self.wf[doctype]["transitions"] if (t["state"], t["action"], t["allowed"]) == (state, f"PP AGS {action}", allowed))
        return bool(eval(t["condition"], {}, {"doc": types.SimpleNamespace(**doc)}))

    def test_a_review_with_nothing_decided_is_not_proposed_and_the_form_says_what_to_do(self):
        line = lambda t: types.SimpleNamespace(treatment=t)     # noqa: E731
        for state in (ags.R_DRAFT, ags.R_SENT_BACK):
            self.assertEqual([self.ask(ags.REVIEW, state, "Propose", ags.REVIEWER, lines=x) for x in (
                [], [line(None), line("")], [line(None), line("Keep")], [line("Transfer")])], [False, False, True, True])
        said = self.f[ags.REVIEW]["lines"]["description"]                       # over the table, before and after the step
        for words in ("Pick a treatment", "take Propose under Actions", "waits for head office", "Qty left at 0 means all of the aged units"):
            self.assertIn(words, said)

    def test_a_transfer_without_a_store_is_refused_in_words_at_propose_and_at_no_save_before(self):
        r = self.m["save_rules"][1]
        self.assertEqual((r["record_type"], r["child_table"], r["kind"], r["field"], r["mode"]), (ags.REVIEW, "lines", "required_when", "to_store", "refuse"))
        self.assertEqual(r["conditions"], [{"field": "treatment", "operator": "=", "value": ags.TRANSFER}, {"field": "suggested_store", "operator": "is not set"},
                                           {"field": "parent.workflow_state", "operator": "=", "value": ags.R_PROPOSED}])
        self.assertIn("To store", r["message"])
        self.assertLessEqual(len(r["message"]), 140)

    def test_the_planning_page_lists_every_stores_aged_stock_with_the_reviews_that_wait(self):
        says = {s["name"]: s.pop("says", "") for s in self.m["planning_screens"]}
        self.assertTrue(all(0 < len(says[s["name"]]) <= 75 for s in self.m["planning_screens"] if not s.get("set_up")))      # what its box says it is for
        for t in self.m["translations"][1:]:                 # and in the languages the till speaks
            self.assertEqual(set(t["words"]), {v for v in says.values() if v} | {s["line"]["text"] for s in self.m["planning_screens"] if s.get("line")}, t["language"])
        self.assertEqual([t["language"] for t in self.m["translations"]], ["en", "es", "fr", "ar"])
        self.assertEqual(self.m["planning_screens"], [{"kind": "report", "name": "PP AGS All stores", "line": {
            "number_card": "PP AGS Reviews to approve", "text": "Reviews waiting for approval: {0}"}}])
        self.assertEqual([(c["name"], c["document_type"], c["function"], c["filters"]) for c in self.m["number_cards"]],
                         [("PP AGS Reviews to approve", ags.REVIEW, "Count", [["finished_as", "is", "not set"], ["workflow_state", "not in", [ags.R_DRAFT, ags.R_SENT_BACK]]])])            # one at a check the retailer added waits too

    def test_a_transfer_goes_to_a_place_that_keeps_stock(self):
        self.assertEqual(json.loads(self.f[ags.LINE]["to_store"]["link_filters"]), [["Warehouse", "is_group", "=", 0], ["Warehouse", "disabled", "=", 0], ["Warehouse", "warehouse_type", "!=", "Transit"]])

    def test_a_step_with_a_draft_is_done_by_submitting_it_and_the_apps_own_done_is_offered_to_no_one(self):
        self.assertFalse(self.ask(ags.ACTION, ags.A_OPEN, "Done", ags.REVIEWER, draft="MAT-STE-1"))
        self.assertTrue(self.ask(ags.ACTION, ags.A_OPEN, "Done", ags.REVIEWER, draft=None))
        self.assertFalse(self.ask(ags.ACTION, ags.A_OPEN, "Done", ags.INTEGRATION, checked_move=None))
        self.assertTrue(self.ask(ags.ACTION, ags.A_OPEN, "Done", ags.INTEGRATION, checked_move=ags.DONE))

    def test_each_ending_writes_its_mark_and_every_step_before_it_clears_it(self):
        self.assertEqual({s["state"]: (s["update_field"], s.get("update_value")) for w in self.m["workflows"] for s in w["states"]},
                         {ags.R_DRAFT: ("finished_as", None), ags.R_PROPOSED: ("finished_as", None), ags.R_SENT_BACK: ("finished_as", None),
                          ags.R_APPROVED: ("finished_as", ags.APPROVED), ags.A_OPEN: ("finished_as", None),
                          ags.A_DONE: ("finished_as", ags.DONE), ags.A_CANCELLED: ("finished_as", ags.CANCELLED)})
        self.assertTrue(all(self.f[d]["finished_as"]["hidden"] and self.f[d]["finished_as"]["no_copy"] for d in (ags.REVIEW, ags.ACTION)))

    def test_the_planner_reads_where_a_line_goes_and_what_sold_there_beside_its_quantity(self):
        c = self.m["reports"][0]["columns"]
        self.assertEqual(c[:8], ["store", *(f"lines.{f}" for f in ["item_name", "treatment", "aged_qty", "qty", "to_store", "sold_there", "value"])])     # eight fit at 1440 wide once Desk's own three are scrolled off

    def test_the_third_report_lists_what_was_decided_with_its_worth(self):
        r = self.m["reports"][2]
        self.assertEqual((r["ref_doctype"], r["filters"], r["order_by"]), (ags.REVIEW, [["actions_made", "=", 1], ["lines.item", "is", "set"]], "review_date desc"))
        self.assertEqual(r["columns"][:5], ["store", "lines.item_name", "lines.treatment", "lines.qty", "lines.value"])
        self.assertLessEqual({"lines.to_store", "lines.note", "review_date", "company", "currency"}, set(r["columns"]))
        self.assertLessEqual(len(self.m["translations"][0]["words"][r["name"]]), 24)

    def test_no_report_hides_a_line_by_a_filter_on_it_or_the_exported_file_has_the_wrong_one(self):
        for r in self.m["reports"]:
            self.assertEqual([f for f in r["filters"] if "." in f[0] and f != ["lines.item", "is", "set"]], [], r["name"])      # every line has an item

    def test_a_transfers_draft_that_waits_rings_its_owners_bell_the_day_after_it_was_made(self):
        n = self.m["notifications"][2]
        self.assertEqual((n["document_type"], n["event"], n["date_changed"], n["days_in_advance"], n["channel"], n["recipients"]),
                         (ags.ACTION, "Days After", "creation", 1, "System Notification", [{"receiver_by_document_field": "action_owner"}]))
        rings = lambda **k: bool(eval(n["condition"], {}, {"doc": types.SimpleNamespace(**dict({"treatment": ags.TRANSFER, "draft": "STE-1", "workflow_state": ags.A_OPEN, "finished_as": "", "checked_move": ""}, **k))}))      # noqa: E731
        self.assertEqual([rings(), rings(workflow_state="Checked at the door"), rings(treatment=ags.MARK_DOWN), rings(draft=None), rings(workflow_state=ags.A_DONE), rings(workflow_state=ags.A_CANCELLED),
                          rings(workflow_state="Filed", finished_as=ags.DONE), rings(workflow_state="Checked at the door", checked_move=ags.DONE)], [True, True, False, False, False, False, False, False])

    def test_the_overdue_notice_rings_for_a_step_waiting_at_a_state_of_the_retailers_own_and_never_for_a_finished_one(self):
        cond = self.m["notifications"][0]["condition"]

        def rings(state, mark=""):
            return bool(eval(cond, {}, {"doc": types.SimpleNamespace(workflow_state=state, finished_as=mark)}))
        self.assertEqual([rings(ags.A_OPEN), rings("Area manager checked"), rings(ags.A_DONE), rings(ags.A_CANCELLED), rings("Filed", ags.DONE)],
                         [True, True, False, False, False])

    def test_the_list_of_actions_names_where_a_transfer_goes(self):
        self.assertEqual([k for k, f in self.f[ags.ACTION].items() if f.get("in_list_view")], ["store", "treatment", "qty", "to_store", "act_by"])           # one more squeezes the item's name
        self.assertNotIn("in_standard_filter", self.f[ags.ACTION]["late"])                # Desk would turn a filter on a tick into *not ticked*

    def test_a_review_shows_its_steps(self):
        self.assertEqual([(x["doctype"], x["link_doctype"], x["link_fieldname"]) for x in self.m["links"]], [(ags.REVIEW, ags.ACTION, "review")])

    def test_a_reason_is_asked_to_send_back_and_never_at_another_step(self):
        r = self.m["save_rules"][0]
        self.assertEqual(len(self.m["save_rules"]), 2)
        self.assertEqual((r["record_type"], r["kind"], r["field"], r["conditions"]),
                         (ags.REVIEW, "required_when", "head_office_note", [{"field": "workflow_state", "operator": "=", "value": ags.R_SENT_BACK}]))
        self.assertLessEqual(len(r["message"]), 140)

    def test_an_approved_reviews_lines_are_read_only_at_a_state_after_it_too(self):
        cond = self.f[ags.REVIEW]["lines"]["read_only_depends_on"]
        self.assertEqual(cond, "eval:doc.finished_as")                                   # the mark: no lock on the site, or the service could not write its figures there
        self.assertFalse([r for r in self.m["save_rules"] if r["kind"] == "locked_in_state"])

    def test_a_review_left_proposed_rings_the_approvers_bell_the_day_after(self):
        n = self.m["notifications"][1]
        self.assertEqual((n["document_type"], n["event"], n["date_changed"], n["days_in_advance"], n["channel"], n["recipients"]),
                         (ags.REVIEW, "Days After", "modified", 1, "System Notification", [{"receiver_by_role": ags.APPROVER}]))
        self.assertEqual([bool(eval(n["condition"], {}, {"doc": types.SimpleNamespace(workflow_state=s, finished_as=f)})) for s, f in (
            (ags.R_DRAFT, ""), (ags.R_PROPOSED, ""), (ags.R_SENT_BACK, ""), (ags.R_APPROVED, ags.APPROVED), ("Area manager checked", ""))], [False, True, False, False, False])

    def test_no_person_reads_a_code_name(self):
        words = self.m["translations"][0]["words"]
        self.assertTrue({ags.PREFIX, ags.REVIEWER, ags.APPROVER, ags.REVIEW, ags.ACTION, ags.LINE, ags.VALUE, "PP AGS All stores", "PP AGS What sold since", "PP AGS What was decided", "PP AGS Transfer waiting"} <= set(words))
        self.assertNotIn(ags.PREFIX, self.m["description"])


if __name__ == "__main__":
    unittest.main()
