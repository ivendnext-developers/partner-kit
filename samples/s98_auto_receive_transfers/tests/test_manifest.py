"""S98's manifest: the kit's copies of the site's checker and of the install's refusals take it whole; the service reads only fields that are there and asks for the
rights it uses; every ending has its mark; what only the app may do is the app's; and no code name is read by a person."""

import json
import os
import re
import sys
import unittest

import standin  # noqa: I001
import app
import atr

sys.path.insert(0, os.path.join(standin.KIT, "tools", "manifest"))
from site_rules import refusals  # noqa: E402
from validate import validate  # noqa: E402

M = standin.MANIFEST
P = M["prefix"]
OWN = lambda s: s[len(P) + 1:]                                                                      # noqa: E731


class ManifestTest(unittest.TestCase):
    def setUp(self):
        atr.use_prefix(P)
        self.d = {d["name"]: d for d in M["doctypes"]}
        self.f = {n: {x["fieldname"]: x for x in d["fields"] if "Break" not in x["fieldtype"]} for n, d in self.d.items()}
        self.w = M["workflows"][0]

    def test_the_site_takes_it(self):
        self.assertEqual((validate(M), refusals(M)), ([], []))
        self.assertEqual((M["title"], "planning_screens" in M, M["allowed_urls"]), ("Auto-receive transfers", False, []))

    def test_an_earlier_release_refuses_it_whole(self):
        """26.12.0 would install a step kept for the app and then refuse every save that brings a record there. Nothing else here is new to it, so one field names a record type that came with 27.1.0."""
        f = self.f[atr.RECORD]["needs_release"]
        self.assertEqual((f["fieldtype"], f["options"], f["hidden"], f["read_only"]), ("Link", "Retail System Check", 1, 1))

    def test_the_service_reads_and_writes_only_fields_that_are_there(self):
        own = self.f[atr.RECORD]
        self.assertLessEqual({x for x in app.RECORD}, set(own) | {"name", "owner"})
        s = standin.Standin()
        s.on(standin.KEENE)
        s.ship([{"item": "rake", "qty": 1}])
        s.after[("POST", app.ENTRY)] = lambda: s.by_hand(s.receipts and next(iter(s.t[atr.RECORD])), race=True)
        s.no_cancel = "no"
        s.work()
        rec = next(iter(s.t[atr.RECORD].values()))
        self.assertLessEqual(set(rec), set(own) | {"name", "owner", "creation", "workflow_state"})
        self.assertEqual(set(rec["goods"][0]), set(self.f[atr.LINE]))
        self.assertEqual(set(rec["told"][0]), set(self.f[atr.PERSON]))
        store = {c["fieldname"]: c for c in M["custom_fields"]}
        self.assertLessEqual({atr.HOURS, atr.START, atr.TELL}, set(store))
        self.assertEqual({c["dt"] for c in M["custom_fields"]}, {"Warehouse"})

    def test_a_store_that_is_switched_on_asks_for_the_other_two(self):
        store = {c["fieldname"]: c for c in M["custom_fields"]}
        self.assertEqual([store[x].get("mandatory_depends_on") for x in (atr.HOURS, atr.START, atr.TELL)], [None] + [f"eval:doc.{atr.HOURS}"] * 2)

    def test_the_rights_it_asks_for_and_no_customer(self):
        rights = {r["doctype"]: r["rights"] for r in M["role_rights"]}
        self.assertEqual({r["role"] for r in M["role_rights"]}, {atr.ROLE})
        self.assertEqual(rights, {app.ENTRY: ["read", "write", "create", "submit", "cancel"], app.BUNDLE: ["read", "write", "create", "submit", "cancel"], "Warehouse": ["read"], app.REQUEST: ["read"], app.COUNT: ["read"],
                                  "System Settings": ["read"]})

    def test_who_may_do_what_on_the_record(self):
        of = {p["role"]: {k for k, v in p.items() if v == 1} for p in self.d[atr.RECORD]["permissions"]}
        self.assertEqual(of[atr.ROLE], {"read", "write", "create"})
        self.assertEqual({r for r, on in of.items() if "write" in on}, {"Retail Manager", "Stock Manager", atr.ROLE})
        self.assertEqual({r for r, on in of.items() if "create" in on}, {atr.ROLE})
        typed = {n for n, x in self.f[atr.RECORD].items() if not x.get("read_only")}
        self.assertEqual(typed, {"note"})                                                           # a person types the note and nothing else

    def test_the_steps(self):
        steps = {(OWN(t["state"]), OWN(t["action"]), OWN(t["next_state"]), t["allowed"]) for t in self.w["transitions"]}
        self.assertEqual(steps, {("Receiving", "Received", "To check", atr.ROLE), ("Receiving", "Leave to the store", "Left to the store", atr.ROLE), ("To check", "All arrived", "Checked", "Retail Manager"),
                                 ("To check", "All arrived", "Checked", "Stock Manager"), ("To check", "Something is missing or wrong", "Missing or wrong", "Retail Manager"),
                                 ("Checked", "Something is missing or wrong", "Missing or wrong", "Retail Manager"), ("Missing or wrong", "All arrived", "Checked", "Retail Manager"), ("Missing or wrong", "Stock corrected", "Corrected", "Stock Manager"),
                                 *((s, "Note the canceled receipt", "Receipt canceled", atr.ROLE) for s in ("To check", "Checked", "Missing or wrong", "Corrected")),
                                 *((s, "Note the receipt by hand", "Received by hand", atr.ROLE) for s in ("Left to the store", "Receipt canceled"))})
        for t in self.w["transitions"]:                                                              # the Administrator holds every role: the app's own steps are kept for its user
            self.assertEqual(t.get("condition"), "by_the_app" if t["allowed"] == atr.ROLE else None)

    def test_every_ending_has_its_mark_and_no_other_state_has_one(self):
        marks = {OWN(s["state"]): (s["update_field"], s.get("update_value")) for s in self.w["states"]}
        self.assertEqual(marks, {n: ("finished_as", None if n in ("Receiving", "To check", "Missing or wrong") else n) for n in marks})
        self.assertEqual(len(marks), 8)
        self.assertEqual({OWN(s["state"]): s["allow_edit"] for s in self.w["states"]}, {"Receiving": atr.ROLE, "To check": "Retail Manager", "Left to the store": atr.ROLE, "Checked": "Retail Manager", "Missing or wrong": "Stock Manager",
                                                                                    "Corrected": atr.ROLE, "Receipt canceled": atr.ROLE, "Received by hand": atr.ROLE})       # who can type the note is who is asked for it
        self.assertEqual((self.f[atr.RECORD]["finished_as"]["hidden"], self.f[atr.RECORD]["finished_as"]["no_copy"]), (1, 1))

    def test_missing_says_what(self):
        r = M["save_rules"][0]
        self.assertEqual((r["kind"], r["field"], r["conditions"]), ("required_when", "note", [{"field": "workflow_state", "operator": "=", "value": atr.state("Missing or wrong")}]))

    def test_who_is_told_of_what_by_mail_and_by_the_bell_apart(self):
        """In one record of both, a site with no outgoing e-mail account loses the bell with the mail."""
        by: dict = {}
        for n in M["notifications"]:
            name, _, way = n["name"].rpartition(" (")
            by.setdefault(OWN(name), {})[way] = n
            self.assertEqual(n["channel"], {"e-mail)": "Email", "bell)": "System Notification"}[way])
        for pair in by.values():
            a, b = pair["e-mail)"], pair["bell)"]
            self.assertEqual({k: v for k, v in a.items() if k not in ("name", "channel")}, {k: v for k, v in b.items() if k not in ("name", "channel")})
        to = {n: [next(iter(r.values())) for r in p["bell)"]["recipients"]] for n, p in by.items()}
        self.assertEqual(to, {"Transfer received automatically": ["user,told"], "Transfer left to the store": ["user,told", "Stock Manager"], "Transfer whose receipt was canceled": ["user,told", "Stock Manager"], "Transfer whose stock is wrong": ["user,told", "Stock Manager"],
                              "Transfer with something missing or wrong": ["Stock Manager"], "Transfer all arrived with a note": ["Stock Manager"], "Transfer nobody has answered": ["Stock Manager"]})
        when = {n: tuple(p["bell)"].get(k) for k in ("event", "value_changed", "datetime_changed", "minutes_offset", "condition")) for n, p in by.items()}
        moved = lambda s, more="": ("Value Change", "workflow_state", None, None, f'doc.workflow_state == "{atr.state(s)}"{more}')       # noqa: E731
        self.assertEqual(when, {"Transfer received automatically": moved("To check", " and not doc.undo_owed"), "Transfer left to the store": moved("Left to the store"), "Transfer whose receipt was canceled": moved("Receipt canceled"),
                                "Transfer whose stock is wrong": ("Value Change", "undo_owed", None, None, "doc.undo_owed"), "Transfer with something missing or wrong": moved("Missing or wrong"), "Transfer all arrived with a note": moved("Checked", " and doc.note"),
                                "Transfer nobody has answered": ("Minutes After", None, "received_on", 2880, "not doc.finished_as")})
        self.assertFalse([n["name"] for n in M["notifications"] if atr.state("Receiving") in (n.get("condition") or "") or n["event"] == "New"])     # nobody is told of a shipment still being received

    def test_no_code_name_is_read_by_a_person(self):
        words = M["translations"][0]["words"]
        shown = {*self.d, atr.ROLE, *(r["name"] for r in M["registered_applications"]), *(s["state"] for s in self.w["states"]), *(t["action"] for t in self.w["transitions"]), *(n["name"] for n in M["notifications"]), P}
        self.assertEqual(shown - set(words), set())
        said = [x.get(k, "") for x in [*(x for d in self.d.values() for x in d["fields"]), *M["custom_fields"]] for k in ("label", "description")]
        said += [r["message"] for r in M["save_rules"]] + [M["description"]] + list(words.values()) + [n[k] for n in M["notifications"] for k in ("subject", "message")]
        said += [getattr(atr, k) for k in ("PICKED", "COUNTED", "COUNTED_ROAD", "MOVED", "INEXACT", "SILENT", "REFUSED", "BY_HAND", "FIRST_BY_HAND", "DIFFERENT", "COUNTED_AFTER", "CANCELED", "CANCELED_AND_RECEIVED", "STUCK_TWICE", "STUCK_DIFFERENT", "STUCK_COUNTED")]
        self.assertFalse([x for x in said if re.search(r"\bATR\b", x)])

    def test_the_picture_of_the_steps_is_whole(self):
        ids = {x["id"] for x in self.w["workflow_data"]}
        self.assertLessEqual({s["workflow_builder_id"] for s in self.w["states"]} | {t["workflow_builder_id"] for t in self.w["transitions"]}, ids)
        at = [(x["position"]["x"], x["position"]["y"]) for x in self.w["workflow_data"] if x["type"] != "transition"]
        self.assertEqual(len(at), len(set(at)))                                                    # no box lies on another

    def test_the_package_names_its_files(self):
        with open(os.path.join(standin.SAMPLE, "app.json"), encoding="utf-8") as f:
            a = json.load(f)
        for p in a["package"]:
            self.assertTrue(os.path.exists(os.path.join(standin.KIT, p)), p)
        self.assertEqual((a["schedule"], a["timeout"]), ({"pass": "rate(15 minutes)"}, 900))


if __name__ == "__main__":
    unittest.main()
