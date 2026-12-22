"""Laptop tests of S26 0.4.0, no shop: an item moved to another item group, a price no rule makes any more, two prices that start
on one day, what each rule says of them, and an import of many items. Every figure is worked out by hand beside it.

    python3 -m unittest discover -s samples/s26_derived_prices/tests -p 'test_*.py'
"""

import json
import sqlite3
import unittest
import urllib.parse
from unittest import mock

import test_s26 as T
from test_s26 import Base, FakeShop, day, rule

import prices as P
import sync as S

DONE = "Running: worked out over the whole list."


class Moves(Base):
    """BUY to SELL: dairy at 1.2, bread at 1.5; nothing prices Loose."""
    rules = [rule("dairy", factor="1.2", group="Dairy"), rule("bread", factor="1.5", group="Bread")]

    def setUp(self):
        super().setUp()
        self.shop.group = {"A": "Milk"}
        self.shop.put("BUY", "A", 10.0, name="b1", valid_from=day(-10))
        self.one_pass("b1")

    def move(self, item, group):
        self.shop.save(item, group)
        return self.one_pass()

    def test_a_move_takes_the_new_groups_price_with_no_price_event(self):
        [made] = self.shop.at("SELL")
        self.assertEqual(self.shop.sells(), "12.00")                       # 10 x 1.2
        self.move("A", "Bread")
        [row] = self.shop.at("SELL")
        self.assertEqual((row["name"], row["price_list_rate"], row["note"]), (made["name"], "15.00", "PP-DPL bread b1"))   # 10 x 1.5
        self.move("A", "Dairy")
        self.assertEqual(self.shop.sells(), "12.00")

    def test_a_move_and_a_cost_change_in_one_pass(self):
        self.shop.save("A", "Bread")
        self.shop.person("b1", price_list_rate=11.0)
        self.one_pass("b1")
        self.assertEqual([r["price_list_rate"] for r in self.shop.at("SELL")], ["16.50"])       # 11 x 1.5, once

    def test_an_item_saved_with_no_move_writes_nothing_and_is_read_once(self):
        self.one_pass()                              # the pass after a restart reads the last ten minutes' items once
        n = len(self.shop.writes)
        self.move("A", None)
        reads = self.shop.reads
        self.one_pass()
        self.assertEqual((len(self.shop.writes), self.shop.reads), (n, reads))

    def test_a_copy_that_slept_through_a_move_there_and_back_puts_it_right(self):
        other = self.fresh()
        self.one_pass(svc=other)
        self.shop.save("A", "Bread")
        self.one_pass()                              # this copy writes 15.00
        self.assertEqual(self.shop.sells(), "15.00")
        self.shop.save("A", "Dairy")                 # and the other one takes the next pass: the group it knew is the group now
        self.one_pass(svc=other)
        self.assertEqual(self.shop.sells(), "12.00")

    def test_an_item_saved_in_a_long_import_is_not_missed(self):
        """Its save carries an earlier time than the newest one the service has read."""
        self.shop.group["Z"] = "Milk"
        self.shop.put("BUY", "Z", 10.0, name="bz", valid_from=day(-10))
        self.one_pass("bz")
        self.shop.save("Z", "Bread")
        early = self.shop.saved.pop("Z")             # saved, not yet committed
        self.shop.group["Z"] = "Milk"
        for _ in range(60):
            self.shop.save("A")
        self.one_pass()
        self.shop.saved["Z"], self.shop.group["Z"] = early, "Bread"
        self.one_pass()
        self.assertEqual(self.shop.sells("Z"), "15.00")

    def test_a_group_moved_in_the_tree_or_given_its_own_rule_is_worked_out_again(self):
        self.shop.parents["Milk"] = "Bread"
        self.one_pass()
        self.assertEqual(self.shop.sells(), "15.00")
        self.shop._rules.append(rule("milk", factor="1.1", group="Milk"))
        self.one_pass()
        self.assertEqual(self.shop.sells(), "11.00")

    def test_a_group_brought_under_a_rule_gets_its_first_prices(self):
        self.shop.group["C"] = "Loose"
        self.shop.put("BUY", "C", 10.0, name="b3")
        self.one_pass("b3")
        self.assertEqual(self.shop.sells("C"), None)
        self.shop.parents["Loose"] = "Bread"
        self.one_pass()
        self.assertEqual(self.shop.sells("C"), "15.00")

    def test_to_a_group_with_no_rule_the_only_price_stays_and_its_rule_names_it(self):
        self.move("A", "Loose")
        self.assertEqual(self.shop.sells(), "12.00")
        self.assertEqual(self.shop.said["dairy"], DONE + " No rule works these out any more, and their last price stays on sale: A.")
        self.shop.person("b1", price_list_rate=11.0)
        self.one_pass("b1")
        self.assertEqual(self.shop.sells(), "12.00")                       # nothing follows the cost: the note says so
        self.move("A", "Dairy")
        self.assertEqual((self.shop.sells(), self.shop.said["dairy"]), ("13.20", DONE))         # 11 x 1.2

    def test_to_a_group_with_no_rule_a_price_the_list_does_not_need_ends(self):
        self.shop.put("SELL", "A", 11.99, name="mine", valid_from=day(-2))
        self.one_pass("mine")
        self.assertEqual(self.shop.said["dairy"], DONE + " Kept as set by hand: A.")
        [made] = [r for r in self.shop.at("SELL") if r["note"]]
        self.move("A", "Loose")
        self.assertEqual((made["name"], self.shop.data[made["name"]]["valid_upto"]), (made["name"], day(-1)))
        self.assertEqual((self.shop.sells(), self.shop.data["mine"]["valid_upto"]), ("11.99", None))
        self.assertEqual(self.shop.said["dairy"], DONE + " Ended, because no rule works them out any more and the list has another price for them: A.")

    def test_a_persons_price_that_ends_or_starts_later_is_not_enough_to_end_ours(self):
        for mine in ({"valid_from": day(-2), "valid_upto": day(3)}, {"valid_from": day(2)}, {"valid_from": day(-2), "packing_unit": 12},
                     {"valid_from": day(-2), "uom": "Box"}):
            with self.subTest(mine):
                self.setUp()
                self.shop.put("SELL", "A", 11.99, name="mine", **mine)
                self.move("A", "Loose")
                [made] = [r for r in self.shop.at("SELL") if r["note"]]
                self.assertEqual(self.shop.data[made["name"]]["valid_upto"], None)

    def test_a_price_a_person_typed_over_is_kept_and_named_by_the_new_groups_rule(self):
        [made] = self.shop.at("SELL")
        self.shop.person(made["name"], price_list_rate=13.33)
        self.move("A", "Bread")
        self.assertEqual((self.shop.data[made["name"]]["price_list_rate"], self.shop.said["bread"]), (13.33, DONE + " Kept as set by hand: A."))
        self.assertEqual(self.shop.said["dairy"], DONE)

    def test_a_cost_with_an_end_date_and_the_next_one_both_move(self):
        self.shop.person("b1", valid_upto=day(5))
        self.shop.put("BUY", "A", 11.0, name="b2", valid_from=day(6))
        self.one_pass("b1", "b2")
        self.move("A", "Bread")
        self.assertEqual(sorted((r["price_list_rate"], r["valid_from"], r["valid_upto"]) for r in self.shop.at("SELL")),
                         [("15.00", day(-10), day(5)), ("16.50", day(6), None)])

    def test_groups_priced_from_two_cost_lists_leave_one_price(self):
        """Dairy from BUY, bread from another cost list: the item's row follows it across."""
        self.shop.cur["BUY2"] = "USD"
        self.shop._rules[1] = rule("bread", src="BUY2", factor="1.5", group="Bread")
        self.shop.put("BUY2", "A", 9.0, name="c1", valid_from=day(-3))
        self.one_pass("c1")
        self.move("A", "Bread")
        live = [r for r in self.shop.at("SELL") if not r["valid_upto"]]
        self.assertEqual([(r["price_list_rate"], r["note"]) for r in live], [("13.50", "PP-DPL bread c1")])        # 9 x 1.5

    def test_two_rules_for_one_list_and_the_chain_after_it(self):
        """SELL gives WHOLESALE: 0.8 for dairy, 0.9 for everything else."""
        self.shop._rules += [rule("trade", "SELL", "WHOLESALE", factor="0.9"), rule("trade dairy", "SELL", "WHOLESALE", factor="0.8", group="Dairy")]
        self.one_pass()
        self.assertEqual(self.shop.sells(plist="WHOLESALE"), "9.60")       # 12 x 0.8
        self.move("A", "Bread")
        self.assertEqual(self.shop.sells(plist="WHOLESALE"), "13.50")      # 15 x 0.9
        self.assertEqual(len(self.shop.at("WHOLESALE")), 1)


