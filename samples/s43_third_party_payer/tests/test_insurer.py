"""S43 asks a plan's insurer at the till (``service/insurers.py``): what the cashier reads for each answer, one approval a sale, the timed
pass that tells the insurer of a cancel, a return and a sale never finished, the approval number on the sale and its claim, and
the claims file in a payer's own columns. Against the stand-in shop, and the practice insurer or the pretend one over HTTP.

    python3 -m unittest discover -s samples/s43_third_party_payer/tests -p 'test_*.py'
"""

import csv
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "standin")]
import test_service as T  # noqa: E402
from test_service import app, press  # noqa: E402
import insurer_service  # noqa: E402
import insurers as I  # noqa: E402

A, SALE, HOUR = "PP ICP Approval", "PHD-26-0001", 3600
LINES = [{"line_id": "L1", "item_code": "PHD-AMOX-500", "qty": 2, "uom": "Nos", "amount": 240, "discount": 0},
         {"line_id": "L2", "item_code": "PHD-PARA-500", "qty": 2, "uom": "Nos", "amount": 50, "discount": 0}]
PLAN = [19200, 3680]            # what the plan alone makes the payer's share of each: 20%, and 2.00 a unit first on the second


class Linked(T.Base):
    """The generic insurer's Silver plan, asked through the practice insurer."""
    LINK = {"kind": I.PRACTICE}

    def setUp(self):
        super().setUp()
        self.clock = [T.NOW]
        self.svc.now = lambda: self.clock[0]
        self.shop.add("PP ICP Insurer Link", name="Kingsmead", title="Kingsmead", **self.LINK)
        self.shop.find("PP ICP Plan", "Generic Silver")["link"] = "Kingsmead"

    def member(self, number):
        self.shop.find("PP ICP Member", "m1")["member_number"] = number

    def ask(self, **kw):
        return self.coverage(**{"sale_ref": SALE, "lines": LINES, **kw})

    def shares(self, answer):
        return [l["payer_share_minor"] for l in answer["lines"]]

    @property
    def held(self):
        return self.shop.find(A, f"GEN-INS-{SALE}")

    def takes(self, answer):
        """The door's contract takes the answer, and each line's two shares are the line."""
        if T.contract:
            self.assertEqual(T.contract_errors("coverage_answer", answer), [])
        if answer["answer"] == "cover":
            self.assertEqual([l["payer_share_minor"] + l["patient_share_minor"] for l in answer["lines"]], [24000, 5000])
            self.assertEqual(answer["totals"]["payer_share_minor"], sum(self.shares(answer)))

    def book(self, name=SALE, answer=None, **kw):
        answer = answer or self.ask(sale_ref=name)[1]
        self.shop.book(name, [{"name": f"row-{l['line_id']}", "item_code": q["item_code"], "qty": q["qty"], "uom": "Nos", "payer_covered_qty": l["covered_qty"],
                               "payer_share": f"{l['payer_share_minor'] / 100:.2f}", "patient_share": f"{l['patient_share_minor'] / 100:.2f}"} for l, q in zip(answer["lines"], LINES)], **kw)
        self.shop.record_of(name, kw.get("doctype") or "POS Invoice")["answer"] = json.dumps(answer)
        return answer

    def give_back(self, name, line, qty, back, sale=SALE):
        self.shop.book(name, [{"name": f"{name}-1", "item_code": "x", "qty": -qty, "uom": "Nos", "pos_invoice_item": f"row-{line}", "payer_back": back}],
                       is_return=1, payer_claim_ref=f"GEN-INS-{sale}")

    def tell(self):
        return self.svc.tell(dict(self.svc.shop))


