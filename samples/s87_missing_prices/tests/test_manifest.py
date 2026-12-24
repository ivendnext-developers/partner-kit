"""S87's manifest: the kit's copy of the site's checker takes it whole, and nothing in it stops an install; the records hold
what the service writes; nobody types a line; the app's user reads what the card says and writes only its own records; every
screen has a plain name.

    python3 -m unittest discover -s samples/s87_missing_prices/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "..", "..", "tools", "manifest")]
import msp  # noqa: E402
from site_rules import refusals  # noqa: E402
from validate import validate, warnings  # noqa: E402

APP, PRICE, ITEMS = "PP MSP Integration", "Sales Master Manager", "Item Manager"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        msp.use_prefix("PP MSP")
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            self.m = json.load(f)
        self.d = {d["name"]: d for d in self.m["doctypes"]}
        self.f = {n: {x["fieldname"]: x for x in d["fields"]} for n, d in self.d.items()}

    def test_the_kits_copy_of_the_sites_checker_and_the_install_rules_take_it(self):
        self.assertEqual((validate(self.m), warnings(self.m), refusals(self.m)), ([], [], []))
        self.assertEqual((self.m["app"], self.m["prefix"], self.m["title"]), ("pp_msp", msp.PREFIX, "Missing prices"))

    def test_the_records_hold_what_the_service_writes(self):
        self.assertTrue({"price_list", "item_code", "why", "stores", "on_hand", "add_the_price"} <= set(self.f[msp.LINE]))
        self.assertTrue({"checked_on", "missing", "new_lines", "more", "lists"} <= set(self.f[msp.CHECK]))
        self.assertTrue({"price_list", "stores", "missing", "new_lines", "note"} <= set(self.f[msp.CHECK_LIST]))
        self.assertEqual(self.f[msp.LINE]["why"]["options"].split("\n"), [msp.NONE, msp.DATES, msp.UNIT, msp.LOTS])
        self.assertGreaterEqual(self.f[msp.LINE]["add_the_price"]["length"], 500)

    def test_nobody_types_in_either_record(self):
        self.assertEqual([k for k, x in self.f[msp.LINE].items() if x.get("reqd")], ["item_code", "price_list"])      # so an empty one is refused
        for n, fields in self.f.items():
            self.assertEqual([k for k, x in fields.items() if x["fieldtype"] not in ("Column Break", "Section Break") and not x.get("read_only")], [], n)

    def test_the_most_stores_come_first_and_the_link_stays_off_the_list(self):
        self.assertEqual((self.d[msp.LINE]["sort_field"], self.d[msp.LINE]["sort_order"]), ("stores", "DESC"))
        self.assertEqual([k for k, x in self.f[msp.LINE].items() if x.get("in_list_view")], ["item_code", "price_list", "why", "stores", "on_hand"])
        self.assertEqual([self.f[msp.LINE][k].get("fetch_from") for k in ("item_name", "item_group")], ["item_code.item_name", "item_code.item_group"])
        self.assertEqual((self.d[msp.LINE]["title_field"], self.f[msp.LINE]["listed_since"]["default"]), ("item_name", "Today"))

    def test_the_people_who_add_prices_and_who_keep_items_read_it_and_delete_a_line(self):
        def may(name):
            return {p["role"]: {k for k, v in p.items() if v == 1} for p in self.d[name]["permissions"]}
        self.assertEqual(may(msp.LINE), {PRICE: {"read", "delete", "report", "export", "print", "email"}, ITEMS: {"read", "delete", "report", "export", "print", "email"},
                                         APP: {"read", "write", "create", "delete"}})
        self.assertEqual(may(msp.CHECK), {PRICE: {"read", "report", "export"}, ITEMS: {"read", "report", "export"}, APP: {"read", "create"}})

    def test_the_apps_user_only_reads_and_never_a_customer_a_store_or_a_sale(self):
        self.assertEqual({(r["doctype"], r["role"]): r["rights"] for r in self.m["role_rights"]},
                         {(d, APP): ["read"] for d in ("POS Profile", "Item", "Item Group", "Item Price", "Bin", "Selling Settings", "System Settings")})

    def test_one_mail_only_when_something_new_is_missing(self):
        (n,) = self.m["notifications"]
        self.assertEqual((n["document_type"], n["event"], n["condition"], n["recipients"]), (msp.CHECK, "New", "doc.new_lines > 0", [{"receiver_by_role": PRICE}]))
        self.assertIn("{% if doc.more %}", n["message"])

    def test_no_code_name_is_read_by_a_person(self):
        words = self.m["translations"][0]["words"]
        names = [msp.PREFIX, self.m["notifications"][0]["name"], self.m["registered_applications"][0]["name"], *self.f]
        self.assertEqual([n for n in names if n not in words or msp.PREFIX in words[n]], [])
        self.assertNotIn(msp.PREFIX, self.m["description"])


if __name__ == "__main__":
    unittest.main()
