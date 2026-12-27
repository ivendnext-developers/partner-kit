"""Open to buy end to end against the stand-in retailer: budgets typed, pasted and imported; what arrived, what is still to come and what is late; a first order from its draft to its
order; what a change says of the budget; and what the pass keeps in step. The day is 12 February 2027, and every figure is worked out by hand."""

import time
import types
import unittest

from standin import NOW
from test_page import PageCase
from test_orders import Firsts
from test_service import SEASON

import app  # noqa: E402, I001
import budgets  # noqa: E402
import rng  # noqa: E402
from retailer import TenantError  # noqa: E402

FEB, MAR, JAN = "2027-02", "2027-03", "2027-01"
SPAN = {"company": "Ace", "from": JAN, "months": 3}


class Money(PageCase):
    """Shoes and Boots stand under All Item Groups."""

    def setUp(self):
        super().setUp()
        self.d.item("SHOE")
        self.d.item("BOOT", group="Boots")
        self.open(page="otb")

    def otb(self, verb="read", page="otb", **body):
        a = self.ask(f"otb_{verb}", page, **SPAN, **body)
        self.assertEqual(a["state"], "ok", a)
        return a

    def put(self, *cells):
        return self.otb("set", cells=[[*c, ""] if len(c) == 3 else list(c) for c in cells])

    def cell(self, a, category, month=FEB):
        return next(r for r in a["rows"] if r[0] == category)[2][[m[0] for m in a["months"]].index(month)]

    def has(self, category, month=FEB, **more):
        """[budget, arrived, still to come, late, open, planned]"""
        c = self.cell(self.otb(**more), category, month)
        return c and c[:6]

    def budget(self, category, month=FEB):
        return next((b for b in self.d.all(rng.BUDGET, item_group=category) if b["month"][:7] == month), None)