class AtTheTill(Linked):
    def test_approved_is_the_plans_split_with_the_insurers_number(self):
        plain = T.Base.coverage(self, sale_ref="X", lines=LINES)
        self.shop.find("PP ICP Plan", "Generic Silver")["link"] = None
        self.assertEqual(self.shares(self.ask()[1]), PLAN)
        self.assertEqual(self.shares(plain[1]), PLAN)
        self.shop.find("PP ICP Plan", "Generic Silver")["link"] = "Kingsmead"
        code, out = self.ask()
        self.takes(out)
        self.assertEqual((code, self.shares(out), self.held["status"]), (200, PLAN, "Approved"))
        number = self.held["approval_number"]
        self.assertTrue(number.startswith("PRACTICE-"))
        self.assertEqual((out["code"], out["message"]), (f"approval:{number}", f"Generic Insurer approved: {number}."))

    def test_part_approved_leaves_the_rest_to_the_customer_with_the_insurers_reason(self):
        self.member("GEN-01")
        out = self.ask()[1]
        self.takes(out)
        self.assertEqual(self.shares(out), [PLAN[0], 0])
        last = out["lines"][1]
        self.assertEqual((last["covered"], last["covered_qty"], last["message"]), (False, 0, "Generic Insurer did not approve it: it needs a letter from the doctor."))
        self.assertEqual(self.held["said"], "PHD-PARA-500: it needs a letter from the doctor")

    def test_refused_says_why_and_the_next_press_asks_again(self):
        self.member("GEN-00")
        out = self.ask()[1]
        self.takes(out)
        self.assertEqual(out, {"answer": "no_cover", "code": "refused", "message": "Generic Insurer did not approve: the cover of this member has ended."})
        self.assertEqual((self.held["status"], self.held["ask"]), ("Refused", 1))
        self.member("GEN-05")                               # the insurer, or the clerk, put it right
        self.assertEqual(self.shares(self.ask()[1]), PLAN)
        self.assertEqual((self.held["status"], self.held["ask"], self.held["said"]), ("Approved", 2, ""))

    def test_no_answer_is_the_tills_own_words_and_the_same_question_next_time(self):
        self.member("GEN-03")
        self.assertEqual(self.ask()[0], 503)                # the till: cannot be reached right now, ask again in a minute
        self.assertEqual((self.held["status"], self.held["ask"]), ("Asking", 1))
        self.assertEqual(self.ask()[0], 503)
        self.assertEqual(self.held["ask"], 1)

    def test_an_insurer_that_takes_its_time(self):
        self.member("GEN-02")
        for _ in range(2):
            out = self.ask()[1]
            self.takes(out)
            self.assertEqual((out["code"], out["message"]), ("waiting", "Waiting for Generic Insurer to decide. Hold the sale, or press Payer again in a few minutes."))
        self.clock[0] += 21
        self.assertEqual(self.shares(self.ask()[1]), PLAN)
        self.assertEqual((self.held["status"], self.held["ask"]), ("Approved", 1))

    def test_a_plan_that_names_no_link_reads_and_writes_nothing_more(self):
        self.shop.find("PP ICP Plan", "Generic Silver")["link"] = None
        self.shop.calls.clear()
        self.ask()
        self.assertEqual([c for c in self.shop.calls if c[0] != "list" or c[1] in (A, "PP ICP Insurer Link")], [])
        self.shop.add("PP ICP Plan", name="no")
        self.assertEqual(self.shop.rows(A), [])

    def test_a_store_that_has_not_taken_the_update_keeps_its_payer(self):
        read = self.shop.get_list

        def older(url, key, doctype, fields, *a, **k):
            if "link" in fields:
                raise app.NoSuchField("the shop answered 417")
            return read(url, key, doctype, fields, *a, **k)
        self.shop.get_list = older
        self.assertEqual(self.shares(self.ask()[1]), PLAN)

    def test_a_right_lost_on_the_link_is_no_cover_never_a_cover_nobody_approved(self):
        read = self.shop.get_list
        self.shop.get_list = lambda url, key, doctype, fields, *a, **k: [] if doctype == "PP ICP Insurer Link" else read(url, key, doctype, fields, *a, **k)
        self.assertEqual(self.ask()[0], 503)

    def test_a_sale_the_plan_pays_nothing_of_is_never_asked(self):
        out = self.ask(lines=[dict(LINES[0], item_code="PHD-VITC")])[1]
        self.assertEqual((out["answer"], out["code"], self.shop.rows(A)), ("no_cover", "pays_nothing", []))


