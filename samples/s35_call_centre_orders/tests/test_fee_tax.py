"""S35 1.6.0: the sales tax on the delivery fee, with no tax template for the retailer to make. Every figure is worked out by hand. The stand-in
taxes as the site does (measured on our test bench): a fixed charge is shared between the lines by their amounts, and a tax row on it takes
each line's own rate on its share.

    python3 -m unittest discover -s samples/s35_call_centre_orders/tests -p 'test_*.py'"""

import copy
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import route  # noqa: E402
import test_fee as tf  # noqa: E402
import test_service as ts  # noqa: E402

EAST, WEST, OWN, CC = "East tax - S", "West tax - S", "Delivery tax - S", tf.CC
HOME, A, B = tf.HOME, tf.A, tf.B
GOODS, NO = "The same as the goods", "No tax"


def says(tax=GOODS, on="Egypt", **fees):
    """The districts with Zone A on Cairo (or as given), and *Tax on the delivery fee* on ``on``."""
    t = tf.tree(**(fees or {"Cairo": A}))
    t[on][route.TAX] = tax
    return t


def order(rates, amounts=(100.0, 300.0), rows=None, at="Call Centre - S", **k):
    """An order of one line for each of ``rates`` ({account: rate}); its goods' tax rows as Desk's form adds them, at rate 0, then ``rows``."""
    o = ts.order(**k)
    o["set_warehouse"] = at
    o["items"] = [{"name": f"l{i}", "item_code": f"I{i}", "qty": 1.0, "rate": a, "amount": a, "warehouse": at, "item_tax_template": f"T{i}" if r else "", "item_tax_rate": json.dumps(r)}
                  for i, (r, a) in enumerate(zip(rates, amounts))]
    heads = list(dict.fromkeys(a for r in rates for a in r))
    o["taxes"] = [net(a) for a in heads] + list(rows or [])
    for i, t in enumerate(o["taxes"], 1):
        t.update(idx=i, name=f"t{i}")
    ts.charge(o)
    return o


def net(account, rate=0.0, **k):
    return {"charge_type": "On Net Total", "account_head": account, "description": account, "rate": rate, "included_in_print_rate": 0, "cost_center": CC, **k}


def fixed(amount=0.0, name=A, **k):
    return {"charge_type": "Actual", "account_head": tf.FEES, "cost_center": CC, "description": name, "rate": 0.0, "tax_amount": amount, **k}


def on(row, account, rate=0.0, name="Tax on delivery"):
    return {"charge_type": "On Previous Row Amount", "row_id": str(row), "account_head": account, "description": name, "rate": rate}