class ReadTest(Money):
    def test_two_retailers_whose_companies_have_one_name_never_share_a_reading(self):
        # one copy of the function serves many sites, and keeps a reading for ten minutes
        read = []
        self.svc.otb_basis = lambda door, site, company, since: read.append(door.base) or types.SimpleNamespace(since=since, of=door.base)
        one, two = types.SimpleNamespace(base="https://ace.example"), types.SimpleNamespace(base="https://other.example")
        self.assertEqual([self.svc.otb_kept(d, None, "Ace", "2027-02").of for d in (one, two, one, two)], [one.base, two.base] * 2)
        self.assertEqual(read, [one.base, two.base])

    def test_what_arrived_what_is_coming_and_what_is_late(self):
        self.put(("Shoes", JAN, "900"), ("Shoes", FEB, "1000"))
        self.d.came("SHOE", 200, "2027-02-03")
        self.d.came("SHOE", -30, "2027-02-05")             # sent back
        self.d.came("SHOE", -50, "2027-02-05", rejected=1)      # rejected goods sent back: they never counted as arrived
        self.d.came("SHOE", 40, "2027-02-06", kind="Purchase Invoice")      # booked in by the supplier's invoice
        self.d.buy("SHOE", 30, 300, "2027-02-20", got=10)      # 200 to come
        self.d.buy("SHOE", 10, 70, "2027-01-20")           # late
        self.d.buy("SHOE", 10, 50, "2027-03-09")           # March's
        self.d.buy("SHOE", 5, 25, "2027-02-25", status="On Hold")      # still counts
        self.d.buy("SHOE", 9, 90, "2027-02-25", status="Closed", got=3)
        self.d.buy("SHOE", 9, 90, "2027-02-25", docstatus=0, status="Draft")
        self.assertEqual(self.has("Shoes"), [1000, 210, 225, 70, 495, 0])      # 200 - 30 + 40; 200 + 25
        self.assertEqual((self.has("Shoes", MAR), self.has("Shoes", JAN)), ([None, 0, 50, 0, None, 0], [900, 0, 0, 0, 900, 0]))
        a = self.otb()
        self.assertEqual([self.cell(a, "Shoes", m)[8] for m in (JAN, FEB)], ["900 left over", "495 open"])
        self.assertEqual(self.cell(a, "All Item Groups")[:2], [None, 210])
        self.assertEqual((a["totals"][1][:5], a["totals"][2], a["read_at"]), ([1000, 210, 225, 70, 495], 0, "2027-02-12 06:00"))

    def test_an_invoice_that_books_no_goods_in_changes_nothing(self):
        n = self.d.came("SHOE", 40, "2027-02-06", kind="Purchase Invoice")
        self.d.t["Purchase Invoice"][n]["update_stock"] = 0
        self.assertFalse(self.has("Shoes"))

    def test_a_service_on_an_order_never_comes_in_and_is_not_waited_for(self):
        self.d.item("DELIVERY", is_stock_item=0)
        self.d.buy("DELIVERY", 1, 500, "2027-02-20")
        self.assertFalse(self.has("Shoes"))
        n = self.d.came("SHOE", 200, "2027-02-03")           # the receipt made from the order has a line for the goods and one for their delivery
        self.d.t["Purchase Receipt"][n]["items"].append({"name": f"{n}/1", "item_code": "DELIVERY", "item_group": "Shoes", "base_net_amount": 35, "return_qty_from_rejected_warehouse": 0})
        self.assertEqual(self.has("Shoes")[1], 200)
        got = self.otb("lines", what="arrived", category="Shoes", month=FEB)
        self.assertEqual((got["lines"], got["all"]), ([[n, "2027-02-03", 200]], 200))
        self.assertEqual(self.has("Boots"), 0)

    def test_a_move_between_the_companys_own_warehouses_is_no_purchase(self):
        self.d.came("SHOE", 200, "2027-02-03")
        self.d.came("SHOE", 200, "2027-02-04", represents_company="Ace")      # the same goods, received by a store from the company itself
        n = self.d.buy("SHOE", 1, 90, "2027-02-20")
        self.d.t["Purchase Order"][n]["represents_company"] = "Ace"
        self.assertEqual(self.has("Shoes")[1:3], [200, 0])
        self.d.came("SHOE", 50, "2027-02-04", represents_company="Bay")      # bought from a sister company: a purchase
        self.assertEqual(self.has("Shoes")[1], 250)

    def test_a_hundred_old_orders_are_counted_apart(self):
        for i in range(100):
            self.d.buy("SHOE", 1, 10, f"2025-{i % 12 + 1:02}-05")
        self.d.buy("SHOE", 1, 7, "2027-02-01")             # due this month, days ago: this month's, and late
        self.assertEqual(self.otb()["older"], [100, 1000])
        a = self.put(("Shoes", FEB, "50"))
        self.assertEqual((self.cell(a, "Shoes")[:5], a["older"]), ([50, 0, 0, 7, 43], [100, 1000]))
        self.assertEqual((len((got := self.otb("lines", what="older", category=""))["lines"]), got["all"]), (100, 1000))

    def test_an_order_is_late_the_day_after_it_was_due(self):
        """The walk of 26 December 2026: an order due on the 15th stood under *Still to come*, with *Late* 0 beside it, and she would have told her head that nothing was late. Read on 12 February."""
        for day, price in (("2027-02-11", 7), ("2027-02-12", 11), ("2027-02-20", 13)):      # yesterday, today, next week
            self.d.buy("SHOE", 1, price, day)
        a = self.put(("Shoes", FEB, "50"))
        self.assertEqual(self.cell(a, "Shoes")[:5], [50, 0, 24, 7, 19])
        late, comes = (self.otb("lines", what=w, category="Shoes", month=FEB) for w in ("late", "to_come"))
        self.assertEqual(([(x[2], x[4], x[5]) for x in late["lines"]], [(x[2], x[4], x[5]) for x in comes["lines"]]), ([("2027-02-11", 1, 7)], [("2027-02-12", 0, 11), ("2027-02-20", 0, 13)]))      # each list adds up to its figure

    def test_what_is_late_is_listed_where_the_first_budget_is_a_later_month(self):
        self.d.buy("SHOE", 1, 70, "2027-02-05")
        a = self.put(("Shoes", "2027-03", "500"))
        self.assertEqual((self.cell(a, "Shoes")[3], self.otb("lines", what="late", category="Shoes", month=FEB)["all"]), (70, 70))

    def test_more_lines_than_one_read_holds(self):
        was, budgets.PAGE = budgets.PAGE, 4
        self.addCleanup(setattr, budgets, "PAGE", was)
        for _ in range(11):
            self.d.buy("SHOE", 1, 10, "2027-02-20")
        self.assertEqual(self.has("Shoes")[2], 110)

    def test_two_companies_are_never_added(self):
        self.d.put("Company", "Bay", default_currency="EUR", lft=3, rgt=4)
        self.d.store("Quay", company="Bay")
        self.d.buy("SHOE", 1, 10, "2027-02-20")
        self.d.buy("SHOE", 1, 500, "2027-02-20", company="Bay")
        self.d.came("SHOE", 70, "2027-02-02", company="Bay")
        a = self.open(page="otb")
        self.assertEqual(a["companies"], [["Ace", "USD"], ["Bay", "EUR"]])
        self.assertEqual(self.has("Shoes")[1:3], [0, 10])
        self.assertEqual(self.cell(self.ask("otb_read", "otb", **{**SPAN, "company": "Bay"}), "Shoes")[1:3], [70, 500])
        self.assertEqual(self.ask("otb_read", "otb", **{**SPAN, "company": "Cove"})["why"], "Pick a company.")

    def test_who_may_read_and_who_may_type(self):
        self.put(("Shoes", FEB, "50"))
        self.open("leo@ace.example", "otb_look")
        self.assertEqual(self.has("Shoes", page="otb_look")[0], 50)
        a = self.ask("otb_set", "otb_look", **SPAN, cells=[["Shoes", FEB, "9", 50]])
        self.assertEqual((a["state"], a["why"], self.budget("Shoes")["budget"]), ("refused", "Budgets are typed by a range planner or an approver. You can read them.", 50))
        self.open()                                          # the page of the range plan has none of these calls, nor this one of those
        self.assertEqual((self.ask("otb_read", "plan", **SPAN)["state"], self.ask("grid", "otb", **self.about())["state"]), ("unknown", "unknown"))

    def test_a_person_kept_to_some_stores_is_told_it_is_for_the_chain(self):
        self.d.put("User Permission", "UP1", user="sam@ace.example", allow="Warehouse", for_value="Oak Street")
        a = self.open("sam@ace.example", "otb")
        self.assertIn("This page is for the whole chain", a["elsewhere"])
        self.assertIn("for the whole chain", self.ask("otb_read", "otb", **SPAN)["why"])
        self.d.put("Company", "Bay", default_currency="EUR", lft=3, rgt=4)      # one kept to a whole company sees that company
        self.d.store("Quay", company="Bay")
        self.d.put("User Permission", "UP2", user="bo@ace.example", allow="Company", for_value="Bay")
        self.assertEqual(self.open("bo@ace.example", "otb")["companies"], [["Bay", "EUR"]])
        self.assertEqual(self.ask("otb_read", "otb", **SPAN)["state"], "refused")

    def test_what_is_behind_a_figure(self):
        self.put(("Shoes", JAN, "900"), ("Shoes", FEB, "1000"))
        late, hold, soon = self.d.buy("SHOE", 10, 70, "2027-01-20"), self.d.buy("SHOE", 5, 25, "2027-02-25", status="On Hold", supplier="Boot Co"), self.d.buy("SHOE", 1, 5, "2027-02-14")
        self.d.buy("BOOT", 1, 9, "2027-02-25")
        a = self.otb("lines", what="to_come", category="Shoes", month=FEB)
        self.assertEqual((a["lines"], a["all"], a["more"]), ([[soon, "Shoes Co", "2027-02-14", 0, 0, 5], [hold, "Boot Co", "2027-02-25", 1, 0, 25]], 30, 0))      # what is late has its own figure
        b = self.otb("lines", what="late", category="All Item Groups", month=FEB)
        self.assertEqual((b["lines"], b["all"]), ([[late, "Shoes Co", "2027-01-20", 0, 1, 70]], 70))
        c = self.cell(self.otb(), "Shoes")
        self.assertEqual((c[2], c[3]), (a["all"], b["all"]))      # each list adds up to the figure that was pressed
        n = self.d.came("SHOE", 200, "2027-02-03")
        self.assertEqual(self.otb("lines", what="arrived", category="Shoes", month=FEB)["lines"], [[n, "2027-02-03", 200]])
        self.assertEqual(self.ask("otb_lines", "otb", **SPAN, what="cost", category="Shoes")["state"], "refused")


