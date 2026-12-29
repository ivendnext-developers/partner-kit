"""A shortage kept as owed (S65 0.6): off unless the store ticks it; the amount is the close's own difference less what the
store forgives, worked out once by the service and never typed; a name proposed only where one person could sell; a manager's
step keeps it, and *Shortages owed* lists it until it is marked paid.

    python3 -m unittest discover -s samples/s65_cash_office/tests -p 'test_*.py'
"""

import json
import os
import unittest
from decimal import Decimal

import test_service as T  # noqa: F401  (sets the paths)
import app
import cof
from test_retailer_steps import AFTER, MANAGER, ROOT, TREASURY, Flow

D = Decimal
with open(os.path.join(ROOT, "manifest.json")) as f:
    M = json.load(f)
NEW = {"amount_owed", "why", "owed_by"}


def row(expected, counted, marked=1, currency="KES", mode="Cash"):
    return {"mode_of_payment": mode, "expected_amount": expected, "closing_amount": counted,
            "difference": float(D(str(counted)) - D(str(expected))), "custom_is_counted": marked, "custom_currency": currency}


def owed(*rows, forgive=5, till="KES", uncounted=()):
    return cof.owed_of(list(rows), till, forgive, set(uncounted))


class Figure(unittest.TestCase):
    def test_f1_the_shortage_less_what_the_store_forgives(self):
        for short, first, want, why in (
                (4, 5, "0", "Short by 4.00: within the 5.00 this store forgives."),
                (5, 5, "0", "Short by 5.00: within the 5.00 this store forgives."),
                (5.01, 5, "0.01", "Short by 5.01, the first 5.00 forgiven: 0.01 owed if kept."),
                (8, 5, "3", "Short by 8.00, the first 5.00 forgiven: 3.00 owed if kept."),
                (8, 0, "8", "Short by 8.00, nothing forgiven: 8.00 owed if kept."),
                (8, None, "8", "Short by 8.00, nothing forgiven: 8.00 owed if kept."),
                (8, -5, "8", "Short by 8.00, nothing forgiven: 8.00 owed if kept."),       # typed below 0: the same as 0
                (1234.5, 5, "1229.5", "Short by 1,234.50, the first 5.00 forgiven: 1,229.50 owed if kept.")):
            self.assertEqual(owed(row(2000, float(D("2000") - D(str(short)))), forgive=first), (D(want), why), (short, first))

    def test_f2_a_third_decimal_is_kept_in_the_figure_and_in_the_words(self):
        self.assertEqual(owed(row(100, 99.875, currency="KWD"), forgive=0.1, till="KWD"),
                         (D("0.025"), "Short by 0.125, the first 0.10 forgiven: 0.025 owed if kept."))

    def test_f3_over_owes_nothing_and_says_nothing(self):
        self.assertEqual(owed(row(100, 108)), (D(0), ""))
        self.assertEqual(owed(row(100, 108, currency="USD")), (D(0), ""))             # over in any currency
        self.assertEqual(owed(row(100, 100)), (D(0), ""))

    def test_f4_every_method_is_added_as_the_closes_own_check_does(self):
        self.assertEqual(owed(row(100, 92), row(50, 58, mode="Card")), (D(0), ""))     # rung on the wrong method: nothing missing
        self.assertEqual(owed(row(100, 92), row(50, 52, mode="Card"))[0], D(1))        # short by 6
        self.assertEqual(owed(row(100, 92), row(50, 48, mode="Card"))[0], D(5))        # short by 10

    def test_f5_a_second_currency_or_a_row_with_none_is_not_worked_out(self):
        for r in (row(100, 92, currency="USD"), row(100, 92, currency=None), row(100, 92, currency="")):
            self.assertEqual(owed(r), (D(0), cof.SECOND_CURRENCY))
        self.assertEqual(owed(row(100, 92), row(20, 19, currency="USD", mode="Dollars")), (D(0), cof.SECOND_CURRENCY))
        self.assertEqual(owed(row(100, 92), row(20, 20, currency="USD", mode="Dollars"))[0], D(3))    # it does not differ
        self.assertEqual(owed(row(100, 92, currency=""), till=""), (D(0), cof.SECOND_CURRENCY))

    def test_f6_a_method_left_at_nothing_is_not_a_shortage_and_an_amount_typed_is_a_count(self):
        self.assertEqual(owed(row(100, 0, marked=0)), (D(0), cof.NOT_COUNTED))
        self.assertEqual(owed(row(100, 92), row(50, 0, marked=0, mode="Card")), (D(0), cof.NOT_COUNTED))
        self.assertEqual(owed(row(100, 0, marked=1))[0], D(95))                        # counted, and the drawer was empty
        self.assertEqual(owed(row(100, 92, marked=0))[0], D(3))                        # typed into the form

    def test_f7_a_method_nobody_counts_is_flagged_where_it_took_payments(self):
        card = row(50, 50, marked=0, mode="Card")
        got = owed(row(100, 92), card, uncounted=["Card"])
        self.assertEqual(got, (D(3), "Short by 8.00, the first 5.00 forgiven: 3.00 owed if kept. Card was not counted: check "
                                     "for a sale rung on the wrong method before you keep this."))
        for rows, un in (((row(100, 92), row(0, 0, marked=0, mode="Card")), ["Card"]),     # it took nothing
                         ((row(100, 92), card), []), ((row(100, 92), dict(card, custom_is_counted=1)), ["Card"])):
            self.assertNotIn("not counted", owed(*rows, uncounted=un)[1])
        self.assertIn(" Card and Points were not counted:", owed(row(100, 92), card, row(5, 5, marked=0, mode="Points"),
                                                                  uncounted=["Card", "Points"])[1])


