"""S96's manifest: the kit's copy of the site's checker takes it whole; who may read an account number and a connection's key;
what the service may write, level by level; the workflow; no code name is read by a person.

    python3 -m unittest discover -s samples/s96_bill_payments/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service"), os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import app  # noqa: E402
from validate import validate  # noqa: E402

bills = app.bills
MAN, REA, SVC, SM = "PP BIL Manager", "PP BIL Reader", "PP BIL Integration", "System Manager"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        bills.use_prefix("PP BIL")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.fields = {n: {f["fieldname"]: f for f in d["fields"]} for n, d in self.types.items()}

    def may(self, dt, role, level=0):
        return {k for p in self.types[dt]["permissions"] if p["role"] == role and p.get("permlevel", 0) == level for k, v in p.items() if v and k not in ("role", "permlevel")}

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual(set(self.types), {bills.BILLER, bills.CONNECTION, bills.PAYMENT, bills.QUERY, bills.DAY, "PP BIL Biller Method"})

    def test_the_service_asks_for_no_field_the_records_lack(self):
        for dt, asked in ((bills.PAYMENT, app.PAYMENT_FIELDS), (bills.BILLER, app.BILLER_FIELDS), (bills.CONNECTION, app.CONNECTION_FIELDS), (bills.DAY, bills.NO_DAY)):
            self.assertLessEqual(set(asked) - {"name", "modified", "creation"}, set(self.fields[dt]), dt)

    def test_a_connections_key_is_read_by_an_administrator_and_the_app_alone(self):
        self.assertEqual({p["role"] for p in self.types[bills.CONNECTION]["permissions"]}, {SM, SVC})
        self.assertEqual(self.may(bills.CONNECTION, SVC), {"read"})
        kind = self.fields[bills.CONNECTION]["kind"]
        self.assertEqual((kind["set_only_once"], kind["reqd"], kind["options"].split("\n")), (1, 1, [bills.SIMULATOR, bills.SERVICE]))

    def test_nobody_writes_a_payment_and_finance_reads_no_account_number(self):
        self.assertEqual({p["role"] for p in self.types[bills.PAYMENT]["permissions"] if p.get("write") or p.get("create") or p.get("delete")}, {SVC})
        self.assertEqual({p["role"] for p in self.types[bills.PAYMENT]["permissions"] if p.get("permlevel") == 1}, {SM, MAN, SVC})
        self.assertEqual({f for f, d in self.fields[bills.PAYMENT].items() if d.get("permlevel")}, {"account", "more_lines"})
        self.assertEqual(self.may(bills.QUERY, REA), set())
        self.assertEqual({p["role"] for d in self.types.values() for p in d.get("permissions", []) if p.get("export")}, set())

    def test_the_service_writes_each_level_it_fills_in_and_never_the_querys_mark(self):
        for dt in (bills.BILLER, bills.PAYMENT, bills.QUERY):
            self.assertLessEqual({"read", "write"}, self.may(dt, SVC, 1), dt)
        self.assertEqual(self.may(bills.QUERY, SVC), {"read", "create"})
        self.assertNotIn("permlevel", self.fields[bills.QUERY]["finished_as"])
        self.assertEqual({f for f, d in self.fields[bills.QUERY].items() if not d.get("permlevel") and d["fieldtype"] not in ("Section Break", "Column Break")}, {"biller_reference", "note", "finished_as"})
        self.assertEqual(self.may(bills.BILLER, MAN, 1), {"read"})
        self.assertEqual({f for f, d in self.fields[bills.BILLER].items() if d.get("permlevel")}, {"company", "ready", "missing", "booked_wrong", "checked_on"})

    def test_one_payment_a_line_one_biller_an_item_one_query_a_question(self):
        self.assertTrue(self.fields[bills.PAYMENT]["line_key"]["unique"] and self.fields[bills.BILLER]["item"]["unique"] and self.fields[bills.CONNECTION]["biller"]["unique"] and self.fields[bills.QUERY]["asked_about"]["unique"])
        self.assertEqual([self.types[dt]["autoname"] for dt in (bills.PAYMENT, bills.QUERY, bills.DAY)], ["hash", "format:{asked_about}", "format:{biller} {day} {currency}"])
        self.assertEqual({f for f, d in self.fields[bills.PAYMENT].items() if d.get("reqd")}, {"state"})        # a cancel may come first, with nothing else
        for f in ("line_key", "sale_ref", "state", "paid_day", "back_day", "sale_day", "needs_look", "pos_day"):
            self.assertTrue(self.fields[bills.PAYMENT][f].get("search_index") or self.fields[bills.PAYMENT][f].get("unique"), f)

    def test_what_the_app_may_do_with_the_retailers_records(self):
        self.assertEqual({r["doctype"]: r["rights"] for r in self.m["role_rights"] if r["role"] == SVC}, {"POS Invoice": ["read"], "Item": ["read", "write"], "Account": ["read"], "POS Profile": ["read"], "System Settings": ["read"]})
        self.assertEqual({(r["doctype"], *r["rights"]) for r in self.m["role_rights"] if r["role"] != SVC}, {("Item", "select"), ("Account", "select"), ("Mode of Payment", "select")})

    def test_the_workflow_leaves_its_mark_and_every_step_back_clears_it(self):
        flow, = self.m["workflows"]
        marks = {s["state"]: (s["update_field"], s.get("update_value")) for s in flow["states"]}
        self.assertEqual(marks, {"PP BIL Asked": ("finished_as", None), "PP BIL Not with the biller": ("finished_as", bills.MONEY_BACK), "PP BIL Kept by the biller": ("finished_as", bills.KEEPS)})
        self.assertEqual({t["next_state"] for t in flow["transitions"] if t["state"] != "PP BIL Asked"}, {"PP BIL Asked"})
        self.assertEqual({t["allowed"] for t in flow["transitions"]}, {MAN})
        f = self.fields[bills.QUERY]["finished_as"]
        self.assertEqual((f["hidden"], f["read_only"], f["no_copy"]), (1, 1, 1))
        ids = {x["id"] for x in flow["workflow_data"]}
        self.assertTrue({s["workflow_builder_id"] for s in flow["states"]} | {t["workflow_builder_id"] for t in flow["transitions"]} <= ids)

    def test_the_extension_points(self):
        subs = {s["key"]: s for s in self.m["extension_subscriptions"]}
        self.assertEqual({k: s["point"] for k, s in subs.items()}, {"page": "page", "check": "check", "fulfil": "fulfil", "setup": "desk_action"})
        self.assertEqual({s["endpoint_url"].split(":8125")[1].rstrip("/") for s in subs.values()}, set(app.KEYS))
        self.assertEqual({k: app.KEYS[s["endpoint_url"].split(":8125")[1].rstrip("/")] for k, s in subs.items()}, {k: k for k in subs})
        self.assertEqual((subs["check"]["timeout_seconds"], subs["check"]["down_answer"], subs["fulfil"]["timeout_seconds"], subs["fulfil"]["down_answer"], subs["fulfil"]["settings"]), (5, "allow_and_flag", 10, "wait", {"item_field": bills.TICK}))
        self.assertTrue(app.CHECK_S < 5 and app.FULFIL_S < 10)
        self.assertEqual((subs["page"]["page_send_user"], subs["page"]["page_send_sale"]), (0, 1))
        self.assertEqual(self.m["sale_attributes"], [{"name": bills.DETAIL}])
        tick, = self.m["custom_fields"]
        self.assertEqual((tick["dt"], tick["fieldname"], tick["read_only"]), ("Item", bills.TICK, 1))

    def test_the_save_rules_words_and_marks(self):
        rules = {r["field"]: r for r in self.m["save_rules"] if r["kind"] == "required_when"}
        self.assertEqual({f: r["conditions"] for f, r in rules.items()}, {"address": [{"field": "kind", "operator": "=", "value": bills.SERVICE}], "service_key": [{"field": "kind", "operator": "=", "value": bills.SERVICE}],
                                                                         "biller_reference": [{"field": "finished_as", "operator": "=", "value": bills.KEEPS}]})
        for r in self.m["save_rules"]:
            self.assertLessEqual(len(r["message"]), 140)

    def test_no_notification_carries_an_account_number(self):
        for n in self.m["notifications"]:
            self.assertEqual(n["channel"], "System Notification")
            self.assertNotIn("doc.account", n["subject"] + n["message"])

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        self.assertEqual(words["PP BIL"], self.m["title"])
        flow, = self.m["workflows"]
        named = {*self.types, MAN, REA, SVC, *(n["name"] for n in self.m["notifications"]), *(r["name"] for r in self.m["reports"]), *(r["name"] for r in self.m["registered_applications"]),
                 *(s["state"] for s in flow["states"]), *(t["action"] for t in flow["transitions"])}
        self.assertLessEqual(named, set(words))
        said = [self.m["description"], *words.values(), *(d.get("description", "") for d in self.types.values()), *(f.get("description", "") + f.get("label", "") for t in self.fields.values() for f in t.values()),
                *(r["message"] for r in self.m["save_rules"]), *(n["subject"] + n["message"] for n in self.m["notifications"])]
        self.assertFalse([s for s in said if "PP BIL" in s])
        self.assertFalse([s for s in said if "Cancel code" in s])           # release 27.1.0 gives the till's button another name
        self.assertLessEqual(len(self.m["registered_applications"][0]["description"]), 140)
        self.assertEqual({p["doc_type"] for p in self.m["property_setters"] if p["property"] == "documentation"}, {n for n, d in self.types.items() if not d.get("istable")})


if __name__ == "__main__":
    unittest.main()