class OffAndOn(Base):
    rules = [rule("R", factor="1.3")]

    def setUp(self):
        super().setUp()
        self.shop.put("BUY", "A", 5.0, name="b1", valid_from=day(-10))
        self.shop.put("BUY", "B", 5.0, name="b2", valid_from=day(-10))
        self.shop.put("SELL", "B", 5.99, name="mine", valid_from=day(-2))
        self.one_pass("b1", "b2")
        self.shop.data["ours"] = {**self.shop.data[self.shop.at("SELL")[0]["name"]], "name": "ours", "item_code": "B", "note": "PP-DPL R b2",
                                  "valid_from": day(-10)}         # written before the person set theirs

    def switch(self, on):
        self.shop._rules[0]["enabled"] = on
        self.one_pass()

    def test_off_ends_what_the_list_does_not_need_and_keeps_and_names_the_rest(self):
        self.switch(0)
        self.assertEqual((self.shop.sells("A"), self.shop.sells("B"), self.shop.data["ours"]["valid_upto"]), ("6.50", "5.99", day(-1)))
        self.assertEqual(self.shop.said["R"], "Switched off. No rule works these out any more, and their last price stays on sale: A. "
                                              "Ended, because no rule works them out any more and the list has another price for them: B.")
        self.shop.person("b1", price_list_rate=6.0)
        self.one_pass("b1")
        self.assertEqual(self.shop.sells("A"), "6.50")
        self.switch(1)
        self.assertEqual((self.shop.sells("A"), self.shop.sells("B")), ("7.80", "5.99"))        # 6 x 1.3 · the person's
        self.assertEqual(self.shop.said["R"], DONE + " Kept as set by hand: B.")

    def test_a_restart_while_off_says_the_same(self):
        self.switch(0)
        said, n = self.shop.said["R"], len(self.shop.writes)
        self.one_pass(svc=self.fresh())
        self.assertEqual((self.shop.said["R"], len(self.shop.writes)), (said, n))

    def test_a_person_who_sets_a_price_beside_the_last_one_ends_it(self):
        self.switch(0)
        self.shop.put("SELL", "A", 6.99, name="new", valid_from=day(0))
        self.one_pass("new")
        self.assertEqual((self.shop.sells("A"), len([r for r in self.shop.at("SELL") if not r["valid_upto"]])), ("6.99", 1))
        self.assertNotIn("stays on sale", self.shop.said["R"])

    def test_a_person_who_deletes_their_price_hands_the_item_back(self):
        del self.shop.data["mine"]
        self.one_pass("mine")
        self.assertEqual((self.shop.sells("B"), self.shop.said["R"]), ("6.50", DONE))

    def test_a_persons_price_with_an_end_date_hands_the_item_back_the_day_after(self):
        self.shop.person("mine", valid_upto=day(1))
        self.shop.person("b2", price_list_rate=6.0)
        self.one_pass("mine", "b2")
        self.assertEqual(self.shop.sells("B"), "5.99")
        self.svc.today = day(2)
        self.one_pass()
        self.assertEqual(self.shop.sells("B", on=2), "7.80")              # 6 x 1.3, no event needed

    def test_a_rule_never_switched_on_is_left_alone(self):
        self.shop._rules.append(rule("draft", tgt="WHOLESALE", enabled=0))
        self.one_pass()
        self.assertNotIn("draft", self.shop.said)

    def test_another_target_list_leaves_the_old_lists_prices_named(self):
        self.shop.put("BUY", "C", 5.0, name="b3")
        self.shop.put("SELL", "C", 5.5, name="theirs")
        self.one_pass("b3")
        self.assertEqual(self.shop.said["R"], DONE + " Kept as set by hand: B, C.")
        self.shop._rules[0]["target_price_list"] = "WHOLESALE"
        self.one_pass()
        self.assertEqual((self.shop.sells("A", "WHOLESALE"), self.shop.sells("A")), ("6.50", "6.50"))
        self.assertIn("their last price stays on sale: A.", self.shop.said["R"])
        self.assertNotIn("Kept as set by hand", self.shop.said["R"])      # B was kept on the list the rule no longer writes

    def test_another_source_list_leaves_no_price_unnamed(self):
        self.shop.cur["BUY2"] = "USD"
        self.shop._rules[0]["source_price_list"] = "BUY2"
        self.one_pass()
        self.assertIn("their last price stays on sale: A.", self.shop.said["R"])


