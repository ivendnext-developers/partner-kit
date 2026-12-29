"""S67's manifest: the kit's copy of the site's checker takes it whole; the fields the service writes are the manifest's
own; the app's user may read every record type the service reads; the button sends only the sale's name.

    python3 -m unittest discover -s samples/s67_loss_prevention/tests -p 'test_*.py'
"""

import importlib.util
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import lpc  # noqa: E402
from validate import validate  # noqa: E402

spec = importlib.util.spec_from_file_location("svc", os.path.join(SAMPLE, "service", "app.py"))
svc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(svc)


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        lpc.use_prefix(self.m["prefix"])
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.fields = {n: {f["fieldname"]: f for f in d["fields"]} for n, d in self.types.items()}

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_lpc", lpc.PREFIX))

    def test_the_event_kinds_and_sources_are_the_services(self):
        for t in (lpc.RULE, lpc.EVENT):
            self.assertEqual(self.fields[t]["kind"]["options"].split("\n"), list(lpc.KINDS))
        self.assertEqual(self.fields[lpc.EVENT]["source"]["options"].split("\n"), list(lpc.SOURCES))
        self.assertEqual(self.fields[lpc.CASE]["per"]["options"].split("\n"), list(lpc.PER))
        self.assertEqual(self.fields[lpc.CASE]["status"]["options"].split("\n"), [lpc.OPEN, lpc.INVESTIGATING,
                                                                                  lpc.CLOSED])

    def test_every_field_the_service_writes_is_on_its_record_type(self):
        sale = {"name": "S", "owner": "a", "posting_date": "2026-12-10", "posting_time": "10:00:00", "customer": "C",
                "custom_pos_terminal": "T", "set_warehouse": "W", "grand_total": -1, "modified": "m",
                "remarks": "Void: X ×1.0 (unpriced): r; by a; within authority", "discount_amount": 1,
                "custom_mpos_sale_discount_amt": 1}
        made = (lpc.refund_events(sale, {}) + lpc.void_events(sale, {}) + [lpc.discount_event(sale, [], {}),
                lpc.price_event(sale, [{"qty": 1}], {}), lpc.hand_event(sale, {}, "why", "https://c", "u", "k", "now"),
                lpc.drawer_event({"name": "D", "modified": "m"}, {}),
                lpc.request_event({"name": "R", "status": "Approved", "modified": "m"}),
                lpc.override_log_event({"name": "M", "modified": "m"}, {}, {}, {}),
                lpc.loyalty_event({"name": "L", "customer": "C", "loyalty_points": -1, "modified": "m"})])
        for e in made:
            self.assertTrue(set(e) <= set(self.fields[lpc.EVENT]), set(e) - set(self.fields[lpc.EVENT]))
        c = lpc.Case(None, "Cashier", "a")
        c.add([{"name": "E1", "at": "x", "store": "W"}])
        c.meet({"name": "R", "score": 1, "cases_go_to": "u"}, 1, 0)
        body = c.body("now")
        self.assertTrue(set(body) <= set(self.fields[lpc.CASE]), set(body) - set(self.fields[lpc.CASE]))
        self.assertTrue(set(body["events"][0]) - {"name"} <= set(self.fields[lpc.CASE_EVENT]))
        for f in ("closed_at",):
            self.assertIn(f, self.fields[lpc.CASE])

    def test_the_stock_losses_the_service_writes_are_what_the_report_and_the_dashboard_add_up(self):
        doc = {"name": "D", "store": "W", "posting_date": "2026-12-10", "posting_time": "9:00:00", "owner": "a", "value": 3}
        made = [lpc.write_off_event(doc, "", {}), lpc.count_event(dict(doc, short=5, over=2), {}),
                lpc.comp_event({"name": "R", "line_amount": 2, "modified": "m"}),
                *lpc.sale_voided_events([], [{"name": "R", "modified": "m"}], {})]
        for e in made:
            self.assertTrue(set(e) <= set(self.fields[lpc.EVENT]), set(e) - set(self.fields[lpc.EVENT]))
        self.assertEqual([e["loss"] for e in made[:2]], [3.0, 3.0])
        self.assertEqual(set(self.fields[lpc.EVENT]["document_type"]["options"].split("\n")) - {""},
                         {e["document_type"] for e in made[:2]})
        report = next(r for r in self.m["reports"] if r["name"] == f"{lpc.PREFIX} Stock losses")
        self.assertTrue({"loss", "short", "over", "reason", "store", "document"} <= set(report["columns"]))
        last_month = [["source", "=", lpc.STOCK], ["at", "Timespan", "last month"]]
        for x in (report, *self.m["number_cards"], *self.m["dashboard_charts"]):        # the same losses, so the same total
            self.assertEqual(x["filters"], last_month + [["reason", "not in", ", ".join(lpc.OUT)]], x["name"])
        for x in (*self.m["number_cards"], *self.m["dashboard_charts"]):
            self.assertEqual(x["aggregate_function_based_on"], "loss", x["name"])

    def test_finance_reads_events_and_changes_none(self):
        for t, d in self.types.items():
            p = [x for x in d["permissions"] if x["role"] == "Accounts Manager"]
            self.assertEqual([{k for k, v in x.items() if v and k != "role"} for x in p],
                             [{"read", "report"}] if t == lpc.EVENT else [], t)

    def test_the_type_a_retailer_ticks_is_the_one_the_service_leaves_out(self):
        [f] = self.m["custom_fields"]
        self.assertEqual((f["dt"], f["fieldname"], f["fieldtype"]), ("Stock Entry Type", "pp_lpc_not_a_loss", "Check"))

    def test_the_apps_user_may_read_every_record_type_the_service_reads(self):
        src = open(os.path.join(SAMPLE, "service", "app.py"), encoding="utf-8").read()
        read = set(re.findall(r'door\.(?:rows|doc)\(\s*"([A-Z][A-Za-z ]+)"', src)) | {svc.ENTRY, svc.STOCK_COUNT}
        self.assertLessEqual({"Comment", "Stock Entry Type", "Reprint Transaction Log", "Retail Override Request"}, read)
        granted = {r["doctype"] for r in self.m["role_rights"] if r["role"] == lpc.INTEGRATION and "read" in r["rights"]}
        self.assertEqual(read - granted, set())
        own = {d["name"] for d in self.m["doctypes"]}
        for t in (lpc.RULE, lpc.EVENT, lpc.CASE):
            p = [x for x in self.types[t]["permissions"] if x["role"] == lpc.INTEGRATION]
            self.assertTrue(p and p[0]["read"], t)
        for t in (lpc.EVENT, lpc.CASE):
            p = [x for x in self.types[t]["permissions"] if x["role"] == lpc.INTEGRATION][0]
            self.assertTrue(p["write"] and p["create"], t)
        self.assertIn(lpc.CASE_EVENT, own)

    def test_an_outside_system_creates_events_and_reads_none(self):
        out = f"{lpc.PREFIX} Outside System"
        for t, d in self.types.items():
            p = [x for x in d["permissions"] if x["role"] == out]
            if t == lpc.EVENT:
                self.assertEqual({k for k, v in p[0].items() if v and k != "role"}, {"create"})       # an event names its cashier and its customer
            else:
                self.assertEqual(p, [], t)
        self.assertTrue(self.fields[lpc.EVENT]["event_key"].get("unique"))

    def test_the_owner_of_a_case_is_written_to_when_it_opens_and_when_they_are_picked_later(self):
        new, given = self.m["notifications"]
        self.assertEqual([(n["event"], n.get("value_changed"), n["recipients"]) for n in (new, given)],
                         [("New", None, [{"receiver_by_document_field": "case_owner"}]),
                          ("Value Change", "case_owner", [{"receiver_by_document_field": "case_owner"}])])
        self.assertEqual({n["document_type"] for n in (new, given)}, {lpc.CASE})
        self.assertEqual(given["condition"], "doc.case_owner and doc.status != 'Closed'")        # no owner, or a closed case: nobody

    def test_the_button_is_on_a_submitted_sale_sends_only_its_name_and_asks_why(self):
        [a] = self.m["desk_actions"]
        self.assertEqual((a["record_type"], a["on_submitted"], a["on_draft"], a["send_fields"], a["service"]),
                         ("POS Invoice", 1, 0, "name", "open"))
        self.assertEqual([(i["fieldname"], i.get("reqd", 0)) for i in a["inputs"]], [("why", 1), ("clip", 0)])
        self.assertEqual(svc.ROUTES, {"/lpc/open": "open"})
        [sub] = self.m["extension_subscriptions"]
        self.assertEqual(sub["key"], "open")
        self.assertTrue(sub["endpoint_url"].endswith("/lpc/open"))
        self.assertEqual(self.m["allowed_urls"], [sub["endpoint_url"]])

    def test_desk_shows_the_record_types_by_their_names(self):
        [t] = self.m["translations"]
        self.assertEqual(t["words"][lpc.CASE], "Loss-prevention case")
        self.assertEqual((t["words"][lpc.PREFIX], self.m["title"]), ("Loss prevention",) * 2)       # the left menu's heading
        roles = {p["role"] for d in self.types.values() for p in d["permissions"]} - {"System Manager", "Accounts Manager"}
        shown = {r["name"] for k in ("reports", "notifications", "registered_applications", "number_cards", "dashboard_charts",
                                     "dashboards") for r in self.m[k]}
        self.assertEqual(set(t["words"]) - {lpc.PREFIX}, set(self.types) | roles | shown)            # each has a plain name
        self.assertFalse([w for w in t["words"].values() if lpc.PREFIX in w])

    def test_a_case_cannot_be_closed_in_the_form_without_its_finding(self):
        self.assertEqual(self.fields[lpc.CASE]["finding"]["mandatory_depends_on"], "eval:doc.status=='Closed'")

    def test_the_example_rules_are_ones_the_pass_can_count(self):
        rules = [r["values"] for r in self.m["records"] if r["doctype"] == lpc.RULE]
        self.assertGreaterEqual(len(rules), 8)
        for r in rules:
            self.assertEqual(r["enabled"], 0, r["title"])        # off until the retailer's numbers are in them
            self.assertTrue(lpc.rule_ok(dict(r, name=r["title"], enabled=1)), r["title"])
        self.assertEqual({r["kind"] for r in rules} | {lpc.BY_HAND}, set(lpc.KINDS))


if __name__ == "__main__":
    unittest.main()