class TypedTest(Money):
    def test_typed_pasted_and_imported_give_the_same_rows(self):
        a = self.put(("Shoes", FEB, "120,000"), ("Boots", FEB, "$ 5 000.50"))
        typed = {k: {x: b[x] for x in ("item_group", "month", "company", "budget", "stands")} for k in ("Shoes", "Boots") for b in [self.budget(k)]}
        self.assertEqual((typed["Shoes"], a["set"], a["said"]), ({"item_group": "Shoes", "month": "2027-02-01", "company": "Ace", "budget": 120000, "stands": "120,000 open"}, 2, []))
        self.put(("Shoes", FEB, "", 120000), ("Boots", FEB, "", 5000.5))      # emptied: the budget goes
        self.assertEqual(self.d.all(rng.BUDGET), [])
        a = self.otb("set", paste={"rows": [["", "Feb 2027"], ["Shoes", "120000.00"], ["boots", "5,000.50"]], "categories": ["Boots"], "months": [MAR]})
        self.assertEqual({k: {x: self.budget(k)[x] for x in v} for k, v in typed.items()}, typed)
        for b in self.d.all(rng.BUDGET):
            self.d.delete(rng.BUDGET, b["name"])
        for k, v in (("Shoes", 120000), ("Boots", 5000.5)):      # as an import makes them, on any day of the month
            self.d.insert(rng.BUDGET, {"item_group": k, "month": "2027-02-17", "company": "Ace", "budget": v})
        self.run_pass()
        self.assertEqual({k: {x: self.budget(k)[x] for x in v} for k, v in typed.items()}, typed)

    def test_what_cannot_be_read_is_left_as_it_was_and_named(self):
        self.put(("Shoes", FEB, "100"))
        a = self.put(("Shoes", FEB, "tbc", 100), ("Boots", FEB, "7"))
        self.assertEqual((self.budget("Shoes")["budget"], self.budget("Boots")["budget"], a["set"]), (100, 7, 1))
        self.assertIn("1 figure could not be read and was left as it was: Shoes, February 2027 (tbc)", a["said"][0])

    def test_two_people_never_write_over_each_other(self):
        self.put(("Shoes", FEB, "100"))
        for was in ("", 90):                                 # the page showed none, or another
            a = self.put(("Shoes", FEB, "300", was))
            self.assertEqual((self.budget("Shoes")["budget"], a["set"]), (100, 0))
            self.assertIn("Somebody else changed 1 budget since this page was read: Shoes, February 2027", a["said"][0])
        self.put(("Shoes", FEB, "300", 100))
        self.assertEqual(self.budget("Shoes")["budget"], 300)

    def test_a_typed_budget_reads_no_order_again(self):
        self.d.buy("SHOE", 1, 10, "2027-02-20")
        self.otb()
        self.d.calls.clear()
        a = self.put(("Shoes", FEB, "100"))
        self.assertEqual((self.cell(a, "Shoes")[4], [c for c in self.d.calls if c[1] in ("Purchase Order", "Purchase Receipt")]), (90, []))
        self.d.buy("SHOE", 1, 15, "2027-02-20")            # and when the page is opened again, everything is
        self.assertEqual(self.has("Shoes")[4], 75)

    def test_a_file_imported_again_takes_the_place_of_the_first(self):
        """Exported, corrected and imported again, each month on its first day; or from a sheet that names it by its last."""
        load = lambda v, d="2027-02-01": self.d.insert(rng.BUDGET, {"item_group": "Shoes", "month": d, "company": "Ace", "budget": v})      # noqa: E731
        load(100)
        self.run_pass()
        load(130)
        self.assertEqual(self.has("Shoes")[0], 130)
        self.run_pass()
        self.assertEqual([(b["month"], b["budget"], b["stands"]) for b in self.d.all(rng.BUDGET)], [("2027-02-01", 130, "130 open")])
        load(140, "2027-02-28")
        self.put(("Shoes", FEB, "150", 140))                 # typed over before the pass came by
        self.assertEqual([(b["month"], b["budget"]) for b in self.d.all(rng.BUDGET)], [("2027-02-01", 150)])