class Owed(T.Base):
    """Westlands' 9 December (``test_service.shop``): Till 1 closed 50 short, Till 2 600 over. The store forgives 5."""

    def setUp(self):
        super().setUp()
        for d in self.s.own[cof.SAFE].values():
            d.update({cof.SINCE_0_2: 0, cof.SINCE_0_4: 0, cof.MARK: None})
        self.s.warehouses[0].update(pp_cof_keep_owed=1, pp_cof_forgive_first=5.0)
        self.s.warehouses[0]["pp_cof_treasury_above"] = 500.0
        self.steps = Flow(self.s, cof.REV)

    def says(self):
        code, out = self.press()
        self.assertEqual(code, 200, out)
        return out["message"]["body"]

    def review(self, close="OPE-1-CL"):
        (r,) = [r for r in self.s.own[cof.REV].values() if r["close"] == close]
        return r

    def name(self, close="OPE-1-CL"):
        return self.review(close)["name"]

    def refused(self, r):
        """The rules' words for a record as it is saved."""
        rules = [x for x in M["save_rules"] if x["record_type"] == cof.REV and x["kind"] == "required_when"]
        return [x["message"] for x in rules if not r.get(x["field"])
                and all(r.get(c["field"]) == c["value"] for c in x["conditions"])]

    def listed(self, report="Shortages owed"):
        (rep,) = [r for r in M["reports"] if r["name"] == f"PP COF {report}"]
        return [r["name"] for r in self.s.rows(cof.REV, ["name"], rep["filters"])]

    def test_o1_a_short_day_says_what_is_owed_and_proposes_the_only_person_who_could_sell(self):
        self.says()
        r = self.review()
        self.assertEqual((r["amount_owed"], r["why"], r["owed_by"], r["currency"], r["workflow_state"]),
                         (45.0, "Short by 50.00, the first 5.00 forgiven: 45.00 owed if kept.", "cashier-1@shop.example", "KES",
                          cof.R_OPEN))
        over = self.review("OPE-2-CL")
        self.assertEqual((over["amount_owed"], over.get("why", "none sent"), over.get("owed_by")), (0.0, "none sent", None))
        self.assertEqual(self.listed(), [])                                         # nothing is owed until a manager keeps it

    def test_o2_a_store_that_never_ticks_it_reads_and_writes_as_before(self):
        bodies, reads = [], []
        for tick in ({"pp_cof_keep_owed": 0, "pp_cof_forgive_first": 5.0}, {"pp_cof_keep_owed": None}, None):
            self.setUp()
            w = self.s.warehouses[0]
            w.pop("pp_cof_keep_owed"), w.pop("pp_cof_forgive_first")
            if tick:
                w.update(tick)
            else:                                                 # a site not yet updated: a read that names one answers 417
                self.s.lacks = {"pp_cof_keep_owed", "pp_cof_forgive_first", *NEW}
            said = self.says()
            self.assertFalse([b for _, b in self.s.inserts if NEW & set(b)])
            asked = {f for r in self.s.reads if r[0] == "rows" for f in r[2]}
            self.assertFalse(asked & {"difference", "custom_currency", "custom_is_counted", "custom_team", "amount_owed"})
            self.assertEqual([len([r for r in self.s.reads if r[:2] == ("rows", dt)]) for dt in ("POS Closing Entry", "Mode of Payment")],
                             [2, 1])                              # since 0.7 the cancelled closes too; not the uncounted methods
            bodies.append((said, sorted(self.s.inserts, key=str), self.safe()["summary"], self.safe()["expected"]))
            reads.append(sorted(map(str, self.s.reads)))
        self.assertEqual(bodies[0], bodies[1])
        self.assertEqual(bodies[0], bodies[2])
        self.assertEqual([r for r in reads[0] if "Warehouse" not in r], [r for r in reads[2] if "Warehouse" not in r])
        self.assertEqual(sum("Warehouse" in r for r in reads[2]), 2)       # refused by the two new names, asked again without them

    def test_o3_no_name_on_a_teams_day_nor_where_the_day_is_not_found(self):
        self.s.openings[0]["custom_team"] = "Morning"
        self.says()
        self.assertEqual((self.review()["amount_owed"], self.review().get("owed_by")), (45.0, None))
        self.setUp()
        self.s.openings = [o for o in self.s.openings if o["name"] != "OPE-1"]
        self.says()
        self.assertEqual((self.review()["amount_owed"], self.review().get("owed_by")), (45.0, None))

    def test_o4_nor_where_nothing_is_owed(self):
        self.s.warehouses[0]["pp_cof_forgive_first"] = 50.0
        self.says()
        self.assertEqual((self.review()["amount_owed"], self.review()["why"], self.review().get("owed_by")),
                         (0.0, "Short by 50.00: within the 50.00 this store forgives.", None))
        self.assertNotIn("owed_by", cof.owed_review({"close": "C"}, cof.ZERO, "Short by 4.00", "KES", "a@shop.example", "", []))

    def test_o5_made_once_and_a_changed_setting_changes_no_review(self):
        self.says()
        self.s.warehouses[0]["pp_cof_forgive_first"] = 20.0
        writes = [w for w in self.s.writes if w[0] == cof.REV]
        self.says()
        self.assertEqual((self.review()["amount_owed"], [w for w in self.s.writes if w[0] == cof.REV]), (45.0, writes))
        self.assertEqual(len(self.s.own[cof.REV]), 3)
        f = {x["fieldname"]: x for d in M["doctypes"] if d["name"] == cof.REV for x in d["fields"]}
        for k in ("amount_owed", "why"):                          # no save, a person's or the service's, writes them again
            self.assertEqual((f[k]["read_only"], f[k]["set_only_once"], f[k]["no_copy"]), (1, 1, 1))

    def test_o6_the_managers_step_keeps_it_and_the_list_shows_it_until_it_is_paid(self):
        self.says()
        n, r = self.name(), self.review()
        self.assertEqual(sorted(self.steps.offered(n, MANAGER)), ["Accept", "Keep as owed", "Send to treasury"])
        self.assertEqual(self.refused(dict(r, workflow_state="PP COF Owed", owed_by=None)),
                         ["Say what happened in Explanation, save, then keep it as owed.",
                          "Name who owes it in Owed by, save, then keep it as owed."])
        r["explanation"] = "a note short"
        self.steps.take(n, "Keep as owed", MANAGER)
        self.assertEqual((r[cof.MARK], self.refused(r), self.listed()), ("Owed", [], [n]))
        self.assertEqual(sorted(self.steps.offered(n, TREASURY)), ["Mark as paid", "Send back"])
        self.assertEqual(self.steps.offered(n, "Accounts User"), {})
        self.assertEqual(sorted(self.steps.offered(n, MANAGER)), ["Mark as paid", "Send back"])
        self.steps.take(n, "Mark as paid", MANAGER)
        self.assertEqual((r[cof.MARK], self.listed(), self.steps.offered(n, MANAGER)), ("Paid", [], {}))
        self.steps.take(n, "Reopen", TREASURY)
        self.assertEqual((r["workflow_state"], self.listed()), ("PP COF Owed", [n]))
        self.steps.take(n, "Send back", MANAGER)
        self.assertEqual((r["workflow_state"], r[cof.MARK], self.listed()), (cof.R_OPEN, None, []))
        self.steps.take(n, "Accept", MANAGER)
        self.assertEqual(self.steps.offered(n, MANAGER), {})
        self.steps.take(n, "Send back", TREASURY)
        self.assertEqual((r["workflow_state"], r[cof.MARK]), (cof.R_OPEN, None))

    def test_o7_nothing_owed_offers_no_step_and_treasurys_is_treasurys(self):
        self.says()
        over = self.name("OPE-2-CL")                               # over by 600: treasury's, and nothing owed
        for role in (MANAGER, TREASURY):
            self.assertNotIn("Keep as owed", self.steps.offered(over, role))
        old = self.s.record(cof.REV, "VAR-BEFORE", route="Store", workflow_state=cof.R_OPEN)          # made before the update
        self.assertEqual(sorted(self.steps.offered(old["name"], MANAGER)), ["Accept", "Send to treasury"])
        self.steps.take("VAR-BEFORE", "Accept", MANAGER)            # accepted with nothing owed: no way back, as before
        self.assertEqual(self.steps.offered("VAR-BEFORE", TREASURY), {})
        self.steps.take(over, "Send to treasury", MANAGER)
        self.assertEqual(sorted(self.steps.offered(over, TREASURY)), ["Accept"])
        self.setUp()
        self.s.warehouses[0]["pp_cof_treasury_above"] = 20.0
        self.says()
        n = self.name()
        self.assertEqual(sorted(self.steps.offered(n, MANAGER)), ["Send to treasury"])
        self.assertEqual(sorted(self.listed("Reviews for treasury")), sorted([n, self.name("OPE-2-CL")]))
        self.steps.take(n, "Send to treasury", MANAGER)
        self.assertEqual(sorted(self.steps.offered(n, TREASURY)), ["Accept", "Keep as owed"])
        self.steps.take(n, "Keep as owed", TREASURY)
        self.assertEqual((self.listed(), self.listed("Reviews for treasury")), ([n], [self.name("OPE-2-CL")]))
        self.assertEqual(sorted(self.steps.offered(n, MANAGER)), ["Mark as paid"])

    def test_o8_a_state_of_the_retailers_own_after_owed_stays_on_the_list(self):
        self.steps.after("PP COF Owed")
        self.says()
        n = self.name()
        self.steps.take(n, "Keep as owed", MANAGER)
        self.steps.take(n, "File", "Area Manager")
        self.assertEqual((self.review()["workflow_state"], self.listed()), (AFTER, [n]))

    def closed_again(self, counted):
        (c,) = [c for c in self.s.closes if c["name"] == "OPE-1-CL"]
        c["docstatus"] = 2
        self.s.shut("OPE-1", "OPE-1-CL-1", "Till 1", T.DAY, {"Cash": (12000.0, counted)})

    def test_o9_a_day_closed_again_names_the_first_review_and_nobody(self):
        for step, words in ((None, "Accept that one first."), ("Keep as owed", "Send that one back and accept it first."),
                            ("Mark as paid", "That one is marked paid: have treasury reopen it, send it back and accept it first."),
                            ("Accept", None)):
            self.setUp()
            self.says()
            n = self.name()
            for s in {"Mark as paid": ("Keep as owed", "Mark as paid")}.get(step, (step,) if step else ()):
                self.steps.take(n, s, MANAGER)
            self.closed_again(11980.0)
            said = self.says()
            r = self.review("OPE-1-CL-1")
            why = "Short by 20.00, the first 5.00 forgiven: 15.00 owed if kept."
            first = f"This till day was closed again: review {n} is for the close that was cancelled. {words} " if words else ""
            self.assertEqual((r["amount_owed"], r["why"], r.get("owed_by")),
                             (15.0, first + why, None if words else "cashier-1@shop.example"), step)
            told = {None: "is for a cancelled close: accept it, do not keep it as owed.", "Accept": None,
                    "Keep as owed": "is owed for a cancelled close: send it back and accept it.",
                    "Mark as paid": "was paid for a cancelled close: ask treasury to reopen it."}[step]
            self.assertTrue(said.startswith(f"Review {n} {told} " if told else "Expected"), said)

    def test_o10_a_new_count_that_adds_up_still_says_the_first_is_owed(self):
        self.says()
        n = self.name()
        self.steps.take(n, "Keep as owed", MANAGER)
        self.closed_again(12000.0)
        self.assertTrue(self.says().startswith(f"Review {n} is owed for a cancelled close: send it back and accept it. "))
        self.assertFalse([r for r in self.s.own[cof.REV].values() if r["close"] == "OPE-1-CL-1"])
        self.assertNotIn(n, self.safe()["summary"])               # the record keeps figures, not a passing step
        self.steps.take(n, "Send back", MANAGER)
        self.steps.take(n, "Accept", MANAGER)
        self.assertNotIn(n, self.says())

    def test_o13_a_close_cancelled_and_counted_again_days_later_still_names_the_first(self):
        """The 9th's close is cancelled once the 9th and the 10th are closed, and counted again on the 12th."""
        self.says()
        n = self.name()
        self.steps.take(n, "Keep as owed", MANAGER)
        self.safe().update(workflow_state=cof.S_CLOSED, counted=54350.0)
        self.s.safe_day("SAFE-2", day="2026-12-10", state=cof.S_CLOSED, counted=54350.0, **{cof.SINCE_0_2: 0, cof.SINCE_0_4: 0, cof.MARK: "Closed"})
        self.s.safe_day("SAFE-3", day="2026-12-12", **{cof.SINCE_0_2: 0, cof.SINCE_0_4: 0, cof.MARK: None})
        (c,) = [c for c in self.s.closes if c["name"] == "OPE-1-CL"]
        for counted, close in ((11950.0, "OPE-1-CL-1"), (12000.0, "OPE-1-CL-2")):          # the same 50 short; then nothing missing
            c["docstatus"] = 2
            self.s.shut("OPE-1", close, "Till 1", "2026-12-12", {"Cash": (12000.0, counted)})
            code, out = self.press(name="SAFE-3")
            self.assertEqual(code, 200, out)
            self.assertIn(f"Review {n} is owed for a cancelled close", out["message"]["body"])
            c = self.s.closes[-1]
        r = self.review("OPE-1-CL-1")
        self.assertIn(f"review {n} is for the close that was cancelled", r["why"])
        self.assertIsNone(r.get("owed_by"))

    def test_o14_the_difference_beside_the_amount_has_its_last_decimal(self):
        for p in self.s.profiles:
            p["currency"] = "KWD"
        for r in self.s.close_rows:
            r["custom_currency"] = "KWD"
            if r["parent"] == "OPE-1-CL" and r["mode_of_payment"] == "Cash":
                r.update(closing_amount=11993.875, difference=-6.125)
        self.says()
        self.assertEqual((self.review()["difference"], self.review()["amount_owed"]), (-6.125, 1.125))

    def test_o15_a_new_count_that_adds_up_says_so_of_a_review_nobody_decided_too(self):
        self.says()
        self.closed_again(12000.0)
        self.assertTrue(self.says().startswith(f"Review {self.name()} is for a cancelled close: accept it, do not keep it as owed. "))

    def test_o11_who_was_named_what_happened_and_the_payments_are_never_read(self):
        self.says()
        self.closed_again(11980.0)
        self.says()
        asked = [f for r in self.s.reads if r[:2] == ("rows", cof.REV) for f in r[2]]
        self.assertFalse(set(asked) & {"owed_by", "owed_name", "explanation", "payments", "*"})

    def test_o12_each_till_in_its_own_currency(self):
        self.s.profiles[0]["currency"] = "USD"                    # Till 1's; its close says KES
        self.says()
        self.assertEqual(self.review()["why"], cof.SECOND_CURRENCY)
        self.setUp()
        self.s.profiles[1]["currency"] = "USD"
        for r in self.s.close_rows:
            if r["parent"] == "OPE-2-CL":
                r.update(custom_currency="USD", difference=-9.0 if r["mode_of_payment"] == "Cash" else 0, closing_amount=8991.0
                         if r["mode_of_payment"] == "Cash" else r["closing_amount"])
        self.says()
        self.assertEqual((self.review("OPE-2-CL")["amount_owed"], self.review("OPE-2-CL")["currency"], self.review()["currency"]),
                         (4.0, "USD", "KES"))