class OneDay(Base):
    """The site refuses two prices of one item that start on the same day, ended or not."""

    def test_both_lists_loaded_on_one_day(self):
        """The old selling prices ended before the rule was added: each new price starts the day after, and every item is priced."""
        for i in range(4):
            self.shop.put("BUY", f"I{i}", 10.0, name=f"b{i}", valid_from=day(-5))
        self.shop.put("SELL", "I0", 9.0, name="s0", valid_from=day(-5), valid_upto=day(-1))
        self.shop.put("SELL", "I1", 9.0, name="s1", valid_from=day(-5), valid_upto=day(-3))
        self.one_pass()
        self.assertEqual([self.shop.sells(f"I{i}") for i in range(4)], ["15.00"] * 4)
        self.assertEqual([self.shop.data[n]["valid_upto"] for n in ("s0", "s1")], [day(-1), day(-3)])
        self.assertEqual([r["valid_from"] for i in range(2) for r in self.shop.at("SELL", f"I{i}") if r["note"]], [day(0), day(-2)])
        n = len(self.shop.writes)
        self.one_pass(svc=self.fresh())
        self.assertEqual(len(self.shop.writes), n)

    def test_one_refused_price_is_named_and_the_pass_goes_on(self):
        for i in range(3):
            self.shop.put("BUY", f"I{i}", 10.0, name=f"b{i}")
        self.shop.no = {"I1"}
        self.one_pass()
        self.assertEqual([self.shop.sells(f"I{i}") for i in range(3)], ["15.00", None, "15.00"])
        self.assertEqual(self.shop.said["R"], DONE + " No price on this list, because the site refused it: I1.")

    def test_a_refused_change_of_a_price_on_sale_says_the_earlier_one_stays(self):
        self.shop.put("BUY", "A", 10.0, name="b1")
        self.one_pass("b1")
        self.shop.no = {"A"}
        self.shop.person("b1", price_list_rate=12.0)
        self.one_pass("b1")
        self.assertEqual(self.shop.sells(), "15.00")
        self.assertEqual(self.shop.said["R"], DONE + " Not written, because the site refused it, so the earlier price stays: A.")

    def test_a_site_that_cannot_take_the_call_stops_the_pass(self):
        self.shop.put("BUY", "A", 10.0, name="b1")
        with mock.patch.object(self.shop, "insert", side_effect=S.F.FeedError("503 on Item Price")), self.assertRaises(S.F.FeedError):
            self.one_pass()

    def test_a_cost_deleted_and_entered_again_the_same_day(self):
        self.shop.put("BUY", "A", 10.0, name="b1", valid_from=day(-5))
        self.one_pass("b1")
        [made] = self.shop.at("SELL")
        for apart in (True, False):                   # the two events in two passes, then in one
            with self.subTest(apart=apart):
                src = "b1" if apart else "b2"
                del self.shop.data[src]
                if apart:
                    self.one_pass("b1")
                    self.assertEqual(self.shop.sells(), None)              # no cost: no price, as before
                new = "b2" if apart else "b3"
                self.shop.put("BUY", "A", 12.0, name=new, valid_from=day(-5))
                self.one_pass(src, new)
                self.assertEqual([(r["name"], r["price_list_rate"], r["valid_upto"]) for r in self.shop.at("SELL")], [(made["name"], "18.00", None)])

    def test_this_months_cost_and_the_next_keep_their_own_rows_when_the_rule_is_replaced(self):
        self.shop.put("BUY", "A", 10.0, name="b1", valid_from=day(-10), valid_upto=day(5))
        self.shop.put("BUY", "A", 12.0, name="b2", valid_from=day(6))
        self.one_pass("b1", "b2")
        rows = {r["note"].split()[-1]: r["name"] for r in self.shop.at("SELL")}
        self.shop._rules = [rule("R", enabled=0), rule("new", factor="1.25")]
        self.one_pass()
        self.assertEqual({r["note"]: (r["name"], r["price_list_rate"]) for r in self.shop.at("SELL")},
                         {"PP-DPL new b1": (rows["b1"], "12.50"), "PP-DPL new b2": (rows["b2"], "15.00")})

    def test_two_costs_that_swap_their_days(self):
        self.shop.put("BUY", "A", 10.0, name="b1", valid_from=day(-10))
        self.shop.put("BUY", "A", 12.0, name="b2", valid_from=day(-5))
        self.one_pass("b1", "b2")
        self.shop.person("b1", valid_from=day(-5))
        self.shop.person("b2", valid_from=day(-3))
        self.svc.load()
        self.event("b1")                              # one event, once: the site refuses the first write until the second is made
        self.assertEqual({r["note"]: r["valid_from"] for r in self.shop.at("SELL")}, {"PP-DPL R b1": day(-5), "PP-DPL R b2": day(-3)})

    def test_next_months_cost_deleted_while_another_price_starts_yesterday(self):
        self.shop.put("BUY", "A", 10.0, name="b1", valid_from=day(-1))
        self.shop.put("BUY", "A", 11.0, name="b2", valid_from=day(6))
        self.one_pass("b1", "b2")
        del self.shop.data["b2"]
        self.one_pass("b2")
        self.assertEqual((self.shop.sells(on=0), self.shop.sells(on=7)), ("15.00", "15.00"))

    def test_two_costs_that_differ_in_packing_unit_alone(self):
        """One price for each day: the smaller pack's cost gives it, and the other is named."""
        self.shop.put("BUY", "A", 9.0, name="a12", packing_unit=12)
        self.shop.put("BUY", "A", 10.0, name="b1")
        self.one_pass("a12", "b1")
        self.assertEqual((self.shop.sells(), len(self.shop.at("SELL"))), ("15.00", 1))
        self.assertIn("A.", self.shop.said["R"])

    def test_an_old_cost_never_takes_the_row_that_sells(self):
        self.shop.put("BUY", "A", 8.0, name="old", valid_from=day(-30), valid_upto=day(-20))
        self.shop.put("BUY", "A", 10.0, name="b1", valid_from=day(-10))
        self.one_pass("old", "b1")
        [made] = self.shop.at("SELL")
        self.assertEqual((made["price_list_rate"], made["valid_upto"]), ("15.00", None))
        del self.shop.data["b1"]
        self.shop.put("BUY", "A", 12.0, name="b2", valid_from=day(-9))
        self.one_pass("b2", "b1")
        self.assertEqual([(r["name"], r["price_list_rate"], r["valid_upto"]) for r in self.shop.at("SELL")], [(made["name"], "18.00", None)])


    def test_a_cost_with_no_start_day_keeps_the_day_its_price_began(self):
        self.shop.put("BUY", "A", 10.0, name="b1", valid_from=None)
        self.one_pass("b1")
        self.svc.today = day(3)
        self.shop.person("b1", price_list_rate=12.0)
        self.one_pass("b1")
        self.assertEqual([(r["price_list_rate"], r["valid_from"]) for r in self.shop.at("SELL")], [("18.00", day(0))])