class ChangeTest(Money, Firsts):
    """A first order of TR2 in Slate: 6 for each of three stores, 18 pairs, needed on 14 March; they cost 50 a pair."""

    def setUp(self):
        super().setUp()
        self.price(50)

    def price(self, rate, *items, **more):
        for z in items or self.new.values():
            self.d.put("Item Price", f"IP-{self.d.count}", **{"item_code": z, "price_list": "Buying", "currency": "USD", "price_list_rate": rate, "uom": "Nos", **more})

    def said(self, c):
        return (self.c(c).get("against_budget") or "").split("\n")

    def test_a_change_says_what_it_buys_before_it_is_approved_and_is_never_refused(self):
        self.put(("Shoes", MAR, "1000"))
        self.d.buy("SHOE", 1, 300, "2027-03-20")
        c = self.launch()
        self.send(c)
        self.assertEqual((self.c(c)["workflow_state"], self.said(c)), (rng.WAITING, ["Shoes, March 2027: this change buys 900 USD. 700 is open. It passes the budget by 200.", "Orders and receipts as of 12 Feb 2027, 06:00."]))
        self.assertEqual(self.has("Shoes", MAR), [1000, 0, 300, 0, 700, 900])
        # a budget typed while it waits: the page and the change agree at once
        a = self.put(("Shoes", MAR, "1500", 1000))
        self.assertEqual((self.cell(a, "Shoes", MAR)[4:7], self.said(c)[0]), ([1200, 900, 300], "Shoes, March 2027: this change buys 900 USD. 1,200 is open. It fits: 300 stays open."))
        self.put(("Shoes", MAR, "", 1500))                   # no budget: nothing is said
        self.assertEqual(self.said(c), [""])

    def test_a_budget_typed_on_a_page_that_was_open_before_the_change_was_sent(self):
        """The page's own reading is older than the change: its sentence comes from a new one."""
        self.put(("Shoes", MAR, "1000"))
        c = self.launch()
        self.send(c)
        self.put(("Shoes", MAR, "1500", 1000))
        self.assertEqual(self.said(c)[0], "Shoes, March 2027: this change buys 900 USD. 1,500 is open. It fits: 600 stays open.")
        before = len([x for x in self.d.calls if x[0] == "update" and x[1] == rng.CHANGE])
        self.put(("Boots", MAR, "7"))                        # another category: its sentence is as it was, and nothing is written on it
        self.assertEqual(len([x for x in self.d.calls if x[0] == "update" and x[1] == rng.CHANGE]), before)

    def test_a_budget_typed_or_imported_in_desk_is_said_on_what_waits_at_the_next_pass(self):
        c = self.launch()
        self.send(c)
        self.run_pass()
        self.assertEqual(self.said(c), [""])
        n = self.d.insert(rng.BUDGET, {"item_group": "Shoes", "month": "2027-03-31", "company": "Ace", "budget": 800})["name"]
        self.run_pass()
        self.assertIn("800 is open. It passes the budget by 100.", self.said(c)[0])
        self.d.t[rng.BUDGET][n]["budget"] = 5000
        self.run_pass()
        self.assertIn("5,000 is open. It fits: 4,100 stays open.", self.said(c)[0])

    def test_the_change_that_waited_first_is_said_again_once_another_is_sent(self):
        self.put(("Shoes", MAR, "1000"))
        a, b = self.launch(), self.launch(4, "TR2/Sand", title="Second")
        self.send(a)
        self.assertIn("1,000 is open. It fits", self.said(a)[0])
        self.send(b)
        self.run_pass()
        self.assertEqual(self.said(a)[0], "Shoes, March 2027: this change buys 900 USD. 400 is open after what other changes plan. It passes the budget by 500.")

    def test_a_change_that_goes_makes_room_for_the_one_that_waits(self):
        self.put(("Shoes", MAR, "1000"))
        for go in (lambda c: self.d.step(c, "Take back"), lambda c: self.d.step(c, "Reject"), lambda c: (self.d.step(c, "Approve"), self.run_pass(), self.d.step(c, "Cancel"))):
            a, b = self.launch(title="First"), self.launch(4, "TR2/Sand", title="Second")
            self.send(a)
            self.send(b)
            self.run_pass()
            self.assertIn("400 is open after what other changes plan. It passes the budget by 500.", self.said(a)[0])
            go(b)
            self.run_pass()
            self.assertEqual(self.said(a)[0], "Shoes, March 2027: this change buys 900 USD. 1,000 is open. It fits: 100 stays open.")
            self.d.step(a, "Take back")
            self.run_pass()

    def test_a_budget_is_saved_though_what_waits_could_not_be_said(self):
        self.put(("Shoes", MAR, "1000"))
        c = self.launch()
        self.send(c)
        self.d.fail = lambda what, *about: TenantError("GET Purchase Receipt -> URLError") if about[0] == "Purchase Receipt" else None
        a = self.put(("Shoes", MAR, "1500", 1000))
        self.assertEqual((self.cell(a, "Shoes", MAR)[0], self.budget("Shoes", MAR)["budget"]), (1500, 1500))
        self.d.fail = None
        self.run_pass(1)
        self.assertIn("1,500 is open", self.said(c)[0])

    def test_the_planner_reads_it_as_she_sends_the_change_from_the_page(self):
        self.put(("Shoes", MAR, "1000"))
        self.open()
        a = self.ask("send", change=self.launch(), title="Launch", **SEASON)
        self.assertEqual(a["budget"][0], "Shoes, March 2027: this change buys 900 USD. 1,000 is open. It fits: 100 stays open.")

    def test_a_second_change_finds_what_the_first_one_plans(self):
        self.put(("Shoes", MAR, "1000"))
        self.approve(self.launch())
        c = self.launch(4, "TR2/Sand", title="Second")
        self.send(c)
        self.assertEqual(self.said(c)[0], "Shoes, March 2027: this change buys 600 USD. 100 is open after what other changes plan. It passes the budget by 500.")

    def test_from_draft_to_order_the_buy_is_in_one_place_and_never_in_two_or_none(self):
        self.put(("Shoes", MAR, "1000"))
        c = self.launch()
        where = lambda: self.has("Shoes", MAR)[1:6]          # noqa: E731
        self.send(c)
        self.assertEqual(where(), [0, 0, 0, 1000, 900])      # waiting for approval
        self.d.step(c, "Approve")
        self.assertEqual(where(), [0, 0, 0, 1000, 900])      # approved, nothing drafted yet
        self.run_pass()
        self.assertEqual((len(self.requests(c)), where()), (3, [0, 0, 0, 1000, 900]))      # three drafts
        self.d.submit(*(r["name"] for r in self.requests(c).values()))
        self.assertEqual(where(), [0, 0, 0, 1000, 900])      # submitted: not on an order yet
        r = self.requests(c)["Purchase", "Oak Street"]["name"]
        z9, z10 = self.new["Slate", "9"], self.new["Slate", "10"]
        self.d.order(r, z10, each=50, docstatus=0, status="Draft")      # an order nobody has submitted
        self.assertEqual(where(), [0, 0, 0, 1000, 900])
        po = self.d.order(r, z10, each=50)                   # 4 pairs, 200
        self.assertEqual(where(), [0, 200, 0, 800, 700])
        self.d.receive(po, 1)
        self.d.came(z10, 50, NOW[0].isoformat())
        self.assertEqual((where(), self.has("Shoes")[1]), ([0, 150, 0, 850, 700], 50))      # one pair came in February
        self.d.t["Purchase Order"][po]["status"] = "Closed"      # the rest is given up
        self.assertEqual(where(), [0, 0, 0, 1000, 700])
        self.d.t["Material Request"][r]["status"] = "Stopped"      # and the two pairs of size 9 with it
        self.assertEqual(where(), [0, 0, 0, 1000, 600])
        self.assertTrue(z9)

    def test_a_buy_the_site_refused_to_draft_is_still_planned(self):
        for z in self.new.values():
            self.d.t["Item"][z]["refused"] = 1
        c = self.launch()
        self.approve(c)
        self.assertEqual((self.requests(c), self.has("Shoes", MAR)[5]), ({}, 900))      # approved, and tried again tomorrow
        self.assertEqual([x[6] for x in self.otb("lines", what="planned", category="Shoes", month=MAR)["lines"]], ["Being drafted"])

    def test_a_change_taken_back_plans_nothing(self):
        c = self.launch()
        self.send(c)
        self.assertEqual(self.has("Shoes", MAR)[5], 900)
        self.d.step(c, "Take back")
        self.assertFalse(self.has("Shoes", MAR))

    def test_what_is_moved_from_a_warehouse_is_no_buy_but_what_the_warehouse_buys_is(self):
        self.d.store("Depot", custom_is_retail_store=0)
        for s in ("Oak Street", "Mill Road", "Pier 9"):
            for z in self.new.values():
                self.d.level(z, s, 0, 0, kind="Transfer")
        c = self.launch(filled_from="Depot", for_warehouse=2)
        self.send(c)
        self.assertEqual({p["first_kind"] for p in self.pairs(c, does=rng.JOIN)}, {"Material Transfer"})
        self.assertEqual([self.has("Shoes", m) and self.has("Shoes", m)[5] for m in (FEB, MAR)], [0, 1000])      # 18 to send and 2 to keep, needed on 5 March

    def test_an_items_buying_price(self):
        self.put(("Shoes", MAR, "1000"))
        prices = self.d.t["Item Price"]
        for want, rows in ((900, [(50, {})]), (18 * 9, [(50, {"currency": "EUR"})]), (18 * 9, []), (18 * 20, [(20, {"supplier": "Shoes Co"})]),      # another money is not used; the last purchase price; a supplier's own where there is no other
                           (900, [(50, {}), (20, {"supplier": "Shoes Co"})]), (18 * 9, [(50, {"price_list": "Old"})]), (18 * 9, [(50, {"customer": "Ann"})]), (6 * 9 + 12 * 50, [(50, {"item_code": self.new["Slate", "10"]})])):      # another list, one customer's; one size alone
            prices.clear()
            for z in self.new.values():
                self.d.t["Item"][z]["last_purchase_rate"] = 9
            for rate, more in rows:
                self.price(rate, *([None] if "item_code" in more else []), **more)
            c = self.launch(title=f"T{want}{len(prices)}")
            self.send(c)
            self.assertEqual(self.has("Shoes", MAR)[5], want, rows)
            self.d.step(c, "Take back")

    def test_an_item_with_no_buying_price_is_said(self):
        self.put(("Shoes", MAR, "1000"))
        self.d.t["Item Price"].clear()
        c = self.launch()
        self.send(c)
        self.assertEqual(self.said(c)[0], "TR2 has no buying price: the 18 it would buy are not counted. Put a price on the site's buying price list.")
        got = self.otb("lines", what="planned", category="Shoes", month=MAR)["lines"]
        self.assertEqual([(x[0], x[1], x[4], x[5], x[6], x[7]) for x in got], [("", "Launch", 18, 0, "Waiting for approval", 6)])

    def test_a_change_is_sent_though_the_budget_could_not_be_read(self):
        self.put(("Shoes", MAR, "1000"))
        self.d.fail = lambda what, *about: TenantError("GET Purchase Receipt -> HTTP 403", 403) if about[0] == "Purchase Receipt" else None
        c = self.launch()
        self.send(c)
        self.assertEqual((self.c(c)["workflow_state"], self.said(c)), (rng.WAITING, [""]))
        self.d.fail = None
        self.run_pass()                                      # and the next pass says it
        self.assertIn("this change buys 900 USD. 1,000 is open. It fits: 100 stays open.", self.said(c)[0])

    def test_a_site_with_no_budgets_reads_no_order_for_one(self):
        self.d.calls.clear()
        c = self.launch()
        self.send(c)
        self.svc.keep_budgets(self.d, app.Site(self.d, self.svc.now()), time.monotonic() + 900)      # the weeks read them, once a day
        self.assertEqual((self.said(c), [x for x in self.d.calls if x[1] in ("Purchase Receipt", "Purchase Invoice")]), ([""], []))


