"""S35 1.5.0: the district's delivery fee, by one of Desk's own Shipping Rules. The stand-in does with a rule what the site does (read in
its code and measured on our test bench): a save of an order that names a rule adds the rule's charge row or sets the amount of the last
fixed row on the rule's account and cost center; taking the rule off leaves the row; a disabled rule still charges.

    python3 -m unittest discover -s samples/s35_call_centre_orders/tests -p 'test_*.py'"""

import copy
import json
import os
import sys
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import route  # noqa: E402
import test_service as ts  # noqa: E402

FEES, CC, OTHER = "Delivery fees - S", "Main - S", "Gift wrap - S"
A, B, NONE, BANDS = "Zone A", "Zone B", "No fee", "Free over 200"


def rule(amount=0.0, based="Fixed", **k):
    return {"label": k.pop("label", None), "shipping_rule_type": "Selling", "company": "Shop", "account": FEES, "cost_center": CC, "disabled": 0,
            "calculate_based_on": based, "shipping_amount": amount, **k}


def rules(**more):
    got = {A: rule(25.0), B: rule(40.0), NONE: rule(0.0), BANDS: rule(based="Net Total", bands=[(200, 25.0), (None, 0.0)]),
           "Off": rule(25.0, disabled=1), "Buy": rule(25.0, shipping_rule_type="Buying"), "Theirs": rule(25.0, company="Other Co"), **more}
    return {n: {**r, "label": r["label"] or n} for n, r in got.items()}


def tree(**fees):
    """test_service's districts, with a rule on the named ones."""
    t = ts.territories()
    for name, r in fees.items():
        t[name][route.FEE] = r
    return t


def order(at="Call Centre - S", taxes=(), rule=None, **k):
    """100.00 and 30.46 a line: 2 x 100 + 30.46 + 0 = 230.46."""
    o = ts.order(**k)
    o["set_warehouse"] = at
    for ln in o["items"]:
        ln["warehouse"] = at
    o["taxes"] = [{"name": f"t{i}", "idx": i, "charge_type": "Actual", "account_head": FEES, "cost_center": CC, "rate": 0.0, **t} for i, t in enumerate(taxes, 1)]
    if rule:
        o["shipping_rule"] = rule
    ts.charge(o)
    return o


def fee(amount, name=A, **k):
    return {"description": name, "tax_amount": amount, **k}


class Site(ts.FakeTenant):
    """``no_answer``: the first save's answer never comes, and it lands after this many looks at the order (-1: never). ``no_rule``:
    the site refuses a save that names a rule. ``off_fails``: how the save that takes the rule off fails, each time it is tried."""

    def __init__(self, orders, no_answer=None, no_rule=False, off_fails=(), chosen=None, unread=0, blind=0, **k):
        super().__init__(orders, rules=k.pop("rules", rules()), **k)
        self.no_answer, self.no_rule, self.off_fails, self.chosen, self.unread = no_answer, no_rule, list(off_fails), chosen, unread
        self.late, self.tried, self.blind = None, [], blind        # ``blind``: this many looks at the header fail

    def write(self, name, body):
        self.tried.append(copy.deepcopy(body))
        o = self.orders[name]
        on = body.get("shipping_rule", o.get("shipping_rule"))
        if body.get("modified") != o["modified"] or self.edit_before_write or self.refuse_write:
            return super().write(name, body)
        if set(body) == {"shipping_rule", "modified"} and not body["shipping_rule"] and self.off_fails:
            how = self.off_fails.pop(0)
            if how == "gone":                       # another copy of the service took the rule off first
                o["shipping_rule"] = ""
                self._touch(name)
                raise app.TenantError("save", 417, "TimestampMismatchError")
            if how == "edited":                     # a person saved the order between the two saves
                o["po_no"] = "typed"
                self._touch(name)
                raise app.TenantError("save", 417, "TimestampMismatchError")
            raise app.TenantError("save", how)
        if on and self.no_rule:
            raise app.TenantError("save", 417, "ValidationError")
        if self.no_answer is not None:
            self.late, self.no_answer = (self.no_answer, name, body), None
            raise app.TenantError("save -> TimeoutError")
        self.land(name, body)

    def land(self, name, body):
        refusal, self.refuse_after = self.refuse_after, None        # a step after the first write refuses it, and the write stands
        super().write(name, body)
        o = self.orders[name]
        r = (self.rules_on or {}).get(o.get("shipping_rule"))       # a site not updated has rules too: this stand-in only does not know their amounts
        if r:
            net = sum(ln["amount"] for ln in o["items"])
            amount = r["shipping_amount"] if r["calculate_based_on"] == "Fixed" else next(a for top, a in r["bands"] if top is None or net <= top)
            mine = [t for t in o["taxes"] if (t["charge_type"], t["account_head"], t.get("cost_center")) == ("Actual", r["account"], r["cost_center"])]
            if mine:
                mine[-1]["tax_amount"] = amount
            else:
                o["taxes"].append({"name": f"new{len(o['taxes'])}", "charge_type": "Actual", "account_head": r["account"], "cost_center": r["cost_center"], "description": r["label"], "tax_amount": amount})
        ts.charge(o)
        if self.chosen and r:                       # someone chose another rule right after this save
            o["shipping_rule"], self.chosen = self.chosen, None
            self._touch(name)
        if refusal:
            raise app.TenantError("save", *refusal)

    def header(self, name):
        if self.blind:
            self.blind -= 1
            raise app.TenantError("GET -> HTTP 500", 500)
        if self.late and self.late[0] >= 0:
            left, who, body = self.late
            self.late = (left - 1, who, body) if left else None
            if not left:
                self.land(who, body)
        return {k: v for k, v in ts.FakeTenant.order(self, name, saved=True).items() if k in app.HEADER}

    def order(self, name, saved=False):
        if saved and self.unread:
            self.unread -= 1
            raise app.TenantError("GET -> HTTP 500", 500)
        return super().order(name, saved)


