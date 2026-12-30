"""S60's laptop tests: the manifest passes the kit's checker and nothing the retailer's install refuses; the app calls
no outside address and holds no money; the project field is the same Link on the four documents Desk's own Create chains
(which copies a field of the same name, unless it is no_copy) from the quote to the order, each delivery and the
invoice, and a Link of its OWN name on the till's POS Invoice, because the day's consolidation copies every same-named
field of each till sale into the combined Sales Invoice; the stage field the same text field on the three line tables;
all optional, settable after submit where a booked document needs them, and a standard filter on each list; the project's builder is required and its name
a read-only copy; no table is required; the project sheet reads each document type through ivn_rows (the viewer's
rights) filtered on the project, never through the framework's own readers, and prints the retailer's letter head; the
builder's projects under Customer; the rights and the help page. Data only: no service.

    python3 -m unittest discover -s samples/s60_project_quotes/tests -p 'test_*.py'
"""
import json
import re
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
PROJECT, STAGE = f"{P} Project", f"{P} Stage"
DT = {d["name"]: d for d in MANIFEST["doctypes"]}
OUTSIDE = ("extension_subscriptions", "webhooks", "registered_applications", "remote_keys", "desk_actions")
CHAIN = {"Quotation", "Sales Order", "Delivery Note", "Sales Invoice"}
HEADERS = CHAIN | {"POS Invoice"}
LINES = {"Quotation Item", "Sales Order Item", "Delivery Note Item"}
(PF,) = MANIFEST["print_formats"]


def fields(dt):
    return {f["fieldname"]: f for f in DT[dt]["fields"]}


