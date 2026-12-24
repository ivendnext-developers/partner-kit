"""S35's manifest: the fields it adds are the Serving store on Territory (a link to Warehouse) and, since 0.3.0, Ship
from beside it; the button is on a
draft Sales Order's form only and sends no more than the order's name and territory, and the feed whose user a service
serving many shops receives when its site connects follows sales orders.

    python3 -m unittest discover -s samples/s35_call_centre_orders/tests -p 'test_*.py'
"""

import json
import os
import unittest

# the listed copy's (0.2.1) service, feed and button: an update compares each whole and a changed service is switched
# off with its consent cleared for every updating retailer; a changed feed registration is refused. Never edit these.
LISTED = json.loads('{"desk_actions": [{"label": "Send to store", "on_draft": 1, "on_submitted": 0, "placement": "form", "record_type": "Sales Order", "roles": ["Sales User", "Sales Manager"], "send_fields": "name, territory", "service": "route"}], "extension_subscriptions": [{"endpoint_url": "https://host.docker.internal:8125/press/route", "key": "route", "label": "Send to store service", "point": "desk_action", "timeout_seconds": 5}], "registered_applications": [{"description": "the call-centre routing service reads and writes sales orders as this feed\'s user", "events": ["Sales Order"], "name": "PP CCO Routing feed"}]}')

MANIFEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json")


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.m = json.load(open(MANIFEST))

    def test_the_serving_store_is_a_link_to_warehouse_on_territory(self):
        f, how, *_ = self.m["custom_fields"]
        self.assertEqual((f["dt"], f["fieldtype"], f["options"]), ("Territory", "Link", "Warehouse"))
        self.assertTrue(f["fieldname"].startswith(self.m["app"] + "_"))
        self.assertEqual((how["dt"], how["fieldname"], how["fieldtype"]), ("Territory", self.m["app"] + "_from", "Select"))
        self.assertEqual(how["options"].split("\n"), ["", "Its own store", "The nearest store with the stock"])  # route.py's

    def test_a_user_permission_on_a_warehouse_never_hides_a_district(self):
        store, how, *_ = self.m["custom_fields"]
        self.assertEqual(store.get("ignore_user_permissions"), 1)

    def test_the_service_the_feed_and_the_button_are_as_listed(self):
        for k, v in LISTED.items():
            self.assertEqual(self.m[k], v, k)

    def test_the_fee_is_a_link_to_desks_own_shipping_rule_and_the_app_only_reads_them(self):
        fee = self.m["custom_fields"][2]
        self.assertEqual((fee["dt"], fee["fieldname"], fee["fieldtype"], fee["options"], fee["label"]),
                         ("Territory", self.m["app"] + "_fee", "Link", "Shipping Rule", "Delivery fee rule"))
        self.assertIn({"doctype": "Shipping Rule", "role": "PP CCO Integration", "rights": ["read"]}, self.m["role_rights"])

    def test_the_tax_on_the_fee_is_a_choice_the_service_knows_and_asks_for_no_new_right(self):
        tax = self.m["custom_fields"][3]
        self.assertEqual((tax["dt"], tax["fieldname"], tax["fieldtype"], tax["label"], tax["options"].split("\n")),
                         ("Territory", self.m["app"] + "_fee_tax", "Select", "Tax on the delivery fee", ["", "The same as the goods", "No tax"]))      # route.py's
        self.assertEqual(sorted(r["doctype"] for r in self.m["role_rights"]),
                         ["Address", "Bin", "Customer", "Item", "POS Invoice", "Sales Order", "Shipping Rule", "Territory", "Warehouse"])

    def test_stock_is_read_only(self):
        self.assertIn({"doctype": "Bin", "role": "PP CCO Integration", "rights": ["read"]}, self.m["role_rights"])

    def test_the_button_is_on_a_drafts_form_and_sends_only_the_name_and_territory(self):
        a, = self.m["desk_actions"]
        self.assertEqual((a["record_type"], a["placement"], a["on_draft"], a["on_submitted"]), ("Sales Order", "form", 1, 0))
        self.assertEqual([x.strip() for x in a["send_fields"].split(",")], ["name", "territory"])
        self.assertEqual(sorted(a["roles"]), ["Sales Manager", "Sales User"])     # shop roles: the install makes none
        sub, = self.m["extension_subscriptions"]
        self.assertEqual((sub["point"], sub["key"]), ("desk_action", a["service"]))

    def test_the_feed_follows_sales_orders_and_the_one_address_is_the_services(self):
        feed, = self.m["registered_applications"]
        self.assertEqual(feed["events"], ["Sales Order"])       # the checker refuses a feed with none; left off, it records nothing
        self.assertEqual(self.m["allowed_urls"], [self.m["extension_subscriptions"][0]["endpoint_url"]])


if __name__ == "__main__":
    unittest.main()
