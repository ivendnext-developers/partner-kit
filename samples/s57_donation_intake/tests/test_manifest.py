"""S57's laptop tests: the manifest passes the kit's checker and nothing the retailer's install refuses; the app calls
no outside address and holds no money, and its one field on a retailer's record (Stock Entry's Donation) is optional;
a given receipt is cancelled by a manager only; the receipt, the report and the retailer's e-mail read the donation's
step, never a tick box (a read-only box is a screen rule, and Duplicate copies a box but never the step); the save rule
locks every field the receipt prints once it is given, the customer's own name among them, which is copied once and never
again; a customer's name and e-mail are read-only copies, a donor who is not one is typed; the report lists donations not cancelled, newest first; the receipt reads only fields that exist, skips a
blank row and states no value; the rights, the help page and the receipt as the print default. Data only: no service.

    python3 -m unittest discover -s samples/s57_donation_intake/tests -p 'test_*.py'
"""
import json
import re
import sys
import os
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools" / "manifest"))
import site_rules  # noqa: E402
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
P = MANIFEST["prefix"]
DONATION, GOODS = f"{P} Donation", f"{P} Goods"
DT = {d["name"]: d for d in MANIFEST["doctypes"]}
OUTSIDE = ("extension_subscriptions", "webhooks", "registered_applications", "remote_keys", "desk_actions")
(WF,) = MANIFEST["workflows"]
(LOCK,) = MANIFEST["save_rules"]
(PF,) = MANIFEST["print_formats"]


def fields(dt):
    return {f["fieldname"]: f for f in DT[dt]["fields"]}


def rights(role):
    row = next(p for p in DT[DONATION]["permissions"] if p["role"] == role)
    return {k for k, v in row.items() if k != "role" and v}


def state(name):
    return next(s for s in WF["states"] if s["state"] == f"{P} {name}")


