"""S65's manifest: the four records and their tables; the two fields on the retailer's records (a reason's pick-up tick,
a store's treasury limit); since 0.2 the people's own steps (closing a safe day, handing a banking over) with their
checks as the steps' conditions, and treasury's reviews a condition on the store manager's Accept; the locks; five buttons each sending only the record's name; the reads the app's role is
given; nobody but a System Manager deletes; the addresses the service's.

    python3 -m unittest discover -s samples/s65_cash_office/tests -p 'test_*.py'
"""

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(os.path.dirname(ROOT))
MANIFEST = os.path.join(ROOT, "manifest.json")
P, INT = "PP COF", "PP COF Integration"
LISTED_LABELS = (("safe", "Cash office safe"), ("banking", "Cash office banking"), ("audit", "Cash office audit"))


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(MANIFEST) as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.flows = {w["document_type"]: w for w in self.m["workflows"]}

    def fields(self, name):
        return {f["fieldname"]: f for f in self.types[f"{P} {name}"]["fields"]}

    def test_the_kits_checker_and_the_sites_install_rules_pass_it(self):
        for tool in ("tools/manifest/validate.py", "tools/manifest/site_rules.py"):
            r = subprocess.run([sys.executable, os.path.join(KIT, tool), MANIFEST], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, tool + r.stdout + r.stderr)

    def test_four_records_and_their_tables(self):
        self.assertEqual(sorted(self.types), sorted(f"{P} {n}" for n in (
            "Safe Day", "Safe Line", "Method Total", "Banking", "Banking Note", "Cash Audit", "Audit Line",
            "Variance Review", "Expense Line", "Cash Limit Alert", "Alert Person")))
        self.assertEqual(self.fields("Safe Day")["expense_lines"]["options"], f"{P} Expense Line")   # 0.2
        self.assertEqual(self.fields("Safe Day")["lines"]["options"], f"{P} Safe Line")
        self.assertEqual(self.fields("Banking")["safe_day"]["options"], f"{P} Safe Day")
        self.assertEqual(self.fields("Variance Review")["close"]["options"], "POS Closing Entry")
        # the schedule is Auto Repeat's, switched on as Customize Form does; the field it fills is the audit's own
        self.assertIn((f"{P} Cash Audit", "allow_auto_repeat", "1"),
                      {(p["doc_type"], p["property"], p["value"]) for p in self.m["property_setters"]})
        self.assertIsNone(self.types[f"{P} Cash Audit"].get("allow_auto_repeat"))     # refused at install: see the manifest
        self.assertEqual(self.fields("Cash Audit")["auto_repeat"]["options"], "Auto Repeat")

    def test_the_two_settings_live_on_the_retailers_own_records(self):
        cf = {(c["dt"], c["fieldname"]): c for c in self.m["custom_fields"]}
        self.assertEqual(sorted(cf), [("POS Opening Entry", "pp_cof_cashier_profile"), ("POS Opening Entry", "pp_cof_team_profile"),
                                      ("Reason Code Master", "pp_cof_pickup"), ("Warehouse", "pp_cof_alerts_to"),
                                      ("Warehouse", "pp_cof_expenses_above"), ("Warehouse", "pp_cof_forgive_first"),
                                      ("Warehouse", "pp_cof_keep_owed"), ("Warehouse", "pp_cof_treasury_above")])
        self.assertFalse(any(d.get("issingle") for d in self.m["doctypes"]))   # no settings record of its own

    def test_0_5_the_alert_is_the_services_to_write_and_the_cash_offices_to_read(self):
        t = self.types[f"{P} Cash Limit Alert"]
        can = {p["role"]: {k for k, v in p.items() if v == 1} for p in t["permissions"]}
        for role in ("Accounts User", "Retail Manager", "Accounts Manager"):
            self.assertFalse(can[role] & {"write", "create", "delete"}, role)
        self.assertEqual(can[INT], {"read", "write", "create"})
        data = [f for f in t["fields"] if "Break" not in f["fieldtype"]]
        self.assertTrue(all(f.get("read_only") for f in data))
        self.assertNotIn(t["name"], self.flows)                 # only the service moves it: no workflow
        # every amount is in the company's currency, as the till's own levels are
        self.assertEqual({f["options"] for f in data if f["fieldtype"] == "Currency"}, {"Company:company:default_currency"})

    def test_0_5_the_day_keeps_its_shift_profiles_by_name_never_as_a_link(self):
        """A Link to a profile somebody has deleted would stop the day from opening."""
        cf = {c["fieldname"]: c for c in self.m["custom_fields"] if c["dt"] == "POS Opening Entry"}
        self.assertEqual({k: (c["fieldtype"], c["fetch_from"], c["hidden"], c["read_only"]) for k, c in cf.items()},
                         {"pp_cof_cashier_profile": ("Data", "user.custom_shift_profile", 1, 1),
                          "pp_cof_team_profile": ("Data", "custom_team.shift_profile", 1, 1)})

    def test_0_5_each_message_goes_once_to_the_people_told(self):
        sent = [(n["channel"], n["event"], n.get("value_changed"), n.get("condition")) for n in self.m["notifications"]]
        stop = 'doc.state == "Takes no cash"'
        self.assertEqual(sorted(sent, key=str), sorted([(c, e, v, q) for c in ("Email", "System Notification")
                                                        for e, v, q in (("New", None, None), ("Value Change", "state", stop))], key=str))
        self.assertEqual({json.dumps(n["recipients"]) for n in self.m["notifications"]},
                         {'[{"receiver_by_document_field": "user,told"}]'})
        person = self.types[f"{P} Alert Person"]["fields"]
        self.assertEqual([(f["fieldname"], f["options"], f["in_list_view"]) for f in person], [("user", "User", 1)])
        store = next(c for c in self.m["custom_fields"] if c["fieldname"] == "pp_cof_alerts_to")
        self.assertEqual({store["options"], self.fields("Cash Limit Alert")["told"]["options"]}, {f"{P} Alert Person"})

    def test_what_the_service_works_out_is_read_only(self):
        for name, fields in (("Safe Day", ("total_in", "total_out", "expected", "difference", "to_bank", "summary",
                                           "worked_out_by", "worked_out_at", "till_expenses", "expenses_limit",
                                           "expenses_over", "expense_lines")),
                             ("Banking", ("expected", "prepared", "difference", "summary", "worked_out_by")),
                             ("Variance Review", ("close", "store", "cashier", "difference", "size", "route")),
                             ("Cash Audit", ("safe_expected", "safe_difference", "tills_difference"))):
            for f in fields:
                self.assertEqual(self.fields(name)[f].get("read_only"), 1, (name, f))
        self.assertEqual(self.fields("Variance Review")["explanation"].get("read_only"), None)

    def test_0_2_closing_and_handing_over_are_the_peoples_steps_and_treasury_a_condition(self):
        """1.1.0: a person's step is the workflow's, never the service's."""
        steps = {}
        for w in self.m["workflows"]:
            for t in w["transitions"]:
                steps.setdefault((w["document_type"], t["state"], t["next_state"]), []).append(t)
        roles = lambda k: {t["allowed"] for t in steps[k]}
        store = {"Accounts User", "Retail Manager", "Accounts Manager"}
        close, hand = (f"{P} Safe Day", f"{P} Open", f"{P} Closed"), (f"{P} Banking", f"{P} Prepared", f"{P} Handed over")
        self.assertEqual(roles(close), store)
        self.assertEqual(roles(hand), store)
        self.assertNotIn(INT, {t["allowed"] for ts in steps.values() for t in ts})      # the app's role holds no step
        for k, needs in ((close, ("doc.worked_out_by", "doc.difference_reason", "doc.expense_reason",
                                  "(doc.counted or 0) - (doc.expected or 0) - (doc.difference or 0)")),
                         (hand, ("doc.worked_out_by", "doc.prepared", "doc.crew_name", "doc.crew_id", "doc.handed_over_on",
                                 "doc.handed_over_at", "doc.receipt", "doc.difference_reason",
                                 "round((n.count or 0) * (n.value or 0), 2) != round(n.amount or 0, 2)",
                                 "[1 for n in (doc.notes or [])] == [1] * int(doc.notes_worked)"))):
            for t in steps[k]:
                for n in needs:
                    self.assertIn(n, t["condition"], (k, n))
                self.assertTrue(0 < len(t["condition_words"]) <= 140)
        review = (f"{P} Variance Review", f"{P} To review", f"{P} Accepted")
        conds = {t["allowed"]: t.get("condition") for t in steps[review]}
        self.assertEqual(conds, {"Retail Manager": 'doc.route != "Treasury"', "Accounts Manager": None})
        self.assertEqual(roles((f"{P} Variance Review", f"{P} To review", f"{P} With treasury")), {"Retail Manager"})
        self.assertEqual(roles((f"{P} Variance Review", f"{P} With treasury", f"{P} Accepted")), {"Accounts Manager"})
        self.assertEqual(self.flows[f"{P} Variance Review"]["states"][0]["state"], f"{P} To review")
        for w in self.m["workflows"]:            # every step drawn: the Builder opens it laid out
            boxes = {d["id"] for d in w["workflow_data"]}
            self.assertTrue({t["workflow_builder_id"] for t in w["transitions"]} <= boxes, w["name"])
            for d in w["workflow_data"]:
                if d.get("type") == "transition":
                    self.assertTrue({d["source"], d["target"]} <= boxes, d["id"])

    def test_0_2_the_steps_conditions_on_a_normal_day(self):
        """Each Close and Hand over condition evaluated as the site does (on the record's own fields), and the three
        roles' copies alike."""
        class Doc(dict):
            __getattr__ = lambda self, k: self.get(k)

        def offered(dt, action, **doc):
            (cond,) = {t["condition"] for w in self.m["workflows"] if w["document_type"] == f"{P} {dt}"
                       for t in w["transitions"] if t["action"] == f"{P} {action}"}     # the three roles' alike
            # the site's safe_eval: no builtins but round (and int, float), rows as dicts read by attribute
            rows = [Doc(n) for n in doc.pop("notes", [])]
            doc["lines"] = [Doc(n) for n in doc.get("lines", [])]
            return bool(eval(cond, {"__builtins__": {}, "round": round, "int": int, "float": float},
                             {"doc": Doc(doc, notes=rows)}))
        lines = [dict(amount_in=1100.0, amount_out=0, worked=1100.0), dict(amount_in=0, amount_out=300.0, worked=-300.0)]
        day = dict(worked_out_by="clerk", opening=200.0, total_in=1100.0, total_out=300.0, expected=1000.0, counted=1000.0,
                   difference=0.0, float_kept=200.0, to_bank=800.0, expenses_over=0.0, lines=lines, lines_worked=2)
        self.assertTrue(offered("Safe Day", "Close", **day))
        self.assertFalse(offered("Safe Day", "Close", **dict(day, worked_out_by=None)))           # never worked out
        self.assertFalse(offered("Safe Day", "Close", **dict(day, counted=0.0, to_bank=0.0)))     # not counted yet
        self.assertTrue(offered("Safe Day", "Close", **dict(
            day, opening=0.0, total_in=0.0, total_out=0.0, lines=[], lines_worked=0, expected=0.0, counted=0.0, to_bank=0.0,
            float_kept=0.0)))
        self.assertFalse(offered("Safe Day", "Close", **dict(day, counted=980.0)))                 # count changed since
        self.assertFalse(offered("Safe Day", "Close", **dict(day, float_kept=300.0)))              # float changed since
        self.assertTrue(offered("Safe Day", "Close", **dict(day, float_kept=1200.0, to_bank=0.0)))  # the float keeps it all
        short = dict(day, counted=980.0, difference=-20.0, to_bank=780.0)
        self.assertFalse(offered("Safe Day", "Close", **short))                                   # no reason
        self.assertTrue(offered("Safe Day", "Close", **dict(short, difference_reason="a note in the bag")))
        self.assertFalse(offered("Safe Day", "Close", **dict(day, expenses_over=50.0)))           # over, no reason
        self.assertTrue(offered("Safe Day", "Close", **dict(day, expenses_over=50.0, expense_reason="a spill")))
        # 0.4: a line or the opening changed after the work-out holds Close until it is worked out again
        milk = dict(amount_in=0, amount_out=100.0, worked=0)
        self.assertFalse(offered("Safe Day", "Close", **dict(day, lines=lines + [milk])))          # a line added
        self.assertFalse(offered("Safe Day", "Close", **dict(day, lines=lines[:1])))               # a line deleted
        self.assertFalse(offered("Safe Day", "Close", **dict(day, lines=[lines[0], dict(lines[1], amount_out=250.0)])))
        self.assertFalse(offered("Safe Day", "Close", **dict(day, opening=500.0)))                 # the first day's opening
        self.assertFalse(offered("Safe Day", "Close", **dict(                                      # a day with no line yet
            day, opening=1000.0, total_in=0.0, total_out=0.0, lines=[milk], lines_worked=0)))
        self.assertTrue(offered("Safe Day", "Close", **dict(                                       # worked out before 0.4
            day, lines=[dict(x, worked=0) for x in lines], lines_worked=0)))
        notes = [dict(value=500.0, count=1, amount=500.0), dict(value=100.0, count=3, amount=300.0),
                 dict(value=0.05, count=3, amount=0.15), dict(value=1.0, count=0, amount=0.0)]
        bank = dict(worked_out_by="clerk", prepared=800.15, expected=800.15, difference=0.0, crew_name="J", crew_id="1",
                    handed_over_on="2026-12-15", handed_over_at="17:30:00", receipt="/private/files/r.pdf", notes=notes)
        self.assertTrue(offered("Banking", "Hand over", **bank))
        self.assertTrue(offered("Banking", "Hand over", **dict(bank, notes=[])))      # a 1.0 banking with no rows
        # 1.2 (the walk of 19 Dec, V1): a count changed after the work-out holds Hand over until it is worked out again
        changed = [dict(n) for n in notes]
        changed[1]["count"] = 4
        self.assertFalse(offered("Banking", "Hand over", **dict(bank, notes=changed)))
        changed[3]["count"] = 2                                                       # a count typed on an empty row
        self.assertFalse(offered("Banking", "Hand over", **dict(bank, notes=[dict(n) for n in notes[:3]] + [changed[3]])))
        # the rows exactly as the service writes them (its Decimal cents, sent as floats) always pass
        sys.path.insert(0, ROOT)
        import cof
        from decimal import Decimal
        rows = cof.as_written(cof.notes_of([{"value": v} for v in (100, 50, 20, 10, 5, 1, 0.5, 0.25, 0.1, 0.05, 0.01)],
                                           [{"value": Decimal(str(v)), "count": c} for v, c in
                                            ((0.05, 7), (0.1, 3), (0.01, 9), (0.25, 3), (0.5, 1), (20, 2))]))
        self.assertTrue(offered("Banking", "Hand over", **dict(bank, notes=rows)))
        # a row deleted or duplicated after the work-out (every row still consistent): the count of rows it wrote
        bank12 = dict(bank, notes_worked=4)
        self.assertTrue(offered("Banking", "Hand over", **bank12))
        self.assertFalse(offered("Banking", "Hand over", **dict(bank12, notes=[dict(n) for n in notes[1:]])))
        self.assertFalse(offered("Banking", "Hand over", **dict(bank12, notes=[dict(n) for n in notes + notes[:1]])))
        worked = [dict(n, amount=round(n["count"] * n["value"], 2)) for n in changed]  # worked out again
        self.assertTrue(offered("Banking", "Hand over", **dict(bank, notes=worked, prepared=902.15, expected=902.15)))
        for missing in ("worked_out_by", "prepared", "crew_name", "crew_id", "handed_over_on", "handed_over_at", "receipt"):
            self.assertFalse(offered("Banking", "Hand over", **dict(bank, **{missing: None})), missing)
        self.assertFalse(offered("Banking", "Hand over", **dict(bank, prepared=750.0, difference=-50.0)))
        self.assertTrue(offered("Banking", "Hand over", **dict(bank, prepared=750.0, difference=-50.0,
                                                            difference_reason="coins kept")))

    def test_1_0_1_banking_after_the_day_closes_hand_over_when_ready_and_the_receipt_by_default(self):
        """The supermarket walk of 10 Dec (COFDESKWALK 5, 6, 7)."""
        bank = {f["fieldname"]: f for f in self.types[f"{P} Banking"]["fields"]}
        self.assertEqual(bank["safe_day_state"].get("fetch_from"), "safe_day.workflow_state")
        (rule,) = [r for r in self.m["save_rules"] if r["record_type"] == f"{P} Banking" and r["kind"] == "required_when"]
        self.assertEqual((rule["field"], rule["conditions"]), ("close_first", [{"field": "safe_day_state", "operator": "=",
                                                                                  "value": f"{P} Open"}]))   # cof.S_OPEN
        # no field fetched from the mark: an update that adds the two together stops (the bench of 23 Dec). A banking of a
        # day in a retailer's own state is refused by Work out the banking instead
        self.assertFalse([f for d in self.m["doctypes"] for f in d["fields"] if "finished_as" in (f.get("fetch_from") or "")])
        self.assertFalse([a for a in self.m["desk_actions"] if a["service"] == "handover"])   # 0.2: the workflow's step
        self.assertIn({"doc_type": f"{P} Banking", "property": "default_print_format", "property_type": "Data",
                       "value": f"{P} Cash collection receipt"}, self.m["property_setters"])

    def test_1_0_3_the_date_says_one_safe_day_a_store_and_date(self):
        """The cold re-walk of 14 Dec: a second safe day for a date already made met the framework's Duplicate Name.
        A save rule cannot refuse it first (unique_across leaves out a record of the same name, and the day's name is
        made from the store and date: measured on the bench, KITAPPSOWED2), so the Date field says it."""
        self.assertFalse([r for r in self.m["save_rules"] if r["kind"] == "unique_across"])
        day = {f["fieldname"]: f for f in self.types[f"{P} Safe Day"]["fields"]}
        self.assertIn("One safe day a store and date", day["date"]["description"])

    def test_a_closed_day_a_handed_over_banking_and_an_accepted_review_are_locked(self):
        locks = {r["record_type"]: r for r in self.m["save_rules"] if r["kind"] == "locked_in_state"}
        safe = {f for f in self.fields("Safe Day") if not f.startswith(("cb_", "sb_"))}
        self.assertEqual(set(locks[f"{P} Safe Day"]["locked_fields"]),
                         safe - {"store", "date", "company", "currency", "finished_as",    # the mark: a step back clears it
                                 "waiting", "bank_now"})    # 0.7's, read only: a changed rule would undo the retailer's own states on it
        bank = {f for f in self.fields("Banking") if not f.startswith(("cb_", "sb_"))}
        self.assertEqual(set(locks[f"{P} Banking"]["locked_fields"]), bank - {"store", "company", "currency", "safe_day_state", "close_first", "finished_as"})   # 1.0.1: the save rule's helpers, never typed
        self.assertEqual(locks[f"{P} Variance Review"]["states"], [f"{P} {x}" for x in ("Accepted", "Owed", "Paid")])   # 0.6
        self.assertEqual(locks[f"{P} Variance Review"]["locked_fields"], ["explanation", "owed_by"])

    def test_three_buttons_each_sending_only_the_name_to_its_own_address(self):
        acts = {a["label"]: a for a in self.m["desk_actions"]}
        self.assertEqual(sorted(acts), ["Work out the audit", "Work out the banking", "Work out the safe"])
        self.assertEqual({a["send_fields"] for a in acts.values()}, {"name"})
        subs = {s["key"]: s["endpoint_url"] for s in self.m["extension_subscriptions"]}
        self.assertEqual({a["service"] for a in acts.values()}, set(subs))
        self.assertEqual(sorted(self.m["allowed_urls"]), sorted(subs.values()))
        self.assertEqual(len({u.split("/cof/")[0] for u in subs.values()}), 1)     # one origin (the site's connect)

    def test_the_apps_role_reads_only_the_tills_cash_records(self):
        self.assertEqual(sorted((r["doctype"], tuple(r["rights"])) for r in self.m["role_rights"]),
                         sorted((d, ("read",)) for d in ("POS Opening Entry", "POS Closing Entry", "POS Profile",
                                                         "Reason Code Master", "Mode of Payment",
                                                         "Retail Drawer Spot Count", "Warehouse", "Store Expense",
                                                         "POS Shift Profile", "POS Invoice")))         # 0.5
        self.assertEqual({r["role"] for r in self.m["role_rights"]}, {INT})

    def test_1_2_the_walks_screens(self):
        """The walk of 19 Dec: a review is titled by its till (V8) and names its cashier (V6); an expense line names
        who paid it (V6); treasury's list shows the state once (V5); the description says Work out the safe makes the
        reviews (V2) and Hand over waits for a count changed since (V1)."""
        rev = self.types[f"{P} Variance Review"]
        self.assertEqual(rev["title_field"], "terminal")
        f = self.fields("Variance Review")
        self.assertEqual((f["terminal"]["label"], f["cashier_name"]["fetch_from"]), ("Till", "cashier.full_name"))
        e = self.fields("Expense Line")
        self.assertEqual((e["paid_by_name"]["fetch_from"], e["paid_by_user"]["options"]), ("paid_by_user.full_name", "User"))
        self.assertEqual(sum(x.get("columns", 0) for x in e.values() if x.get("in_list_view")), 10)
        (r,) = [r for r in self.m["reports"] if r["name"] == f"{P} Reviews for treasury"]
        self.assertNotIn("workflow_state", r["columns"])
        self.assertIn("Work out the safe also makes a Variance review", self.m["description"])
        self.assertNotIn("The same press makes", self.m["description"])

    def test_0_4_the_last_states_write_the_mark_and_the_first_ones_clear_it(self):
        """A record is finished by its mark, so a state the retailer adds after the app's last one leaves it finished."""
        marks = {(w["document_type"][len(P) + 1:], s["state"][len(P) + 1:]): s.get("update_value")
                 for w in self.m["workflows"] for s in w["states"] if s.get("update_field") == "finished_as"}
        self.assertEqual(marks, {("Safe Day", "Open"): None, ("Safe Day", "Closed"): "Closed",
                                 ("Banking", "Prepared"): None, ("Banking", "Handed over"): "Handed over",
                                 ("Banking", "Cancelled"): "Cancelled", ("Variance Review", "To review"): None,
                                 ("Variance Review", "Accepted"): "Accepted", ("Variance Review", "Owed"): "Owed",
                                 ("Variance Review", "Paid"): "Paid"})                         # 0.6
        for name in ("Safe Day", "Banking", "Variance Review"):
            f = self.fields(name)["finished_as"]
            self.assertEqual((f["hidden"], f["read_only"], f["no_copy"]), (1, 1, 1))      # a duplicate is not finished
        for name in ("Safe Day", "Banking"):
            self.assertEqual(self.fields(name)["worked_out_by"]["no_copy"], 1)            # nor worked out
        done = {"field": "finished_as", "operator": "is not set"}          # the buttons: there until the record is finished,
        conds = {a["service"]: a.get("conditions") for a in self.m["desk_actions"]}     # so one that waits says what to do
        self.assertEqual(conds["safe"], [{"field": "workflow_state", "operator": "!=", "value": f"{P} Closed"}, done])
        self.assertEqual(conds["banking"], [{"field": "workflow_state", "operator": "!=", "value": f"{P} {x}"}
                                            for x in ("Handed over", "Cancelled")] + [done])
        (r,) = [r for r in self.m["reports"] if r["name"] == f"{P} Reviews for treasury"]
        self.assertEqual(r["filters"], [["route", "=", "Treasury"], ["workflow_state", "!=", f"{P} Accepted"],
                                        ["finished_as", "is", "not set"]])
        # the receipt of a cancelled banking says so, in whatever state it was moved on to
        self.assertIn('or doc.finished_as == "Cancelled"', self.m["print_formats"][0]["html"])
        self.assertNotIn(P, self.m["description"])                                        # no code name a person reads

    def test_the_three_services_kept_are_the_listed_ones(self):
        # an update compares each entry whole: a changed one is switched off and its consent cleared on every site
        want = [{"key": k, "point": "desk_action", "label": l, "endpoint_url": f"https://host.docker.internal:8125/cof/{k}",
                 "timeout_seconds": 10} for k, l in LISTED_LABELS]
        self.assertEqual(self.m["extension_subscriptions"], want)

    def test_the_expenses_over_the_limit_report(self):
        (r,) = [r for r in self.m.get("reports") or [] if r["ref_doctype"] == f"{P} Safe Day"]
        self.assertEqual(r["filters"], [["expenses_over", ">", 0]])
        self.assertEqual(self.fields("Safe Day")["expenses_over"]["fieldtype"], "Currency")   # never a tick a report filters on

    def test_only_a_system_manager_deletes(self):
        for d in self.m["doctypes"]:
            for p in d.get("permissions") or []:
                self.assertEqual(bool(p.get("delete")), p["role"] == "System Manager", (d["name"], p["role"]))

    def test_a_review_is_made_by_the_service_only(self):
        perms = {p["role"]: p for p in self.types[f"{P} Variance Review"]["permissions"]}
        self.assertEqual({r for r, p in perms.items() if p.get("create")}, {INT, "System Manager"})


if __name__ == "__main__":
    unittest.main()
