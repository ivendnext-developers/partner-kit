"""S85's laptop tests: the manifest passes the kit's checker and nothing the retailer's install refuses; the app calls no outside
address and holds no money and no stock (the deposit is words); the tools are the app's own list, so none is a stock item; who may do
what; what a rental copies, and what its lock leaves open; the moves, a manager alone reopening; Days late sits on a field the manifest adds, since the
rule writes no other; Tools out, the late notice (with nothing of the customer in it) and the agreement; plain names for every screen.
Data only: no service.

    python3 -m unittest discover -s samples/s85_tool_rental/tests -p 'test_*.py'
"""
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools" / "manifest"))
import site_rules  # noqa: E402
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
P = MANIFEST["prefix"]
RENTAL, TOOL = f"{P} Rental", f"{P} Tool"
DT = {d["name"]: d for d in MANIFEST["doctypes"]}
(WF,), (REPORT,), (BELL,), (PF,), (LATE,) = (MANIFEST[k] for k in ("workflows", "reports", "notifications", "print_formats", "custom_fields"))
RULE = {r["kind"]: r for r in MANIFEST["save_rules"]}
CASHIER, MANAGER = "Retail Cashier", "Retail Manager"
OUTSIDE = ("extension_subscriptions", "webhooks", "registered_applications", "remote_keys", "desk_actions", "automation_flows")
LOCKED = {"tool", "customer", "store", "out_at", "due_back", "condition_out", "id_seen", "deposit_note", "returned_at", "condition_back"}


def fields(dt):
    return {f["fieldname"]: f for f in DT[dt]["fields"]}


