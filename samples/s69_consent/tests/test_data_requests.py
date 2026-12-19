"""S69's laptop tests (0.2.0, 0.3.0): the data requests register. A customer's request to see, correct or erase their data, or
to stop all messages, is recorded with the customer's ID alone (no copied name, a name with no personal data), moved by
a Sales Manager through Received, Identity checked, Answered or Refused, each step saying what it needs; the senders'
reader role never reads it; what was sent stays private; the open requests are listed by the date to answer by. That an
update keeps every consent is proved by the App library copy's script and on the bench.

    python3 -m unittest discover -s samples/s69_consent/tests -p 'test_*.py'
"""
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
P = MANIFEST["prefix"]
REQ = f"{P} Data Request"
DT = {d["name"]: d for d in MANIFEST["doctypes"]}
F = {f["fieldname"]: f for f in DT[REQ]["fields"]}
WF = next(w for w in MANIFEST.get("workflows") or [] if w["document_type"] == REQ)
STATES = {s["state"]: s for s in WF["states"]}


def st(name):
    return f"{P} {name}"


class DataRequestTest(unittest.TestCase):
    def test_the_four_requests_and_the_two_dates(self):
        self.assertEqual(F["request"]["options"].split("\n"), ["See my data", "Correct my data", "Erase my data", "Stop all messages"])
        self.assertEqual((F["received_on"]["reqd"], F["received_on"]["default"], F["due_on"]["reqd"]), (1, "Today", 1))

    def test_the_request_keeps_the_customers_id_alone(self):
        self.assertEqual((F["customer"]["fieldtype"], F["customer"]["options"]), ("Link", "Customer"))
        copied = [f["fieldname"] for f in DT[REQ]["fields"] if f.get("fetch_from")]
        self.assertEqual(copied, [])                               # an erasure leaves no copy of a name here
        self.assertEqual(DT[REQ]["autoname"], "CNS-R-.#######")   # no personal data in names, URLs or logs; its own counter
        self.assertEqual(DT[REQ]["title_field"], "customer")
        self.assertFalse(DT[REQ].get("make_attachments_public"))
        self.assertEqual(F["answer_file"]["fieldtype"], "Attach")

    def test_the_senders_reader_never_reads_a_request(self):
        roles = {p["role"] for p in DT[REQ]["permissions"]}
        self.assertNotIn(f"{P} Reader", roles)
        self.assertEqual(roles, {"System Manager", "Sales Manager", "Sales User"})
        su = next(p for p in DT[REQ]["permissions"] if p["role"] == "Sales User")
        self.assertEqual((su["create"], su["delete"], su["export"]), (1, 0, 0))   # store staff record; a manager deletes

    def test_the_workflow_moves_by_a_sales_manager_and_closes_at_the_end(self):
        self.assertEqual(set(STATES), {st("Received"), st("Identity checked"), st("Answered"), st("Refused")})
        self.assertEqual(WF["states"][0]["state"], st("Received"))
        self.assertEqual({t["allowed"] for t in WF["transitions"]}, {"Sales Manager"})
        moves = {(t["state"], t["next_state"]) for t in WF["transitions"]}
        self.assertEqual(moves, {(st("Received"), st("Identity checked")), (st("Identity checked"), st("Answered")),
                                 (st("Received"), st("Refused")), (st("Identity checked"), st("Refused")), (st("Refused"), st("Received"))})
        self.assertNotIn((st("Received"), st("Answered")), moves)  # no answer before the identity is checked
        closed = {s: STATES[s].get("update_value") for s in STATES if STATES[s].get("update_field") == "closed"}
        self.assertEqual(closed, {st("Received"): "0", st("Identity checked"): "0", st("Answered"): "1", st("Refused"): "1"})

    def test_each_step_says_what_it_needs(self):
        need = {r["conditions"][0]["value"]: r["field"] for r in MANIFEST["save_rules"]
                if r["record_type"] == REQ and r["kind"] == "required_when"}
        self.assertEqual(need, {st("Identity checked"): "identity_note", st("Answered"): "answer", st("Refused"): "refused_reason"})
        for r in MANIFEST["save_rules"]:
            if r["record_type"] == REQ:
                self.assertEqual((r["mode"], r["conditions"][0]["field"], r["conditions"][0]["operator"]), ("refuse", "workflow_state", "="))
                self.assertNotIn("enabled", r)                     # on from the install
        # 0.3.0: each refusal says what to fill in and what to choose next, never a bare "... is required."
        said = {r["field"]: r.get("message") for r in MANIFEST["save_rules"] if r["record_type"] == REQ}
        self.assertEqual(said, {
            "identity_note": "Write how the identity was checked, then save. If you pressed Check identity, choose it again under Actions.",
            "answer": "Write what was done, then save. If you pressed Answer, choose it again under Actions.",
            "refused_reason": "Write why it was refused, then save. If you pressed Refuse, choose it again under Actions.",
        })
        steps = {"identity_note": "Check identity", "answer": "Answer", "refused_reason": "Refuse"}
        for field, words in said.items():
            self.assertLessEqual(len(words), 140)                  # the site's longest rule message
            self.assertIn(F[field]["label"].lower(), words.lower())
            self.assertIn(f"If you pressed {steps[field]}, choose it again under Actions.", words)   # true after a plain save too

    def test_open_requests_by_the_date_to_answer_by_and_under_the_customer(self):
        rep = next(r for r in MANIFEST["reports"] if r["ref_doctype"] == REQ)
        self.assertEqual((rep["filters"], rep["order_by"]), ([["closed", "=", 0]], "due_on asc"))
        self.assertTrue(set(rep["columns"]) <= set(F) | {"name", "workflow_state"})
        self.assertIn({"doctype": "Customer", "link_doctype": REQ, "link_fieldname": "customer", "group": "Consent"}, MANIFEST["links"])


if __name__ == "__main__":
    unittest.main()
