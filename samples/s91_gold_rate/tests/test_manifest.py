"""S91's manifest: the kit's copy of the site's checker takes it whole; who may write what; the workflow and its condition; the
two checks as they arrive; the certified module; no code name is read by a person.

    python3 -m unittest discover -s samples/s91_gold_rate/tests -p 'test_*.py'
"""

import base64
import hashlib
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [HERE, SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import gold  # noqa: E402
import standin  # noqa: E402
from validate import validate  # noqa: E402

KEEPER, SVC, SM = "PP GLD Gold Rate Keeper", "PP GLD Integration", "System Manager"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        gold.use_prefix("PP GLD")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.fields = {n: {f["fieldname"]: f for f in d["fields"]} for n, d in self.types.items()}

    def may(self, dt, role, level=0):
        return {k for p in self.types[dt]["permissions"] if p["role"] == role and p.get("permlevel", 0) == level for k, v in p.items() if v and k not in ("role", "permlevel")}

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertLess(len(json.dumps(self.m)), 200_000)                            # the App library serves at most 256 KB, the module inside it

    def test_the_service_reads_and_writes_the_fields_it_names(self):
        rate, line = self.fields[gold.RATE], self.fields[f"{gold.PREFIX} Gold Rate Line"]
        self.assertEqual(standin.RATE - set(rate), {"name", "modified", "workflow_state"})
        self.assertEqual(standin.ROW - set(line), {"name", "idx"})
        self.assertLessEqual({"price_lists", "rounding_step", "rounding", "says"}, set(self.fields[gold.SETTINGS]))
        self.assertEqual({(f["dt"], f["fieldname"]) for f in self.m["custom_fields"]}, {("Item", gold.F_PURITY), ("Item", gold.F_MAKING)})
        self.assertEqual(self.fields[gold.SETTINGS]["rounding"]["options"].split("\n"), list(gold.ROUNDING))

    def test_what_the_app_worked_out_is_the_apps_alone(self):
        for dt, names in ((gold.RATE, standin.LEVEL1), (f"{gold.PREFIX} Gold Rate Line", {"checked_purity", "checked_rate", "last_rate", "items", "words"}), (gold.SETTINGS, {"says"})):
            self.assertEqual({n for n, f in self.fields[dt].items() if f.get("permlevel") == 1}, names)
            self.assertTrue(all(self.fields[dt][n]["read_only"] for n in names))
        self.assertEqual((self.may(gold.RATE, KEEPER, 1), self.may(gold.RATE, SM, 1), self.may(gold.RATE, SVC, 1)), ({"read"}, {"read"}, {"read", "write"}))
        self.assertNotIn("delete", self.may(gold.RATE, KEEPER) | self.may(gold.RATE, SM))
        self.assertNotIn("create", self.may(gold.RATE, SVC))

    def test_duplicate_brings_the_purities_and_nothing_else(self):
        for dt, kept in ((gold.RATE, {"rates"}), (f"{gold.PREFIX} Gold Rate Line", {"purity"})):
            self.assertEqual({n for n, f in self.fields[dt].items() if f["fieldtype"] not in ("Section Break", "Column Break") and not f.get("no_copy")}, kept)
        day = self.fields[gold.RATE]["day"]
        self.assertEqual((day["reqd"], day["set_only_once"], day["default"], self.types[gold.RATE]["autoname"]), (1, 1, "Today", "format:{day}"))

    def test_the_services_rights(self):
        self.assertEqual({(r["doctype"], *r["rights"]) for r in self.m["role_rights"] if r["role"] == SVC}, {("Item", "read"), ("Price List", "read"), ("Item Price", "read", "write", "create"), ("System Settings", "read")})
        self.assertEqual([r for r in self.m["role_rights"] if r["role"] != SVC], [])

    def test_the_workflow(self):
        flow, = self.m["workflows"]
        self.assertEqual({s["state"]: (s["allow_edit"], s["update_field"], s.get("update_value")) for s in flow["states"]},
                         {gold.DRAFT: (KEEPER, "confirmed_as", None), gold.CONFIRMED: (SVC, "confirmed_as", "Confirmed")})
        self.assertEqual([(t["state"], t["action"], t["next_state"], t["allowed"], t["allow_self_approval"], bool(t.get("condition"))) for t in flow["transitions"]],
                         [(gold.DRAFT, "PP GLD Confirm", gold.CONFIRMED, KEEPER, 1, True), (gold.CONFIRMED, "PP GLD Correct", gold.DRAFT, KEEPER, 1, False)])
        f = self.fields[gold.RATE]["confirmed_as"]
        self.assertEqual((f["hidden"], f["read_only"], f["no_copy"], f.get("permlevel", 0)), (1, 1, 1, 0))     # a person's step writes it: at level 1 the site would put it back
        ids = {x["id"] for x in flow["workflow_data"]}
        self.assertTrue({s["workflow_builder_id"] for s in flow["states"]} | {t["workflow_builder_id"] for t in flow["transitions"]} <= ids)

    def test_confirm_is_the_services_own_test(self):
        """The condition on the site and ``as_checked`` in the service say the same of the same record."""
        row = {"name": "1", "purity": "24K", "rate": 72.5, "checked_rate": 72.5, "checked_purity": "24K"}
        cases = [([row], 1), ([row], 0), ([row], 2), ([], 0), ([{**row, "rate": 72.51}], 1), ([{**row, "purity": "22K"}], 1), ([{**row, "rate": 0, "checked_rate": 0, "checked_purity": ""}], 0),
                 ([{**row, "rate": -1, "checked_rate": -1}], 1), ([row, {**row, "purity": "22K", "checked_purity": "22K"}], 2), ([row, row], 1), ([{**row, "rate": None, "checked_rate": None}], 1)]
        for rows, n in cases:
            rec = {"rates": rows, "checked_rows": n}
            self.assertEqual(bool(standin.condition(rec)), gold.as_checked(rec), (rows, n))

    def test_the_two_checks(self):
        ask, rule = self.m["extension_subscriptions"]
        self.assertEqual((ask["key"], ask["point"], ask["down_answer"], ask["sequence"], ask["timeout_seconds"]), ("gold", "check", "allow_and_flag", 5, 3))
        self.assertEqual((rule["transport"], rule["module"], rule["down_answer"], rule["sequence"]), ("wasm", "no_price", "ask", 10))
        self.assertLess(ask["sequence"], rule["sequence"])                           # online the cashier reads the reason, not the rule
        self.assertEqual(self.m["allowed_urls"], [ask["endpoint_url"]])

    def test_the_certified_module_is_the_one_carried(self):
        mod, = self.m["extension_modules"]
        raw = base64.b64decode(mod["wasm"])
        self.assertEqual((hashlib.sha256(raw).hexdigest(), mod["point"], mod["metered"], raw[:4]), (mod["sha256"], "check", True, b"\0asm"))
        self.assertEqual(len(base64.b64decode(mod["certificate"])), 64)
        self.assertEqual({mod["partner_name"], self.m["extension_subscriptions"][1]["partner_name"]}, {"PP GLD"})      # the app's own name: another app's module installs beside it
        with open(os.path.join(SAMPLE, "module", "samples", "samples.json"), encoding="utf-8") as f:
            samples = json.load(f)["samples"]
        for s in samples:                                                            # the rule by hand, on every case the module was admitted with
            bad = [ln for ln in json.loads(s["input"])["lines"] if not any(ln[k] for k in ("rate_minor", "discount_minor", "is_free_item", "promo_qty_milli"))]
            said = json.loads(s["expected"])
            self.assertEqual(said["verdict"], "refuse" if bad else "allow", s["id"])
            self.assertLessEqual(len(said.get("reason", "")), 140)

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        self.assertEqual(words["PP GLD"], self.m["title"])
        flow, = self.m["workflows"]
        named = {*self.types, KEEPER, SVC, *(r["name"] for r in self.m["registered_applications"]), *(s["state"] for s in flow["states"]), *(t["action"] for t in flow["transitions"])}
        self.assertLessEqual(named, set(words))
        said = [self.m["description"], *words.values(), *(d.get("description", "") for d in self.types.values()), *(f.get("description", "") + f.get("label", "") for t in self.fields.values() for f in t.values()),
                *(f["label"] + f["description"] for f in self.m["custom_fields"]), *(s["label"] for s in self.m["extension_subscriptions"]), flow["transitions"][0]["condition_words"]]
        self.assertFalse([s for s in said if "PP GLD" in s])
        self.assertLessEqual(len(self.m["registered_applications"][0]["description"]), 140)
        self.assertEqual({p["doc_type"] for p in self.m["property_setters"] if p["property"] == "documentation"}, {d for d, t in self.types.items() if not t.get("istable")})


if __name__ == "__main__":
    unittest.main()