class OverHttp(Linked):
    """The pretend insurer at an address, as a partner's service is."""
    LINK = {"kind": I.SERVICE, "service_key": "standin-key", "insurer_code": "KM"}

    def setUp(self):
        self.insurer = insurer_service.Insurer(now=lambda: self.clock[0], sleep=lambda s: time.sleep(1.2))
        self.insurer.signed = lambda *a: True               # the tests' clock is not the wall's; test_promises.py checks the signature
        srv = insurer_service.make_server(self.insurer, 0)
        threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.LINK = dict(self.LINK, address=f"http://127.0.0.1:{srv.server_address[1]}")
        super().setUp()

    def asked(self, call="ask"):
        return [b for c, b in self.insurer.calls if c == call]

    def test_what_the_insurer_is_sent(self):
        self.ask(lines=[*LINES, {"line_id": "L3", "item_code": "PHD-VITC", "qty": 1, "uom": "Nos", "amount": 30, "discount": 0}],
                 prescription={"reference": "RX-1", "prescriber": "Dr A", "prescriber_licence": "L-9"})
        q, = self.asked()
        self.assertEqual({k: v for k, v in q.items() if k != "lines"}, {
            "v": 1, "call": "ask", "insurer": "KM", "site": "shop.example", "sale": f"GEN-INS-{SALE}", "ask": 1, "date": "2026-10-23", "store": "Pharmacy Dispensary",
            "approval": None, "request": None, "plan": "Generic Silver", "currency": "KES", "currency_exponent": 2,
            "member": {"number": "GEN-000123", "card_serial": None, "policy_number": "POL-9"},
            "prescription": {"reference": "RX-1", "prescriber": "Dr A", "prescriber_licence": "L-9"}})
        self.assertEqual([(l["line"], l["amount_minor"], l["payer_share_minor"], l["qty"]) for l in q["lines"]], [("L1", 24000, PLAN[0], 2), ("L2", 5000, PLAN[1], 2)])
        self.assertNotIn("PHD-VITC", json.dumps(q))         # what the customer pays is none of the insurer's business

    def test_the_same_sale_with_the_same_lines_has_one_approval(self):
        first = self.ask()[1]
        self.clock[0] += 11 * 60                            # Pay asks again after ten minutes
        self.assertEqual(self.ask()[1], first)
        self.assertEqual(len(self.asked()), 1)
        self.assertEqual(self.held["asked_at"], int(self.clock[0]))

    def test_changed_lines_replace_the_first(self):
        self.ask()
        out = self.ask(lines=[dict(LINES[0], qty=1, amount=120), LINES[1]])[1]
        self.assertEqual([(q["ask"], q["approval"]) for q in self.asked()], [(1, None), (2, "KM-000001")])
        self.assertEqual((self.insurer.open(), out["code"], self.held["approval_number"]), ({f"GEN-INS-{SALE}": "KM-000002"}, "approval:KM-000002", "KM-000002"))
        self.ask()                                          # and back again: the first approval is gone, so it is a question of its own
        self.assertEqual(([q["ask"] for q in self.asked()], self.insurer.open()), ([1, 2, 3], {f"GEN-INS-{SALE}": "KM-000003"}))

    def test_a_sale_taken_up_from_hold_has_a_new_reference_and_keeps_its_approval(self):
        """As the till does it: the held sale comes back under another ``sale_ref``."""
        first = self.ask()[1]
        out = self.ask(sale_ref="TAKEN-UP")[1]
        self.assertEqual((out["code"], out["claim_ref"], self.shares(out), len(self.asked())), (first["code"], "GEN-INS-TAKEN-UP", self.shares(first), 1))
        self.assertEqual([(a["status"], a["asked_as"]) for a in self.shop.rows(A)], [("Moved", f"GEN-INS-{SALE}"), ("Approved", f"GEN-INS-{SALE}")])
        out = self.ask(sale_ref="AGAIN")[1]                 # and held once more
        self.assertEqual((len(self.asked()), self.insurer.open()), (1, {f"GEN-INS-{SALE}": "KM-000001"}))
        self.book("AGAIN", out)
        self.give_back("RET-1", "L2", 2, "-36.80", sale="AGAIN")
        self.clock[0] += 2 * HOUR
        self.assertEqual(self.tell(), {"used": 1, "closed": 0, "returns": 1, "left": 0})        # neither of the moved ones is closed
        self.assertEqual((self.asked("cancel"), self.asked("return")[0]["sale"]), ([], f"GEN-INS-{SALE}"))

    def test_another_basket_of_the_same_patient_never_touches_the_one_on_hold(self):
        """The medicine waits for the insurer, on hold, and the patient buys the rest."""
        self.member("GEN-02")
        self.ask()
        self.member("GEN-05")
        self.shop.find(A, f"GEN-INS-{SALE}")["basis"] = "the held sale's own"
        self.assertEqual(self.ask(sale_ref="REST", lines=[LINES[1]])[1]["code"], "approval:KM-000001")
        self.assertEqual((self.held["status"], [q["sale"] for q in self.asked()]), ("Waiting", [f"GEN-INS-{SALE}", "GEN-INS-REST"]))

    def test_two_drafts_in_desk_for_one_patient_keep_their_own_shares(self):
        """A Desk draft keeps its reference. Two with the same lines: the second goes on with the first's approval, and the first, asked again,
        has one of its own, by a name of its own."""
        one, two = self.ask(sale_ref="INV-1")[1], self.ask(sale_ref="INV-2")[1]
        self.assertEqual(one["code"], two["code"])
        again = self.ask(sale_ref="INV-1")[1]
        self.assertEqual((again["code"], self.shares(again)), ("approval:KM-000002", PLAN))
        self.assertEqual(self.insurer.open(), {"GEN-INS-INV-1": "KM-000001", "GEN-INS-INV-1-2": "KM-000002"})
        self.ask(sale_ref="INV-1", lines=[LINES[0]])        # and changes nothing of the second
        self.assertEqual((self.insurer.open()["GEN-INS-INV-1"], self.ask(sale_ref="INV-2")[1]["code"]), ("KM-000001", "approval:KM-000001"))

    def test_a_customer_corrected_on_the_sale_is_the_approvals_own(self):
        """The wrong patient picked first, then the right one, on the same sale; and then the sale waits on hold."""
        self.shop.add("Customer", name="C3")
        self.shop.add("PP ICP Member", name="m3", customer="C3", plan="Generic Silver", payer="GEN-INS", active=1, member_number="GEN-77")
        self.ask()
        out = self.ask(customer="C3", member="m3")[1]
        self.assertEqual((self.held["customer"], self.insurer.open()), ("C3", {f"GEN-INS-{SALE}": "KM-000002"}))
        self.assertEqual(self.ask(sale_ref="TAKEN-UP", customer="C3", member="m3")[1]["code"], out["code"])
        self.assertEqual(len(self.asked()), 2)

    def test_an_insurer_still_deciding_goes_on_while_the_sale_is_on_hold(self):
        self.member("GEN-02")
        self.ask()
        self.clock[0] += 21
        self.assertEqual(self.ask(sale_ref="TAKEN-UP")[1]["code"], "approval:KM-000001")
        self.assertEqual([(q["sale"], q["ask"], q["request"]) for q in self.asked()], [(f"GEN-INS-{SALE}", 1, None), (f"GEN-INS-{SALE}", 1, "RQ-1")])

    def test_a_second_sale_to_the_same_patient_is_a_question_of_its_own(self):
        """The first is booked, and the pass has not noted it yet."""
        self.book()
        self.assertEqual(self.ask(sale_ref="SECOND")[1]["code"], "approval:KM-000002")
        self.assertEqual(set(self.insurer.open()), {f"GEN-INS-{SALE}", "GEN-INS-SECOND"})

    def test_a_sale_never_finished_and_taken_up_by_nobody_is_closed_by_the_reference_the_insurer_knows(self):
        self.ask()
        self.ask(sale_ref="TAKEN-UP")
        self.clock[0] += 2 * HOUR
        self.assertEqual((self.tell()["closed"], self.insurer.open(), self.asked("cancel")[0]["sale"]), (1, {}, f"GEN-INS-{SALE}"))

    def test_a_taking_over_cut_off_half_way_goes_on_at_the_next_press(self):
        self.ask()
        insert = self.shop.insert

        def refuse(*a):
            raise app.ShopUnreadable("timed out")
        self.shop.insert = refuse
        self.assertEqual(self.ask(sale_ref="TAKEN-UP")[0], 503)
        self.shop.insert = insert
        self.assertEqual((self.ask(sale_ref="TAKEN-UP")[1]["code"], self.insurer.open()), ("approval:KM-000001", {f"GEN-INS-{SALE}": "KM-000001"}))

    def test_an_answer_lost_on_the_way_is_the_same_approval_next_time(self):
        self.insurer.mode = "lost"
        self.assertEqual(self.ask()[0], 503)
        self.insurer.mode = "up"
        self.assertEqual(self.ask()[1]["code"], "approval:KM-000001")
        self.assertEqual([q["ask"] for q in self.asked()], [1, 1])

    def test_a_slow_insurer_is_no_cover_inside_the_doors_five_seconds(self):
        self.insurer.mode, self.insurer.sleep = "slow", lambda s: time.sleep(5)
        t = time.monotonic()
        self.assertEqual(self.ask()[0], 503)
        self.assertLess(time.monotonic() - t, 4.7)

    def test_a_slow_store_leaves_the_insurer_what_is_left(self):
        write = self.shop.insert
        self.shop.insert = lambda *a: (time.sleep(0.5), write(*a))[1]
        self.insurer.mode, self.insurer.sleep = "slow", lambda s: time.sleep(5)
        read = self.shop.get_list
        self.shop.get_list = lambda *a, **k: (time.sleep(0.25), read(*a, **k))[1]
        t = time.monotonic()
        self.assertEqual(self.ask()[0], 503)
        self.assertLess(time.monotonic() - t, 4.7)

    def test_an_approval_that_could_not_be_written_is_no_cover(self):
        update = self.shop.update

        def refuse(url, key, doctype, name, values, wait=0):
            raise app.ShopUnreadable("timed out")
        self.shop.update = refuse
        self.assertEqual(self.ask()[0], 503)
        self.shop.update = update
        self.assertEqual((self.held["status"], self.ask()[1]["code"]), ("Asking", "approval:KM-000001"))

    def test_only_an_answer_in_the_contract_counts(self):
        good = [{"line": "L1", "share_minor": 100}, {"line": "L2", "share_minor": 0}]
        for bad in ({}, {"state": "approved"}, {"state": "approved", "approval": "", "lines": good}, {"state": "approved", "approval": "a;b", "lines": good},
                    {"state": "approved", "approval": "x" * 41, "lines": good}, {"state": "approved", "approval": "<b>", "lines": good}, {"state": "approved", "approval": 7, "lines": good},
                    {"state": "approved", "approval": "A", "lines": good[:1]}, {"state": "approved", "approval": "A", "lines": [good[0]] * 2},
                    *({"state": "approved", "approval": "A", "lines": [{"line": "L1", **l}, good[1]]} for l in (
                        {"share_minor": 24001}, {"share_minor": -1}, {"share_minor": 1.5}, {"share_minor": True}, {"share_minor": "9"}, {}, {"share_minor": 1, "qty": 3}, {"share_minor": 1, "qty": "1"})),
                    {"state": "waiting"}, {"state": "waiting", "request": "<i>"}, {"state": "yes"}):
            self.insurer.answer = lambda call, body, bad=bad: (200, bad)
            self.assertEqual(self.ask()[0], 503, bad)
        self.insurer.answer = lambda call, body: (200, {"state": "refused", "sentence": "<b>No.</b> " + "x" * 200})
        out = self.ask()[1]
        self.takes(out)
        self.assertLessEqual(len(out["message"]), 140)

    def test_the_insurers_word_is_the_payers_share(self):
        """More than the plan's rules make it, less, fewer units, or none: what it approves is what it will be billed."""
        self.insurer.decide = lambda sale, b: {"state": "approved", "approval": "A1", "lines": [{"line": "L1", "share_minor": 24000}, {"line": "L2", "share_minor": 1000, "qty": 1, "sentence": "one pack a month."}]}
        out = self.ask()[1]
        self.takes(out)
        self.assertEqual((self.shares(out), out["lines"][1]["covered_qty"], out["lines"][1]["message"]), ([24000, 1000], 1, "Generic Insurer: one pack a month."))
        self.shop.rows(A).clear()                           # each a patient of its own
        self.insurer.decide = lambda sale, b: {"state": "approved", "approval": "A2", "lines": [{"line": "L1", "share_minor": 24000}, {"line": "L2", "share_minor": 5000}]}
        out = self.ask(sale_ref="R", rounding_minor=-30)[1]
        self.assertEqual((self.shares(out), out["totals"]["patient_share_minor"]), ([24000, 4970], 30))         # the rounding is the customer's
        self.shop.rows(A).clear()
        self.insurer.decide = lambda sale, b: {"state": "approved", "approval": "A3", "lines": [{"line": l, "share_minor": 0} for l in ("L1", "L2")]}
        out = self.ask(sale_ref="Z")[1]
        self.assertEqual((out["answer"], out["message"], self.shop.find(A, "GEN-INS-Z")["status"]), ("no_cover", "Generic Insurer did not approve it.", "Refused"))

    def test_free_packs_of_a_program_stay_named_beside_the_approval(self):
        self.shop.find("PP ICP Plan", "Generic Silver").update(buy_units=1, free_units=1, patient_units=0, patient_days=0)
        out = self.ask()[1]
        self.assertEqual(out["code"], "approval:KM-000001;free:L1=1,L2=1")
        self.assertEqual((app.C.free_of(out["code"]), app.C.approval_of(out["code"])), ({1: Decimal(1), 2: Decimal(1)}, "KM-000001"))
        self.member("GEN-01")
        self.assertEqual(self.ask()[1]["code"], "approval:KM-000002;free:L1=1")       # none of a line it does not pay

    # ── what the timed pass tells ────────────────────────────────────────────

    def test_a_sale_never_finished_is_closed_once_after_an_hour(self):
        self.ask()
        self.clock[0] += 50 * 60
        self.assertEqual((self.tell()["closed"], self.asked("cancel")), (0, []))
        self.clock[0] += 11 * 60
        self.assertEqual([self.tell()["closed"], self.tell()["closed"]], [1, 0])
        told, = self.asked("cancel")
        self.assertEqual((told["sale"], told["ask"], told["approval"]), (f"GEN-INS-{SALE}", 1, "KM-000001"))
        self.assertEqual((self.insurer.open(), self.held["status"]), ({}, "Closed"))
        self.assertEqual(self.ask()[1]["code"], "approval:KM-000002")       # recalled from hold later: a question of its own
        self.assertIsNone(self.asked()[-1]["approval"])

    def test_a_lost_answer_is_closed_too_and_one_still_waiting_has_a_day(self):
        self.insurer.mode = "lost"
        self.ask()
        self.insurer.mode = "up"
        self.member("GEN-02")
        self.shop.add("Customer", name="C3")
        self.shop.add("PP ICP Member", name="m3", customer="C3", plan="Generic Silver", payer="GEN-INS", active=1, member_number="GEN-02")
        self.ask(sale_ref="W", customer="C3", member="m3")
        self.clock[0] += 2 * HOUR
        self.assertEqual(self.tell()["closed"], 1)
        self.assertEqual((self.held["status"], self.shop.find(A, "GEN-INS-W")["status"]), ("Closed", "Waiting"))
        self.clock[0] += 23 * HOUR
        self.assertEqual(self.tell()["closed"], 1)

    def test_a_booked_sale_is_used_and_never_closed(self):
        self.book()
        self.clock[0] += 2 * HOUR
        self.assertEqual(self.tell(), {"used": 1, "closed": 0, "returns": 0, "left": 0})
        self.assertEqual((self.held["status"], self.held["sale"], self.held["sale_doctype"]), ("Used", SALE, "POS Invoice"))
        self.clock[0] += 60 * HOUR
        self.assertEqual((self.tell(), self.asked("cancel")), ({"used": 0, "closed": 0, "returns": 0, "left": 0}, []))

    def test_a_draft_invoice_in_desk_that_was_never_submitted_is_closed(self):
        self.book(doctype="Sales Invoice", docstatus=0)
        self.clock[0] += 2 * HOUR
        self.assertEqual(self.tell()["closed"], 1)

    def test_a_cancelled_sale_is_closed_once(self):
        self.book()
        self.clock[0] += 2 * HOUR
        self.tell()
        self.shop.find("POS Invoice", SALE)["docstatus"] = 2
        self.assertEqual([self.tell()["closed"], self.tell()["closed"], len(self.asked("cancel"))], [1, 0, 1])
        self.assertEqual(self.insurer.open(), {})

    def test_a_sale_cancelled_within_the_hour_is_closed_once(self):
        self.book()
        self.shop.find("POS Invoice", SALE)["docstatus"] = 2
        self.assertEqual([self.tell()["closed"], self.tell()["closed"]], [1, 0])
        self.clock[0] += 2 * HOUR
        self.assertEqual((self.tell()["closed"], len(self.asked("cancel"))), (0, 1))

    def test_each_return_is_told_once_with_what_is_left(self):
        self.book()
        self.give_back("RET-1", "L1", 1, "-96.00")
        self.assertEqual([self.tell()["returns"], self.tell()["returns"]], [1, 0])
        self.give_back("RET-2", "L1", 1, "-96.00")
        self.give_back("RET-3", "L2", 2, "-36.80")
        self.clock[0] += 2 * HOUR                           # and the sale is noted as used in the same pass
        self.assertEqual(self.tell(), {"used": 1, "closed": 0, "returns": 2, "left": 0})
        told = self.asked("return")
        self.assertEqual([(t["return"], t["approval"], t["lines"], t["back_minor"]) for t in told], [
            ("RET-1", "KM-000001", [{"line": "L1", "qty": 1.0, "back_minor": 9600}], 9600), ("RET-2", "KM-000001", [{"line": "L1", "qty": 1.0, "back_minor": 9600}], 9600),
            ("RET-3", "KM-000001", [{"line": "L2", "qty": 2.0, "back_minor": 3680}], 3680)])
        self.assertEqual((told[0]["left_minor"], told[-1]["left_minor"], self.held["told"]), (sum(PLAN) - 9600, 0, "RET-1\nRET-2\nRET-3"))

    def test_a_sale_that_came_back_whole_leaves_nothing_though_the_total_was_rounded(self):
        self.insurer.decide = lambda sale, b: {"state": "approved", "approval": "A1", "lines": [{"line": "L1", "share_minor": 24000}, {"line": "L2", "share_minor": 5000}]}
        self.book(answer=self.ask(rounding_minor=-30)[1])
        self.give_back("RET-1", "L1", 2, "-240.00")
        self.give_back("RET-2", "L2", 2, "-49.70")
        self.tell()
        self.assertEqual([t["left_minor"] for t in self.asked("return")][-1], 0)

    def test_a_return_an_insurer_did_not_hear_is_told_at_the_next_pass(self):
        self.book()
        self.give_back("RET-1", "L1", 1, "-96.00")
        self.insurer.mode = "down"
        self.assertEqual((self.tell()["left"], self.held["told"] if "told" in self.held else None), (1, None))
        self.insurer.mode = "up"
        self.assertEqual((self.tell()["returns"], self.held["told"]), (1, "RET-1"))

    def test_a_sale_whose_days_closing_was_cancelled_is_closed(self):
        self.book(payer_journal=None)
        self.clock[0] += 2 * HOUR
        self.assertEqual(self.tell()["closed"], 1)

    def test_the_till_that_uses_an_approval_as_the_pass_runs_keeps_it(self):
        self.ask()
        self.clock[0] += 2 * HOUR
        sales = self.svc.sales_of

        def meanwhile(shop, refs):                          # the pass has read it; the cashier takes the sale up
            self.svc.sales_of = sales
            self.ask()
            return sales(shop, refs)
        self.svc.sales_of = meanwhile
        self.assertEqual((self.tell()["closed"], self.asked("cancel"), self.held["status"]), (0, [], "Approved"))

    def test_an_insurer_that_is_silent_never_holds_up_another(self):
        self.shop.add("PP ICP Insurer Link", name="Other", title="Other", kind=I.PRACTICE)
        for i in range(6):
            for link in ("Kingsmead", "Other"):
                self.shop.add(A, name=f"{link}-{i}", claim_ref=f"{link}-{i}", asked_as=f"{link}-{i}", status="Approved", link=link, ask=1, asked_at=int(T.NOW) - 2 * HOUR, basis="b", digits=2, answer="{}")
        self.insurer.mode = "down"
        self.assertEqual(self.tell(), {"used": 0, "closed": 6, "returns": 0, "left": 6})
        self.assertEqual(len(self.asked("cancel")), app.SILENT_MOST)

    def test_a_return_of_a_sale_nobody_approved_tells_nobody(self):
        self.shop.find("PP ICP Plan", "Generic Silver")["link"] = None
        self.book()
        self.give_back("RET-1", "L1", 1, "-96.00")
        self.assertEqual((self.tell()["returns"], self.asked("return")), (0, []))

    def test_an_insurer_that_is_down_is_told_at_the_next_pass(self):
        self.ask()
        self.clock[0] += 2 * HOUR
        self.insurer.mode = "down"
        self.assertEqual((self.tell()["left"], self.held["status"]), (1, "To close"))
        self.insurer.mode = "up"
        self.assertEqual((self.tell()["closed"], self.held["status"]), (1, "Closed"))

    def test_the_till_never_uses_an_approval_being_closed(self):
        self.ask()
        self.clock[0] += 2 * HOUR
        self.insurer.mode = "down"
        self.tell()
        self.insurer.mode = "up"
        self.assertEqual(self.ask()[1]["code"], "approval:KM-000002")       # recalled while the insurer was not told yet
        self.tell()
        self.assertEqual((self.held["status"], self.insurer.open()), ("Approved", {f"GEN-INS-{SALE}": "KM-000002"}))

    def test_a_sale_asked_again_while_its_cancel_is_on_the_way_keeps_its_new_approval(self):
        self.ask()
        self.clock[0] += 2 * HOUR
        cancel, svc = self.insurer.cancel, self

        def meanwhile(sale, b):
            self.insurer.cancel = cancel
            out = cancel(sale, b)
            svc.asked_again = True
            return out
        self.insurer.cancel = meanwhile
        update = self.shop.update

        def after(url, key, doctype, name, values, wait=0):
            if values.get("status") == "Closed" and getattr(self, "asked_again", None):
                self.fail("the new approval was written over")
            return update(url, key, doctype, name, values, wait)
        real = self.svc.side

        def side(shop, link):
            s = real(shop, link)
            tell = s.cancel

            def cancel_then_ask(**sent):
                got = tell(**sent)
                self.shop.update = update
                self.ask()
                self.shop.update = after
                return got
            s.cancel = cancel_then_ask
            return s
        self.svc.side = side
        self.tell()
        self.assertEqual((self.held["status"], self.held["approval_number"]), ("Approved", "KM-000002"))

    def test_one_store_that_fails_never_stops_the_pass(self):
        self.shop.fail = True
        self.assertEqual(self.svc.run(), {"one": {"error": "ShopUnreadable"}})

    def test_a_store_with_no_link_is_one_read(self):
        self.shop.rows("PP ICP Insurer Link").clear()
        self.shop.calls.clear()
        self.assertEqual((self.tell()["left"], len(self.shop.calls)), (0, 1))

    # ── the claim ────────────────────────────────────────────────────────────

    def test_the_approval_number_goes_on_the_claim_and_in_the_file(self):
        self.book()
        self.call("/icp/press/claims", press("PP ICP Payer", "GEN-INS"), "claims")
        self.assertEqual(self.shop.find("PP ICP Claim", f"GEN-INS-{SALE}")["approval"], "KM-000001")
        self.shop.find("PP ICP Payer", "GEN-INS").update(date_format="DD/MM/YYYY", file_columns=[
            {"shows": "The same text on every row", "heading": "FACILITY", "text": "PH-0042"}, {"shows": "Approval number", "heading": "AUTH_NO"}, {"shows": "Sale date", "heading": "SERVICE DATE"},
            {"shows": "Customer"}, {"shows": "GTIN", "heading": None}, {"shows": "Payer share", "heading": "NET"}])
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        batch, = self.shop.rows("PP ICP Claim Batch")
        self.assertEqual(batch["csv"].splitlines()[:2], ["FACILITY,AUTH_NO,SERVICE DATE,Customer,GTIN,NET", "PH-0042,KM-000001,23/10/2026,C1,,192.00"])
        self.assertEqual(batch["held"], f"GEN-INS-{SALE}")