def rights(role):
    row = next(p for p in DT[PROJECT]["permissions"] if p["role"] == role)
    return {k for k, v in row.items() if k != "role" and v}


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])
        self.assertEqual(site_rules.refusals(MANIFEST), [])   # nor anything the retailer's install refuses

    def test_no_outside_address_no_money_no_rule_of_its_own(self):
        self.assertEqual(MANIFEST["allowed_urls"], [])
        self.assertFalse([k for k in OUTSIDE if MANIFEST.get(k)])          # no service, feed, key or Desk action
        money = [(d, f["fieldname"]) for d in DT for f in DT[d]["fields"] if f["fieldtype"] in ("Currency", "Percent")]
        self.assertEqual(money, [])                                        # the till and the ERP keep the money
        self.assertFalse(MANIFEST.get("workflows") or MANIFEST.get("save_rules"))

    def test_the_project_field_is_one_optional_link_on_the_five_documents_carried_by_create(self):
        got = [c for c in MANIFEST["custom_fields"] if c["fieldtype"] == "Link"]
        self.assertEqual({c["dt"] for c in got}, HEADERS)
        self.assertEqual(len(got), len(HEADERS))
        chain = {c["fieldname"] for c in got if c["dt"] in CHAIN}
        self.assertEqual(chain, {MANIFEST["app"] + "_project"})                # one name: Create copies it down the chain
        (till,) = [c for c in got if c["dt"] == "POS Invoice"]
        self.assertEqual(till["fieldname"], MANIFEST["app"] + "_till_project")  # never the chain's: the day's
        # consolidation maps each till sale into the combined Sales Invoice, same-named fields included
        for c in got:
            self.assertEqual(c.get("in_standard_filter"), 1, c["dt"])         # each list filters by project
            self.assertEqual(c["options"], PROJECT)
            self.assertFalse(c.get("reqd") or c.get("no_copy") or c.get("read_only") or c.get("hidden") or c.get("default"))
            self.assertEqual(c.get("allow_on_submit"), 1, c["dt"])         # a booked till sale or order is named later

    def test_the_stage_field_is_one_optional_text_field_on_the_three_line_tables(self):
        got = [c for c in MANIFEST["custom_fields"] if c["dt"] in LINES]
        self.assertEqual({c["dt"] for c in got}, LINES)
        self.assertEqual(len(got), len(LINES))
        self.assertEqual({c["fieldname"] for c in got}, {MANIFEST["app"] + "_stage"})
        for c in got:
            self.assertEqual(c["fieldtype"], "Data")
            self.assertFalse(c.get("reqd") or c.get("no_copy") or c.get("read_only") or c.get("hidden"))
        so = next(c for c in got if c["dt"] == "Sales Order Item")
        self.assertEqual(so.get("allow_on_submit"), 1)                      # renamed on a submitted order's line
        self.assertEqual(so["insert_after"], "delivery_date")               # beside the line's own date
        self.assertEqual(len(MANIFEST["custom_fields"]), len(HEADERS) + len(LINES))

    def test_the_builder_is_required_and_its_name_a_read_only_copy(self):
        f = fields(PROJECT)
        self.assertEqual((f["customer"]["fieldtype"], f["customer"]["options"], f["customer"].get("reqd")),
                         ("Link", "Customer", 1))
        self.assertEqual((f["customer_name"].get("fetch_from"), f["customer_name"].get("read_only")),
                         ("customer.customer_name", 1))
        self.assertEqual((f["store_name"].get("fetch_from"), f["store_name"].get("read_only")), ("store.warehouse_name", 1))
        self.assertIn("doc.store_name or doc.store", PF["html"])
        self.assertEqual(f["status"]["options"].split("\n"), ["Open", "Completed", "Cancelled"])
        self.assertEqual(f["status"].get("default"), "Open")
        self.assertEqual(DT[PROJECT]["title_field"], "project_name")
        self.assertEqual(DT[STAGE].get("istable"), 1)

    def test_no_table_is_ever_required(self):
        for d in DT.values():
            for f in d["fields"]:
                if f["fieldtype"] == "Table":
                    self.assertFalse(f.get("reqd"), f["fieldname"])

    def test_the_sheet_reads_each_document_with_the_viewers_rights_filtered_on_the_project(self):
        html = PF["html"]
        self.assertEqual((PF["doc_type"], PF["print_format_type"]), (PROJECT, "Jinja"))
        reads = dict(re.findall(r'ivn_rows\("([^"]+)", filters=\{"([a-z0-9_]+)": doc\.name\}', html))
        self.assertEqual(set(reads), HEADERS)
        field = {c["dt"]: c["fieldname"] for c in MANIFEST["custom_fields"] if c["dt"] in HEADERS}
        self.assertEqual(reads, field)                                      # each read filters on that type's own field
        self.assertNotRegex(html, r"\b(get_all|get_list|get_doc|get_value|db\.)")   # never the framework's own readers
        self.assertIn("{{ letter_head|", html)                            # a Jinja print places it itself (run 22)
        own = set(fields(PROJECT)) | {"name", "status"}
        self.assertFalse({m for m in re.findall(r"doc\.([a-z0-9_]+)", html)} - own - {"get_formatted", "doctype"})
        self.assertFalse({m for m in re.findall(r"\bs\.([a-z0-9_]+)", html)} - set(fields(STAGE)) - {"get_formatted"})

    def test_a_section_the_reader_sees_nothing_in_is_left_out(self):
        # The reader gets no rows both when there are none and when they may not read them, so the sheet never says there are none.
        self.assertNotIn("{% else %}", PF["html"])
        self.assertIn("Lists only the documents that the person who printed it may see.", PF["html"])
        self.assertEqual(len(re.findall(r"limit=200\) %\}\n\{% if rows %\}<h3 [^>]*>\{\{ _\(\"[^\"]+\"\) \}\}</h3>\n<table", PF["html"])), len(HEADERS))

    def test_the_builder_lists_its_projects(self):
        got = {(ln["doctype"], ln["link_doctype"], ln["link_fieldname"]) for ln in MANIFEST["links"]}
        self.assertEqual(got, {("Customer", PROJECT, "customer")})

    def test_the_trade_desk_keeps_projects_no_one_but_a_system_manager_deletes(self):
        self.assertEqual(rights("Sales User"), {"read", "write", "create", "report", "print"})
        self.assertNotIn("delete", rights("Sales Manager"))
        self.assertIn("delete", rights("System Manager"))
        self.assertEqual(rights("Stock User"), {"read", "report"})
        self.assertEqual(rights("Accounts User"), {"read"})
        self.assertEqual(rights("Retail Manager"), {"read", "report", "print"})   # reads the whole sheet

    def test_the_project_opens_its_help(self):
        ps = {x["property"]: x for x in MANIFEST["property_setters"]}
        self.assertEqual(set(ps), {"documentation", "default_print_format"})
        self.assertTrue(all(x["doc_type"] == PROJECT for x in ps.values()))
        self.assertTrue(ps["documentation"]["value"].endswith("project_quotes.html#projects"))

    def test_print_opens_the_project_sheet_by_default(self):   # Print opens the sheet, not the plain record
        ps = next(x for x in MANIFEST["property_setters"] if x["property"] == "default_print_format")
        self.assertEqual((ps["doc_type"], ps["value"]), (PROJECT, PF["name"]))

    def test_the_english_words_cover_every_name_the_store_sees(self):   # Desk shows people's words, never the code
        (en,) = [t["words"] for t in MANIFEST["translations"] if t["language"] == "en"]
        names = set(DT) | {PF["name"]} | {r["name"] for r in MANIFEST["reports"]}
        self.assertEqual(sorted(names - set(en)), [])
        self.assertTrue(all(w and not w.startswith(P) for w in en.values()))

    def test_desks_search_finds_the_cards_title(self):   # the search bar matches a report by its word
        (en,) = [t["words"] for t in MANIFEST["translations"] if t["language"] == "en"]
        (rep,) = MANIFEST["reports"]
        self.assertEqual((rep["ref_doctype"], en[rep["name"]]), (PROJECT, MANIFEST["title"]))
        self.assertEqual(en[MANIFEST["prefix"]], MANIFEST["title"])          # the heading of the app's own menu in Desk
        self.assertNotIn(MANIFEST["prefix"], MANIFEST["description"])        # the install screen's words name no code
        self.assertFalse(rep.get("filters") or rep.get("roles"))   # every project; the record's own read decides


if __name__ == "__main__":
    unittest.main()