class Manifest(unittest.TestCase):
    def test_m1_off_by_default_and_the_store_says_what_it_means(self):
        f = {c["fieldname"]: c for c in M["custom_fields"] if c["dt"] == "Warehouse"}
        self.assertEqual((f["pp_cof_keep_owed"]["fieldtype"], f["pp_cof_keep_owed"].get("default")), ("Check", None))
        self.assertIn("law", f["pp_cof_keep_owed"]["description"])
        self.assertIn("Variance Allowed", f["pp_cof_forgive_first"]["description"])

    def test_m2_the_fields_show_only_where_there_is_something_to_say(self):
        f = {x["fieldname"]: x for d in M["doctypes"] if d["name"] == "PP COF Variance Review" for x in d["fields"]}
        self.assertFalse([k for k in NEW if f[k].get("in_list_view") or f[k].get("in_standard_filter")])      # the list of a store that never ticks it
        self.assertEqual({k: f[k].get("depends_on") for k in ("sb_owed", "amount_owed", "owed_by", "owed_name", "payments")},
                         {"sb_owed": "why", "amount_owed": "amount_owed", "owed_by": "amount_owed", "owed_name": "owed_by",
                          "payments": "amount_owed"})

    def test_m3_an_update_adds_no_lock_that_names_a_new_state(self):
        """An update adds a new rule before it rewrites the workflow: a new lock naming a new state stops it."""
        locks = [r["rule_name"] for r in M["save_rules"] if r["kind"] == "locked_in_state"]
        self.assertEqual(locks, ["PP COF safe day locked once closed", "PP COF banking locked once handed over",
                                 "PP COF review locked once accepted"])

    def test_m4_whoever_may_write_a_review_notes_a_payment_while_it_is_owed(self):
        (w,) = [w for w in M["workflows"] if w["document_type"] == "PP COF Variance Review"]
        self.assertEqual([s["allow_edit"] for s in w["states"]],
                         ["Retail Manager", "Accounts Manager", "Accounts Manager", "Desk User", "Accounts Manager"])
        (lock,) = [r for r in M["save_rules"] if r["rule_name"] == "PP COF review locked once accepted"]
        self.assertNotIn("payments", lock["locked_fields"])
        (d,) = [d for d in M["doctypes"] if d["name"] == "PP COF Variance Review"]
        self.assertFalse(next(x for x in d["fields"] if x["fieldname"] == "payments").get("read_only"))
        # who reads, and who writes, a review that names a person: the roles it had
        self.assertEqual({p["role"]: (p.get("read"), p.get("write")) for p in d["permissions"]},
                         {"Retail Manager": (1, 1), "Accounts Manager": (1, 1), "Accounts User": (1, 0), "System Manager": (1, 1),
                          "PP COF Integration": (1, 1)})
        self.assertEqual({r["mode"] for r in M["save_rules"]}, {"refuse"})          # a flag would keep a shortage with no name
        ids = [t["workflow_builder_id"] for t in w["transitions"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_m5_the_list_is_the_three_roles_that_report_on_a_review(self):
        (r,) = [r for r in M["reports"] if r["name"] == "PP COF Shortages owed"]
        self.assertEqual((sorted(r["roles"]), r["add_total_row"], r["filters"]),
                         (["Accounts Manager", "Accounts User", "Retail Manager"], 1, [["finished_as", "=", "Owed"]]))
        self.assertEqual(r["columns"], ["owed_name", "amount_owed", "store", "close_date", "terminal", "difference", "payments", "explanation",
                                        "currency", "owed_by"])        # who and how much first; a saved list fetches these alone: no currency, the wrong sign
        self.assertNotIn("planning_screens", M)                   # what happened, never a planning tool


if __name__ == "__main__":
    unittest.main()
