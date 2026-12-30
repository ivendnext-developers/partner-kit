"""S94's manifest: the kit's copy of the site's checker takes it whole; the records hold what the service writes and nobody types there; who may do
what; the app's user reads what the card says and submits nothing; no code name is read by a person; its planning screens are its own."""

import datetime
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service"), os.path.join(SAMPLE, "..", "..", "tools", "manifest"), os.path.join(SAMPLE, "..", "..", "tools", "app_template", "service")]
import buy  # noqa: E402
import otb  # noqa: E402
import rng  # noqa: E402
import send  # noqa: E402
import week  # noqa: E402
from site_rules import refusals  # noqa: E402
from trading import TradingWeeks  # noqa: E402
from validate import validate  # noqa: E402

APP, PLANNER, APPROVER, READER, ADMIN = "PP RNG Integration", "PP RNG Range Planner", "PP RNG Range Approver", "PP RNG Range Reader", "System Manager"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        rng.use_prefix("PP RNG")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        with open(os.path.join(SAMPLE, "service", "app.py"), encoding="utf-8") as f:
            self.service = f.read()
        self.d = {d["name"]: d for d in self.m["doctypes"]}
        self.f = {n: {x["fieldname"]: x for x in d["fields"]} for n, d in self.d.items()}

    def may(self, name):
        return {p["role"]: {k for k, v in p.items() if v == 1} for p in self.d[name]["permissions"]}

    def test_the_pages_send_nobody_to_the_menu_for_a_planning_screen(self):
        # a screen marked as a planning tool is on the Planning page and leaves the app's group in the menu
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for folder in (root, os.path.join(root, "service")):
            for f in sorted(os.listdir(folder)):
                if f.endswith((".py", ".js", ".html")):
                    with open(os.path.join(folder, f), encoding="utf-8") as h:
                        text = h.read()
                    self.assertNotIn("from the menu", text, f)
                    for name in ("Range change", "Store cluster", "Share rule", "Open to buy", "Send to stores", "Range plan"):
                        self.assertNotIn(f"{name}, in the menu", text, f)

    def test_the_kits_copy_of_the_sites_checker_and_the_install_rules_take_it(self):
        self.assertEqual((validate(self.m), refusals(self.m)), ([], []))
        self.assertEqual((self.m["app"], self.m["prefix"], self.m["title"]), ("pp_rng", rng.PREFIX, "Assortment planning"))

    def test_the_records_hold_every_field_the_service_writes(self):
        pair = {"item", "ranged_item", "does", "day", "range_from", "level", "qty", "most", "has_most", "request_type", "starts_like", "result", "why", "had_row", "was_level", "was_qty", "was_most", "tried_on", "style", "already", "color", "size", "request", "arrived", *rng.NO_FIRST}
        self.assertEqual(set(self.f[rng.NOTICE_LINE]) - {"item_name"}, pair)
        self.assertTrue({"in_range", "from_date", "to_date", "stop_on", "similar_item", "range_change", "pair_key", "was", "read_on", "sizes", "color", "similar_color"} <= set(self.f[rng.RANGE]))
        self.assertEqual(set(self.f[rng.READING]), {"store", "item_group", "compared", "sales_from", "sales_to", "read_at", "figures", "size_figures", "written_on", "pair_key"})
        self.assertTrue({"asked", "clusters_then", "asked_by", "begun", "decided", "approved_on", "canceled_on", "carried_out", "how_far", "progress", "needs_look", "totals", "what_it_does", "how_ordered", "starts_on", "stops_on", "first_orders", "submit_by", "first_look", "to_draft", "followed_on"} <= set(self.f[rng.CHANGE]))
        figures = {"what_happens", "stores", "with_level", "without_level", "level_least", "level_most", "qty_least", "qty_most", "sold", "stores_sold", "a_week", "in_stock", "on_order", "stores_ordering", "ran_out"}
        self.assertTrue({"moved", "filled", "sizes", "color", "similar_color", "first_order", "a_store_gets", "for_warehouse", "filled_from", "size_curve", "level_too"} <= set(self.f[rng.LINE]))
        self.assertEqual({k for k, x in self.f[rng.CURVE_SIZE].items() if not x.get("read_only")}, {"size", "yours"})      # what a person types; the rest is read
        self.assertEqual(set(self.f[rng.CURVE_SIZE]), set(buy.Curve([{"size": "9"}]).figures()[0]))
        self.assertTrue(figures <= {k for k, x in self.f[rng.LINE].items() if x.get("read_only")})

    def test_the_weeks_the_figures_on_the_range_line_and_the_two_reports(self):
        t = otb.Tree([{"name": "All", "lft": 1, "rgt": 4}, {"name": "Shoes", "lft": 2, "rgt": 3}])
        x = week.Trading(otb.Open(t, otb.Basis("", {}, {}, {}, [], ""), {}, datetime.date(2027, 2, 12)), week.Kept("2027-02-07", {}, {}, "", ""), {})
        self.assertEqual(set(self.f[rng.WEEK]) - {k for k, v in self.f[rng.WEEK].items() if "Break" in v["fieldtype"]}, {"item_group", "week", "company", "read_at", "pair_key", *TradingWeeks.beside(x, "Shoes", -1, {})})
        self.assertFalse([k for k, v in self.f[rng.WEEK].items() if "Break" not in v["fieldtype"] and not v.get("read_only")])
        self.assertEqual({r for r, p in self.may(rng.WEEK).items() if p & {"write", "create", "delete"}}, {APP})
        self.assertTrue({"sales_value", "margin", "sell_through", "class_here", "stock_at_cost", "class_in_chain", "classed_in", "currency", "worth_from", "worth_to"} <= set(self.f[rng.RANGE]))
        for r in self.m["reports"]:
            self.assertEqual((r["report_type"], [c for c in [*r["columns"], *(f[0] for f in r["filters"]), r["order_by"].split()[0]] if c not in self.f[r["ref_doctype"]]]), ("Report Builder", []))
        self.assertEqual([r["filters"] for r in self.m["reports"]], [[["last_whole_week", "=", 1], ["turn_weeks", ">", 0]], [["class_here", "is", "set"], ["in_range", "=", 1]]])
        self.assertNotIn("sold", self.m["reports"][1]["columns"])      # it is of the day the line was planned, and the value of the days last read
        words = self.m["translations"][0]["words"]
        self.assertEqual([words[n] for n in (rng.WEEK, *(r["name"] for r in self.m["reports"]))], ["Trading week", "Stock turn by category", "ABC classes, as read on Range plan"])

    def test_the_plan_is_written_by_approved_changes_alone(self):
        self.assertEqual({r for r, p in self.may(rng.RANGE).items() if p & {"write", "create", "delete"}}, {APP})
        self.assertEqual({r for r, p in self.may(rng.NOTICE).items() if p & {"write", "create"}}, {APP})
        for name in (rng.RANGE, rng.NOTICE):
            self.assertFalse([k for k, x in self.f[name].items() if "Break" not in x["fieldtype"] and not x.get("read_only")], name)

    def test_who_may_do_what(self):
        look = {"read", "report", "export", "print"}
        every = look | {"write", "create", "delete"}
        self.assertEqual(self.may(rng.CHANGE), {ADMIN: every, PLANNER: every, APPROVER: look | {"write"}, READER: look, APP: {"read", "write", "create"}})
        for name in (rng.LINE, rng.CLUSTER):
            self.assertEqual({r for r, p in self.may(name).items() if "import" in p}, {ADMIN, PLANNER})
            self.assertEqual((self.d[name]["allow_import"], self.may(name)[APPROVER], self.may(name)[READER]), (1, look, look))
        self.assertEqual({(a["label"], a["record_type"], a["placement"]): a["roles"] for a in self.m["desk_actions"]},
                         {("Send for approval", rng.CHANGE, "form"): [PLANNER], ("Read sales", rng.CLUSTER, "form"): [PLANNER], ("Draft the order", rng.NOTICE, "form"): [PLANNER, READER],
                          ("Start the levels now", rng.CHANGE, "form"): [PLANNER, READER], ("Start the levels now", rng.NOTICE, "form"): [PLANNER, READER], ("Read the sizes", rng.CURVE, "form"): [PLANNER],
                          ("Open the range plan", rng.CLUSTER, "form"): [PLANNER], ("Open the range plan", rng.CHANGE, "both"): [PLANNER]})
        self.assertEqual(self.may(rng.LINE)[APP], {"read", "write", "create", "delete"})      # Undo takes a line off
        self.assertEqual(self.may(rng.READING), {APP: {"read", "write", "create", "delete"}})      # a store's figures: nobody opens them past the page

    def test_who_plans_and_who_reads_have_a_page_each(self):
        pages = {s["key"]: s for s in self.m["extension_subscriptions"] if s["point"] == "page"}
        self.assertEqual({k: (s["label"], s["page_roles"], s["page_placement"], s["page_send_user"], s["page_send_sale"]) for k, s in pages.items()},
                         {"plan": ("Range plan", [PLANNER], "Desk page", 1, 0), "look": ("Range plan, to read", [APPROVER, READER], "Desk page", 1, 0), "deliver": ("Send to stores", [PLANNER], "Desk page", 1, 0),
                          "otb": ("Open to buy", [PLANNER, APPROVER], "Desk page", 1, 0), "otb_look": ("Open to buy, to read", [READER], "Desk page", 1, 0),
                          "week": ("Last week", [PLANNER, APPROVER, READER], "Desk page", 1, 0)})      # reading alone, so one page serves all three
        self.assertEqual({s["endpoint_url"] for s in self.m["extension_subscriptions"]}, set(self.m["allowed_urls"]))

    def test_a_request_opens_its_change_and_a_change_lists_its_requests(self):
        f, a, s = self.m["custom_fields"]
        self.assertEqual((f["dt"], f["fieldname"], f["options"], f["no_copy"], f["read_only"]), ("Material Request", rng.FIELD, rng.CHANGE, 1, 1))      # Duplicate leaves it out: the app deletes what carries it
        self.assertIn({"doctype": rng.CHANGE, "link_doctype": "Material Request", "link_fieldname": rng.FIELD, "group": "First orders"}, self.m["links"])
        # a transfer names its allocation, which a copy of it does not; its store goes on to the entry that receives it
        self.assertEqual((a["dt"], a["fieldname"], a["options"], a["no_copy"], a["read_only"]), ("Stock Entry", rng.SENT_FROM, rng.ALLOCATION, 1, 1))
        self.assertEqual((s["dt"], s["fieldname"], s["options"], s.get("no_copy"), s["read_only"]), ("Stock Entry", rng.FOR_STORE, "Warehouse", None, 1))
        self.assertIn({"doctype": rng.ALLOCATION, "link_doctype": "Stock Entry", "link_fieldname": rng.SENT_FROM, "group": "Goods"}, self.m["links"])
        rng.use_prefix("IVENDNEXT RNG")
        self.assertEqual((rng.FIELD, rng.SENT_FROM, rng.FOR_STORE), ("ivendnext_rng_change", "ivendnext_rng_allocation", "ivendnext_rng_for_store"))

    def test_a_first_order_asks_for_nothing_on_a_line_without_one(self):
        x = self.f[rng.LINE]
        self.assertEqual((x["first_order"]["options"].split("\n"), x["first_order"]["default"], x["level_too"]["options"].split("\n"), x["level_too"]["default"]), ([buy.NONE, buy.SAME, buy.SHARED], buy.NONE, [rng.AS_THE_CHANGE, "Yes", "No"], rng.AS_THE_CHANGE))
        self.assertFalse([k for k in ("first_order", "a_store_gets", "size_curve", "filled_from", "for_warehouse", "level_too", "color") if x[k].get("reqd")])
        self.assertEqual(self.f[rng.CHANGE]["start_levels"]["default"], "1")

    def test_a_lines_share_is_its_rules_and_blank_until_a_person_or_the_rule_fills_it(self):
        x, r = self.f[rng.LINE], self.f[rng.RULE]
        self.assertEqual((x["share_rule"]["options"], x["share_by"]["options"].split("\n"), r["share_by"]["options"].split("\n")), (rng.RULE, ["", buy.BY_CATEGORY, buy.BY_SIMILAR], [buy.BY_CATEGORY, buy.BY_SIMILAR]))
        for k in ("share_total", "share_rule", *buy.OF_A_RULE):
            self.assertEqual((x[k]["depends_on"], x[k].get("reqd"), x[k].get("default"), x[k].get("fetch_from")), (f"eval:doc.first_order == '{buy.SHARED}'", None, None, None), k)
        self.assertEqual({k for k in buy.OF_A_RULE if k in r}, set(buy.OF_A_RULE))
        self.assertFalse(self.f[rng.CLUSTER]["most_options"].get("default"))
        self.assertFalse(self.d[rng.RULE].get("allow_rename"))      # a renamed rule would read as another one
        for k in ("in_packs", "by_size"):                    # what a total refuses can be cleared where it stands
            self.assertIn(f"|| doc.{k}", x[k]["depends_on"])

    def test_the_apps_user_reads_no_customer_supplier_or_sale_and_submits_nothing(self):
        mine = {r.get("doctype") or r.get("report"): r.get("rights") for r in self.m["role_rights"] if r["role"] == APP}
        self.assertEqual(mine, {"Warehouse": ["read"], "POS Profile": ["read"], "User Permission": ["read"], "Company": ["read"], "Item": ["read", "write", "report"], "Item Group": ["read"], "Bin": ["read"], "Item Attribute": ["read"], "Brand": ["read"], "Stock Ledger Entry": ["read"], "Material Request": ["read", "create", "delete"], "Purchase Order": ["read"], "Purchase Receipt": ["read"], "Purchase Invoice": ["read"], "POS Invoice": ["read"], "Sales Invoice": ["read"], "Item Price": ["read"], "Buying Settings": ["read"], "Stock Entry": ["read", "create", "delete"], "Stock Settings": ["read"],
                                "System Settings": ["read"], "Retail AI Agents": ["read"], "Item Variant Settings": ["read", "write"], "Reorder Levels by Store": None})

    def test_the_planner_can_fill_the_forms(self):
        theirs = {r["doctype"]: r["rights"] for r in self.m["role_rights"] if r["role"] == PLANNER}
        self.assertEqual(theirs, {"Item": ["read"], "Item Group": ["read"], "Warehouse": ["read"], "Company": ["select"]})      # a field fetched from a link needs Read

    def test_the_approval_is_the_retailers_to_change_and_two_steps_are_kept(self):
        w = self.m["workflows"][0]
        marks = {s["state"]: (s["update_field"], s.get("update_value")) for s in w["states"]}
        self.assertEqual(marks, {rng.DRAFT: ("decided", None), rng.WAITING: ("decided", None), rng.APPROVED: ("decided", rng.YES), rng.REJECTED: ("decided", None), rng.CANCELED: ("decided", rng.NO)})
        steps = {(t["state"], t["action"]): t for t in w["transitions"]}
        self.assertEqual((steps[rng.DRAFT, rng.SEND]["allowed"], steps[rng.DRAFT, rng.SEND]["condition"]), (APP, "by_the_app"))
        self.assertEqual({(t["action"], t["allow_self_approval"]) for t in w["transitions"] if t["next_state"] in (rng.APPROVED, rng.REJECTED)}, {("PP RNG Approve", 1), ("PP RNG Reject", 1)})
        self.assertEqual(steps[rng.APPROVED, "PP RNG Cancel"]["condition"], "not doc.begun")
        self.assertEqual({t["allowed"] for t in w["transitions"] if t["next_state"] == rng.APPROVED}, {APPROVER})
        self.assertTrue(w["workflow_data"] and all(x.get("workflow_builder_id") for x in w["states"] + w["transitions"]))
        # nobody is mailed for a step the app alone takes
        self.assertEqual({s["state"] for s in w["states"] if s["send_email"]}, {rng.WAITING, rng.REJECTED})

    def test_a_sent_changes_lines_are_locked_and_a_line_names_where(self):
        rules = {r["field"]: r for r in self.m["save_rules"]}
        self.assertEqual(rules["only_in_draft"]["conditions"], [{"field": "change_state", "operator": "!=", "value": rng.DRAFT}])
        self.assertEqual(self.f[rng.LINE]["change_state"]["fetch_from"], "range_change.workflow_state")
        self.assertEqual(rules["cluster"]["conditions"], [{"field": "store", "operator": "is not set"}])
        self.assertEqual({r["record_type"] for r in rules.values()}, {rng.LINE})      # none on a budget: a file imported again takes the place of the first

    def test_a_store_is_told_at_its_own_address_never_through_a_role(self):
        for x in self.m["notifications"]:
            if x["document_type"] == rng.NOTICE:
                self.assertEqual(x["recipients"], [{"receiver_by_document_field": "store_email"}])
                self.assertIn("doc.part == 1", x["condition"])
        readers = [x for x in self.m["notifications"] if x["document_type"] == rng.CHANGE]
        told = [{"receiver_by_role": READER}, {"receiver_by_document_field": "asked_by"}]      # and the planner who sent it
        self.assertEqual([(x["recipients"], x["value_changed"]) for x in readers], [(told, "approved_on"), (told, "canceled_on")])

    def test_the_stores_e_mail_shows_on_its_record(self):
        # iVendNext keeps the field and hides it: nobody could fill it in
        self.assertIn({"doc_type": "Warehouse", "field_name": "email_id", "property": "hidden", "property_type": "Check", "value": "0"}, self.m["property_setters"])

    def test_a_sent_changes_dates_and_kind_are_locked_for_the_approver_too(self):
        for k in ("starting_range", "sales_from", "sales_to"):
            self.assertIn(rng.DRAFT, self.f[rng.CHANGE][k]["read_only_depends_on"])

    def test_a_store_keeps_its_fence_and_a_cluster_opens_for_all(self):
        self.assertFalse(self.f[rng.NOTICE]["store"].get("ignore_user_permissions"))
        self.assertEqual(self.f[rng.CLUSTER_STORE]["store"]["ignore_user_permissions"], 1)
        self.assertIn("custom_is_retail_store", self.f[rng.CLUSTER_STORE]["store"]["link_filters"])

    def test_its_planning_screens_are_its_own(self):
        last, page, otb, out, tool, setup, rules = self.m["planning_screens"]
        says = {s["name"]: s.pop("says", "") for s in self.m["planning_screens"]}
        self.assertEqual({k for k, v in says.items() if not v}, {rng.CLUSTER, rng.RULE})      # every tool says what it is for; set-up says nothing
        for lang in ("es", "fr", "ar"):                      # and the words beside its name are there in the languages the till speaks
            words = next(t["words"] for t in self.m["translations"] if t["language"] == lang)
            self.assertEqual(set(words), {v for v in says.values() if v} | {s["line"]["text"] for s in self.m["planning_screens"] if s.get("line")})
            self.assertTrue(all(len(v) <= 75 and v.count("{0}") == k.count("{0}") for k, v in words.items()))
        self.assertTrue(tool["line"]["text"].endswith(": {0}"))      # right for one and for many
        self.assertEqual(last, {"kind": "page", "name": "week"})      # what a planner opens first in her week, and what a reader may open
        self.assertEqual(otb, {"kind": "page", "name": "otb"})
        self.assertEqual((out["kind"], out["name"], out["line"]["number_card"]), ("page", "deliver", self.m["number_cards"][1]["name"]))
        self.assertEqual((self.m["number_cards"][1]["document_type"], self.m["number_cards"][1]["filters"]), (rng.ALLOCATION, [["workflow_state", "=", rng.DRAFT]]))
        self.assertTrue(len(out["line"]["text"]) <= 40 and out["line"]["text"].count("{0}") == 1)
        self.assertEqual((page, tool["name"], setup), ({"kind": "page", "name": "plan"}, rng.CHANGE, {"kind": "doctype", "name": rng.CLUSTER, "set_up": True}))
        self.assertEqual(rules, {"kind": "doctype", "name": rng.RULE, "set_up": True})
        card = self.m["number_cards"][0]
        self.assertEqual((tool["line"]["number_card"], card["document_type"], card["filters"]), (card["name"], rng.CHANGE, [["workflow_state", "=", rng.WAITING]]))
        self.assertTrue(len(tool["line"]["text"]) <= 40 and tool["line"]["text"].count("{0}") == 1)

    def test_an_allocation_is_made_on_its_page_and_sent_or_canceled_by_a_planner(self):
        look = {"read", "report", "export", "print"}
        self.assertEqual(self.may(rng.ALLOCATION), {ADMIN: look | {"write", "delete"}, PLANNER: look | {"write"}, APPROVER: look | {"write"}, READER: look, APP: {"read", "write", "create"}})      # Write: a step is a save, one the retailer gives the approver too
        self.assertEqual({r for r, p in self.may(rng.ALLOCATION_ITEM).items() if p & {"write", "create"}}, {APP})
        for name in (rng.ALLOCATION, rng.ALLOCATION_ITEM, rng.ALLOCATION_STORE, rng.ALLOCATION_TRANSFER):
            self.assertEqual([k for k, x in self.f[name].items() if "Break" not in x["fieldtype"] and not x.get("read_only")], ["allocation_title"] if name == rng.ALLOCATION else [], name)
        import deliveries
        self.assertEqual(set(deliveries.HEAD) - set(self.f[rng.ALLOCATION]), {"name", "workflow_state", "creation", "modified"})
        self.assertEqual(set(deliveries.ITEM) - set(self.f[rng.ALLOCATION_ITEM]), {"name"})
        self.assertEqual(set(deliveries.STORE), set(self.f[rng.ALLOCATION_STORE]))
        w = self.m["workflows"][1]
        self.assertEqual({s["state"]: s.get("update_value") for s in w["states"]}, {rng.DRAFT: None, rng.SENT_OUT: send.SENT, rng.CANCELED: rng.NO})
        steps = [(t["state"], t["action"], t["next_state"], t["allowed"], t.get("condition")) for t in w["transitions"]]
        self.assertEqual(steps, [(rng.DRAFT, rng.SEND_OUT, rng.SENT_OUT, PLANNER, "doc.worked"), (rng.DRAFT, rng.SEND_OUT, rng.SENT_OUT, APP, "doc.worked"), (rng.DRAFT, "PP RNG Cancel", rng.CANCELED, PLANNER, None), (rng.SENT_OUT, "PP RNG Cancel", rng.CANCELED, PLANNER, "not doc.carried_out")])
        self.assertTrue(w["workflow_data"] and all(x.get("workflow_builder_id") for x in w["states"] + w["transitions"]))

    def test_a_budget_is_typed_by_planners_and_approvers_and_everything_beside_it_is_read(self):
        look = {"read", "report", "export", "print"}
        every = look | {"write", "create", "delete", "import"}
        self.assertEqual(self.may(rng.BUDGET), {ADMIN: every, PLANNER: every, APPROVER: every, READER: look, APP: {"read", "write", "create", "delete"}})
        f = self.f[rng.BUDGET]
        self.assertEqual((self.d[rng.BUDGET]["allow_import"], {k for k, x in f.items() if "Break" not in x["fieldtype"] and not x.get("read_only")}, {k for k, x in f.items() if x.get("reqd")}), (1, {"item_group", "month", "budget", "company", "planned_sales", "weeks_to_end"}, {"item_group", "month", "budget", "company"}))
        import budgets
        import otb
        self.assertEqual(set(budgets.ROW) - set(f), {"name", "modified"})
        o = otb.Open(otb.Tree([{"name": "A", "lft": 1, "rgt": 2}]), otb.Basis("2027-01", {}, {}, {}, [], ""), {("A", "2027-03"): 1.0}, rng.day("2027-03-03"))
        self.assertEqual(set(budgets.OpenToBuy.otb_beside(o, ("A", "2027-03"), o.basis)) - {k for k, x in f.items() if x.get("read_only")}, set())
        import intake
        import making
        p = intake.Plan(o, intake.Sales({}, {}, {}, "", ""), {("A", "2027-03"): intake.Typed(1, 1)})
        kept = {*making.MakeBudget.plan_beside(p, ("A", "2027-03"), True), *intake.first_budget({}, 1, "2027-03-03"), "no_budget", "plan_typed"}
        self.assertEqual((kept - {k for k, x in f.items() if x.get("read_only")}, set(intake.plan_body(intake.Typed(1, 1))) - set(f)), (set(), set()))
        self.assertEqual({x["options"] for x in f.values() if x["fieldtype"] == "Currency"}, {"Company:company:default_currency"})
        self.assertEqual([k for k in ("against_budget", "budget_on") if k not in self.f[rng.CHANGE]], [])
        self.assertNotIn(rng.BUDGET, {w["document_type"] for w in self.m["workflows"]})      # nobody says yes before something happens: the retailer may add a workflow of its own

    def test_the_approvers_form_opens_on_what_it_does_and_costs(self):
        """Pairs, cost and budget stood two screens down, under dates and ticks."""
        order = [f["fieldname"] for f in self.d[rng.CHANGE]["fields"]]
        first = order[:order.index("sec_budget")]
        self.assertLessEqual({"change_title", "reason", "how_far", "totals", "against_budget", "first_orders", "submit_by", "first_look"}, set(first))
        self.assertFalse({"starting_range", "start_levels", "sales_from", "sales_to", "starts_on", "stops_on"} & set(first))
        self.assertTrue(all(x in ("change_title", "reason") or self.f[rng.CHANGE][x].get("depends_on") for x in first if x != "col_top"))      # a new change opens on its name, with nothing empty under it

    def test_the_day_of_the_rest_promises_a_mail_only_where_one_goes(self):
        said = self.f[rng.ALLOCATION]["rest_on"]["description"]
        self.assertIn("If it is a later day than the one it was sent on, planners and readers also get a mail", said)

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        names = set(self.d) | {rng.PREFIX, PLANNER, APPROVER, READER} | {x["name"] for k in ("notifications", "number_cards") for x in self.m[k]} | {x["rule_name"] for x in self.m["save_rules"]}
        for w in self.m["workflows"]:
            names |= {s["state"] for s in w["states"]} | {t["action"] for t in w["transitions"]}
        self.assertEqual({x for x in names if x not in words}, set())
        self.assertFalse([v for v in words.values() if rng.PREFIX in v])
        read = [self.m["description"], *(x.get("description", "") for f in self.f.values() for x in f.values()), *(x.get("message", "") for x in self.m["notifications"] + self.m["save_rules"])]
        self.assertFalse([t for t in read if re.search(r"\bPP\b|\bRNG\b", t)])


if __name__ == "__main__":
    unittest.main()
