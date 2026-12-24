"""S81 0.3.0's laptop tests of the delivery claim: a record of its own beside the return follow-up, made from a goods receipt by the
person who found the fault, with what is wrong and which goods and no amount; the rest is fetched. Its steps, who takes them and what
each needs; a closed claim may be opened again. Its report, count and bell read the claims that have not finished, the bell counted
from the day the claim was made; they stay right with steps of the retailer's own. Rejected at receipt reads the engine's own receipts.

    python3 -m unittest discover -s samples/s81_supplier_returns/tests -p 'test_*.py'
"""
import json
import unittest

from test_retailer_steps import BUYER, CLOSED, CREDITED, DESK, DISPUTED, FINANCE, MANIFEST, P, RAISED, Site, lists, new

CLAIM, STORE = f"{P} Delivery Claim", f"{P} Store"
DT, WF = MANIFEST["doctypes"][1], MANIFEST["workflows"][1]
FIELDS = {f["fieldname"]: f for f in DT["fields"]}
REPORT, REJECTED = MANIFEST["reports"][1:]
OPEN = [["workflow_state", "!=", CREDITED], ["workflow_state", "!=", CLOSED], ["finished_as", "is", "not set"]]


def rights(role):
    return {k for k, v in next(p for p in DT["permissions"] if p["role"] == role).items() if k != "role" and v}


class ClaimTest(unittest.TestCase):
    def test_a_claim_asks_for_the_receipt_what_is_wrong_and_which_goods_alone(self):
        self.assertEqual((DT["name"], WF["document_type"]), (CLAIM, CLAIM))
        self.assertEqual([k for k, f in FIELDS.items() if f.get("reqd")], ["receipt", "problem", "goods"])
        self.assertEqual(FIELDS["problem"]["options"], "\nShort\nDamaged\nOvercharged")      # blank first: a person says which
        r = FIELDS["receipt"]
        self.assertFalse(r.get("unique") or r.get("set_only_once"))     # several claims on one receipt; a corrected receipt is picked by hand
        self.assertEqual(json.loads(r["link_filters"]), [["Purchase Receipt", "is_return", "=", 0], ["Purchase Receipt", "status", "!=", "Cancelled"]])
        # Desk's + under Connections fills every link to the record it is pressed on: there is one
        self.assertEqual([k for k, f in FIELDS.items() if f.get("options") == "Purchase Receipt"], ["receipt"])

    def test_the_rest_is_fetched_from_the_receipt(self):
        self.assertEqual({k: f["fetch_from"] for k, f in FIELDS.items() if f.get("fetch_from")}, {
            "supplier": "receipt.supplier", "supplier_name": "receipt.supplier_name", "store": "receipt.set_warehouse",
            "received_on": "receipt.posting_date", "currency": "receipt.currency", "company": "receipt.company"})
        self.assertFalse([k for k, f in FIELDS.items() if f.get("fetch_from") and k != "store" and not f.get("read_only")])
        self.assertTrue(FIELDS["store"].get("fetch_if_empty") and not FIELDS["store"].get("read_only"))
        self.assertEqual((FIELDS["store"]["fieldtype"], FIELDS["store"]["options"]), ("Link", "Warehouse"))      # the store fence

    def test_the_amounts_are_notes_typed_by_a_person(self):
        self.assertEqual([k for k, f in FIELDS.items() if f["fieldtype"] == "Currency"], ["claim_amount", "credit_amount"])
        for k in ("claim_amount", "credit_amount"):
            self.assertEqual(FIELDS[k]["options"], "currency")
            self.assertIn("books nothing", FIELDS[k]["description"])

    def test_a_duplicate_brings_no_amount_answer_credit_or_mark(self):
        self.assertEqual({k for k, f in FIELDS.items() if f.get("no_copy")}, {
            "their_invoice", "raised_on", "claim_amount", "supplier_reference", "dispute_note", "closing_note", "credit_note_no", "credit_note_date",
            "credit_amount", "finished_as"})

    def test_the_steps_who_takes_them_and_what_each_needs(self):
        cut = len(P) + 1
        self.assertEqual({(t["state"][cut:], t["action"][cut:], t["next_state"][cut:], t.get("condition")) for t in WF["transitions"]}, {
            ("Raised", "Dispute", "Disputed", "doc.dispute_note"),
            ("Raised", "Credited", "Credited", "doc.credit_note_no"), ("Disputed", "Credited", "Credited", "doc.credit_note_no"),
            ("Raised", "Close without credit", "Closed", "doc.closing_note"), ("Disputed", "Close without credit", "Closed", "doc.closing_note"),
            ("Closed", "Open again", "Raised", None)})
        self.assertEqual({t["allowed"] for t in WF["transitions"]}, {BUYER})
        self.assertTrue(all(bool(t.get("condition")) == bool(t.get("condition_words")) for t in WF["transitions"]))
        self.assertEqual({s["state"]: s["allow_edit"] for s in WF["states"]}, {RAISED: DESK, DISPUTED: DESK, CREDITED: BUYER, CLOSED: BUYER})
        self.assertTrue({t["workflow_builder_id"] for t in WF["transitions"]} <= {b["id"] for b in WF["workflow_data"]})

    def test_store_staff_and_the_buyer_make_claims_and_delete_none(self):
        self.assertEqual(rights(STORE), {"read", "write", "create", "report", "print"})
        self.assertEqual(rights(BUYER), {"read", "write", "create", "report", "export", "print", "email"})      # e-mail: the claim, to the supplier
        self.assertNotIn(f"{P} Integration", [p["role"] for p in DT["permissions"]])       # no flow makes a claim

    def test_the_report_the_count_and_the_bell_read_the_open_claims_from_the_day_they_were_made(self):
        self.assertEqual((REPORT["ref_doctype"], REPORT["filters"], REPORT["order_by"]), (CLAIM, OPEN, "raised_on asc"))
        self.assertLessEqual({"their_invoice", "currency"}, set(REPORT["columns"]))      # the invoice the buyer quotes; Desk adds the state itself
        card, bell = MANIFEST["number_cards"][1], MANIFEST["notifications"][1]
        self.assertEqual((card["document_type"], card["filters"]), (CLAIM, OPEN))
        self.assertEqual((bell["document_type"], bell["event"], bell["date_changed"], bell["days_in_advance"]), (CLAIM, "Days After", "raised_on", 14))
        self.assertEqual(bell["recipients"], [{"receiver_by_role": BUYER}])
        self.assertEqual((FIELDS["raised_on"]["default"], FIELDS["raised_on"]["read_only"]), ("Today", 1))

    def test_rejected_at_receipt_leaves_out_returns_and_names_its_roles(self):
        self.assertEqual(REJECTED["ref_doctype"], "Purchase Receipt")
        self.assertEqual(REJECTED["filters"], [["is_return", "=", 0], ["docstatus", "=", 1], ["items.rejected_qty", ">", 0]])
        for c in ("supplier_name", "posting_date", "items.warehouse", "items.item_code", "items.rejected_qty", "items.uom", "items.rate", "currency"):
            self.assertIn(c, REJECTED["columns"])
        # named: a report on a retailer's record takes that record's roles as it is made, before the app's own have their right on it
        self.assertEqual(REJECTED["roles"], ["System Manager", BUYER, STORE])

    def test_the_page_shows_both_lists_and_the_claim_is_under_its_receipt_and_supplier(self):
        (page,) = MANIFEST["workspaces"]
        shown = [b["data"]["shortcut_name"] for b in page["blocks"] if b["type"] == "shortcut"]
        self.assertEqual(shown, [s["label"] for s in page["shortcuts"]])
        self.assertEqual(shown, ["Waiting for credit", "Return follow-ups", "Claims waiting for credit", "Delivery claims", "Rejected at receipt"])
        self.assertEqual({(x["doctype"], x["link_fieldname"]) for x in MANIFEST["links"] if x["link_doctype"] == CLAIM},
                         {("Purchase Receipt", "receipt"), ("Supplier", "supplier")})
        self.assertTrue(MANIFEST["property_setters"][1]["value"].endswith("supplier_returns.html#the-claim"))