class ByHand(Base):
    """A person's price that began as a copy of ours carries our note: it is theirs all the same."""

    def setUp(self):
        super().setUp()
        self.shop.put("BUY", "A", 10.0, name="b1", valid_from=day(-10))
        self.one_pass("b1")
        [self.ours] = self.shop.at("SELL")

    def test_a_copy_with_another_start_is_kept_and_ours_stays_under_it(self):
        for name in ("a-copy", "z-copy"):            # whichever is read first
            with self.subTest(name):
                self.shop.data[name] = {**self.ours, "name": name, "price_list_rate": 14.0, "valid_from": day(-1), "valid_upto": day(1), "modified_by": "person"}
                self.shop.person("b1", price_list_rate=11.0)
                self.one_pass("b1", name)
                self.assertEqual((self.shop.sells(), self.shop.data[self.ours["name"]]["valid_upto"]), ("14.0", None))
                self.assertEqual(self.shop.said["R"], DONE + " Kept as set by hand: A.")
                self.svc.today = day(2)
                self.one_pass()
                self.assertEqual(self.shop.sells(on=2), "16.50")          # theirs has ended: 11 x 1.5
                del self.shop.data[name]
                self.svc.today = day(0)

    def test_a_copy_on_another_item_leaves_the_first_items_price_ours(self):
        self.shop.data["copy"] = {**self.ours, "name": "copy", "item_code": "B", "price_list_rate": 14.0, "modified_by": "person"}
        self.shop.person("b1", price_list_rate=11.0)
        self.one_pass("copy", "b1")
        self.assertEqual((self.shop.sells("A"), self.shop.sells("B")), ("16.50", "14.0"))

    def test_a_price_typed_over_and_ended_is_left_ended(self):
        self.shop.person(self.ours["name"], price_list_rate=14.0, valid_upto=day(-1))
        self.shop.person("b1", price_list_rate=11.0)
        self.one_pass("b1")
        reads = self.shop.reads
        self.one_pass()
        self.assertEqual((self.shop.sells(), len(self.shop.at("SELL")), self.shop.reads), (None, 1, reads))