HOME = "Maadi Store - S"


class Fee(unittest.TestCase):
    def setUp(self):
        slept = mock.patch.object(app.time, "sleep")
        slept.start()
        self.addCleanup(slept.stop)

    def press(self, o=None, t=None, again=False, **k):
        if not again:
            self.site = Site([o or order()], tree=t or tree(Cairo=A), **k)
        out = app.Service({"PP_POINT_SECRET": "x"}, self.site).route_order(self.site, "SO-0001")
        self.o, self.said, self.out = self.site.orders["SO-0001"], out["message"], out
        self.assertLessEqual(len(self.said["body"]), 280)
        return self.o

    def charged(self, *want, total, rule=None):
        """The fee's rows and what the customer pays, by hand; and the rule left on the order: none, unless the case says so."""
        self.assertEqual([(t["description"], t["tax_amount"]) for t in self.o["taxes"] if t["charge_type"] == "Actual"], list(want))
        self.assertEqual((self.o["grand_total"], self.o.get("shipping_rule") or None), (total, rule))

    def says(self, *words, title=None, level=None):
        for w in words:
            self.assertIn(w, self.said["body"])
        if title:
            self.assertEqual(self.said["title"], title)
        if level:
            self.assertEqual(self.said["level"], level)

    def test_f1_a_press_sends_the_order_and_puts_its_districts_fee_on_once(self):
        self.press()
        self.charged((A, 25.0), total=255.46)                       # 230.46 + 25.00
        self.assertEqual(self.o["set_warehouse"], HOME)
        first, second = self.site.tried
        self.assertEqual(first["shipping_rule"], A)
        self.assertEqual(second, {"shipping_rule": "", "modified": "2026-10-21 10:00:01.000001"})    # the header alone: no table is sent with named fields
        self.says("Delivery fee 25.00 (Zone A). Its total is now 255.46 (was 230.46). This order and its 3 lines now ship from Maadi Store - S",
                  title="Sent to store", level="success")
        self.assertNotIn("tax or prices", self.said["body"])

    def test_f2_pressed_again_the_fee_is_worked_out_again_and_never_added_twice(self):
        self.press(t=tree(Cairo=BANDS))
        self.charged((BANDS, 0.0), total=230.46)                    # over 200.00: free
        self.o["items"][0].update(qty=1.0, amount=100.0)            # the agent takes one off: 130.46
        ts.charge(self.o)
        self.press(again=True)
        self.charged((BANDS, 25.0), total=155.46)
        self.says("Delivery fee 25.00 (Free over 200). Its total is now 155.46 (was 130.46). This order already ships from Maadi Store - S", title="Already with its store")
        self.assertNotIn("Nothing changed", self.said["body"])
        self.assertIs(self.out["refresh"], True)
        self.press(again=True)
        self.charged((BANDS, 25.0), total=155.46)
        self.says("Delivery fee 25.00 (Free over 200). This order")
        self.o["items"][0].update(qty=3.0, amount=300.0)
        ts.charge(self.o)
        self.press(again=True)
        self.says("Delivery fee is now 0.00 (was 25.00). Its total is now 330.46")

    def test_f3_the_nearest_rule_up_the_tree_is_taken_above_the_store_too(self):
        self.press(t=tree(Egypt=B, Maadi=A))
        self.charged((A, 25.0), total=255.46)
        t = tree(Egypt=B)
        t["Maadi"][route.FROM] = route.OWN
        self.press(t=t)                                             # Maadi has a store of its own, and Cairo no rule: Egypt's
        self.charged((B, 40.0), total=270.46)

    def test_f4_the_district_changed_the_same_row_takes_the_other_rules_amount_and_name(self):
        self.press(order(taxes=[fee(40.0, B)]))
        self.charged((A, 25.0), total=255.46)
        self.says("Delivery fee is now 25.00 (was 40.00).")
        blank = rules(**{A: rule(25.0, cost_center=None)})          # a rule with no cost center fills the row on the company's own
        self.press(order(taxes=[fee(40.0, B)]), rules=blank)
        self.assertEqual(self.site.tried[0]["taxes"][0]["description"], A)

    def test_f5_a_fee_typed_by_hand_on_the_fees_account_is_taken_over_not_added_to(self):
        self.press(order(taxes=[fee(12.5, "Typed")]))
        self.charged((A, 25.0), total=255.46)
        self.says("Delivery fee is now 25.00 (was 12.50).")

    def test_f5b_a_fee_typed_on_another_account_is_named(self):
        self.press(order(taxes=[fee(12.5, "Delivery", account_head=OTHER)]))
        self.charged(("Delivery", 12.5), (A, 25.0), total=267.96)
        self.says("It also carries Delivery 12.50: delete it if it is a delivery fee too.", title="Check the delivery fee", level="warning")
        self.press(again=True)                                      # said again, and no longer a warning: the agent has read it
        self.says("It also carries Delivery 12.50", title="Already with its store", level="info")

    def test_f6_two_rows_on_the_fees_account_are_named_and_none_renamed(self):
        self.press(order(taxes=[fee(10.0, "Island"), fee(5.0, B)]))
        self.charged(("Island", 10.0), (B, 25.0), total=265.46)
        self.says("two charges on the delivery fee's account: Island 10.00 and Zone B 25.00. Delete the one that is not the delivery fee.",
                  title="Check the delivery fee", level="warning")
        self.press(order(taxes=[fee(12.5, "Typed", cost_center="Branch - S")]))      # the rule fills no row of another cost center: it adds one
        self.charged(("Typed", 12.5), (A, 25.0), total=267.96)
        self.says("Typed 12.50 and Zone A 25.00")
        self.assertNotIn("Delivery fee", self.said["body"])         # 37.50 is nobody's fee

    def test_f7_the_no_fee_rule_an_agent_chose_stays_and_no_press_adds_a_fee(self):
        self.press(order(rule=NONE, taxes=[fee(0.0, NONE)]))
        self.charged((NONE, 0.0), total=230.46, rule=NONE)
        self.says("This order has your rule No fee: no delivery fee.", title="Sent to store")
        self.press(again=True)
        self.charged((NONE, 0.0), total=230.46, rule=NONE)
        self.says("no delivery fee", "Nothing changed.")
        self.press(order(rule=NONE, taxes=[fee(0.0, NONE), fee(25.0, "Old", account_head=OTHER)]))
        self.says("no delivery fee. It carries Old 25.00: delete it if it is an old delivery fee.", title="Sent to store")

    def test_f7b_a_no_fee_rule_the_app_put_on_never_stays(self):
        self.press(t=tree(Cairo=NONE))                              # a district delivered free: were it left on, the next district's fee would never come
        self.charged((NONE, 0.0), total=230.46)
        self.site.terr = tree(Cairo=A)
        self.press(again=True)
        self.charged((A, 25.0), total=255.46)

    def test_f8_another_rule_an_agent_chose_keeps_its_fee_once_and_comes_off(self):
        self.press(order(rule=B, taxes=[fee(40.0, B)]))
        self.charged((B, 40.0), total=270.46)
        self.says("The fee of Zone B, which you chose, was kept: 40.00. The next press sets the district's fee.")
        self.press(again=True)
        self.charged((A, 25.0), total=255.46)
        self.press(order(rule=B, taxes=[fee(40.0, B)]), t=tree(Cairo="Off"))
        self.assertNotIn("next press", self.said["body"])           # it would set none: the district's rule is disabled
        self.press(order(rule=B, taxes=[fee(40.0, B)]), off_fails=[500, 500])
        self.assertNotIn("The next press", self.said["body"])
        self.press(order(rule=B, taxes=[fee(40.0, B)], territory="Giza", at=HOME), t=dict(tree(Maadi=A), Giza={"parent_territory": "Egypt", ts.F: HOME}))
        self.says("was kept: 40.00. This order")                    # this district has no rule: no next press will set one

    def test_f9_a_rule_the_site_would_charge_wrongly_is_never_put_on(self):
        for name, why in (("Off", "disabled"), ("Buy", "not a Selling rule"), ("Theirs", "another company's"), ("Gone", "no longer there")):
            self.press(t=tree(Cairo=name))
            self.charged(total=230.46)
            self.assertEqual(self.o["set_warehouse"], HOME)
            self.assertEqual(len(self.site.tried), 1)
            self.assertNotIn("shipping_rule", self.site.tried[0])
            self.says(f"The delivery fee was not added: the rule {name} is {why}. Add the fee yourself, and tell your manager.", title="Check the delivery fee", level="warning")
            self.press(order(rule=name, taxes=[fee(25.0, name)]), t=tree(Cairo=name))      # already on the order: it comes off, and its row is named
            self.charged((name, 25.0), total=255.46)
            self.says(f"It carries {name} 25.00: check that it is the right delivery fee, and tell your manager.")
            self.assertNotIn("Add the fee", self.said["body"])      # an agent who added it, and pressed again, is not told to add another

    def test_f9a_an_agents_rule_that_may_not_be_used_gives_way_to_the_districts(self):
        self.press(order(rule="Off", taxes=[fee(25.0, "Off")]), t=tree(Cairo=B))
        self.charged((B, 40.0), total=270.46)

    def test_f9b_a_rule_the_app_may_not_read_is_never_put_on(self):
        self.press(rules=None)                                      # the field is there and the right is not
        self.charged(total=230.46)
        self.says("Zone A is not readable by the app")

    def test_f10_a_district_with_no_rule_is_said_when_others_have_one(self):
        self.press(order(territory="Giza", taxes=[fee(25.0)]), t=dict(tree(Maadi=A), Giza={"parent_territory": "Egypt", ts.F: HOME}))
        self.charged((A, 25.0), total=255.46)
        self.says("No delivery fee rule covers Giza. It carries Zone A 25.00: check that it is the right delivery fee, and ask your manager to set Delivery fee rule on the district.",
                  title="Check the delivery fee")
        self.press(again=True)
        self.says("No delivery fee rule covers Giza.", "Nothing changed.")

    def test_f11_a_retailer_with_no_rule_and_a_site_not_updated_come_out_as_before(self):
        for on in (rules(), None):
            for r in (None, B):                                     # a rule the agent chose stays where they put it
                self.press(order(rule=r), t=tree(), rules=on)
                (body,) = self.site.tried
                self.assertEqual(set(body), {"set_warehouse", "items", "modified"})
                self.assertEqual(self.o.get("shipping_rule"), r)
                if on is None and r is None:
                    self.assertEqual(self.said["body"], "This order and its 3 lines now ship from Maadi Store - S, the store for Maadi.")
                    self.press(again=True)
                    self.assertEqual(self.said["body"], "This order already ships from Maadi Store - S, the store for Maadi. Nothing changed.")
                    self.assertNotIn("refresh", self.out)

    def test_f12_a_save_the_site_refuses_with_the_rule_is_made_without_it(self):
        self.press(order(taxes=[fee(40.0, B)]), no_rule=True)
        self.charged((B, 40.0), total=270.46)                       # not renamed either
        self.assertEqual(self.o["set_warehouse"], HOME)
        self.says("The delivery fee was not added: iVendNext would not take the rule Zone A on this order.", "It carries Zone B 40.00: check that it is the right delivery fee, and tell your manager.", level="warning")
        self.press(again=True)                                      # already there: nothing is left to save
        self.says("iVendNext would not take the rule Zone A", "Nothing changed.")
        self.press(order(rule=A, at=HOME), no_rule=True)            # the rule was on it: it comes off
        self.charged(total=230.46)

    def test_f13_a_busy_site_is_never_taken_for_a_refusal(self):
        with self.assertRaises(app.TenantError):
            self.press(refuse_write=(500, "QueryDeadlockError"))
        self.assertEqual(len(self.site.tried), 1)

    def test_f14_a_first_save_with_no_answer_still_ends_with_the_rule_off(self):
        for looks in (0, 1, 3, 5):
            self.press(no_answer=looks)
            self.charged((A, 25.0), total=255.46)
            self.says("Delivery fee 25.00 (Zone A).", title="Sent to store")
        self.press(no_answer=1, blind=1)                            # one look fails: the next one is made
        self.charged((A, 25.0), total=255.46)
        with self.assertRaises(app.TenantError):                    # it never landed: the site says *did not answer*, as before
            self.press(no_answer=-1)
        self.assertEqual(self.site.orders["SO-0001"]["set_warehouse"], "Call Centre - S")

    def test_f15_the_second_save_is_tried_again_and_a_rule_left_on_is_said(self):
        self.press(off_fails=["edited"])
        self.charged((A, 25.0), total=255.46)
        self.assertEqual(self.o["po_no"], "typed")
        self.press(off_fails=["gone"])
        self.charged((A, 25.0), total=255.46)
        self.says("Delivery fee 25.00", title="Sent to store")
        self.press(off_fails=[500], blind=1)                        # it failed, and the order cannot be looked at: never said as off
        self.says("Press Send to store once more before you submit it.")
        self.press(off_fails=[500, 500])
        self.charged((A, 25.0), total=255.46, rule=A)
        self.says("The delivery fee is on the order. Press Send to store once more before you submit it.", title="Check the delivery fee", level="warning")
        self.press(again=True)
        self.charged((A, 25.0), total=255.46)

    def test_f16_a_save_that_cannot_be_read_again_still_ends_with_the_rule_off(self):
        for k in ({}, {"no_answer": 1}):
            self.press(unread=1, **k)
            self.charged((A, 25.0), total=255.46)
            self.assertEqual(self.said["body"], app.unread_fee(HOME))

    def test_f17_an_edit_before_the_first_save_is_never_written_over_and_never_called_unchanged(self):
        for at in ("Call Centre - S", HOME):
            self.press(order(at=at), edit_before_write=1)
            self.assertEqual(self.said["body"], app.CHANGED)
            self.charged(total=230.46)
        self.press(order(rule=A, taxes=[fee(25.0)]), edit_before_write=1)         # the district's rule, left there by another press: it comes off
        self.charged((A, 25.0), total=255.46)
        self.press(order(rule=B, taxes=[fee(40.0, B)]), edit_before_write=1)      # the rule the agent chose is still theirs at the next press
        self.charged((B, 40.0), total=270.46, rule=B)

    def test_f18_a_rule_someone_chose_meanwhile_is_theirs(self):
        self.press(chosen=B)
        self.assertEqual((self.said["body"], self.o["shipping_rule"]), (app.CHANGED, B))
        self.assertIs(self.out["refresh"], True)

    def test_f19_a_refusal_after_the_write_leaves_no_rule_behind(self):
        self.press(refuse_after=(417, "ValidationError"))
        self.charged((A, 25.0), total=255.46)

    def test_f20_the_store_for_its_stock_carries_the_districts_fee(self):
        t = tree(Cairo=A)
        t["Cairo"][route.FROM] = route.NEAREST
        o = order()
        for ln in o["items"]:
            ln.update(stock_qty=ln["qty"], is_stock_item=1)
        bins = {(i, "Cairo Store - S"): (9.0, 0.0) for i in "AB"}
        self.press(o, t=t, bins=bins)
        self.assertEqual(self.o["set_warehouse"], "Cairo Store - S")
        self.charged((A, 25.0), total=255.46)

    def test_f20a_a_lost_tax_and_the_fee_come_back_in_one_press(self):
        o = order(at=HOME)
        for ln in o["items"]:
            ln["item_tax_rate"] = json.dumps({"City tax - S": 5.0})
        o["taxes"] = [{"name": "t1", "idx": 1, "charge_type": "On Net Total", "account_head": "Old tax - S", "rate": 0.0}]
        ts.charge(o)
        self.press(o)
        self.charged((A, 25.0), total=266.98)                       # 230.46 + 5% 11.52 + 25.00
        self.says("sales tax was missing from the order, and it is on it now. Delivery fee 25.00 (Zone A). Its total is now 266.98", title="Sales tax added")
        self.press(o, t=tree(Cairo="Off"))
        self.says("The delivery fee was not added", title="Check the delivery fee")

    def test_f20b_a_tax_on_the_fee_hides_no_warning_about_the_goods(self):
        on_fee = [{"charge_type": "Actual", "account_head": FEES, "tax_amount": 25.0}, {"charge_type": "On Previous Row Amount", "account_head": "Delivery tax - S", "row_id": "1", "rate": 8.0}]
        bare = {"items": [{"item_code": "A", "amount": 100.0}], "taxes": on_fee}
        self.assertEqual(route.untaxed(bare), bare["items"][:1])     # the till may charge tax on it: the agent is told
        self.assertEqual(route._tax_note(bare), "")                 # and the fee's own tax is never read as another store's
        goods = {"charge_type": "On Net Total", "account_head": "City tax - S", "rate": 5.0}
        self.assertEqual([], route.untaxed(dict(bare, taxes=[goods])))
        self.assertIn("City tax - S at 5%", route._tax_note(dict(bare, taxes=[goods, *on_fee])))

    def test_f21_every_answer_fits_and_the_agents_next_step_comes_first(self):
        long = "R" * 100
        self.press(t=tree(Cairo=long), rules=rules(**{long: rule(25.0)}), off_fails=[500, 500])
        self.assertTrue(self.said["body"].startswith("The delivery fee is on the order. Press Send to store once more"))

    def test_f22_an_amount_reads_as_a_person_writes_it(self):
        self.assertEqual([route.money(v) for v in (25, 25.5, 1.125, None)], ["25.00", "25.50", "1.125", "0.00"])