def rights(dt, role):
    row = next(p for p in DT[dt]["permissions"] if p["role"] == role)
    return {k for k, v in row.items() if k != "role" and v}


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])
        self.assertEqual(site_rules.refusals(MANIFEST), [])

    def test_no_outside_address_no_money_and_no_stock(self):
        self.assertEqual(MANIFEST["allowed_urls"], [])
        self.assertFalse([k for k in OUTSIDE if MANIFEST.get(k)])
        every = [f for d in DT.values() for f in d["fields"]] + [LATE]
        self.assertFalse([f["fieldname"] for f in every if f["fieldtype"] in ("Currency", "Float", "Percent")])
        self.assertEqual(fields(RENTAL)["deposit_note"]["fieldtype"], "Small Text")          # the deposit is what staff type
        self.assertEqual({f["options"] for f in every if f["fieldtype"] == "Link"}, {TOOL, "Warehouse", "Item", "Customer", "POS Invoice"})
        self.assertEqual({c["dt"] for c in MANIFEST["custom_fields"]}, {RENTAL})             # no field on a record of the retailer's

    def test_a_tool_is_named_by_its_tag_and_leaves_the_picker_when_ticked(self):
        t = DT[TOOL]
        self.assertEqual((t["autoname"], t["allow_rename"], t["allow_import"]), ("field:tool_code", 1, 1))
        self.assertEqual({n for n, f in fields(TOOL).items() if f.get("reqd")}, {"tool_code", "what", "store"})
        self.assertEqual(fields(TOOL)["disabled"]["fieldtype"], "Check")                     # Desk's search leaves out a record so named and ticked
        self.assertEqual(t["search_fields"], "what,store")

    def test_who_may_do_what(self):
        self.assertEqual(rights(TOOL, CASHIER), {"read"})
        self.assertEqual(rights(TOOL, MANAGER), {"read", "write", "create", "report", "print", "export"})
        for role in (CASHIER, MANAGER):
            self.assertEqual(rights(RENTAL, role), {"read", "write", "create", "report", "print"})     # no export: names and phones
        roles = {p["role"] for d in DT.values() for p in d["permissions"]} | {s["allow_edit"] for s in WF["states"]} | {t["allowed"] for t in WF["transitions"]}
        self.assertEqual(roles, {CASHIER, MANAGER, "System Manager"})

    def test_what_a_rental_copies(self):
        f = fields(RENTAL)
        got = {n: (x["fetch_from"], bool(x.get("fetch_if_empty"))) for n, x in f.items() if x.get("fetch_from")}
        self.assertEqual(got, {"what": ("tool.what", False), "store": ("tool.store", True), "charge_item": ("tool.charge_item", True),
                               "customer_name": ("customer.customer_name", False), "customer_phone": ("customer.custom_phone_no", False),
                               "customer_mobile": ("customer.mobile_no", False)})
        self.assertTrue(all(f[n].get("read_only") for n in got))
        self.assertEqual(DT[RENTAL]["autoname"], "RNT-.#####")                               # a count of its own: format:RNT-{#####} shares one with every app
        self.assertEqual({n for n, x in f.items() if x.get("reqd")}, {"tool", "customer", "out_at", "due_back"})
        self.assertEqual((f["out_at"]["fieldtype"], f["out_at"]["default"], f["due_back"]["fieldtype"], f["due_back"].get("default")), ("Datetime", "Now", "Datetime", None))

    def test_a_duplicate_takes_the_customer_and_nothing_else(self):
        kept = {n for n, x in {**fields(RENTAL), LATE["fieldname"]: LATE}.items() if not x.get("no_copy") and not x["fieldtype"].endswith("Break")}
        self.assertEqual(kept, {"customer", "customer_name", "customer_phone", "customer_mobile"})

    def test_days_late_is_worked_out_on_a_field_the_manifest_adds(self):
        r = RULE["derived"]
        self.assertEqual((r["record_type"], r["formula"], r["source"], r["source_b"], r["field"]), (RENTAL, "days_between", "due_back", "returned_at", LATE["fieldname"]))
        self.assertTrue(LATE["fieldname"].startswith(MANIFEST["app"] + "_"))
        self.assertEqual((LATE["dt"], LATE["fieldtype"], LATE["read_only"], LATE["depends_on"], LATE["insert_after"]), (RENTAL, "Int", 1, "returned_at", "returned_at"))

    def test_the_lock_leaves_open_what_a_later_save_would_change(self):
        r = RULE["locked_in_state"]
        self.assertEqual((r["record_type"], r["mode"], set(r["locked_fields"])), (RENTAL, "refuse", LOCKED))
        self.assertEqual(set(r["states"]), {f"{P} {s}" for s in ("Returned", "Not returned", "Cancelled")})
        f = fields(RENTAL)
        self.assertFalse(LOCKED & {n for n in f if f[n].get("fetch_from") and n != "store"})      # read again at each save, or filled later
        self.assertTrue(f["store"]["fetch_if_empty"])                                            # required on the tool, so always filled
        # the form closes by the mark, so at a step the retailer adds after the ending too
        self.assertEqual({n for n, x in f.items() if x.get("read_only_depends_on") == "eval:doc.finished_as"} | {"store"}, LOCKED)
        self.assertIn("A manager can reopen it", r["message"])
        self.assertIn("still out? Empty this", f["returned_at"]["description"])                  # the old return would close the real one

    def test_the_moves(self):
        cut = len(P) + 1
        self.assertEqual({(t["state"][cut:], t["action"][cut:]): (t["next_state"][cut:], t["allowed"]) for t in WF["transitions"]}, {
            ("Out", "Take back"): ("Returned", CASHIER), ("Out", "Close as not returned"): ("Not returned", MANAGER), ("Out", "Cancel"): ("Cancelled", MANAGER),
            ("Returned", "Reopen"): ("Out", MANAGER), ("Not returned", "Reopen"): ("Out", MANAGER), ("Cancelled", "Reopen"): ("Out", MANAGER)})
        self.assertEqual({s["allow_edit"] for s in WF["states"]}, {CASHIER})                 # the counter names the last sale on a rental a manager closed
        self.assertEqual(WF["states"][0]["state"], f"{P} Out")                               # where a new rental starts
        self.assertNotIn("override_status", WF)                                              # it would take the state off the form and the list
        boxes = {s["workflow_builder_id"] for s in WF["states"]} | {t["workflow_builder_id"] for t in WF["transitions"]}
        self.assertEqual(boxes, {x["id"] for x in WF["workflow_data"] if x["type"] != "transition"})

    def test_tools_out(self):
        self.assertEqual((REPORT["ref_doctype"], REPORT["filters"], REPORT["order_by"]), (RENTAL, [["finished_as", "is", "not set"]], "due_back asc"))
        self.assertEqual(set(REPORT["roles"]), {CASHIER, MANAGER, "System Manager"})
        self.assertEqual(REPORT["columns"][:4], ["name", "tool", "what", "due_back"])         # the way to the rental first; the day before a screen's edge cuts it off
        self.assertLessEqual({"customer_phone", "customer_mobile", "returned_at"}, set(REPORT["columns"]))
        self.assertLessEqual(set(REPORT["columns"]) - {"name"}, set(fields(RENTAL)))

    def test_the_late_notice_goes_to_who_made_the_rental_and_names_no_customer(self):
        self.assertEqual((BELL["document_type"], BELL["event"], BELL["date_changed"], BELL["days_in_advance"], BELL["channel"]),
                         (RENTAL, "Days After", "due_back", 1, "System Notification"))
        self.assertEqual(BELL["recipients"], [{"receiver_by_document_field": "owner"}])
        read = set(re.findall(r"doc\.(?:get_formatted\('(\w+)'\)|(\w+))", BELL["subject"] + BELL["message"]))
        self.assertEqual({a or b for a, b in read}, {"what", "tool", "due_back"})

    def test_the_rentals_show_where_people_look_for_them(self):
        self.assertEqual({(x["doctype"], x["link_doctype"], x["link_fieldname"]) for x in MANIFEST["links"]},
                         {(TOOL, RENTAL, "tool"), ("Customer", RENTAL, "customer"), ("POS Invoice", RENTAL, "paid_by")})
        ps = {(x["doc_type"], x["property"]): x["value"] for x in MANIFEST["property_setters"]}
        self.assertEqual(ps[(RENTAL, "default_print_format")], PF["name"])
        self.assertTrue(ps[(RENTAL, "documentation")].endswith("tool_rental.html#the-rental"))
        self.assertTrue(ps[(TOOL, "documentation")].endswith("tool_rental.html#the-tools"))

    def test_every_screen_has_a_plain_name(self):
        ((words,),) = [[t["words"] for t in MANIFEST["translations"] if t["language"] == "en"]]
        names = {P, REPORT["name"], PF["name"], BELL["name"], *DT} | {s["state"] for s in WF["states"]} | {t["action"] for t in WF["transitions"]}
        self.assertEqual(set(words), names)
        self.assertEqual((words[P], words[RENTAL], words[TOOL], words[REPORT["name"]]), ("Tool rental", "Rental", "Rental tool", "Tools out"))
        shown = json.dumps([list(words.values()), MANIFEST["title"], MANIFEST["description"], [f.get("label") for d in DT.values() for f in d["fields"]]])
        self.assertNotIn(P, shown)
        self.assertNotRegex(shown, r"\b[Hh]ire\b")                                           # Desk would offer *New Hire*


if __name__ == "__main__":
    unittest.main()
