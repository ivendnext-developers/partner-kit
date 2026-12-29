"""S72's manifest: the kit's copy of the site's checker takes it whole; the one field and its mark are the service's; the
app's user reads what the pass reads and makes label lists only; the store's role reads and prints them.

    python3 -m unittest discover -s samples/s72_shelf_labels/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
sys.path.insert(0, os.path.join(SAMPLE, "service"))
import app  # noqa: E402
import filepass  # noqa: E402
import pricefiles as pf  # noqa: E402
import shelf  # noqa: E402
import slp  # noqa: E402
from validate import validate  # noqa: E402


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)

    def test_the_kits_copy_of_the_sites_checker_takes_the_whole_manifest(self):
        self.assertEqual(validate(self.m), [])
        self.assertEqual((self.m["app"], self.m["prefix"]), ("pp_slp", slp.PREFIX))
        self.assertEqual([d["name"] for d in self.m["doctypes"]], [shelf.ROUND, shelf.CHECK, pf.FILE])   # the lists are the engine's own

    def test_the_lists_field_is_the_services_and_never_copied_and_the_store_names_its_label_format(self):
        f, check, made_from, fmt, label, scale, number = self.m["custom_fields"]
        self.assertEqual((made_from["dt"], made_from["fieldname"], made_from["fieldtype"], made_from["options"], made_from["read_only"], made_from["no_copy"]),
                         (slp.LIST, slp.PRICE_LIST, "Link", "Price List", 1, 1))
        self.assertEqual((check["dt"], check["fieldname"], check["options"], check["no_copy"]),
                         (slp.LIST, shelf.LIST_FIELD, shelf.ROUND, 1))
        self.assertEqual((f["dt"], f["fieldname"], f["fieldtype"], f["read_only"], f["no_copy"]),
                         (slp.LIST, slp.FIELD, "Datetime", 1, 1))
        self.assertEqual((fmt["dt"], fmt["fieldname"], fmt["fieldtype"], fmt["options"]),
                         ("Warehouse", slp.FORMAT_FIELD, "Link", "Thermal Label"))
        self.assertEqual([(x["dt"], x["fieldname"], x["fieldtype"], x["default"]) for x in (label, scale)],
                         [("Warehouse", pf.LABEL_TICK, "Check", "0"), ("Warehouse", pf.SCALE_TICK, "Check", "0")])
        self.assertEqual((number["dt"], number["fieldname"], number["fieldtype"], number["no_copy"]), ("Item", pf.SCALE_NO, "Data", 1))

    def test_the_mark_shows_the_apps_lists(self):
        mark, checks, out = self.m["list_marks"]
        self.assertEqual((out["record_type"], out["conditions"]), (pf.FILE, [{"field": "left_out_count", "operator": ">", "value": "0"}]))
        self.assertEqual((checks["record_type"], checks["label"], checks["conditions"]),
                         (slp.LIST, "Shelf check", [{"field": shelf.LIST_FIELD, "operator": "is set", "value": ""}]))
        self.assertEqual((mark["record_type"], mark["label"], mark["conditions"]),
                         (slp.LIST, "Price changes", [{"field": slp.FIELD, "operator": "is set", "value": ""}]))

    def test_the_label_list_shows_each_lists_store(self):
        # the engine's own Store field, not on its list by itself; the app changes nothing else of the retailer's
        self.assertEqual(self.m["property_setters"], [
            {"doc_type": slp.LIST, "field_name": "warehouse", "property": "in_list_view", "value": 1,
             "property_type": "Check"}] + [
            {"doc_type": d, "property": "documentation", "property_type": "Data",
             "value": f"https://developer.ivendnext.com/recipes/shelf_labels.html#{at}"} for d, at in (
                (shelf.ROUND, "the-check"), (shelf.CHECK, "the-check"), (pf.FILE, "the-price-files"))])

    def test_the_role_people_are_given_has_a_plain_name(self):
        (en,) = self.m["translations"]
        self.assertEqual((en["language"], en["words"][slp.LABELS]), ("en", "Labels"))
        for text in (self.m["title"], self.m["description"]):          # no code name where a person reads
            self.assertNotIn(self.m["prefix"], text)

    def test_the_apps_user_reads_what_the_pass_reads_and_only_makes_label_lists(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        for d in ("Warehouse", "POS Profile", "Item", "Item Price", "Bin", "Thermal Label", "System Settings"):
            self.assertEqual(rights[(d, slp.INTEGRATION)], ["read"], d)
        self.assertEqual(rights[(slp.LIST, slp.INTEGRATION)], ["read", "create"])
        self.assertFalse({d for d, r in rights if r == slp.INTEGRATION} & {"Customer", "POS Invoice", "Sales Invoice"})

    def test_the_stores_role_reads_and_prints_the_lists_and_sees_their_links(self):
        rights = {(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]}
        self.assertEqual(rights[(slp.LIST, slp.LABELS)], ["read", "print"])
        self.assertEqual((rights[("Warehouse", slp.LABELS)], rights[("Thermal Label", slp.LABELS)]),
                         (["select"], ["select"]))

    def test_the_feed_registration_only_makes_the_apps_user(self):
        # it follows a record type saved now and then (label formats), never the busy label list: events nobody reads
        # would pile up on the retailer's site
        self.assertEqual([(r["events"], r["reads_events"]) for r in self.m["registered_applications"]],
                         [(["Thermal Label"], False)])

    def test_the_page_opens_in_desk_with_the_person_who_is_signed_in(self):
        # one service of its own: a site that updates has no other service whose consent this could clear
        (page,) = self.m["extension_subscriptions"]
        self.assertEqual((page["key"], page["point"], page["page_placement"], page["page_roles"], page["page_send_user"]),
                         ("desk", "page", "Desk page", ["Desk User"], 1))
        self.assertEqual([page["endpoint_url"]], self.m["allowed_urls"])
        self.assertTrue(page["endpoint_url"].endswith(app.PAGE + "/"))

    def test_every_figure_of_a_check_is_read_only_and_the_service_writes_each_field_it_names(self):
        rnd, check = ({f["fieldname"]: f for f in d["fields"] if not f["fieldtype"].endswith("Break")} for d in self.m["doctypes"][:2])
        for f in (*rnd.values(), *check.values()):
            self.assertEqual(f.get("read_only"), 1, f["fieldname"])
        self.assertTrue({*shelf.FIGURES, "labels", "note", "done_at", "started_at", "day", "client_key", "checked_by"} <= set(rnd))
        self.assertTrue({*app.CHECK_OUT, "shelf_check", "store", "checked_by", "checked_at"} <= set(check))
        self.assertEqual(check["answer"]["options"].split("\n"), list(shelf.ANSWERS))

    def test_the_people_who_print_read_and_report_on_the_checks_and_change_none(self):
        # without *report* Desk sends the person back to the plain list, and neither report opens
        for d in self.m["doctypes"][:2]:
            p = {x["role"]: x for x in d["permissions"]}
            self.assertEqual([p[slp.LABELS][k] for k in ("read", "report", "write", "create", "delete")], [1, 1, 0, 0, 0])
            self.assertEqual([p[slp.INTEGRATION][k] for k in ("read", "write", "create", "delete")], [1, 1, 1, 0])

    def test_a_person_changes_tell_alone_and_nobody_makes_or_deletes_a_price_file(self):
        d = self.m["doctypes"][2]
        self.assertEqual(d["track_changes"], 0)                     # each write would keep the old text and the new
        self.assertEqual([f["fieldname"] for f in d["fields"] if not f["fieldtype"].endswith("Break") and not f.get("read_only")], ["tell"])
        rights = {p["role"]: [k for k in ("read", "write", "create", "delete") if p[k]] for p in d["permissions"]}
        self.assertEqual(rights, {"System Manager": ["read", "write"], slp.LABELS: ["read", "write"], slp.INTEGRATION: ["read", "write", "create"],
                                  f"{slp.PREFIX} Price file reader": ["read"]})
        fields = {f["fieldname"]: f for f in d["fields"]}
        self.assertEqual({fields[x]["fieldtype"] for x in ("price_file", "left_out")}, {"Code"})      # a site cleans any other text as HTML
        self.assertTrue({"name", *filepass.HEAD, "price_file", "left_out_at"} - {"name"} <= set(fields))
        self.assertEqual(fields["kind"]["options"].split("\n"), [pf.LABELS, pf.SCALES])

    def test_the_bell_goes_to_the_person_in_tell_and_to_no_role(self):
        (n,) = self.m["notifications"]
        self.assertEqual((n["document_type"], n["event"], n["value_changed"], n["channel"], n["recipients"]),
                         (pf.FILE, "Value Change", "left_out_at", "System Notification", [{"receiver_by_document_field": "tell"}]))

    def test_no_new_right_on_a_record_the_retailer_has(self):
        self.assertEqual({r["doctype"] for r in self.m["role_rights"]},
                         {"Warehouse", "POS Profile", "Item", "Item Price", "Bin", "Thermal Label", "System Settings", slp.LIST})

    def test_every_module_the_service_opens_is_in_the_package(self):
        with open(os.path.join(SAMPLE, "app.json"), encoding="utf-8") as f:
            files = json.load(f)["package"]
        for name in ("pricefiles.py", "shelf.py", "slp.py", "service/filepass.py", "service/app.py"):
            self.assertIn(f"samples/s72_shelf_labels/{name}", files)

    def test_every_screen_has_a_plain_name(self):
        words = self.m["translations"][0]["words"]
        for name in (*(d["name"] for d in self.m["doctypes"]), *(r["name"] for r in self.m["reports"])):
            self.assertIn(name, words)
            self.assertNotIn("SLP", words[name])

    def test_the_function_runs_every_hour(self):
        with open(os.path.join(SAMPLE, "app.json"), encoding="utf-8") as f:
            a = json.load(f)
        self.assertEqual((a["runs"], a["schedule"]), ("function", {"pass": "rate(1 hour)"}))


if __name__ == "__main__":
    unittest.main()