class ManyStores(unittest.TestCase):
    """The pass as CitiXsys hosting runs it: by its schedule, over every connected store, each with its own key and name."""

    def test_each_store_is_told_for_by_its_own_key_and_one_that_fails_stops_no_other(self):
        shops_, seen, told = {f"https://shop-{n}.ivendnext.com": T.FakeShop() for n in "abc"}, set(), []

        class Api:
            def __getattr__(self, name):
                def call(url, key, *a, **kw):
                    seen.add((url, key))
                    return getattr(shops_[url], name)(url, key, *a, **kw)
                return call

        class Side:
            def __init__(self, link, site, anywhere, now):
                self.site, self.anywhere = site, anywhere

            def cancel(self, **sent):
                told.append((self.site, self.anywhere, sent["sale"]))
                return True
        store = app.shops.FileStore(os.path.join(tempfile.mkdtemp(), "shops.json"))
        for url, shop in shops_.items():
            n = url[13]
            store.put(url[8:], {"site": url[8:], "url": url, "secrets": {"user:icp@x": f"key-{n}"}})
            shop.add("PP ICP Insurer Link", name="K", kind=I.SERVICE)
            shop.add(A, name=f"S-{n}", status="Approved", link="K", asked_as=f"S-{n}", ask=1, asked_at=int(T.NOW) - 2 * HOUR, digits=2, answer="{}")
        shops_["https://shop-a.ivendnext.com"].fail = True
        svc = app.Service({"IVN_LIBRARY_APP": "pp_icp", "ICP_PREFIX": "PP ICP"}, store=store, api=Api(), now=lambda: T.NOW, sides=Side)
        with unittest.mock.patch.object(app, "Service", lambda conf: svc):
            self.assertEqual(app.lambda_handler({"ivn_schedule": "pass"}), {"schedule": "pass", "shops": 3})
        self.assertEqual(sorted(told), [("shop-b.ivendnext.com", False, "S-b"), ("shop-c.ivendnext.com", False, "S-c")])      # False: only an address on the internet
        self.assertEqual(seen, {(f"https://shop-{n}.ivendnext.com", f"key-{n}") for n in "abc"})
        self.assertEqual(sorted(app.function.Claimed(store, 60).sites()), sorted(u[8:] for u in shops_))        # every store is free for the next run

    def test_the_hosting_runs_the_pass(self):
        with open(os.path.join(os.path.dirname(HERE), "app.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["schedule"], {"pass": "rate(15 minutes)"})


class Columns(T.Base):
    """The claims file in a payer's own columns: here every one there is."""

    def setUp(self):
        super().setUp()
        self.shop.find("PP ICP Payer", "GEN-INS").update(date_format="YYYYMMDD", file_columns=[{"shows": k} for k in app.K.SHOWS])

    def booked(self, name="PHD-26-0001"):
        return self.shop.book(name, T.door_lines(self.coverage(sale_ref=name)[1]))

    def file(self):
        self.call("/icp/press/claims", press("PP ICP Payer", "GEN-INS"), "claims")
        return self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")[1]["message"]["body"]

    def test_every_column_shows_what_the_standard_file_has(self):
        self.booked()
        self.file()
        rows = list(csv.DictReader(io.StringIO(self.shop.rows("PP ICP Claim Batch")[0]["csv"])))
        self.shop.find("PP ICP Payer", "GEN-INS").update(date_format=None, file_columns=[])
        c = self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0001")
        standard = list(csv.DictReader(io.StringIO(app.K.claims_file([dict(c, status="Ready")], {"code": "GEN-INS"}))))
        self.assertEqual(len(rows), 2)
        for mine, theirs in zip(rows, standard):
            self.assertEqual({app.K.SHOWS[k]: v for k, v in mine.items() if app.K.SHOWS.get(k) in theirs}, dict(theirs, sale_date="20261023"))

    def test_a_press_cut_off_is_finished_although_the_file_does_not_name_the_sale(self):
        self.shop.find("PP ICP Payer", "GEN-INS")["file_columns"] = [{"shows": "Item"}, {"shows": "Payer share"}]
        self.booked()
        self.booked("PHD-26-0002")
        update, n = self.shop.update, []

        def cut_off(url, key, doctype, name, values, wait=0):
            if doctype == "PP ICP Claim" and n:
                raise app.ShopUnreadable("cut off")
            n.append(name)
            return update(url, key, doctype, name, values, wait)
        self.shop.update = cut_off
        self.assertIn("1 claims of", self.file())
        self.shop.update = update
        self.assertIn("is complete: its last 1 claims are marked sent", self.file())
        self.assertEqual((len(self.shop.rows("PP ICP Claim Batch")), {c["status"] for c in self.shop.rows("PP ICP Claim")}), (1, {"Submitted"}))

    def test_a_store_on_an_older_manifest_has_the_standard_file(self):
        read = self.shop.get_list

        def older(url, key, doctype, fields, *a, **k):
            if {"approval", "held", "date_format"} & set(fields):
                raise app.NoSuchField("the shop answered 417")
            return read(url, key, doctype, fields, *a, **k)
        self.shop.get_list = older
        self.booked()
        self.assertIn("1 claims in", self.file())
        self.assertEqual(self.shop.rows("PP ICP Claim Batch")[0]["csv"].splitlines()[0], ",".join(app.K.FILE_COLUMNS))


if __name__ == "__main__":
    unittest.main()
