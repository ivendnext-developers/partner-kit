"""S35 1.3.0: an order takes its new store's sales tax. The shop's record API is stood in by test_service.FakeTenant, whose save
charges a tax row's account at each line's own rate and charges nothing for an account with no row, as iVendNext's does.
Our test bench proves the same on real orders, to the cent, beside an order made at the new store.

    python3 -m unittest discover -s samples/s35_call_centre_orders/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import route  # noqa: E402
import test_service as ts  # noqa: E402
from test_service import F, FakeTenant, charge  # noqa: E402

EAST, WEST = "East Store - S", "West Store - S"
TREE = {"All": {"parent_territory": ""}, "East": {"parent_territory": "All", F: EAST}, "West": {"parent_territory": "All", F: WEST}}
T10, T5, T52, T0 = ("East 10", {"East tax": 10.0}), ("West 5", {"West tax": 5.0}), ("West 5+2", {"West tax": 5.0, "City tax": 2.0}), ("Zero", {"East tax": 0.0})
HOUSES = {EAST: {"company": "Shop", "custom_item_tax_template": "East 10"}, WEST: {"company": "Shop", "custom_item_tax_template": "West 5"}}
BOTH = {EAST: {"A": T10, "B": T10}, WEST: {"A": T5, "B": T5}}


def row(account, **k):
    return {"name": f"tx-{account}", "charge_type": "On Net Total", "account_head": account, "description": account, "rate": 0,
            "set_by_item_tax_template": 0, "category": None, "included_in_print_rate": 0, "cost_center": "Main", **k}      # as a real site saves the form's row


def order(at=EAST, to="West", tax=T10, rows=("East tax",), **k):
    """2 of A at 100.00 and 1 of B at 33.33 (233.33), entered at ``at`` for the district ``to``."""
    o = {"name": "SO-0001", "docstatus": 0, "company": "Shop", "territory": to, "set_warehouse": at, "modified": "2026-12-22 10:00:00.000001",
         "items": [{"name": f"row-{i}", "item_code": c, "qty": q, "rate": r, "net_rate": r, "amount": q * r, "warehouse": at,
                    "item_tax_template": tax[0] if tax else None, "item_tax_rate": json.dumps(tax[1]) if tax else "{}"}
                   for i, (c, q, r) in enumerate((("A", 2, 100.0), ("B", 1, 33.33)))],
         "taxes": [r if isinstance(r, dict) else row(r) for r in rows], **k}
    charge(o)
    return o


class TaxTest(unittest.TestCase):
    start, tearDown, use, post, press = (ts.ServiceTest.start, ts.ServiceTest.tearDown, ts.ServiceTest.use, ts.ServiceTest.post, ts.ServiceTest.press)

    def setUp(self):
        self.tenant = FakeTenant([order()], tree=TREE, warehouses=HOUSES, taxes=BOTH)
        self.start()

    def given(self, o, taxes=BOTH, **k):
        self.use(FakeTenant([o], tree=TREE, warehouses=k.pop("w", HOUSES), taxes=taxes, **k))
        return self.press()[1]["message"]

    def now(self):
        o = self.tenant.orders["SO-0001"]
        return o["set_warehouse"], o["grand_total"], {t["account_head"]: t["tax_amount"] for t in o["taxes"]}

    def test_t1_the_new_stores_tax_is_charged_and_the_old_ones_is_not(self):
        self.assertEqual(self.tenant.orders["SO-0001"]["grand_total"], 256.66)      # 233.33 + 10%
        m = self.given(order())
        self.assertEqual(self.now(), (WEST, 245.0, {"East tax": 0.0, "West tax": 11.67}))
        self.assertEqual((m["title"], m["level"]), ("Sent to store", "warning"))
        self.assertTrue(m["body"].startswith("Its total is now 245.0 (was 256.66)"), m["body"])
        self.assertEqual(len(self.tenant.writes), 1)                                # the store and its tax in one write

    def test_t2_pressed_again_nothing_changes(self):
        self.given(order())
        m = self.press()[1]["message"]
        self.assertEqual((m["title"], m["level"], len(self.tenant.writes)), ("Already with its store", "info", 1))

    def test_t3_there_and_back_is_the_first_stores_tax_to_the_cent(self):
        self.given(order())
        self.tenant.orders["SO-0001"]["territory"] = "East"
        self.press()
        self.assertEqual(self.now(), (EAST, 256.66, {"East tax": 23.33, "West tax": 0.0}))

    def test_t4_the_new_row_is_as_the_form_adds_it_and_keeps_how_the_price_holds_the_tax(self):
        for included in (0, 1):
            self.given(order(rows=[row("East tax", included_in_print_rate=included)]))
            sent = self.tenant.writes[0][1]["taxes"]
            self.assertEqual(sent[0]["name"], "tx-East tax")                        # the rows it had go back as they were
            self.assertEqual({k: v for k, v in sent[1].items() if k != "tax_amount"}, {
                "charge_type": "On Net Total", "account_head": "West tax", "description": "West tax", "rate": 0, "category": "Total",
                "add_deduct_tax": "Add", "set_by_item_tax_template": 1, "included_in_print_rate": included, "cost_center": "Main"})

    def test_t5_an_order_entered_where_there_is_no_tax_takes_the_stores_and_the_sites_default(self):
        self.given(order(at="Warehouse - S", tax=None, rows=()))
        self.assertEqual(self.now(), (WEST, 245.0, {"West tax": 11.67}))
        self.assertNotIn("included_in_print_rate", self.tenant.writes[0][1]["taxes"][0])      # left out: the site's own default fills it

    def test_t6_every_tax_of_the_new_store_has_its_row(self):
        self.given(order(), taxes={WEST: {"A": T52, "B": T5}})
        self.assertEqual(self.now(), (WEST, 249.0, {"East tax": 0.0, "West tax": 11.67, "City tax": 4.0}))

    def test_t7_a_delivery_charge_stays(self):
        self.given(order(rows=["East tax", row("Delivery", charge_type="Actual", tax_amount=12.5)]))
        self.assertEqual(self.now(), (WEST, 257.5, {"East tax": 0.0, "Delivery": 12.5, "West tax": 11.67}))

    def test_t8_tax_rows_taken_off_by_a_person_are_never_put_back(self):
        m = self.given(order(rows=()))
        self.assertEqual(self.now(), (WEST, 233.33, {}))
        self.assertEqual((m["title"], m["level"]), ("Check the sales tax", "warning"))
        self.assertTrue(m["body"].startswith("This order carries no sales tax."))
        m = self.press()[1]["message"]
        self.assertEqual((m["title"], m["level"], len(self.tenant.writes)), ("Already with its store", "warning", 1))
        self.assertIn("carries no sales tax", m["body"])

    def test_t9_a_store_with_no_tax_for_an_item_is_refused_in_words(self):
        m = self.given(order(), taxes={WEST: {"A": T5}})
        self.assertEqual(self.tenant.writes, [])
        self.assertIn(f"{WEST} has no sales tax set for B", m["body"])

    def test_t10_a_template_picked_by_hand_stays_only_when_it_is_the_new_stores_own(self):
        m = self.given(order(), taxes={"none": {}})                                 # neither item has a tax row anywhere
        self.assertIn("no sales tax set for A", m["body"])
        self.given(order(tax=T5, rows=("West tax",)), taxes={"none": {}})
        self.assertEqual(self.now(), (WEST, 245.0, {"West tax": 11.67}))

    def test_t11_no_tax_is_no_tax_at_the_new_store_too(self):
        self.given(order(tax=T0), taxes={"none": {}})                               # an exempt order: its template's rate is 0
        self.assertEqual(self.now(), (WEST, 233.33, {"East tax": 0.0}))

    def test_t12_a_rate_typed_on_the_old_stores_row_does_not_follow_the_order(self):
        for included in (0, 1):
            m = self.given(order(rows=[row("East tax", rate=10, included_in_print_rate=included)]))
            self.assertEqual(self.now(), (WEST, 245.0, {"East tax": 0.0, "West tax": 11.67}))        # never 268.33, both stores' tax
            self.assertEqual(self.tenant.writes[0][1]["taxes"][1]["included_in_print_rate"], included)
            self.assertEqual(m["title"], "Sent to store")
        self.given(order(at=EAST, to="West", tax=T10, rows=[row("East tax", rate=10)]), taxes={WEST: {"A": ("West on East's account", {"East tax": 5.0}), "B": ("West on East's account", {"East tax": 5.0})}})
        self.assertEqual(self.now(), (WEST, 245.0, {"East tax": 11.67}))              # one account for both stores: its row stays as it is
        self.assertNotIn("taxes", self.tenant.writes[0][1])

    def test_t12b_a_rate_typed_where_there_was_no_tax_is_named_beside_the_new_stores(self):
        m = self.given(order(at="Warehouse - S", tax=None, rows=[row("East tax", rate=10)]))
        self.assertEqual((m["title"], m["level"], self.now()[1]), ("Check the sales tax", "warning", 268.33))   # a fee or another store's tax: the agent knows
        self.assertEqual(self.tenant.writes[0][1]["taxes"][1]["included_in_print_rate"], 0)      # as the row beside it, not the site's default
        self.assertTrue(m["body"].startswith("It charges East tax at 10%, typed on the order. If that is another store's tax, correct it"), m["body"])

    def test_t21_a_tax_set_on_the_store_alone_is_said_and_a_store_that_charges_none_is_not(self):
        plain = lambda **k: order(tax=None, rows=(), **k)  # noqa: E731
        for at in (EAST, WEST):                                                     # sent there, and already there
            m = self.given(plain(at=at), taxes={"West 5": {"West tax": 5.0}})
            self.assertEqual((m["title"] if at == EAST else m["level"], m["level"], self.now()), ("Check the sales tax" if at == EAST else "warning", "warning", (WEST, 233.33, {})))
            self.assertTrue(m["body"].startswith(f"There is no sales tax on A: {WEST}'s tills charge it"), m["body"])
        m = self.given(plain(), taxes={"West 5": {"West tax": 0.0}})                # a store that charges no tax has a template of 0
        self.assertEqual((m["title"], m["level"]), ("Sent to store", "success"))
        m = self.given(order(tax=None, rows=[row("East tax", rate=10)]), taxes={"West 5": {"West tax": 5.0}})
        self.assertIn("It charges East tax at 10%, typed on the order.", m["body"])

    def test_t8b_a_missing_tax_is_said_with_a_delivery_charge_on_the_order(self):
        ship = row("Delivery", charge_type="Actual", tax_amount=12.5)
        for o in (order(rows=[ship]), order(at=WEST, tax=T5, rows=[ship])):
            m = self.given(o)
            self.assertEqual((m["level"], self.now()[1:]), ("warning", (245.83, {"Delivery": 12.5})))
            self.assertTrue(m["body"].startswith("This order carries no sales tax."), m["body"])

    def test_t13_the_chains_own_tax_table_is_left_as_it_is(self):
        rows = [row("East tax"), row("West tax"), row("State tax", rate=1)]
        self.given(order(rows=rows, taxes_and_charges="By store"))
        self.assertEqual(self.now(), (WEST, 247.33, {"East tax": 0.0, "West tax": 11.67, "State tax": 2.33}))
        self.assertNotIn("taxes", self.tenant.writes[0][1])
        self.given(order(rows=[row("East tax", rate=1), rows[1]], taxes_and_charges="By store"))
        self.assertEqual(self.now(), (WEST, 247.33, {"East tax": 2.33, "West tax": 11.67}))      # a rate of the chain's own table is every store's
        self.assertEqual(self.press()[1]["message"]["title"], "Already with its store")

    def test_t14_an_order_that_lost_its_tax_before_1_3_0_gets_it_at_the_next_press(self):
        m = self.given(order(at=WEST, tax=T5, rows=("East tax",)))
        self.assertEqual(self.now(), (WEST, 245.0, {"East tax": 0.0, "West tax": 11.67}))
        self.assertEqual((m["title"], m["level"]), ("Sales tax added", "warning"))
        self.assertIn("Its total is now 245.0 (was 233.33). It ships from West Store - S, as before.", m["body"])
        self.assertEqual(set(self.tenant.writes[0][1]), {"taxes", "modified"})
        self.assertEqual(self.press()[1]["message"]["title"], "Already with its store")

    def test_t14b_a_repair_the_site_refuses_is_said_as_not_saved(self):
        m = self.given(order(at=WEST, tax=T5, rows=("East tax",)), refuse_write=(417, "MandatoryError"))
        self.assertEqual((m["body"], self.tenant.writes), (app.NOT_SAVED, []))      # never *press Send to store again*, for ever

    def test_t15_an_edit_saved_meanwhile_stands(self):
        for o in (order(), order(at=WEST, tax=T5)):
            m = self.given(o, edit_before_write=1)
            self.assertEqual((m["body"], self.tenant.writes), (app.CHANGED, []))

    def test_t16_an_account_the_save_still_leaves_out_is_never_called_sent(self):
        class Narrow(FakeTenant):                                                   # a new price moved a line to a template of another account
            def write(self, name, body):
                for ln in body.get("items", []):
                    ln["item_tax_rate"] = '{"Luxury tax": 20.0}'
                return super().write(name, body)
        self.use(Narrow([order()], tree=TREE, warehouses=HOUSES, taxes=BOTH))
        m = self.press()[1]["message"]
        self.assertEqual((m["title"], m["level"]), ("Check the sales tax", "warning"))
        self.assertIn("Do not submit it: press Send to store again.", m["body"])

    def test_t17_one_question_for_each_item_and_price(self):
        o = order()
        o["items"] += [dict(o["items"][0], name=f"more-{i}") for i in range(5)]
        self.given(o)
        self.assertEqual(sorted(self.tenant.asked), [("A", WEST), ("B", WEST)])
        self.assertEqual({ln["item_tax_template"] for ln in self.tenant.orders["SO-0001"]["items"]}, {"West 5"})

    def entered_before(self, **k):
        """Entered at West for West while no tax was set: no template on a line (unset), no tax row."""
        return order(at=WEST, tax=None, rows=k.pop("rows", ()), **k)

    def test_t22_a_tax_set_since_the_order_was_entered_is_on_it_at_the_next_press(self):
        m = self.given(self.entered_before(), taxes={"none": {}})
        self.assertEqual((m["title"], self.tenant.writes), ("Already with its store", []))             # not set yet
        self.tenant.taxes = BOTH                                                                       # the manager sets it
        m = self.press()[1]["message"]
        self.assertEqual(self.now(), (WEST, 245.0, {"West tax": 11.67}))
        self.assertEqual((m["title"], m["level"]), ("Sales tax added", "warning"))
        self.assertEqual(m["body"], "The sales tax is on this order now. Its total is now 245.0 (was 233.33). If this customer owes none, delete the tax rows.")
        self.assertNotIn("included_in_print_rate", self.tenant.writes[0][1]["taxes"][0])              # as on a new order: the site's own default
        for _ in range(2):
            self.assertEqual(self.press()[1]["message"]["title"], "Already with its store")
        self.assertEqual((len(self.tenant.writes), self.now()[1]), (1, 245.0))                        # once, however often it is pressed

    def test_t23_an_order_whose_lines_have_a_tax_is_never_changed(self):
        two = lambda a, b: dict(self.entered_before(), items=[dict(ln, item_tax_template=t, item_tax_rate=r) for ln, (t, r) in zip(self.entered_before()["items"], (a, b))])  # noqa: E731
        west, none, taken_off = ("West 5", '{"West tax": 5.0}'), (None, "{}"), ("", "{}")
        for a, b, rows, starts in ((west, none, [row("West tax")], "There is no sales tax on B, though it is set now. If the customer owes tax, delete that line and add it again"),
                                   (west, west, [], "This order carries no sales tax. If the customer owes tax, delete its lines and add them again"),      # somebody took the rows off
                                   (taken_off, taken_off, [], "There is no sales tax on A and B, though it is set now. If the customer owes tax,"),              # somebody took the templates off
                                   (taken_off, none, [], "There is no sales tax on A and B, though it is set now.")):
            o = {**two(a, b), "taxes": rows}
            charge(o)
            self.assertFalse(route.never_taxed(o))                                                     # the press asks for no tax at all
            m = self.given(o)
            self.assertEqual((m["level"], self.tenant.writes), ("warning", []), m["body"])
            self.assertTrue(m["body"].startswith(starts), m["body"])
            self.assertTrue(m["body"].endswith("Nothing changed."), m["body"])

    def test_t24_a_tax_typed_by_hand_is_never_charged_beside_the_apps(self):
        m = self.given(self.entered_before(rows=[row("Any tax", rate=5)]))                             # a percentage of its own
        self.assertEqual((self.now()[1], self.tenant.writes), (245.0, []))
        self.assertIn("It charges Any tax at 5%, typed on the order", m["body"])
        m = self.given(self.entered_before(rows=[row("West tax", charge_type="Actual", tax_amount=11.67)]))     # the amount itself, on that account
        self.assertEqual((self.now()[1], self.tenant.writes, m["level"]), (245.0, [], "info"))         # it has its tax: nothing is asked
        m = self.given(self.entered_before(rows=[row("Delivery", charge_type="Actual", tax_amount=12.5)]))      # a charge on another account: said
        self.assertEqual(self.now(), (WEST, 257.5, {"Delivery": 12.5, "West tax": 11.67}))
        self.assertIn("If Delivery 12.50 is this tax, typed by hand, delete it.", m["body"])

    def test_t25_a_line_that_still_has_no_tax_is_said(self):
        m = self.given(self.entered_before(), taxes={WEST: {"A": T5}, "West 5": {"West tax": 5.0}})
        self.assertEqual(self.now(), (WEST, 243.33, {"West tax": 10.0}))
        self.assertEqual(m["title"], "Check the sales tax")
        self.assertTrue(m["body"].startswith(f"There is no sales tax on B: {WEST}'s tills charge it, but it is not set on the item"), m["body"])
        self.assertIn("Its total is now 243.33 (was 233.33)", m["body"])

    def test_t26_a_store_that_charges_none_an_exempt_order_and_a_read_that_fails(self):
        for taxes in ({WEST: {"A": T0, "B": T0}}, {"none": {}}):
            m = self.given(self.entered_before(), taxes=taxes)
            self.assertEqual((m["title"], m["level"], self.tenant.writes), ("Already with its store", "info", []))

        for code, answer in ((None, 502), (500, 502), (417, 200)):                  # nothing is written on a tax that was not read; 417: an item disabled since
            class Slow(FakeTenant):
                def tax_at(self, order, line, store, template=""):
                    raise app.TenantError("POST item details -> no answer", code)  # noqa: B023
            self.use(Slow([self.entered_before()], tree=TREE, warehouses=HOUSES, taxes=BOTH))
            self.assertEqual((self.press()[0], self.tenant.writes), (answer, []))

    def test_t27_an_edit_saved_meanwhile_is_never_called_unchanged(self):
        m = self.given(self.entered_before(), edit_before_write=1)
        self.assertEqual((m["body"], self.tenant.writes), (app.CHANGED, []))

    def test_t28_the_chains_own_tax_table_needs_no_row_more(self):
        self.given(self.entered_before(rows=[row("East tax"), row("West tax")], taxes_and_charges="By store"))
        self.assertEqual(self.now(), (WEST, 245.0, {"East tax": 0.0, "West tax": 11.67}))
        self.assertNotIn("taxes", self.tenant.writes[0][1])

    LEFT = "There is no sales tax on {}, though it is set now. If the customer owes tax, delete that line and add it again, then press Send to store. This order"
    BOTH_LEFT = "There is no sales tax on A and B, though it is set now. If the customer owes tax, delete those lines and add them again, then press Send to store. "
    ROWS_TOO = "If not, delete the tax rows, or the invoice can charge it. "

    def freed(self, *codes, never=(), **k):
        """Entered at East for West; the agent emptied *Item Tax Template* on the lines of ``codes``. ``never``: the lines that never had one."""
        o = order(**k)
        for ln in o["items"]:
            if ln["item_code"] in codes + tuple(never):
                ln.update(item_tax_template="" if ln["item_code"] in codes else None, item_tax_rate="{}")
        charge(o)
        return o

    def templates(self):
        return [ln.get("item_tax_template") for ln in self.tenant.orders["SO-0001"]["items"]]

    def test_t29_a_template_that_a_person_took_off_stays_off_in_a_move(self):
        for o in (self.freed("A", "B"), self.freed("A", "B", rows=())):                                 # the tax rows left at 0, or deleted too
            m = self.given(o)
            self.assertEqual((self.now()[:2], sum(self.now()[2].values()), self.templates()), ((WEST, 233.33), 0, ["", ""]))
            self.assertNotIn("taxes", self.tenant.writes[0][1])
            self.assertEqual((m["title"], m["level"]), ("Check the sales tax", "warning"))
            self.assertTrue(m["body"].startswith(self.BOTH_LEFT + self.ROWS_TOO * bool(o["taxes"]) + "This order"), m["body"])     # Desk's invoice fills an empty template again
            m = self.press()[1]["message"]
            self.assertEqual((m["title"], len(self.tenant.writes)), ("Already with its store", 1))
            self.tenant.orders["SO-0001"]["territory"] = "East"                                          # and back to the first store
            self.press()
            self.assertEqual((self.now()[:2], sum(self.now()[2].values())), ((EAST, 233.33), 0))

    def test_t30_one_line_taken_off_and_the_other_takes_the_new_stores_tax(self):
        for off, tax, total, left in (("A", 1.67, 235.0, ["", "West 5"]), ("B", 10.0, 243.33, ["West 5", ""])):
            m = self.given(self.freed(off))
            self.assertEqual((self.now(), self.templates()), ((WEST, total, {"East tax": 0.0, "West tax": tax}), left))
            self.assertTrue(m["body"].startswith(self.LEFT.format(off).removesuffix("This order")), m["body"])
            self.assertNotIn("delete the tax rows", m["body"])                                           # the other line's tax is on them
        self.given(self.freed("B"), taxes={WEST: {"A": T5}})                                             # a line freed at a store with no tax for it: sent, never refused
        self.assertEqual(self.now()[:2], (WEST, 243.33))

    def test_t33_every_line_taken_off_is_said_behind_one_that_never_carries_tax(self):
        food = {"name": "row-9", "item_code": "Rice", "qty": 1, "rate": 50.0, "net_rate": 50.0, "amount": 50.0, "warehouse": EAST, "item_tax_template": None, "item_tax_rate": "{}"}
        for off, total, said in ((("A", "B"), 283.33, self.BOTH_LEFT + self.ROWS_TOO), (("B",), 293.33, self.LEFT.format("B").removesuffix("This order"))):
            o = self.freed(*off)
            o["items"].insert(0, dict(food))                                                             # listed first, with no tax anywhere
            charge(o)
            m = self.given(o)
            self.assertEqual((self.now()[1], m["title"]), (total, "Check the sales tax"))
            self.assertTrue(m["body"].startswith(said), m["body"])
        self.assertIn("A, B and 2 more, though", route.left_off({}, ["A", "B", "C", "A", "D"]))

    def test_t31_a_line_never_set_beside_one_taken_off(self):
        class Fills(FakeTenant):                                                                         # as a real site: a save fills a template that is unset, never one that is empty
            def write(self, name, body):
                super().write(name, body)
                for ln in self.orders[name]["items"]:
                    if ln.get("item_tax_template") is None:
                        ln["item_tax_template"], ln["item_tax_rate"] = T5[0], json.dumps(T5[1])
        self.use(Fills([self.freed("A", never="B")], tree=TREE, warehouses=HOUSES, taxes=BOTH))
        for _ in range(2):                                                                               # every template that the order had is off: nobody pays tax, however often it is pressed
            self.press()
            self.assertEqual((self.now()[1], self.templates(), len(self.tenant.writes)), (233.33, ["", ""], 1))
        o = self.freed("A", never="B")
        o["items"].append(dict(order()["items"][1], name="row-2"))                                       # one is kept: the line never set takes the new store's tax, as before
        self.given(o)
        self.assertEqual((self.now()[1], self.templates()), (269.99, ["", "West 5", "West 5"]))          # 266.66 + 5% of 66.66

    def test_t32_a_tax_typed_by_hand_on_a_freed_order_is_said_and_not_doubled(self):
        m = self.given(self.freed("A", "B", rows=[row("East tax", rate=10)]))
        self.assertEqual((self.now()[1], self.templates()), (256.66, ["", ""]))
        self.assertIn("It charges East tax at 10%, typed on the order.", m["body"])

    def test_t18_the_top_of_the_tree_asks_for_a_district(self):
        m = self.given(order(to="All"))
        self.assertIn("All is not a district", m["body"])
        self.assertEqual(self.tenant.writes, [])

    def test_t20_an_item_disabled_since_is_said_as_the_save_would(self):
        class Off(FakeTenant):
            def tax_at(self, order, line, store, template=""):
                raise app.TenantError("POST item details -> HTTP 417", 417, "ValidationError")
        self.use(Off([order()], tree=TREE, warehouses=HOUSES, taxes=BOTH))
        self.assertEqual((self.press()[1]["message"]["body"], self.tenant.writes), (app.NOT_SAVED, []))

    def test_t19_an_account_marked_not_applicable_needs_no_row(self):
        self.assertEqual(route.rates({"item_tax_rate": '{"X": "N/A", "Y": 5.0}'}), {"Y": 5.0})
        self.assertEqual(route.rates({"item_tax_rate": "not json"}), {})


if __name__ == "__main__":
    unittest.main()