class FeeTax(tf.Fee):
    """The harness of ``test_fee``; its own cases are not run again here."""

    def press(self, o=None, t=None, again=False, **k):
        """At the store it goes to, each item has the tax it has where it was entered, unless the case says otherwise."""
        k.setdefault("taxes", {HOME: {ln["item_code"]: (ln["item_tax_template"], json.loads(ln["item_tax_rate"])) for ln in (o or {}).get("items") or [] if ln["item_tax_template"]}})
        return super().press(o, t, again, **k)

    def rows(self):
        return [(t["account_head"], t["charge_type"], t.get("row_id"), t["rate"], t["tax_amount"]) for t in self.o["taxes"]]

    def taxed(self, *want, total):
        """(account, amount) of each tax on the fee; each row on the fee's own; what the customer pays."""
        at = next(i for i, t in enumerate(self.o["taxes"], 1) if t["charge_type"] == "Actual")
        got = [t for t in self.o["taxes"] if t["charge_type"] == "On Previous Row Amount"]
        self.assertEqual([(t["account_head"], t["tax_amount"]) for t in got], list(want))
        self.assertEqual({t["row_id"] for t in got}, {str(at)} if got else set())
        self.assertEqual(self.o["grand_total"], total)
        self.assertFalse(self.o.get("shipping_rule"))

    def test_t1_the_fee_is_taxed_as_the_goods_with_no_template(self):
        self.press(order([{WEST: 5.0}, {WEST: 5.0}]), t=says())
        self.assertEqual(self.rows(), [(WEST, "On Net Total", None, 0.0, 20.0), (tf.FEES, "Actual", None, 0, 25.0), (WEST, "On Previous Row Amount", "2", 5.0, 1.25)])
        self.taxed((WEST, 1.25), total=446.25)                      # 400.00 + 20.00 + 25.00 + 1.25
        self.assertEqual([t["description"] for t in self.o["taxes"][1:]], [A, f"{A}: {WEST}"])
        self.assertEqual([t.get("included_in_print_rate") for t in self.o["taxes"][1:]], [0, 0])
        self.says("Delivery fee 25.00 plus 1.25 tax (Zone A). Its total is now 446.25 (was 420.00).", title="Sent to store", level="success")
        self.assertEqual(self.site.tried[1], {"shipping_rule": "", "modified": "2026-10-21 10:00:01.000001"})        # one write, then the rule off

    def test_t25_a_tax_set_since_goes_on_the_goods_and_on_the_fee_in_one_press(self):
        o = order([{}, {}])
        for ln in o["items"]:
            ln["item_tax_template"] = None
        self.press(o, t=says())
        self.taxed(total=425.0)                                     # 400.00 + 25.00: no tax was set
        self.site.taxes = {HOME: {"I0": ("W", {WEST: 5.0}), "I1": ("W", {WEST: 5.0})}}
        self.press(again=True)
        self.taxed((WEST, 1.25), total=446.25)
        self.says("Its total is now 446.25 (was 425.00).", "Delivery fee 25.00 plus 1.25 tax (Zone A).", title="Sales tax added", level="warning")
        self.press(again=True)
        self.taxed((WEST, 1.25), total=446.25)

    def test_t26_the_tax_typed_as_an_amount_beside_a_fee_is_named_as_one(self):
        o = order([{}, {}], rows=[fixed(20.0, "VAT", account_head="VAT - S")])
        for ln in o["items"]:
            ln["item_tax_template"] = None
        self.press(o, t=says())
        self.says("It also carries VAT 20.00: delete it if it is a delivery fee too. ")
        self.site.taxes = {HOME: {"I0": ("W", {WEST: 5.0}), "I1": ("W", {WEST: 5.0})}}
        self.press(again=True)
        self.says("It also carries VAT 20.00: delete it if it is a delivery fee too, or this tax typed by hand.")
        for t, words in ((tf.tree(Cairo="Off"), "It carries VAT 20.00: check that it is the right delivery fee, and not this tax typed by hand"), (tf.tree(Giza=A), "and not this tax typed by hand")):
            o = order([{}, {}], rows=[fixed(20.0, "VAT", account_head="VAT - S")], at=HOME)      # the fee's rule is off; no rule covers the district
            for ln in o["items"]:
                ln["item_tax_template"] = None
            self.press(o, t=t, taxes={HOME: {"I0": ("W", {WEST: 5.0}), "I1": ("W", {WEST: 5.0})}})
            self.says(words)

    def test_t28_a_rule_the_site_refuses_while_the_tax_goes_on(self):
        o = order([{}, {}], rows=[fixed(20.0, "VAT", account_head="VAT - S")], at=HOME)
        for ln in o["items"]:
            ln["item_tax_template"] = None
        self.press(o, t=says(), no_rule=True, taxes={HOME: {"I0": ("W", {WEST: 5.0}), "I1": ("W", {WEST: 5.0})}})
        self.assertEqual(self.o["grand_total"], 440.0)              # the goods' tax is on it all the same: 400.00 + 20.00 + the typed 20.00
        self.says("would not take the rule Zone A", "or this tax typed by hand")

    def test_t27_what_the_caller_must_hear_is_never_cut(self):
        o = order([{}, {}], rows=[fixed(150.0, "Installation of the washing machine", account_head="Fitting - S")], at=HOME)
        for ln in o["items"]:
            ln["item_tax_template"] = None
        self.press(o, t=says(), taxes={HOME: {"I0": ("W", {WEST: 5.0}), "I1": ("W", {WEST: 5.0})}})
        self.assertLessEqual(len(self.said["body"]), 280)
        self.says("Its total is now 596.25 (was 550.00). If this customer owes none, delete the tax rows.")

    def test_t2_pressed_again_the_tax_is_on_it_once(self):
        self.press(order([{WEST: 5.0}, {WEST: 5.0}]), t=says())
        first = self.rows()
        self.press(again=True)
        self.assertEqual(self.rows(), first)
        self.says("Delivery fee 25.00 plus 1.25 tax (Zone A). This order already ships from", title="Already with its store")
        self.o["items"][1].update(amount=100.0)                     # a line changed: 200.00 of goods; the fee and its tax stay
        ts.charge(self.o)
        self.press(again=True)
        self.taxed((WEST, 1.25), total=236.25)

    def test_t3_two_rates_on_one_order_each_line_on_its_share(self):
        self.press(order([{WEST: 5.0}, {WEST: 12.0}]), t=says())
        self.taxed((WEST, 2.56), total=468.56)                      # 6.25 at 5% and 18.75 at 12%: 0.3125 + 2.25
        self.assertEqual(self.o["taxes"][-1]["rate"], 0)
        self.press(order([{WEST: 5.0}, {OWN: 12.0}]), t=says())     # two accounts: a row on each
        self.taxed((WEST, 0.31), (OWN, 2.25), total=468.56)
        self.press(order([{WEST: 5.0}, {}]), t=says())              # a line with no tax: its share is not taxed
        self.taxed((WEST, 0.31), total=430.31)
        self.assertEqual(self.o["taxes"][-1]["rate"], 0)            # a rate there would be charged on that line's share too

    def test_t4_the_new_stores_tax_and_not_the_old_ones(self):
        there = {HOME: {"I0": ("W", {WEST: 5.0}), "I1": ("W", {WEST: 5.0})}}
        self.press(order([{EAST: 10.0}, {EAST: 10.0}]), t=says(), taxes=there)
        self.taxed((WEST, 1.25), total=446.25)
        self.press(order([{EAST: 10.0}, {EAST: 10.0}], rows=[fixed(25.0), on(2, EAST, 10.0, f"{A}: {EAST}")]), t=says(), taxes=there)     # pressed at the first store, then the district corrected
        self.taxed((WEST, 1.25), total=446.25)
        self.assertNotIn(EAST, [t["account_head"] for t in self.o["taxes"] if t["charge_type"] != "On Net Total"])

    def test_t5_a_tax_typed_or_set_for_the_whole_order_is_the_goods_tax_too(self):
        o = order([{}, {}], rows=[net(WEST, 15.0)])                 # one rate everywhere, from the chain's own tax table
        self.press(o, t=says())
        self.taxed((WEST, 3.75), total=488.75)                      # 400.00 + 60.00 + 25.00 + 3.75
        self.assertEqual(self.o["taxes"][-1]["rate"], 15.0)

    def test_t6_no_tax_on_the_goods_none_on_the_fee(self):
        self.press(order([{}, {}]), t=says())
        self.taxed(total=425.0)
        self.assertNotIn("taxes", self.site.tried[0])
        self.press(order([{WEST: 0.0}, {WEST: 0.0}]), t=says())     # zero-rated
        self.taxed(total=425.0)
        o = order([{WEST: 5.0}, {WEST: 5.0}], at=HOME, rows=[fixed(25.0), on(2, WEST, 5.0, f"{A}: {WEST}")])
        del o["taxes"][0]                                           # a customer who pays no tax: the agent took the goods' row off
        o["taxes"][1]["row_id"] = "1"
        ts.charge(o)
        self.press(o, t=says())
        self.taxed(total=425.0)
        self.says("This order carries no sales tax.")

    def test_t7_a_district_that_says_nothing_adds_none_and_takes_the_apps_own_off(self):
        self.press(order([{WEST: 5.0}, {WEST: 5.0}]))
        self.taxed(total=445.0)
        self.assertNotIn("taxes", self.site.tried[0])
        for t in (None, says(NO)):
            self.press(order([{WEST: 5.0}, {WEST: 5.0}]), t=says())
            self.taxed((WEST, 1.25), total=446.25)
            self.site.terr = t or tf.tree(Cairo=A)                  # corrected to a district whose fee is not taxed
            self.press(again=True)
            self.taxed(total=445.0)
            self.says("Delivery fee 25.00 (Zone A). Its total is now 445.00 (was 446.25). This order already ships")

    def test_t8_the_nearest_word_up_the_tree_counts(self):
        t = says(GOODS)
        t["Maadi"][route.TAX] = NO
        self.press(order([{WEST: 5.0}, {WEST: 5.0}]), t=t)
        self.taxed(total=445.0)
        t["Maadi"][route.TAX] = "Something else"                    # no choice of the app's: read as blank
        self.press(order([{WEST: 5.0}, {WEST: 5.0}]), t=t)
        self.taxed((WEST, 1.25), total=446.25)

    def test_t9_a_company_with_a_template_already_is_never_taxed_twice(self):
        for tax in (GOODS, ""):
            self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(0.0, "Delivery fee"), on(2, OWN, 8.0)]), t=says(tax))
            self.taxed((OWN, 2.0), total=447.0)                     # the fee's own rate: theirs, kept
            self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(0.0, "Delivery fee"), on(2, WEST)]), t=says(tax))
            self.taxed((WEST, 1.25), total=446.25)
            self.press(again=True)
            self.taxed((WEST, 1.25), total=446.25)
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(0.0, "Delivery fee"), on(2, EAST)]), t=says())     # the template has no row for this store
        self.taxed((EAST, 0.0), (WEST, 1.25), total=446.25)
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(0.0, "Delivery fee"), on(2, OWN, 8.0)]), t=says(NO))
        self.taxed(total=445.0)
        total_row = {"charge_type": "On Previous Row Total", "row_id": "2", "account_head": OWN, "description": "On all", "rate": 0.0}
        rows = order([{WEST: 5.0}], rows=[fixed(25.0), total_row])["taxes"]
        self.assertIs(route.dressed(rows, order([{WEST: 5.0}])["items"], {"row": dict(tf.rule(25.0), label=A), "tax": GOODS}), rows)    # taxed already, on the total up to it

    def test_t10_the_fee_named_after_another_district_and_its_tax_with_it(self):
        self.press(order([{WEST: 5.0}, {WEST: 5.0}]), t=says())
        self.site.terr = says(Cairo=B)
        self.press(again=True)
        self.taxed((WEST, 2.0), total=462.0)
        self.assertEqual([t["description"] for t in self.o["taxes"][1:]], [B, f"{B}: {WEST}"])
        self.says("Delivery fee is now 40.00 plus 2.00 tax (was 25.00). Its total is now 462.00 (was 446.25).")

    def test_t11_a_row_that_names_another_by_its_number_follows_it(self):
        late = [fixed(25.0), on(2, WEST, 5.0, f"{A}: {WEST}"), fixed(10.0, "Gift wrap", account_head=tf.OTHER), on(4, OWN, 8.0, "Tax on gift wrap")]
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=late), t=says(NO))
        self.assertEqual([(t["idx"], t["account_head"], t.get("row_id"), t["tax_amount"]) for t in self.o["taxes"]],
                         [(1, WEST, None, 20.0), (2, tf.FEES, None, 25.0), (3, tf.OTHER, None, 10.0), (4, OWN, "3", 0.8)])
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=late), t=says())
        self.assertEqual([(t["account_head"], t.get("row_id"), t["tax_amount"]) for t in self.o["taxes"][1:]],
                         [(tf.FEES, None, 25.0), (tf.OTHER, None, 10.0), (OWN, "3", 0.8), (WEST, "2", 1.25)])

    def test_t12_a_fee_typed_or_chosen_by_the_agent_is_taxed_the_same(self):
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(12.5, "Typed")]), t=says())
        self.taxed((WEST, 1.25), total=446.25)
        o = order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(40.0, B)])
        o["shipping_rule"] = B
        self.press(o, t=says())
        self.taxed((WEST, 2.0), total=462.0)
        self.says("The fee of Zone B, which you chose, was kept: 40.00 plus 2.00 tax.")

    def test_t13_a_refused_rule_leaves_no_tax_row_behind(self):
        self.press(order([{WEST: 5.0}, {WEST: 5.0}]), t=says(), no_rule=True)
        self.assertEqual(self.rows(), [(WEST, "On Net Total", None, 0.0, 20.0)])
        self.assertEqual(self.o["set_warehouse"], HOME)

    def test_t14_a_free_delivery_is_not_taxed(self):
        self.press(order([{WEST: 5.0}, {WEST: 5.0}]), t=says(Cairo=tf.BANDS))
        self.taxed((WEST, 0.0), total=420.0)
        self.assertNotIn("plus", self.said["body"])

    def test_t15_the_fees_tax_is_never_read_as_the_goods(self):
        """An order whose goods' rows a person took off is taxed nowhere, though the fee's row names the account."""
        o = order([{WEST: 5.0}], amounts=(100.0,), rows=[fixed(25.0), on(2, WEST)])
        self.assertEqual((route.unpaid(o), route.taxed(o, o["items"][0])), ([], True))
        o["taxes"] = [fixed(25.0), on(1, WEST)]
        self.assertEqual((route.unpaid(o), route.taxed(o, o["items"][0])), ([WEST], False))
        self.assertIsNone(route.tax_rows(o, o["items"]))
        o["taxes"] = [net(EAST, 3.0), on(1, WEST, 2.0)]             # a tax on another tax is the goods'
        self.assertEqual((route.unpaid(o), route.taxed(o, o["items"][0])), ([], True))

    def test_t16_the_tax_alone_moved_and_the_store_is_not_blamed(self):
        """A draft with the fee on it, from before the manager said how it is taxed, sent on to its store."""
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(25.0)]), t=says())
        self.taxed((WEST, 1.25), total=446.25)
        self.says("Delivery fee 25.00 plus 1.25 tax (Zone A). Its total is now 446.25 (was 445.00). This order and", title="Sent to store", level="success")
        self.assertNotIn("the store's own tax", self.said["body"])

    def test_t17_no_old_stores_rate_stays_on_the_fee(self):
        """The order moves from a 10% store to a 5% one, each with an account of its own, and the fee's row is not worked out anew, or not known."""
        there = {HOME: {"I0": ("W", {WEST: 5.0}), "I1": ("W", {WEST: 5.0})}}

        def pressed_before(name=A):
            return order([{EAST: 10.0}, {EAST: 10.0}], rows=[fixed(25.0, name), on(2, EAST, 10.0, f"{A}: {EAST}")])
        self.press(pressed_before(), t=says(Cairo="Off"), taxes=there)
        self.taxed((EAST, 0.0), total=445.0)
        self.says("the rule Off is disabled. It carries Zone A 25.00 with no sales tax: delete it and its tax row if it is a delivery fee. Choose a Shipping Rule on the order and press Send to store again, and tell your manager.", title="Check the delivery fee")
        o = pressed_before()
        o["taxes_and_charges"] = "The chain's own - S"              # an order that began with the company's default tax template
        for t in (says(Cairo="Off"), dict(says(Giza=A), Cairo={"parent_territory": "Egypt", ts.F: HOME})):
            self.press(copy.deepcopy(o), t=t, taxes=there)
            self.taxed((EAST, 0.0), total=445.0)
            self.says("It carries Zone A 25.00 with no sales tax")
        self.press(pressed_before("Delivery to your door"), t=says(), taxes=there)        # someone reworded the fee's row
        self.assertEqual((self.o["grand_total"], sum(t["tax_amount"] for t in self.o["taxes"] if t["charge_type"] == "On Previous Row Amount")), (446.25, 1.25))

    def test_t18_the_rate_beside_the_fee_is_the_goods_own(self):
        """A chain's template at 20%, on an order of goods that are all at another rate: a percentage off the total is spread by the row's rate."""
        for rate, tax, total in ((0.0, 0.0, 425.0), (5.0, 1.25, 446.25)):
            o = order([{WEST: rate}, {WEST: rate}])
            o["taxes"][0]["rate"] = 20.0
            self.press(o, t=says())
            self.taxed((WEST, tax), total=total)
            self.assertEqual(self.o["taxes"][-1]["rate"], rate)
        o = order([{WEST: 5.0}, {}])
        o["taxes"][0]["rate"] = 20.0                                # a line with no word of its own takes the template's
        self.press(o, t=says())
        self.taxed((WEST, 4.06), total=494.06)                      # 5% of 6.25 and 20% of 18.75; goods 5.00 and 60.00
        self.assertEqual(self.o["taxes"][-1]["rate"], 20.0)

    def test_t19_a_retailers_own_row_named_after_the_fee_stays(self):
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(0.0, A), on(2, OWN, 8.0, f"{A}: VAT 8%")]))
        self.taxed((OWN, 2.0), total=447.0)

    def test_t20_a_fee_typed_by_hand_is_not_said_to_be_right_when_it_is_not_taxed(self):
        t = dict(says(Maadi=A), Giza={"parent_territory": "Egypt", ts.F: HOME})
        goods = [{WEST: 5.0}, {WEST: 5.0}]
        self.press(order(goods, territory="Giza", rows=[fixed(25.0, "Typed")]), t=t)
        self.taxed(total=445.0)
        self.says("No delivery fee rule covers Giza. It carries Typed 25.00 with no sales tax: delete it if it is a delivery fee. Choose a Shipping Rule on the order and press Send to store again, and ask your manager to set Delivery fee rule on the district.")
        self.press(order(goods, territory="Giza"), t=t)
        self.says("No delivery fee rule covers Giza. Choose a Shipping Rule on the order and press Send to store again, and ask")
        o = order(goods, territory="Giza")
        o["shipping_rule"] = B
        self.press(o, t=t)                                          # what the words asked for
        self.taxed((WEST, 2.0), total=462.0)
        self.press(again=True)
        self.says("It carries Zone B 40.00: check that it is the right delivery fee")
        self.press(order([{}, {}], territory="Giza", rows=[fixed(25.0, "Typed")]), t=t)        # nothing on the order is taxed
        self.says("It carries Typed 25.00: check that it is the right delivery fee")
        self.press(order(goods), t=says(), no_rule=True)
        self.says("would not take the rule Zone A on this order. Choose a Shipping Rule on the order")

    def test_t21_the_charge_that_the_agent_is_told_to_delete_can_be_deleted(self):
        """Desk renumbers the rows when one is deleted and leaves ``row_id``: a tax row must still stand after the row it names."""
        wrap = {"account_head": tf.OTHER}
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(12.5, "Delivery", **wrap)]), t=says())
        self.says("It also carries Delivery 12.50: delete it if it is a delivery fee too.")
        self.assertEqual([t["description"] for t in self.o["taxes"]], [WEST, A, "Delivery", f"{A}: {WEST}"])
        left = [t for t in self.o["taxes"] if t["description"] != "Delivery"]
        self.assertEqual(left[int(left[-1]["row_id"]) - 1]["description"], A)
        self.assertGreater(left.index(left[-1]) + 1, int(left[-1]["row_id"]))
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(12.5, "Delivery", **wrap), on(2, OWN, 8.0)]), t=says())
        self.says("It also carries Delivery 12.50: delete it and its tax row if it is a delivery fee too.")
        o = order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(0.0, tf.NONE), fixed(12.5, "Delivery", **wrap), on(3, OWN, 8.0)])
        o["shipping_rule"] = tf.NONE
        self.press(o, t=says())
        self.says("It carries Delivery 12.50: delete it and its tax row if it is an old delivery fee.")

    def test_t22_with_two_charges_on_the_account_neither_is_taxed(self):
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(10.0, "Island"), fixed(5.0, B)]), t=says())
        self.assertEqual(self.o["grand_total"], 455.0)              # 400.00 + 20.00 + 10.00 + 25.00
        self.says("Delete the one that is not the delivery fee, then press Send to store again.")
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(10.0, "Island", cost_center="Branch - S")]), t=says())
        self.assertEqual(self.o["grand_total"], 455.0)

        self.press(order([{WEST: 5.0}, {WEST: 5.0}]), t=says())     # a charge typed there after a press: the tax that the press put on goes
        self.o["taxes"].append(dict(fixed(10.0, "Island"), name="t9", idx=4))
        ts.charge(self.o)
        self.press(again=True)
        self.assertEqual(self.o["grand_total"], 470.0)              # 420.00 + 25.00 + 25.00, and no tax on either
        self.o["taxes"].pop()                                       # the agent deletes it and presses, as asked
        ts.charge(self.o)
        self.press(again=True)
        self.taxed((WEST, 1.25), total=446.25)

    def test_t23_with_the_tax_in_the_goods_price_the_fees_tax_is_on_top(self):
        """iVendNext refuses a row marked *in the price* that is worked out on one that is not."""
        o = order([{WEST: 5.0}, {WEST: 5.0}])
        o["taxes"][0]["included_in_print_rate"] = 1
        self.press(o, t=says())
        self.assertEqual([t["included_in_print_rate"] for t in self.o["taxes"]], [1, 0, 0])

    def test_t24_the_store_is_named_when_it_moved_the_total_with_the_fees_tax(self):
        there = {HOME: {"I0": ("W", {WEST: 10.0}), "I1": ("W", {WEST: 10.0})}}
        self.press(order([{WEST: 5.0}, {WEST: 5.0}], rows=[fixed(25.0), on(2, WEST, 5.0, f"{A}: {WEST}")]), t=says(), taxes=there)
        self.taxed((WEST, 2.5), total=467.5)
        self.says("Delivery fee 25.00 plus 2.50 tax (Zone A). Its total is now 467.50 (was 446.25): the store's own tax or prices apply.", level="warning")


for _n in [n for n in dir(tf.Fee) if n.startswith("test_")]:
    setattr(FeeTax, _n, None)


if __name__ == "__main__":
    unittest.main()
