"""S95's manifest: the kit's copy of the site's checker takes it whole; what the app fills nobody types, and Duplicate never brings it; who may do what;
the app's user reads what the page says and writes on its own records and on promotions alone; no code name is read by a person; its planning screen is
marked; no step of the workflow goes round a check."""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(SAMPLE, "service"), SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import app  # noqa: E402
import mdp  # noqa: E402
from site_rules import refusals  # noqa: E402
from validate import validate  # noqa: E402

APP, PLANNER, APPROVER, READER, STORE, ADMIN = "PP MDP Integration", "PP MDP Planner", "PP MDP Approver", "PP MDP Reader", "PP MDP Notice Reader", "System Manager"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        mdp.use_prefix("PP MDP")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.d = {d["name"]: d for d in self.m["doctypes"]}
        self.f = {n: {x["fieldname"]: x for x in d["fields"] if "Break" not in x["fieldtype"]} for n, d in self.d.items()}

    def test_the_kits_copy_of_the_sites_checker_and_the_install_rules_take_it(self):
        self.assertEqual((validate(self.m), refusals(self.m)), ([], []))
        self.assertEqual((self.m["app"], self.m["prefix"], self.m["title"]), ("pp_mdp", mdp.PREFIX, "Season markdown plan"))

    def test_what_a_person_types_and_nothing_else(self):
        typed = {n: t for n, f in self.f.items() if (t := {k for k, x in f.items() if not x.get("read_only")})}          # a notice is the service's alone
        self.assertEqual(typed, {mdp.PLAN: {"plan_title", "sold_from", "last_day", "stores", "steps", "lines"}, mdp.STORE: {"store"}, mdp.STEP: {"from_date", "percent"},
                                 mdp.LINE: {"item", "starts_at", "own_1", "own_2", "own_3", "own_4"}})

    def test_duplicate_brings_what_was_typed_and_no_figure(self):
        self.assertEqual({p["role"] for p in self.d[mdp.NOTICE]["permissions"] if p.get("create")}, {APP})            # nobody can duplicate a notice
        for n, f in self.f.items():
            if n in (mdp.NOTICE, mdp.NOTICE_LINE):
                continue
            self.assertEqual([k for k, x in f.items() if x.get("read_only") and not x.get("no_copy") and not x.get("fetch_from")], [], n)

    def test_a_person_kept_to_some_stores_may_open_a_plan_that_names_others(self):
        self.assertEqual(self.f[mdp.STORE]["store"]["ignore_user_permissions"], 1)
        self.assertNotIn("ignore_user_permissions", self.f[mdp.NOTICE]["store"])              # and no notice of another store

    def test_the_stores_e_mail_address_can_be_typed(self):
        """iVendNext hides *Email Address* on a warehouse, and each store's notice goes there."""
        self.assertIn(("Warehouse", "email_id", "hidden", "0"), [(p["doc_type"], p.get("field_name"), p["property"], p["value"]) for p in self.m["property_setters"]])

    def test_a_notice_prints_as_the_list_a_store_walks_the_floor_with(self):
        self.assertIn((mdp.NOTICE, "default_print_format", "PP MDP Store notice"), [(p["doc_type"], p["property"], p["value"]) for p in self.m["property_setters"]])

    def test_who_may_do_what(self):
        look = {"read", "report", "export", "print"}
        self.assertEqual({p["role"]: {k for k, v in p.items() if v == 1} for p in self.d[mdp.PLAN]["permissions"]}, {ADMIN: look | {"write", "create", "delete"}, PLANNER: look | {"write", "create", "delete"}, APPROVER: look | {"write"}, READER: look, APP: {"read", "write"}})
        self.assertEqual({p["role"]: {k for k, v in p.items() if v == 1} for p in self.d[mdp.NOTICE]["permissions"]}, {ADMIN: look | {"delete"}, PLANNER: look, APPROVER: look, READER: look, STORE: look, APP: {"read", "write", "create"}})          # a store reads its notice, and no plan with its costs
        rights = {}
        for r in self.m["role_rights"]:
            rights.setdefault(r["role"], {})[r["doctype"]] = r["rights"]
        self.assertEqual(rights[APP].pop("Promotion Bonus Buys Master"), ["read", "create", "write"])      # the one record of the retailer's it writes on
        self.assertEqual({k for r in rights[APP].values() for k in r}, {"read"})
        self.assertFalse({"Customer", "Supplier", "Employee", "User"} & set(rights[APP]))
        self.assertEqual({a["label"]: a["roles"] for a in self.m["desk_actions"]}, {"Work out": [PLANNER], "Add lines": [PLANNER], "Send for approval": [PLANNER]})
        self.assertEqual({a["send_fields"] for a in self.m["desk_actions"]}, {"name"})

    def test_send_for_approval_is_offered_until_the_yes_and_never_after_it(self):
        """At the draft and at any step of the retailer's before the yes; not while it waits for the approver, and never once a plan is approved, stopped or ended, whatever step of theirs it stands at."""
        send = next(a for a in self.m["desk_actions"] if a["label"] == "Send for approval")
        self.assertLessEqual(len(send["conditions"]), 3)                                    # a site takes no more
        holds = {"is not set": lambda v, _w: not v, "!=": lambda v, w: (v or "") != w}
        on = lambda state, stage: all(holds[c["operator"]]({"workflow_state": state, "stage": stage}[c["field"]], c.get("value")) for c in send["conditions"])      # noqa: E731
        self.assertEqual([on(s, "") for s in (mdp.DRAFT, "Finance checked", mdp.WAITING)], [True, True, False])
        self.assertEqual({k for k in app.STAGED for s in (mdp.APPROVED, mdp.STOPPED, mdp.ENDED, "Filed") if on(s, k)}, set())

    def test_a_steps_figures_fit_the_table(self):
        """Measured in Desk on release 26.12.0: the table has 716 pixels for its columns in a window of 1440, and in one of 1280 the first 628 show without a scroll, 71 of them the tick and the
        number. The widest text of each column, with its margins of 17: a date 91; the heading At this step's prices 138; $ 17,510,800.00 113; $9,999,999.99 under 147; 166 lines, 124,350 units 160."""
        wide = {f["fieldname"]: int(f.get("width") or {1: 60, 2: 100, 3: 140}[f["columns"]]) for f in self.d[mdp.STEP]["fields"] if f.get("in_list_view")}
        self.assertLessEqual(sum(wide.values()), 716)
        self.assertLessEqual(71 + sum(w for f, w in wide.items() if f != "below_cost"), 628)
        need = {"from_date": 91, "percent": 60, "stock_value": 138, "taken_off": 113, "against_cost": 147, "below_cost": 160}
        self.assertEqual({f: w for f, w in wide.items() if w < need[f]}, {})

    def test_who_is_told_by_mail_is_told_by_the_bell_apart(self):
        """In one record of both, a site with no outgoing e-mail account loses the bell with the mail. Neither half has the name 0.2.2 gave the two in one:
        an update can change neither its channel nor its mark for the bell, and switches off a record that the new version does not name."""
        by = {n["name"]: n for n in self.m["notifications"]}
        self.assertEqual({n: x["channel"] for n, x in by.items()}, {"PP MDP Plan to approve (bell)": "System Notification", "PP MDP Plan to approve (e-mail)": "Email", "PP MDP Plan not on the tills (bell)": "System Notification",
                                                                    "PP MDP Plan not on the tills (e-mail)": "Email", "PP MDP Store notice": "Email"})       # a store's address is no user
        self.assertFalse([n for n, x in by.items() if x.get("send_system_notification")])
        for n in ("PP MDP Plan to approve", "PP MDP Plan not on the tills"):
            a, b = ({k: v for k, v in by[x].items() if k not in ("name", "channel")} for x in (f"{n} (bell)", f"{n} (e-mail)"))
            self.assertEqual(a, b)

    def test_what_a_store_reads_of_goods_brought_back_holds_on_both_releases(self):
        help_ = self.f[mdp.NOTICE]["till_help"]["default"]
        self.assertNotIn("offers the full ticket price", help_)                                       # untrue from 27.1.0: it can be
        self.assertIn("it can be the full ticket price, even while the markdown runs", help_)

    def test_the_services_and_the_buttons_meet(self):
        self.assertEqual({s["endpoint_url"].split("/", 3)[3]: s["key"] for s in self.m["extension_subscriptions"]}, {k.lstrip("/"): v for k, v in app.ROUTES.items()})
        self.assertEqual(sorted(self.m["allowed_urls"]), sorted(s["endpoint_url"] for s in self.m["extension_subscriptions"]))

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        self.assertEqual({n for n in [*self.d, self.m["prefix"], APP, PLANNER, APPROVER, READER, STORE, *(x["name"] for k in ("notifications", "number_cards", "print_formats") for x in self.m[k]), *(x[k] for k in ("state",) for x in self.m["workflows"][0]["states"]), *(t["action"] for t in self.m["workflows"][0]["transitions"]), *(r["name"] for r in self.m["registered_applications"])]} - set(words), set())
        self.assertFalse([v for v in words.values() if "PP " in v])
        self.assertNotIn("PP MDP", self.m["description"])
        self.assertEqual(words[mdp.PLAN], "Markdown plan")

    def test_its_planning_screen_is_marked(self):
        says = {s["name"]: s.pop("says", "") for s in self.m["planning_screens"]}
        self.assertTrue(all(0 < len(says[s["name"]]) <= 75 for s in self.m["planning_screens"] if not s.get("set_up")))      # what its box says it is for
        for t in self.m["translations"][1:]:                 # and in the languages the till speaks
            self.assertEqual(set(t["words"]), {v for v in says.values() if v} | {s["line"]["text"] for s in self.m["planning_screens"] if s.get("line")}, t["language"])
        self.assertEqual([t["language"] for t in self.m["translations"]], ["en", "es", "fr", "ar"])
        self.assertEqual(self.m["planning_screens"], [{"kind": "doctype", "name": mdp.PLAN, "line": {"number_card": "PP MDP Plans to approve", "text": "Markdown plans to approve: {0}"}}])
        self.assertEqual([(c["name"], c["filters"]) for c in self.m["number_cards"]], [("PP MDP Plans to approve", [["workflow_state", "=", mdp.WAITING]])])

    def test_no_step_goes_round_a_check(self):
        steps = self.m["workflows"][0]["transitions"]
        to = lambda s: {(t["allowed"], t.get("condition", "")) for t in steps if t["next_state"] == s}      # noqa: E731
        self.assertEqual(to(mdp.APPROVED), {(APPROVER, "doc.checked")})
        ours = {t["next_state"]: t["condition"] for t in steps if t["allowed"] == APP}
        self.assertEqual(set(ours), {mdp.WAITING, mdp.ENDED})
        for state, word in ((mdp.WAITING, "Send"), (mdp.ENDED, "End")):                          # the Administrator holds every role, the app's too
            self.assertTrue(ours[state].startswith(f'doc.own_step == "{word}" and (doc.modified_by or "").lower().endswith(("@integration.example"'))
        self.assertEqual({s["state"]: s.get("update_value") for s in self.m["workflows"][0]["states"] if "update_field" in s}, {mdp.DRAFT: None, mdp.APPROVED: mdp.ASKS, mdp.STOPPED: mdp.STOP})
        self.assertEqual({s["allow_edit"] for s in self.m["workflows"][0]["states"] if s["state"] != mdp.DRAFT}, {APP})      # past the draft the form is read-only


if __name__ == "__main__":
    unittest.main()