def moves():
    cut = len(P) + 1
    return {(t["state"][cut:], t["action"][cut:]): (t["next_state"][cut:], t["allowed"]) for t in WF["transitions"]}


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])
        self.assertEqual(site_rules.refusals(MANIFEST), [])   # nor anything the retailer's install refuses

    def test_no_outside_address_no_money_and_one_optional_field_on_stock_entry(self):
        self.assertEqual(MANIFEST["allowed_urls"], [])
        self.assertFalse([k for k in OUTSIDE if MANIFEST.get(k)])          # no service, feed, key or Desk action
        money = [(d, f["fieldname"]) for d in DT for f in DT[d]["fields"] if f["fieldtype"] in ("Currency", "Percent")]
        self.assertEqual(money, [])                                        # the receipt states no value
        # one field on a retailer's record: an update adds custom fields AFTER it changes the app's own record type, so a
        # donation field fetched from a field the same update adds to Company or Letter Head breaks the update (run
        # pp-20261215T181856Z-94775): the organisation's letter head and its heading wait for proposed POS row H6
        (cf,) = MANIFEST["custom_fields"]
        self.assertEqual((cf["dt"], cf["fieldtype"], cf["options"]), ("Stock Entry", "Link", DONATION))
        self.assertTrue(cf["fieldname"].startswith(MANIFEST["app"] + "_"))    # the reserved field prefix
        self.assertFalse(cf.get("reqd") or cf.get("read_only") or cf.get("hidden") or cf.get("default"))
        self.assertEqual(cf.get("allow_on_submit"), 1)                      # a submitted receipt can still name it
        self.assertIn('"Material Receipt"', cf["depends_on"])               # shown on a Material Receipt only

    def test_no_tick_box_the_receipt_reads_the_step(self):
        # read-only is the browser's rule only (the API sets a box) and Desk's Duplicate copies a box but never the
        # workflow's own step, nor the mark it writes (no_copy, test_retailer_steps): so nothing here is a tick
        self.assertFalse([n for n, x in fields(DONATION).items() if x["fieldtype"] == "Check"])
        html = PF["html"]
        self.assertIn('state.endswith(" Cancelled")', html)
        self.assertIn('state.endswith(" Receipt given")', html)

    def test_a_given_receipt_is_cancelled_by_a_manager_only_and_nothing_leaves_cancelled(self):
        m = moves()
        self.assertEqual(m[("Received", "Give receipt")], ("Receipt given", "Sales User"))
        self.assertEqual(m[("Received", "Cancel")], ("Cancelled", "Sales User"))
        self.assertEqual(m[("Receipt given", "Cancel")], ("Cancelled", "Sales Manager"))
        self.assertEqual(set(m), {("Received", "Give receipt"), ("Received", "Cancel"), ("Receipt given", "Cancel")})
        self.assertEqual(state("Cancelled")["allow_edit"], "System Manager")

    def test_the_lock_holds_every_field_the_receipt_prints_once_it_is_given(self):
        self.assertEqual((LOCK["record_type"], LOCK["kind"], LOCK["mode"]), (DONATION, "locked_in_state", "refuse"))
        self.assertEqual(set(LOCK["states"]), {f"{P} Receipt given", f"{P} Cancelled"})
        printed = set(re.findall(r"\bdoc\.(\w+)", PF["html"])) - {"get_formatted", "name", "doctype", "workflow_state", "finished_as", "store_name"}
        self.assertLessEqual(printed | {"goods", "customer"}, set(LOCK["locked_fields"]))
        # a locked copy must never be fetched again: the lock would refuse every save once the customer is renamed or
        # erased, the manager's Cancel too (measured, 0.4.0)
        f = fields(DONATION)
        for name in LOCK["locked_fields"]:
            self.assertTrue(not f[name].get("fetch_from") or f[name].get("fetch_if_empty") == 1, name)
        self.assertEqual(fields(DONATION)["store_name"]["fetch_from"], "store.warehouse_name")
        self.assertIn("doc.store_name or doc.store", PF["html"])
        self.assertNotIn("store_name", LOCK["locked_fields"])   # follows the store: the same place under its new name
        self.assertLessEqual(set(LOCK["locked_fields"]), set(fields(DONATION)))
        self.assertLessEqual(len(LOCK["message"]), 140)
        self.assertNotIn("enabled", LOCK)   # a manifest installs every rule switched off: the README's set-up switches it on

    def test_a_customers_details_are_read_only_copies_and_a_walk_up_donor_is_typed(self):
        f = fields(DONATION)
        for name, src in (("customer_name", "customer.customer_name"), ("customer_email", "customer.custom_email")):
            self.assertEqual((f[name]["fetch_from"], f[name].get("read_only")), (src, 1), name)
        # the name is the one on the receipt, so it is copied once (0.4.0); the e-mail follows the customer, for the retailer's
        # own notification, and goes with an erase
        self.assertEqual((f["customer_name"].get("fetch_if_empty"), f["customer_email"].get("fetch_if_empty")), (1, None))
        self.assertEqual(f["customer_name"].get("no_copy"), 1)   # a duplicate takes the customer's name of its own day
        # typed, never fetched: a fill from the customer would change a given 1.0 receipt's locked donor at its next save
        # (the manager's Cancel refused) and keep a wrongly picked customer's name; the list shows the customer's name instead
        for name in ("donor_name", "donor_phone", "donor_email", "donor_address"):
            self.assertFalse(f[name].get("fetch_from") or f[name].get("read_only") or f[name].get("reqd"), name)
        self.assertEqual(f["customer_name"].get("in_list_view"), 1)
        self.assertEqual(DT[DONATION]["fields"][0]["fieldname"], "donor_name")   # the donor first on the form
        self.assertFalse(f["customer"].get("reqd"))

    def test_donations_lists_those_not_cancelled_newest_first(self):
        r = MANIFEST["reports"][0]
        self.assertEqual((r["ref_doctype"], r["filters"], r["order_by"]), (DONATION, [["workflow_state", "!=", f"{P} Cancelled"], ["finished_as", "!=", "Cancelled"]], "received_on desc"))
        self.assertLessEqual(set(r["columns"]) - {"name"}, set(fields(DONATION)))
        # a Check the report filters on is never a standard filter: Desk turns the saved filter into the unticked box and
        # drops it (runs 11 and 20)
        f = fields(DONATION)
        self.assertFalse([x[0] for x in r["filters"] if x[0] in f and f[x[0]]["fieldtype"] == "Check" and f[x[0]].get("in_standard_filter")])

    def test_no_receipt_is_given_for_no_goods(self):
        tables = [f for f in DT[DONATION]["fields"] if f["fieldtype"] == "Table"]
        self.assertEqual([(f["options"], f["label"]) for f in tables], [(GOODS, "What they dropped off")])
        # a walk's door attendant saved empty donations by mistake; a required table cannot ship in an
        # update (the installer refuses a field that becomes mandatory: run pp-20261215T181236Z-85039), so the table stays
        # optional, as in 1.0, and Give receipt is offered only once a row is listed: no receipt for nothing, and an old
        # empty donation can still be cancelled
        self.assertFalse([f["fieldname"] for f in tables if f.get("reqd")])
        give = next(t for t in WF["transitions"] if t["action"] == f"{P} Give receipt")
        # a row Desk keeps for its default count and unit is not goods: the receipt prints only a row with a kind or what it is
        self.assertEqual((give["condition"], give["condition_words"]),
                         ("[g for g in doc.goods if g.category or g.description]", "the donation lists what they dropped off"))
        cancel = [t for t in WF["transitions"] if t["action"] == f"{P} Cancel"]
        self.assertFalse([t for t in cancel if t.get("condition")])
        self.assertEqual(DT[GOODS].get("istable"), 1)

    def test_the_receipt_reads_only_fields_that_exist_and_states_no_value(self):
        html = PF["html"]
        for var, dt in (("doc", DONATION), ("g", GOODS)):
            used = set(re.findall(rf"\b{var}\.(\w+)", html)) - {"get_formatted", "doctype"}
            self.assertLessEqual(used, set(fields(dt)) | {"name", "workflow_state"}, var)   # the workflow adds workflow_state
        self.assertIn("{% for g in doc.goods if g.category or g.description %}", html)   # a blank row is never printed
        self.assertIn("They are described here; no value is stated.", html)
        self.assertNotIn("No goods or services", html)    # whether a store gave something back is its own words to add
        self.assertIn('doc.donor_name or doc.customer_name or _("an anonymous donor")', html)
        self.assertLess(html.index("Cancelled: this is not a receipt."), html.index("Not yet a receipt"))   # a cancelled one says so first
        self.assertIn('dir="auto"', html)
        # a Jinja print places the letter head itself (the standard template does it for its own): the charity's name
        # and registration number are the retailer's Letter Head (bench run 4 printed none without this)
        self.assertTrue(html.split(">", 1)[1].lstrip().startswith("{% if letter_head and not no_letterhead %}"))
        self.assertIn("{{ letter_head|", html)

    def test_a_customer_lists_its_donations(self):
        got = {(ln["doctype"], ln["link_doctype"], ln["link_fieldname"]) for ln in MANIFEST["links"]}
        self.assertEqual(got, {("Customer", DONATION, "customer")})

    def test_store_staff_take_donations_no_one_but_a_system_manager_deletes_and_stock_reads(self):
        self.assertEqual(rights("Sales User"), {"read", "write", "create", "report", "print"})
        self.assertNotIn("delete", rights("Sales Manager"))   # a given receipt is cancelled, never deleted: the donor keeps its number
        self.assertIn("delete", rights("System Manager"))
        self.assertEqual(rights("Stock User"), {"read"})   # to name a donation on a Material Receipt

    def test_the_donation_opens_its_help(self):
        ps = {x["property"]: x for x in MANIFEST["property_setters"]}
        self.assertEqual(set(ps), {"documentation", "default_print_format"})
        self.assertTrue(all(x["doc_type"] == DONATION for x in ps.values()))
        self.assertTrue(ps["documentation"]["value"].endswith("donation_intake.html#donations"))

    def test_print_opens_the_donor_receipt_by_default(self):
        ps = next(x for x in MANIFEST["property_setters"] if x["property"] == "default_print_format")
        self.assertEqual(ps["value"], PF["name"])
        self.assertEqual(PF["doc_type"], DONATION)

    def test_the_english_words_cover_every_name_the_store_sees(self):   # Desk shows people's words, never the code
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json"), encoding="utf-8") as f:
            m = json.load(f)
        names = {d["name"] for d in m.get("doctypes", [])}
        for key in ("print_formats", "reports", "registered_applications", "sale_attributes", "workspaces",
                    "number_cards", "notifications", "dashboard_charts"):
            names |= {x["name"] for x in m.get(key, [])}
        for wf in m.get("workflows", []):
            names |= {wf["name"]} | {s["state"] for s in wf["states"]} | {t["action"] for t in wf["transitions"]}
        for d in m.get("doctypes", []):
            names |= {p["role"] for p in d.get("permissions", []) if not p["role"].endswith(" Integration")}
        (en,) = [t["words"] for t in m["translations"] if t["language"] == "en"]
        self.assertEqual(sorted(n for n in names if n.startswith(m["prefix"]) and n not in en), [])
        self.assertTrue(all(w and not w.startswith(m["prefix"]) for w in en.values()))
        self.assertEqual(en[m["prefix"]], m["title"])     # the heading of the app's own menu in Desk


if __name__ == "__main__":
    unittest.main()
