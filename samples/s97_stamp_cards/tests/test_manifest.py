"""S97's manifest: the kit's copies of the site's checker and of the install's refusals take it whole; what is locked while a campaign runs; who may do what; the
app's user reads the records the service names and no customer; no code name is read by a person; and no planning screen, since a rule the till applies is none."""

import json
import os
import re
import sys
import unittest

import standin  # noqa: I001
import app
import retailer
import stc

sys.path.insert(0, os.path.join(standin.KIT, "tools", "manifest"))
from site_rules import refusals  # noqa: E402
from validate import validate  # noqa: E402

SERVICE, MANAGER, ADMIN = "PP STC Integration", "PP STC Manager", "System Manager"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(standin.SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.d = {d["name"]: d for d in self.m["doctypes"]}
        self.f = {n: {x["fieldname"]: x for x in d["fields"] if "Break" not in x["fieldtype"]} for n, d in self.d.items()}

    def test_the_site_takes_it(self):
        self.assertEqual((validate(self.m), refusals(self.m)), ([], []))
        self.assertEqual((self.m["app"], self.m["title"], "planning_screens" in self.m), ("pp_stc", "Stamp cards", False))

    def test_the_service_reads_only_fields_the_records_have(self):
        steps = {f"steps.{x}" for x in self.f[stc.STEP]}
        for asked, held in ((retailer.CAMPAIGN_ROW, set(self.f[stc.CAMPAIGN]) | steps), (retailer.CARD, set(self.f[stc.CARD]))):
            self.assertLessEqual({x.split(" as ")[0] for x in asked}, held | {"name", "modified"})
        self.assertFalse({"customer_name", "mobile_no", "email_id", "till_phone", "till_email"} & set(retailer.CARD))

    def test_what_is_asked_of_a_till_sale_is_what_the_card_tells_the_retailer(self):
        """The whole list, written out: a field more is a new thing said to every retailer, on the card and in the guide."""
        self.assertEqual(retailer.READS["POS Invoice"], {
            "name", "docstatus", "company", "customer", "pos_profile", "posting_date", "posting_time", "base_grand_total", "base_rounded_total", "base_net_total", "base_discount_amount",
            "apply_discount_on", "total_qty", "is_return", "return_against", "transaction_mode", "custom_pos_recall_reference", "custom_deliver_against", "custom_mpos_sale_ref",
            "custom_coupons.coupon_name", "custom_coupons.item_row_reference", "custom_coupons.discount_amount", "items.name", "items.idx", "items.item_code", "items.item_group", "items.qty", "items.base_amount",
            "items.pos_invoice_item"})

    def test_what_the_till_and_the_service_say_of_a_choice_is_one_text(self):
        f = self.f[stc.CAMPAIGN]
        self.assertEqual((f["count_by"]["options"].split("\n"), f["goods_are"]["options"].split("\n")), ([stc.SPENT, stc.UNITS], [stc.ALL_BUT, stc.ONLY]))

    def test_the_rule_is_locked_while_it_runs_and_its_days_tills_and_groups_are_not(self):
        lock = next(r for r in self.m["save_rules"] if r["kind"] == "locked_in_state")
        self.assertEqual(lock["states"], ["PP STC Running"])
        typed = {n for n, x in self.f[stc.CAMPAIGN].items() if not x.get("read_only")}
        self.assertEqual(typed - set(lock["locked_fields"]), {"title", "collect_until", "swap_until", "tills", "customer_groups", "steps"})
        self.assertLessEqual(set(lock["locked_fields"]), typed)                             # never a field the site fills itself, or Pause would be refused
        held = {n for n, x in self.f[stc.CAMPAIGN].items() if x.get("read_only_depends_on") == "eval:doc.giving==1"}
        self.assertEqual(held, {*lock["locked_fields"], "steps"} - {"company"})                           # a step's code is the coupon's own, copied at each save: the form holds the steps, no lock
        self.assertTrue(self.f[stc.STEP]["coupon_code"]["read_only"])
        self.assertNotIn("read_only_depends_on", self.f[stc.CAMPAIGN]["company"])           # with the last till taken off it is asked for, and the rule then says to pause first

    def test_no_company_is_filled_in_and_none_is_asked_for_beside_the_tills(self):
        c, s = self.f[stc.CAMPAIGN]["company"], self.f[stc.STEP]
        self.assertTrue(c["default"].startswith(":"))                                       # Desk then fills in nothing: a group's default is often its other company
        self.assertEqual((c["depends_on"], c["mandatory_depends_on"], c.get("reqd")), ("eval:doc.tills==''", "eval:doc.tills==''", None))
        self.assertFalse([n for n, x in s.items() if x.get("reqd")])                        # Tab leaves an empty line under Steps: it stops no save
        for n in ("sec_wait", "sec_start"):
            self.assertEqual(next(x for x in self.d[stc.CAMPAIGN]["fields"] if x["fieldname"] == n)["depends_on"], "eval:doc.giving==0 && doc.creation")

    def test_the_days_between_are_counted_before_they_are_judged(self):
        """Rules of one place run by their names, so *collects forwards* would judge the days of the save before."""
        at = {r["field"]: r["sequence"] for r in self.m["save_rules"] if r["kind"] == "derived"}
        self.assertEqual({r["field"]: at[r["field"]] < r["sequence"] for r in self.m["save_rules"] if r["kind"] == "threshold" and r["field"] in at},
                         {"pp_stc_days_to_collect": True, "pp_stc_days_to_swap": True})

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        w = self.m["workflows"][0]
        shown = {*self.d, MANAGER, SERVICE, *(r["name"] for k in ("registered_applications", "print_formats", "reports") for r in self.m[k]), *(s["state"] for s in w["states"]), *(t["action"] for t in w["transitions"])}
        self.assertEqual(shown - set(words), set())
        self.assertFalse([v for v in words.values() if "STC" in v])
        self.assertFalse([x["html"] for x in self.m["print_formats"] if "STC" in x["html"] or "workflow_state" in x["html"] or "letter_head" in x["html"]])      # a letterhead prints the record type's own name, and the company the site filled in
        said = [x.get(k, "") for d in self.d.values() for x in d["fields"] for k in ("label", "description")] + [r.get("message", "") for r in self.m["save_rules"]] + [self.m["description"]]
        self.assertFalse([x for x in said if "STC" in x])

    def test_each_step_of_the_campaign_writes_the_tick_the_service_reads(self):
        w = self.m["workflows"][0]
        self.assertEqual({s["state"]: (s["update_field"], s["update_value"]) for s in w["states"]},
                         {"PP STC Draft": ("giving", "0"), "PP STC Running": ("giving", "1"), "PP STC Paused": ("giving", "0")})
        n = len(self.m["prefix"]) + 1                       # a copy of the sample has a prefix of its own
        self.assertEqual({(t["state"][n:], t["action"][n:], t["next_state"][n:]) for t in w["transitions"]},
                         {("Draft", "Start", "Running"), ("Running", "Pause", "Paused"), ("Paused", "Resume", "Running")})
        self.assertEqual((self.f[stc.CAMPAIGN]["giving"]["read_only"], self.f[stc.CAMPAIGN]["giving"]["no_copy"]), (1, 1))      # Duplicate never brings a running campaign
        for name in ("stc.py", "service/app.py", "service/retailer.py"):                    # the service knows no step by its name, so a retailer's own is no riddle to it
            with open(os.path.join(standin.SAMPLE, name), encoding="utf-8") as f:
                self.assertIsNone(re.search(r"workflow_state|[\"'](Running|Paused|Draft)[\"']", f.read()), name)

    def test_who_may_do_what(self):
        of = lambda n: {p["role"]: {k for k, v in p.items() if v == 1} for p in self.d[n]["permissions"]}      # noqa: E731
        self.assertEqual(of(stc.CAMPAIGN)[SERVICE], {"read"})
        self.assertEqual(of(stc.CARD), {ADMIN: {"read", "delete", "report", "export", "print"}, MANAGER: {"read", "report", "export", "print"}, SERVICE: {"read", "write", "create"}})
        rights = {}
        for r in self.m["role_rights"]:
            rights.setdefault(r["role"], {})[r["doctype"]] = r["rights"]
        self.assertEqual(rights[SERVICE], {t: ["read"] for t in retailer.READS})              # no Customer, no Item, and nothing of the retailer's is written
        pickers = {x["options"] for f in self.f.values() for x in f.values() if x["fieldtype"] == "Link" and not x["options"].startswith("PP STC")}
        self.assertEqual(set(rights[MANAGER]), pickers - {"Retail Setting"})                 # hidden: the site itself copies the stores' limit from it
        self.assertTrue(self.f[stc.CARD_TILL]["limit_from"]["hidden"])
        self.assertEqual(rights[MANAGER].pop("Coupon"), ["read"])                             # its name is copied onto the step
        self.assertEqual({k for r in rights[MANAGER].values() for k in r}, {"select"})

    def test_the_addresses_are_the_services_own(self):
        urls = [*(s["endpoint_url"] for s in self.m["extension_subscriptions"]), *(k["endpoint_url"] for k in self.m["remote_keys"])]
        self.assertEqual(sorted(urls), sorted(self.m["allowed_urls"]))
        self.assertEqual({"/" + u.split("/", 3)[3] for u in urls}, set(app.ROUTES))
        self.assertEqual([s["down_answer"] for s in self.m["extension_subscriptions"] if s["point"] == "check"], ["allow_and_flag"])


if __name__ == "__main__":
    unittest.main()
