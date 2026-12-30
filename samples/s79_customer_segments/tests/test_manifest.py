"""S79's manifest: the kit's copy of the site's checker takes it whole; the activity holds what the night writes and the
segment what its conditions read; the members' contact details are fetched by the site; no condition reads a personal
attribute; the workflow is the manager's; the app's user only reads the retailer's records.

    python3 -m unittest discover -s samples/s79_customer_segments/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
from standin import manifest, seg  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        seg.use_prefix("PP SEG")
        self.m = manifest()
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.f = {n: {f["fieldname"]: f for f in d["fields"]} for n, d in self.types.items()}
        self.wf = self.m["workflows"][0]

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_seg", seg.PREFIX))
        names = [d["name"] for d in self.m["doctypes"]]
        self.assertLess(names.index(seg.MEMBER), names.index(seg.SEGMENT))   # a links entry names a type listed before it
        self.assertEqual(self.m["links"], [{"doctype": seg.SEGMENT, "link_doctype": seg.MEMBER, "link_fieldname": "segment",
                                            "group": "Members"}])

    def test_the_planning_page_lists_the_segments_and_the_settings_as_set_up(self):
        says = {s["name"]: s.pop("says", "") for s in self.m["planning_screens"]}
        self.assertTrue(all(0 < len(says[s["name"]]) <= 75 for s in self.m["planning_screens"] if not s.get("set_up")))      # what its box says it is for
        for t in self.m["translations"][1:]:                 # and in the languages the till speaks
            self.assertEqual(set(t["words"]), {v for v in says.values() if v} | {s["line"]["text"] for s in self.m["planning_screens"] if s.get("line")}, t["language"])
        self.assertEqual([t["language"] for t in self.m["translations"]], ["en", "es", "fr", "ar"])
        self.assertEqual(self.m["planning_screens"], [{"kind": "doctype", "name": seg.SEGMENT}, {"kind": "doctype", "name": "PP SEG Settings", "set_up": True}])
        self.assertTrue(all(self.types[s["name"]].get("description") for s in self.m["planning_screens"]))          # its box has no figure: it says what the screen is

    def test_the_activity_holds_what_the_night_writes_all_read_only(self):
        act = self.f[seg.ACTIVITY]
        self.assertTrue(set(seg.ACTIVITY_FIELDS) - {"name"} <= set(act), set(seg.ACTIVITY_FIELDS) - set(act))
        self.assertIn("worked_out_on", act)
        self.assertTrue(all(f.get("read_only") for f in act.values() if f["fieldtype"] != "Column Break"))
        for d in seg.WINDOWS:
            self.assertIn(f"visits_{d}", act)
            self.assertIn(f"spend_{d}", act)
        self.assertNotIn("unique", act["customer"])          # a customer merge moves rows by a direct write

    def test_the_segment_holds_every_field_its_conditions_read_and_no_personal_attribute(self):
        s = self.f[seg.SEGMENT]
        read = {"by_last_visit", "last_visit_min_days", "last_visit_max_days", "by_visits", "visits_period", "visits_min",
                "visits_max", "by_spend", "spend_period", "spend_min", "spend_max", "home_stores", "customer_groups",
                "consent_purpose", "consent_channel", "size_now", "still_to_come", "refreshed_at", "note"}
        self.assertTrue(read <= set(s), read - set(s))
        for k in ("visits_period", "spend_period"):
            self.assertEqual({seg.period_of(o) for o in s[k]["options"].split("\n")}, set(seg.WINDOWS))
        self.assertEqual(tuple(s["consent_channel"]["options"].split("\n")[1:]), seg.CONSENT_CHANNELS)
        self.assertEqual((self.types[seg.SEGMENT]["autoname"], s["segment_name"].get("set_only_once")), ("field:segment_name", 1))
        self.assertEqual(self.f[f"{seg.PREFIX} Store"]["store"]["options"], "Warehouse")
        self.assertEqual(self.f[f"{seg.PREFIX} Group"]["customer_group"]["options"], "Customer Group")
        everything = " ".join(f"{f['fieldname']} {f.get('label', '')} {f.get('fetch_from', '')}"
                              for d in (seg.ACTIVITY, seg.SEGMENT) for f in self.types[d]["fields"]).lower()
        for word in ("birth", "gender", "salutation", "religion", "nationality", "age"):
            self.assertNotIn(word, everything.replace("page", ""))

    def test_the_members_contact_details_are_fetched_by_the_site_never_written_by_the_service(self):
        m = self.f[seg.MEMBER]
        self.assertEqual({k: m[k]["fetch_from"] for k in ("customer_name", "phone", "mobile", "email", "contact_email")},
                         {"customer_name": "customer.customer_name", "phone": "customer.custom_phone_no",
                          "mobile": "customer.mobile_no", "email": "customer.custom_email", "contact_email": "customer.email_id"})
        self.assertEqual(m["segment"]["options"], seg.SEGMENT)
        shown = [k for k, f in m.items() if f.get("in_list_view")]           # a number wherever the retailer keeps it
        self.assertEqual(shown, ["segment", "customer_name", "phone", "mobile", "email", "contact_email"])
        self.assertEqual(m["customer"].get("in_list_view"), 0)     # said, not left out: an update keeps what it is not told

    def test_every_record_type_role_state_and_step_has_a_plain_name_and_the_description_names_no_code(self):
        words = self.m["translations"][0]["words"]
        coded = [seg.PREFIX, self.m["registered_applications"][0]["name"], *self.types, seg.MANAGER, seg.INTEGRATION, *(s["state"] for s in self.wf["states"]),
                 *(t["action"] for t in self.wf["transitions"])]
        self.assertEqual([c for c in coded if not words.get(c) or seg.PREFIX in words[c]], [])
        self.assertNotIn(seg.PREFIX, self.m["description"])

    def test_the_workflow_is_the_managers_and_the_default_segment_starts_in_draft(self):
        self.assertEqual([s["state"] for s in self.wf["states"]], [seg.DRAFT, seg.ACTIVE, seg.PAUSED])
        moves = {(t["state"], t["next_state"]) for t in self.wf["transitions"]}
        self.assertEqual(moves, {(seg.DRAFT, seg.ACTIVE), (seg.ACTIVE, seg.PAUSED), (seg.PAUSED, seg.ACTIVE),
                                 (seg.ACTIVE, seg.DRAFT), (seg.PAUSED, seg.DRAFT)})
        self.assertEqual({t["allowed"] for t in self.wf["transitions"]}, {seg.MANAGER})
        self.assertEqual({s["allow_edit"] for s in self.wf["states"]}, {seg.MANAGER})
        acts = {(t["state"], t["action"]) for t in self.wf["transitions"]}
        self.assertEqual(len(acts), len(self.wf["transitions"]))          # no two steps leave a state by one action
        ids = {s["workflow_builder_id"] for s in self.wf["states"]} | {t["workflow_builder_id"] for t in self.wf["transitions"]}
        self.assertEqual(ids, {d["id"] for d in self.wf["workflow_data"]})
        rec = self.m["records"][0]
        self.assertEqual((rec["doctype"], rec["name"]), (seg.SEGMENT, "Lapsing regulars"))
        self.assertEqual(seg.filters_of(rec["values"], seg.datetime.date(2026, 12, 16)),
                         [["last_visit", "is", "set"], ["last_visit", "<=", "2026-10-17"], ["last_visit", ">=", "2026-06-19"], ["visits_365", ">=", 6]])

    def test_count_is_a_press_on_the_segment_for_the_manager(self):
        sub, act = self.m["extension_subscriptions"][0], self.m["desk_actions"][0]
        self.assertEqual((sub["key"], sub["point"], act["service"], act["record_type"], act["label"]),
                         ("count", "desk_action", "count", seg.SEGMENT, "Count"))
        self.assertEqual(set(act["roles"]), {seg.MANAGER, "System Manager"})
        self.assertTrue(sub["endpoint_url"].endswith("/seg/count"))
        self.assertEqual(self.m["allowed_urls"], [s["endpoint_url"] for s in self.m["extension_subscriptions"]])

    def test_what_they_buy_is_a_press_of_its_own_that_asks_for_a_store_the_person_may_see(self):
        sub, act = self.m["extension_subscriptions"][1], self.m["desk_actions"][1]
        self.assertEqual((sub["key"], act["service"], act["record_type"], act["label"], act["send_fields"]),
                         ("buys", "buys", seg.SEGMENT, "What they buy", "name"))        # a service of its own: Count keeps its consent
        self.assertTrue(sub["endpoint_url"].endswith("/seg/buys"))
        store, month = act["inputs"]
        self.assertEqual((store["fieldname"], store["fieldtype"], store["options"], store["reqd"]), ("store", "Link", "Warehouse", 1))
        self.assertEqual((month["fieldname"], month["options"].split("\n"), month["default"]), ("month", list(seg.MONTHS), seg.MONTHS[0]))
        b, line = self.f[seg.BOUGHT], self.f[f"{seg.BOUGHT} Line"]
        self.assertEqual((b["store"]["fieldtype"], b["store"]["options"]), ("Link", "Warehouse"))    # a person kept to a store reads its answers alone
        self.assertEqual((b["company"]["options"], b["company"]["fetch_from"]), ("Company", "store.company"))      # and one kept to a company
        self.assertEqual(b["segment"]["fieldtype"], "Data")               # a link would stop the segment's deletion
        self.assertEqual(set(line), {"item_group", "spent_year", "share_pct", "spent_month"})
        self.assertNotIn("customer", {f.get("options", "").lower() for f in [*b.values(), *line.values()]})
        perms = {p["role"]: p for p in self.types[seg.BOUGHT]["permissions"]}
        self.assertEqual((perms[seg.MANAGER]["read"], perms[seg.MANAGER]["write"], perms[seg.MANAGER]["create"]), (1, 0, 0))

    def test_an_updated_site_and_a_new_one_show_the_same_form(self):
        """An update puts a new field last on a form; this order puts it in its place."""
        order = {p["doc_type"]: json.loads(p["value"]) for p in self.m["property_setters"] if p["property"] == "field_order"}
        self.assertEqual(set(order), {seg.SEGMENT, seg.ACTIVITY, seg.MEMBER})
        for t, fields in order.items():
            self.assertEqual(fields, [f["fieldname"] for f in self.types[t]["fields"]])

    def test_the_three_loyalty_conditions_and_the_fields_they_read(self):
        s, act = self.f[seg.SEGMENT], self.f[seg.ACTIVITY]
        self.assertTrue({"loyalty_member", "by_points_expiring", "points_expire_days", "loyalty_levels"} <= set(s))
        self.assertEqual(s["loyalty_levels"]["options"], f"{seg.PREFIX} Level")
        self.assertEqual((self.f[f"{seg.PREFIX} Level"]["loyalty_level"]["options"], act["loyalty_level"]["options"]), ("Loyalty Level", "Loyalty Level"))
        self.assertTrue(set(seg.LOYALTY_FIELDS) <= set(act))
        self.assertEqual(self.f[seg.MEMBER]["points_expire_on"]["fieldtype"], "Date")
        self.assertEqual(self.f[seg.SETTINGS]["loyalty_read"]["fieldtype"], "Check")       # answers 0 on an updated site, is absent before

    def test_the_apps_user_reads_the_retailers_records_and_writes_only_its_own(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        self.assertEqual({d for d, r in rights if r == seg.INTEGRATION}, {"POS Invoice", "POS Profile", "Warehouse", "Customer", "System Settings", "Loyalty Journal", "Loyalty Level", "Loyalty Setup"})
        self.assertTrue(all(v == ["read"] for (d, r), v in rights.items() if r == seg.INTEGRATION))
        self.assertTrue(all(v == ["select"] for (d, r), v in rights.items() if r == seg.MANAGER))
        perms = {n: {p["role"]: p for p in d.get("permissions", [])} for n, d in self.types.items()}
        for t in (seg.ACTIVITY, seg.MEMBER):
            self.assertEqual((perms[t][seg.MANAGER]["write"], perms[t][seg.MANAGER]["create"]), (0, 0))
            self.assertEqual(perms[t][seg.MANAGER]["export"], 1)
        reg = self.m["registered_applications"][0]
        self.assertEqual((reg["reads_events"], len(reg["description"]) <= 140), (False, True))


if __name__ == "__main__":
    unittest.main()