class Notes(Base):
    def test_ten_names_and_how_many_more(self):
        for i in range(13):
            self.shop.put("BUY", f"I{i:02d}", 10.0, name=f"b{i}")
            self.shop.put("SELL", f"I{i:02d}", 9.0, name=f"s{i}")
        self.one_pass()
        self.assertEqual(self.shop.said["R"], DONE + " Kept as set by hand: " + ", ".join(f"I{i:02d}" for i in range(10)) + " and 3 more.")

    def test_a_price_set_by_hand_on_an_ordinary_day_is_named_at_once(self):
        self.shop.put("BUY", "A", 10.0, name="b1")
        self.one_pass("b1")
        [made] = self.shop.at("SELL")
        self.shop.person(made["name"], price_list_rate=14.0)
        self.one_pass(made["name"])
        self.assertEqual(self.shop.said["R"], DONE + " Kept as set by hand: A.")

    def test_two_copies_do_not_write_over_each_others_names(self):
        self.shop.put("BUY", "A", 10.0, name="b1")
        self.shop.put("SELL", "A", 9.0, name="s1")
        self.one_pass("b1")
        other = self.fresh()
        self.one_pass(svc=other)
        self.shop.put("BUY", "B", 10.0, name="b2")
        self.shop.put("SELL", "B", 9.0, name="s2")
        self.one_pass("b2")                                  # this copy alone sees B's events
        said = []
        with mock.patch.object(self.shop, "say", lambda *a: said.append(a)):
            self.one_pass(svc=other)
            self.one_pass()
        self.assertEqual(said, [])

    def test_a_rule_that_is_refused_again_says_so_again(self):
        self.one_pass()
        for step, words in (("0.05", "Not running: the rounding step or the floor is finer than 0 decimal places."), ("1", DONE)) * 2:
            self.shop._rules[0].update(rounding_step=step, decimal_places=0)
            self.one_pass()
            self.assertEqual(self.shop.said["R"], words)