class TheReads(unittest.TestCase):
    """The two reads as the site gets them, on the wire."""

    def setUp(self):
        self.asked, self.code = [], 200
        self.door = app.Tenant("http://site.invalid", "k", "s")
        self.door._send = self.send

    def send(self, method, url, body, what):
        self.asked.append({k: v[0] for k, v in urllib.parse.parse_qs(url.partition("?")[2]).items()})
        if self.code != 200:
            raise app.TenantError(f"GET {what} -> HTTP {self.code}", self.code)
        return {"data": [{"name": A, "disabled": 0, "company": None}]}

    def test_a_rule_is_read_by_its_named_fields(self):
        self.assertEqual(self.door.rules([A, B]), {A: {"name": A, "disabled": 0}})
        self.assertEqual((json.loads(self.asked[0]["fields"]), json.loads(self.asked[0]["filters"])), (route.RULE, [["name", "in", [A, B]]]))

    def test_a_right_the_role_lacks_makes_a_rule_unreadable_and_a_dead_site_does_not(self):
        self.code = 403
        self.assertEqual(self.door.rules([A]), {A: {}})
        self.code = 500
        with self.assertRaises(app.TenantError):
            self.door.rules([A])

    def test_a_site_not_yet_updated_has_no_fee_whatever_it_answers(self):
        for self.code in (403, 417, 500, None):
            self.assertIs(self.door.any_fee(), False)
        self.code = 200
        self.assertIs(self.door.any_fee(), True)
        self.assertEqual((self.asked[-1]["limit_page_length"], json.loads(self.asked[-1]["filters"])), ("1", [["pp_cco_fee", "is", "set"]]))


if __name__ == "__main__":
    unittest.main()