class ClaimRetailerSteps(unittest.TestCase):
    def waits(self, d):
        self.assertEqual((lists(d, 1), d.finished_as), ((True, True, True), None), d)

    def finished(self, d, how):
        self.assertEqual((lists(d, 1), d.finished_as), ((False, False, False), how), d)

    def test_the_steps_as_the_app_ships_them(self):
        s, d = Site(1), new(dispute_note="Left whole", credit_note_no="CN-1", closing_note="Too small")
        self.waits(d)
        self.assertTrue(s.take(d, f"{P} Dispute", BUYER))
        self.waits(d)
        self.assertTrue(s.take(d, f"{P} Close without credit", BUYER))
        self.finished(d, "Closed")
        self.assertTrue(s.take(d, f"{P} Open again", BUYER))            # the supplier credits late: it waits again
        self.waits(d)
        self.assertTrue(s.take(d, f"{P} Credited", BUYER))
        self.finished(d, "Credited")

    def test_a_check_before_credited_and_a_step_after_it(self):
        s = Site(1)
        s.check_before()
        s.step_after(CREDITED)
        for start in (RAISED, DISPUTED):
            d = new(start, credit_note_no="CN-1")
            self.assertFalse(s.take(d, f"{P} Credited", BUYER))         # nobody goes round the check
            for action in ("Approve", "Reject", "Approve"):
                self.assertTrue(s.take(d, action, FINANCE))
                self.waits(d)
            for action in (f"{P} Credited", "Review"):
                self.assertTrue(s.take(d, action, BUYER))
                self.finished(d, "Credited")

    def test_another_role_credits(self):
        s = Site(1)
        for t in s.wf["transitions"]:
            if t["next_state"] == CREDITED:
                t["allowed"] = FINANCE
        d = new(credit_note_no="CN-1")
        self.assertFalse(s.take(d, f"{P} Credited", BUYER))
        self.assertTrue(s.take(d, f"{P} Credited", FINANCE))
        self.finished(d, "Credited")


if __name__ == "__main__":
    unittest.main()