class Many(Base):
    """A retailer who moves five thousand items in one import."""
    rules = Moves.rules

    def test_five_thousand_items_moved(self):
        for i in range(5000):
            self.shop.group[f"I{i:04d}"] = "Milk"
            self.shop.data[f"b{i}"] = {"name": f"b{i}", "item_code": f"I{i:04d}", "uom": "Nos", "price_list": "BUY", "price_list_rate": 3.0,
                                       "valid_from": day(-10), "valid_upto": None, "note": None, "packing_unit": 0, "modified_by": "person"}
        self.shop._check = lambda row: None                 # the stand-in's own check reads every row: not what is measured
        with mock.patch.object(self.shop, "_some", self._quick()):
            self.one_pass()
            self.assertEqual(len(self.shop.writes), 5000)
            for i in range(5000):
                self.shop.save(f"I{i:04d}", "Bread")
            self.shop.reads, stops = 0, iter([False] * 10 + [True] * 9)
            with mock.patch.object(self.svc, "late", lambda: next(stops, False)):       # the pass's time is up after ten pages
                self.assertTrue(self.one_pass()["backfill"]["more"])
                self.assertEqual(len(self.shop.writes), 7000)                            # what is done is kept
            self.one_pass()
            self.one_pass()
        self.assertEqual({r["price_list_rate"] for r in self.shop.at_all("SELL")}, {"4.50"})     # 3 x 1.5
        self.assertEqual(len(self.shop.writes), 10000)       # one write an item, never two
        self.assertLess(self.shop.reads, 200)                # two reads for each page of two hundred items

    def _quick(self):
        shop, by_item = self.shop, {}

        def some(keep, after="", limit=0):
            shop.reads += 1
            free = dict(zip(keep.__code__.co_freevars, (c.cell_contents for c in keep.__closure__ or ())))
            if "items" in free:
                if len(by_item) < 5000:
                    by_item.clear()
                    for r in shop.data.values():
                        by_item.setdefault(r["item_code"], {})
                rows = [r for i in free["items"] for r in (shop.data.get("b" + str(int(i[1:]))), shop.data.get(made.get(i, ""))) if r]
            else:
                rows = shop.data.values()
            out = sorted((dict(r) for r in rows if keep(r) and r["name"] > after), key=lambda r: r["name"])
            return out[:limit] if limit else out
        made, new = {}, shop._new

        def _new(doc, by):
            name = new(doc, by)
            if by == "svc":
                made[doc["item_code"]] = name
            return name
        shop._new = _new
        return some


