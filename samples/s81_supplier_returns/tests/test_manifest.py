"""S81's laptop tests: the manifest passes the kit's checker and nothing the retailer's install refuses; the app calls no
outside address, hosts nothing and books nothing (its one money figure, the credit amount, is a note, and nothing is added
to a retailer's record); the flow makes the follow-up from a submitted return only, setting the return alone, so the site
fetches the rest; the store comes from the goods receipt the goods came on, because a return made with Return in Desk names
none of its own; one return has one follow-up; every step that moves the follow-up names the field it needs, and nothing
leaves Credited or Closed; store staff take Collected only, the buyer the rest; the bell, the report and the card read the
follow-ups that have not finished (test_retailer_steps.py walks them); the rights, the help page. The delivery claim beside
them is test_claims.py's. Data only: no service.

    python3 -m unittest discover -s samples/s81_supplier_returns/tests -p 'test_*.py'
"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools" / "manifest"))
import site_rules  # noqa: E402
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
P = MANIFEST["prefix"]
CASE = f"{P} Return Follow Up"
STORE, BUYER, INTEG = f"{P} Store", f"{P} Buyer", f"{P} Integration"
DT = MANIFEST["doctypes"][0]          # the return follow-up; the delivery claim is test_claims.py's
WF = MANIFEST["workflows"][0]
(FLOW,) = MANIFEST["automation_flows"]
BELL = MANIFEST["notifications"][0]
REPORT = MANIFEST["reports"][0]
CARD = MANIFEST["number_cards"][0]
OUTSIDE = ("extension_subscriptions", "webhooks", "registered_applications", "remote_keys", "desk_actions",
           "custom_fields", "save_rules")
OPEN = [["workflow_state", "!=", f"{P} Credited"], ["workflow_state", "!=", f"{P} Closed"], ["finished_as", "is", "not set"]]


def fields():
    return {f["fieldname"]: f for f in DT["fields"]}


def moves():
    cut = len(P) + 1
    return {(t["state"][cut:], t["action"][cut:], t["allowed"]): t for t in WF["transitions"]}


def rights(role):
    row = next(p for p in DT["permissions"] if p["role"] == role)
    return {k for k, v in row.items() if k != "role" and v}


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])
        self.assertEqual(site_rules.refusals(MANIFEST), [])   # nor anything the retailer's install refuses

    def test_nothing_outside_nothing_on_a_retailers_record_and_the_credit_is_a_note(self):
        self.assertEqual(MANIFEST["allowed_urls"], [])
        self.assertFalse([k for k in OUTSIDE if MANIFEST.get(k)])      # no service, feed, key, action, field or rule
        money = sorted(f["fieldname"] for f in DT["fields"] if f["fieldtype"] in ("Currency", "Percent"))
        self.assertEqual(money, ["credit_amount", "return_value"])
        f = fields()
        self.assertTrue(f["return_value"].get("read_only") and f["return_value"]["fetch_from"] == "return_receipt.grand_total")
        self.assertIn("books nothing", f["credit_amount"]["description"])

    def test_the_flow_makes_the_follow_up_from_a_submitted_return_alone(self):
        self.assertEqual((FLOW["document_type"], FLOW["trigger_type"]), ("Purchase Receipt", "Doc Submitted"))
        self.assertEqual(FLOW["filters"], [["is_return", "=", 1]])
        (step,) = FLOW["actions"]
        self.assertEqual((step["action_type"], step["doctype"]), ("Create Document", CASE))
        # the return alone: the site fetches the rest. Never {{ doc.set_warehouse }}: a return made over the API with
        # no header store (NULL) failed the flow's run on the bench, and ten failed runs switch the flow off
        self.assertEqual(step["values"], {"return_receipt": "{{ doc.name }}"})

    def test_the_rest_is_fetched_and_read_only_and_the_store_is_the_receipts(self):
        f = fields()
        fetched = {k: v["fetch_from"] for k, v in f.items() if v.get("fetch_from")}
        self.assertTrue(all(f[k].get("read_only") for k in fetched if k != "store"))
        self.assertEqual(fetched["store"], "against_receipt.set_warehouse")     # a Desk return blanks its own store
        # a receipt with its store on its lines only leaves it blank: a person picks it once, and the next save keeps it
        self.assertTrue(f["store"].get("fetch_if_empty") and not f["store"].get("read_only"))
        self.assertEqual(fetched["against_receipt"], "return_receipt.return_against")
        self.assertLess([x["fieldname"] for x in DT["fields"]].index("against_receipt"),
                        [x["fieldname"] for x in DT["fields"]].index("store"))  # fetched in field order
        self.assertEqual((f["store"]["fieldtype"], f["store"]["options"]), ("Link", "Warehouse"))   # the store fence

    def test_one_return_has_one_follow_up_and_its_link_stays_on_the_form(self):
        r = fields()["return_receipt"]
        self.assertTrue(r.get("unique") and r.get("reqd") and r.get("set_only_once"))
        # a submitted return, by its Status: Desk reads the filters out under the list, and "Docstatus equals 1" is no word
        self.assertEqual(json.loads(r["link_filters"]), [["Purchase Receipt", "is_return", "=", 1],
                                                         ["Purchase Receipt", "status", "not in", ["Draft", "Cancelled"]]])
        self.assertEqual((r["fieldtype"], r["options"]), ("Link", "Purchase Receipt"))
        self.assertFalse(DT["autoname"].startswith("field:"))   # Desk hides a naming field once saved: no link to the return

    def test_every_step_names_the_field_it_needs(self):
        need = {"Collected": "doc.collected_by", "Dispute": "doc.dispute_note",
                "Credited": "doc.credit_note_no or doc.debit_note", "Close without credit": "doc.closing_note"}
        for (_, action, _), t in moves().items():
            self.assertEqual(t["condition"], need[action], action)
            self.assertTrue(t.get("condition_words"))
            self.assertEqual(t["allow_self_approval"], 1)

    def test_the_moves_are_exactly_the_readmes(self):
        cut = len(P) + 1
        got = {(t["state"][cut:], t["action"][cut:], t["next_state"][cut:]) for t in WF["transitions"]}
        self.assertEqual(got, {
            ("Raised", "Collected", "Collected"), ("Disputed", "Collected", "Collected"),
            ("Raised", "Dispute", "Disputed"), ("Collected", "Dispute", "Disputed"),
            ("Raised", "Credited", "Credited"), ("Collected", "Credited", "Credited"), ("Disputed", "Credited", "Credited"),
            ("Raised", "Close without credit", "Closed"), ("Collected", "Close without credit", "Closed"),
            ("Disputed", "Close without credit", "Closed")})
        boxes = {b["id"] for b in WF["workflow_data"]}
        self.assertTrue({t["workflow_builder_id"] for t in WF["transitions"]} <= boxes)   # each step is drawn

    def test_store_staff_take_collected_only_the_buyer_the_rest_nothing_leaves_credited_or_closed(self):
        m = moves()
        self.assertEqual({(s, role) for (s, a, role) in m if a == "Collected"}, {("Raised", "Desk User"), ("Disputed", BUYER)})
        self.assertEqual({role for (_, a, role) in m if a != "Collected"}, {BUYER})
        self.assertFalse([k for k in m if k[0] in ("Credited", "Closed")])
        edit = {s["state"][len(P) + 1:]: s["allow_edit"] for s in WF["states"]}
        self.assertEqual(edit, {"Raised": "Desk User", "Collected": "Desk User", "Disputed": "Desk User",
                                "Credited": BUYER, "Closed": BUYER})
        self.assertEqual(rights(STORE), {"read", "write", "report", "print"})          # never creates or deletes
        self.assertEqual(rights(BUYER), {"read", "write", "create", "report", "export", "print"})
        self.assertNotIn("delete", rights(INTEG))

    def test_the_bell_the_report_and_the_card_read_the_open_follow_ups(self):
        self.assertEqual((BELL["event"], BELL["date_changed"], BELL["days_in_advance"], BELL["channel"]),
                         ("Days After", "returned_on", 14, "System Notification"))
        self.assertEqual(BELL["recipients"], [{"receiver_by_role": BUYER}])
        self.assertEqual(BELL["condition"], f'doc.workflow_state != "{P} Credited" and doc.workflow_state != "{P} Closed" and not doc.finished_as')
        self.assertIn("{{ doc.return_receipt }}", BELL["subject"])
        self.assertEqual((REPORT["filters"], REPORT["order_by"]), (OPEN, "returned_on asc"))
        self.assertIn("currency", REPORT["columns"])        # the value in the return's own currency
        self.assertNotIn("workflow_state", REPORT["columns"])   # Desk adds the state column itself
        self.assertEqual((CARD["function"], CARD["filters"]), ("Count", OPEN))
        # an update refuses a number card whose filters changed: the changed count has a new name, and the page shows it
        self.assertEqual(CARD["name"], f"{P} Returns still waiting for credit")
        (page,) = MANIFEST["workspaces"]
        self.assertEqual([c["number_card_name"] for c in page["number_cards"]], [CARD["name"], f"{P} Claims waiting for credit"])
        self.assertEqual([b["data"]["number_card_name"] for b in page["blocks"] if b["type"] == "number_card"],
                         [CARD["name"], f"{P} Claims waiting for credit"])

    def test_every_name_a_person_reads_is_a_plain_one(self):
        (words,) = [t["words"] for t in MANIFEST["translations"] if t["language"] == "en"]
        self.assertEqual(words[P], MANIFEST["title"])
        self.assertNotIn(P, MANIFEST["description"])
        made = [x["name"] for k in ("doctypes", "reports", "number_cards", "workspaces", "notifications", "automation_flows") for x in MANIFEST[k]]
        made += [x for w in MANIFEST["workflows"] for x in [s["state"] for s in w["states"]] + [t["action"] for t in w["transitions"]]] + [STORE, BUYER, INTEG]
        self.assertEqual([n for n in made if n not in words], [])
        self.assertEqual([n for n in words if n not in made + [P]], [])
        seen = [str(f.get(k) or "") for d in MANIFEST["doctypes"] for f in d["fields"] for k in ("label", "description")]
        self.assertFalse([x for x in seen if P in x or "authoris" in x or "app fills" in x])

    def test_rights_on_the_retailers_records_read_and_select_only(self):
        got = {(r["doctype"], r["role"]): r["rights"] for r in MANIFEST["role_rights"]}
        self.assertEqual(got, {("Purchase Receipt", STORE): ["read", "report"], ("Purchase Receipt", BUYER): ["read", "report"],
                               ("Warehouse", STORE): ["select"], ("Warehouse", BUYER): ["select"],
                               ("Supplier", BUYER): ["select"], ("Purchase Invoice", BUYER): ["select"],
                               ("Currency", STORE): ["select"], ("Currency", BUYER): ["select"]})

    def test_the_follow_up_is_listed_under_its_return_and_its_supplier_and_opens_its_help(self):
        self.assertEqual({(x["doctype"], x["link_fieldname"]) for x in MANIFEST["links"] if x["link_doctype"] == CASE},
                         {("Purchase Receipt", "return_receipt"), ("Supplier", "supplier")})
        ps = MANIFEST["property_setters"][0]
        self.assertEqual((ps["doc_type"], ps["property"]), (CASE, "documentation"))
        self.assertTrue(ps["value"].endswith("supplier_returns.html#the-follow-up"))


if __name__ == "__main__":
    unittest.main()
