"""S95's manifest: the kit's copy of the site's checker takes it whole; what the app fills nobody types, and Duplicate never brings it; who may do what;
the app's user reads what the page says and writes its own plans alone; no code name is read by a person; its planning screen is marked."""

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

APP, PLANNER, READER, ADMIN = "PP MDP Integration", "PP MDP Planner", "PP MDP Reader", "System Manager"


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
        typed = {n: {k for k, x in f.items() if not x.get("read_only")} for n, f in self.f.items()}
        self.assertEqual(typed, {mdp.PLAN: {"plan_title", "sold_from", "last_day", "stores", "steps", "lines"}, mdp.STORE: {"store"}, mdp.STEP: {"from_date", "percent"},
                                 mdp.LINE: {"item", "starts_at", "own_1", "own_2", "own_3", "own_4"}})

    def test_duplicate_brings_what_was_typed_and_no_figure(self):
        for n, f in self.f.items():
            self.assertEqual([k for k, x in f.items() if x.get("read_only") and not x.get("no_copy") and not x.get("fetch_from")], [], n)

    def test_a_person_kept_to_some_stores_may_open_a_plan_that_names_others(self):
        self.assertEqual(self.f[mdp.STORE]["store"]["ignore_user_permissions"], 1)

    def test_who_may_do_what(self):
        look = {"read", "report", "export", "print"}
        self.assertEqual({p["role"]: {k for k, v in p.items() if v == 1} for p in self.d[mdp.PLAN]["permissions"]}, {ADMIN: look | {"write", "create", "delete"}, PLANNER: look | {"write", "create", "delete"}, READER: look, APP: {"read", "write"}})
        rights = {}
        for r in self.m["role_rights"]:
            rights.setdefault(r["role"], {})[r["doctype"]] = r["rights"]
        self.assertEqual({k for r in rights[APP].values() for k in r}, {"read"})                       # it writes on nothing of the retailer's
        self.assertFalse({"Customer", "Supplier", "Employee", "User"} & set(rights[APP]))
        self.assertEqual({a["label"]: a["roles"] for a in self.m["desk_actions"]}, {"Work out": [PLANNER], "Add lines": [PLANNER]})
        self.assertEqual({a["send_fields"] for a in self.m["desk_actions"]}, {"name"})

    def test_the_services_and_the_buttons_meet(self):
        self.assertEqual({s["endpoint_url"].split("/", 3)[3]: s["key"] for s in self.m["extension_subscriptions"]}, {k.lstrip("/"): v for k, v in app.ROUTES.items()})
        self.assertEqual(sorted(self.m["allowed_urls"]), sorted(s["endpoint_url"] for s in self.m["extension_subscriptions"]))

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        self.assertEqual({n for n in [*self.d, self.m["prefix"], APP, PLANNER, READER, *(r["name"] for r in self.m["registered_applications"])]} - set(words), set())
        self.assertFalse([v for v in words.values() if "PP " in v])
        self.assertNotIn("PP MDP", self.m["description"])
        self.assertEqual(words[mdp.PLAN], "Markdown plan")

    def test_its_planning_screen_is_marked(self):
        self.assertEqual(self.m["planning_screens"], [{"kind": "doctype", "name": mdp.PLAN}])


if __name__ == "__main__":
    unittest.main()