class Again(Moves):
    def test_a_copy_that_forgot_everything_writes_nothing(self):
        self.shop.put("SELL", "B", 9.0, name="mine")
        self.shop.group["B"] = "Bread"
        self.shop.put("BUY", "B", 7.0, name="b2", valid_from=day(-3))
        self.shop.group["C"] = "Milk"
        self.shop.put("BUY", "C", 7.0, name="b3", valid_from=day(-3))
        self.one_pass("b2", "b3", "mine")
        self.move("A", "Loose")
        self.move("C", "Bread")
        n, said = len(self.shop.writes), dict(self.shop.said)
        for _ in range(2):
            self.one_pass(*list(self.shop.data), svc=self.fresh())
        self.assertEqual((len(self.shop.writes), self.shop.said), (n, said))

    def test_the_reconcile_finds_nothing_to_write_after_a_pass_and_names_what_a_pass_would(self):
        self.assertTrue(self.svc.reconcile()["clean"])
        self.shop.save("A", "Bread")
        self.svc.load()
        n = len(self.shop.writes)
        rep = self.svc.reconcile()
        self.assertEqual([(d["item"], d["what"], d["have"], d["want"]) for d in rep["differences"]], [("A", "price differs", "12.00", "15.00")])
        self.assertEqual(len(self.shop.writes), n)
        self.one_pass()
        self.assertTrue(self.svc.reconcile()["clean"])


class Addresses(unittest.TestCase):
    """A customer's site refuses a request line over 4,094 bytes: every read of many names is cut to fit, whatever the names."""

    def test_no_address_is_too_long(self):
        seen = []

        class Api:
            def call(self, method, path, params=None, body=None):
                line = f"{method} {path}?{urllib.parse.urlencode(params or {})} HTTP/1.1"
                values = [v for f in json.loads(params["filters"]) if f[1] == "in" for v in f[2]]
                seen.append((len(line), values))
                return {"data": []}
        shop = S.Shop(Api())
        P_, P.STAMP = P.STAMP, "IVENDNEXT-DPL"
        try:
            for names in ([f"{i:03d}" for i in range(1000)], [f"牛乳パック-{i}" for i in range(500)], [f"Café & crème 1/2\" {i}" for i in range(300)], ["x" * 140] * 1):
                for read in (lambda n: shop.rows_for("Ladenpreise für Süd & West", n), shop.by_name, shop.item_groups):
                    seen.clear()
                    read(names)
                    self.assertLessEqual(max(n for n, _ in seen), 4094)
                    self.assertEqual(sorted(v for _, vs in seen for v in vs), sorted(set(names)))       # each asked once, none lost
        finally:
            P.STAMP = P_

    def test_a_row_for_one_customer_is_no_source(self):
        class Api:
            def call(self, *a, **k):
                return {"data": [{"name": "b1", "customer": "C1"}, {"name": "b2"}]}
        self.assertEqual(list(S.Shop(Api()).by_name(["b1", "b2"])), ["b2"])


if __name__ == "__main__":
    unittest.main()