class PassTest(Money):
    def test_each_budgets_figures_once_a_day_and_one_typed_in_desk_at_the_next_pass(self):
        self.d.insert(rng.BUDGET, {"item_group": "Shoes", "month": "2027-02-01", "company": "Ace", "budget": 1000})
        self.d.came("SHOE", 200, "2027-02-03")
        self.run_pass()
        b = self.budget("Shoes")
        self.assertEqual({k: b[k] for k in ("arrived", "still_to_come", "late", "open_to_buy", "planned", "open_after", "stands", "read_at")},
                         {"arrived": 200, "still_to_come": 0, "late": 0, "open_to_buy": 800, "planned": 0, "open_after": 800, "stands": "800 open", "read_at": "2027-02-12 06:00"})
        self.d.came("SHOE", 100, "2027-02-04")
        self.d.calls.clear()
        self.run_pass()                                      # nothing was typed, and it is the same day: no paper is read
        self.assertEqual((self.budget("Shoes")["arrived"], [c for c in self.d.calls if c[1] == "Purchase Receipt"]), (200, []))
        self.budget("Shoes")["budget"] = 1200                # in Desk
        self.run_pass()
        self.assertEqual((self.budget("Shoes")["stands"], self.budget("Shoes")["arrived"]), ("900 open", 300))
        self.d.came("SHOE", 50, "2027-02-04")
        self.run_pass(1)                                     # the next day
        self.assertEqual(self.budget("Shoes")["stands"], "850 open")

    def test_a_month_long_over_is_left_as_it_was_read(self):
        self.put(("Shoes", "2026-11", "10"), ("Shoes", "2026-12", "10"))
        self.run_pass()
        for d in ("2026-11-03", "2026-12-03"):
            self.d.came("SHOE", 4, d)
        self.run_pass(1)
        self.assertEqual([self.budget("Shoes", m)["stands"] for m in ("2026-11", "2026-12")], ["10 left over", "6 left over"])      # December is one of the two a return may still change

    def test_a_retailers_own_step_on_a_budget_changes_nothing(self):
        self.put(("Shoes", FEB, "100"))
        self.budget("Shoes")["workflow_state"] = "Waiting for finance"
        self.assertEqual(self.has("Shoes")[0], 100)
        self.run_pass(1)
        self.assertEqual(self.budget("Shoes")["workflow_state"], "Waiting for finance")

    def test_two_companies_keep_their_own(self):
        self.d.put("Company", "Bay", default_currency="EUR", lft=3, rgt=4)
        self.d.store("Quay", company="Bay")
        for c, v in (("Ace", 100), ("Bay", 700)):
            self.d.insert(rng.BUDGET, {"item_group": "Shoes", "month": "2027-02-01", "company": c, "budget": v})
        self.d.came("SHOE", 30, "2027-02-03", company="Bay")
        self.run_pass()
        self.assertEqual({b["company"]: b["stands"] for b in self.d.all(rng.BUDGET)}, {"Ace": "100 open", "Bay": "670 open"})


if __name__ == "__main__":
    unittest.main()
