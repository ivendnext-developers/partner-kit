"""Two copies of the service on one retailer, a cost file worked a page at a time, and what leaves the retailer's site: a stand-in
of the site's record API answers each read by its own filters, so a price the reads do not leave out is seen to go.

    python3 -m unittest discover -s samples/s26_derived_prices/tests -p 'test_*.py'
"""

import json
import os
import random
import re
import sqlite3
import sys
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import prices as P  # noqa: E402
import sync as S  # noqa: E402
from test_s26 import TODAY, Base, Events, FakeShop, NoEvents, day, general, rule  # noqa: E402


class Cut(S.Service):
    """A pass whose time is up once it has written ``cut`` prices, or read ``pages`` pages of a list."""
    cut = pages = None

    def late(self):
        return self.cut is not None and len(self.shop.writes) - self.began >= self.cut or \
            self.pages is not None and len(self.shop.pages) - self.turned >= self.pages

    def work(self, feed, store):
        self.began, self.turned = len(self.shop.writes), len(self.shop.pages)
        return super().work(feed, store)


class SharedMarks:
    """The shops table as every copy reads it."""

    def __init__(self):
        self.kept, self.puts = {}, 0

    def get(self):
        return json.loads(json.dumps(self.kept))

    def put(self, marks):
        self.kept, self.puts = marks, self.puts + 1


class TwoCopies(unittest.TestCase):
    """A factor typed 15 for 1.5 and put right within minutes: 450 costs of 10.00, a trade list at 0.9 of the shelf."""

    def setUp(self):
        self.shop = FakeShop([rule("long"), rule("trade", "SELL", "WHOLESALE", factor="0.9")])
        for i in range(450):
            self.shop.put("BUY", f"I{i:03d}", "10", name=f"s{i:03d}")
        self.shop._check = lambda row: None                      # the stand-in's own check reads every row: not what is measured
        self.table, self.dbs = SharedMarks(), {c: sqlite3.connect(":memory:", isolation_level=None) for c in "ABC"}
        for c in "AB":
            self.go(c)
        self.right()

    def go(self, copy, cut=None, at=None, do=None, marks=True, changed=(), pages=None):
        svc = Cut(self.shop, self.dbs[copy], today=TODAY, marks=self.table if marks else None)
        svc.cut, svc.pages, real, n = cut, pages, self.shop.update, [0]

        def update(name, fields):
            n[0] += 1
            if n[0] == at:
                do()
            return real(name, fields)
        with mock.patch.object(self.shop, "update", update):
            return svc.work(Events(changed, gone=[n for n in changed if n not in self.shop.data]), S.F.Store(":memory:"))

    def factor(self, v, n=0):
        self.shop._rules[n]["factor"] = v

    def wrong(self, plist="SELL", right="15.00"):
        return sum(str(r["price_list_rate"]) != right for r in self.shop.at_all(plist))

    def right(self):
        self.assertEqual((self.wrong(), self.wrong("WHOLESALE", "13.50")), (0, 0))

    def test_put_right_after_a_whole_pass_of_another_copy(self):
        self.factor("15")
        self.go("A")
        self.assertEqual(self.wrong(), 450)
        self.factor("1.5")
        self.go("B")
        self.right()

    def test_put_right_after_another_copy_stopped_at_its_share(self):
        self.factor("15")
        self.go("A", cut=200)
        self.assertEqual(self.wrong(), 200)
        self.factor("1.5")
        self.go("B")
        self.right()

    def test_one_copy_that_stopped_at_its_share(self):
        """No second copy, and no table: the state file alone, as ``sync.py run`` keeps it."""
        self.go("C", marks=False)
        self.factor("15")
        self.go("C", cut=200, marks=False)
        self.assertEqual(self.wrong(), 200)
        self.factor("1.5")
        self.go("C", marks=False)
        self.right()

    def test_put_right_inside_the_pass_stops_it_at_the_next_page(self):
        self.factor("15")
        self.go("A", at=100, do=lambda: self.factor("1.5"))
        self.assertEqual(self.wrong(), 200)                      # the page in hand is finished, the other 250 never go wrong
        self.go("B")
        self.right()

    def test_put_right_while_the_second_copy_is_mid_pass(self):
        self.factor("15")
        self.go("A", cut=200)
        self.go("B", at=100, do=lambda: self.factor("1.5"))
        self.go("A")
        self.right()

    def test_typed_wrong_a_second_time_goes_on_from_the_start(self):
        """A copy's own page cursor for the mistyped rule is no use once another copy has put the list right."""
        self.factor("15")
        self.go("A", cut=200)
        self.factor("1.5")
        self.go("B")
        self.factor("15")                                        # and this time it is meant
        self.go("A")
        self.assertEqual(self.wrong(right="150.00"), 0)

    def test_the_rule_says_that_a_changed_list_is_being_worked_out_again(self):
        done = "Running: worked out over the whole list."
        self.assertEqual(self.shop.said["long"], done)
        self.factor("15")
        self.go("A", cut=200)
        self.assertEqual(self.shop.said["long"], "Running: working the list out again.")
        self.factor("1.5")
        self.go("B", cut=200)
        self.assertEqual(self.shop.said["long"], "Running: working the list out again.")
        self.go("C", cut=0)                                      # a copy that has just started leaves the words as they are
        self.assertEqual(self.shop.said["long"], "Running: working the list out again.")
        self.go("B")
        self.assertEqual(self.shop.said["long"], done)
        self.go("C", cut=0)
        self.assertEqual(self.shop.said["long"], done)

    def test_two_rules_at_once(self):
        self.factor("15")
        self.factor("9", 1)
        self.go("A", cut=300)
        self.factor("1.5")
        self.factor("0.9", 1)
        self.go("B")
        self.right()

    def test_a_rule_off_and_on_again_while_the_other_copy_slept(self):
        self.shop._rules[0]["enabled"] = 0
        self.go("A")
        self.shop.person("s007", price_list_rate="20")          # its event is worked by A, and no rule prices it then
        self.shop._rules[0]["enabled"] = 1
        self.go("B")
        self.assertEqual(self.shop.sells("I007"), "30.00")

    def test_a_hand_price_that_only_the_other_copy_knew_is_deleted(self):
        """Its event names a price and no item: the copy that takes it reads the lists again, and the item goes back to its rule."""
        self.shop._rules[1]["enabled"] = 0                       # with no list worked out from the shelf, nothing else names the item
        self.go("A")
        self.go("B")
        for item, cost in (("I007", "s007"), ("I008", None)):
            hand = self.shop.put("SELL", item, 14.0, name=f"hand{item}", valid_from=day(-3))
            self.go("A", changed=[hand])
            if cost:
                self.shop.person(cost, price_list_rate="12")
                self.go("A", changed=[cost])
        self.assertEqual((self.shop.sells("I007"), self.shop.sells("I008")), ("14.0", "14.0"))
        del self.shop.data["handI007"], self.shop.data["handI008"]
        self.go("B", changed=["handI007", "handI008"])
        self.assertEqual((self.shop.sells("I007"), self.shop.sells("I008")), ("18.00", "15.00"))
        reads = self.shop.reads
        self.go("B", changed=["s007"])                           # and an ordinary event reads no list again
        self.assertLess(self.shop.reads - reads, 10)

    def test_a_deleted_hand_price_that_a_trade_price_was_made_from(self):
        """The trade price says which item it was and on which list: that item is worked out again, and no list is read."""
        self.go("A", changed=[self.shop.put("SELL", "I007", 14.0, name="hand", valid_from=day(-3))])
        self.assertEqual(self.shop.sells("I007", "WHOLESALE"), "12.60")
        del self.shop.data["hand"]
        reads = self.shop.reads
        self.go("B", changed=["hand"])
        self.assertEqual((self.shop.sells("I007"), self.shop.sells("I007", "WHOLESALE")), ("15.00", "13.50"))
        self.assertLess(self.shop.reads - reads, 15)

    def test_a_long_list_is_read_to_its_end_while_other_prices_are_deleted(self):
        """A price deleted that no copy knew, a customer's perhaps, in every pass: the changed rule's list is right all the same."""
        self.factor("1.6")
        for n in range(4):                                       # a page a pass: 450 items are three
            self.go("A", pages=1, changed=[f"gone{n}"])
        self.assertEqual((self.wrong(right="16.00"), self.wrong("WHOLESALE", "14.40")), (0, 0))

    def test_an_ordinary_change_and_a_quiet_minute(self):
        self.factor("1.6")
        self.go("A")
        self.go("B")
        self.assertEqual((self.wrong(right="16.00"), self.wrong("WHOLESALE", "14.40")), (0, 0))
        writes, puts, reads = len(self.shop.writes), self.table.puts, self.shop.reads
        self.go("A")
        self.go("B")
        self.assertEqual((len(self.shop.writes), self.table.puts, self.shop.reads), (writes, puts, reads))

    def test_the_mark_is_kept_before_a_price_is_written(self):
        self.factor("15")
        with mock.patch.object(self.table, "put", side_effect=RuntimeError("the table did not answer")):
            with self.assertRaises(RuntimeError):
                self.go("A")
        self.right()


class CostFile(Base):
    """A supplier's cost file of thousands."""
    rules = [rule()]

    def test_two_thousand_changed_costs_are_read_a_page_at_a_time(self):
        shop = self.shop
        for i in range(2000):
            shop.data[f"b{i:04d}"] = {"name": f"b{i:04d}", "item_code": f"I{i:04d}", "uom": "Nos", "price_list": "BUY", "price_list_rate": 3.0,
                                      "valid_from": day(-10), "valid_upto": None, "note": None, "packing_unit": 0, "modified_by": "person"}
        shop._check = lambda row: None                           # the stand-in's own check reads every row: not what is measured
        self.one_pass()
        for i in range(2000):
            shop.data[f"b{i:04d}"]["price_list_rate"] = 4.0
        shop.reads, before = 0, len(shop.writes)
        feed = Events(sorted(shop.data)[:2000])
        self.svc.work(feed, S.F.Store(":memory:"))
        self.assertEqual((len(shop.writes) - before, {r["price_list_rate"] for r in shop.at_all("SELL")}), (2000, {"6.00"}))
        self.assertLess(shop.reads, 200)                         # four reads for each fifty prices, not four a price

    def test_one_feed_read_pass_after_pass_as_run_watch_does(self):
        """Each pass works by its own rules alone: one switched off or corrected since writes nothing any more."""
        self.shop.put("BUY", "A", 10.0, name="b1")
        feed, store = Events([]), S.F.Store(":memory:")
        for factor, on, cost, want in (("15", 1, 10.0, "150.00"), ("1.5", 1, 20.0, "30.00"), ("1.5", 0, 30.0, "30.00")):
            self.shop._rules[0].update(factor=factor, enabled=on)
            self.shop.person("b1", price_list_rate=cost)
            feed.left, before = Events(["b1"]).left, len(self.shop.writes)
            for e in feed.left:
                e["id"] += factor + str(on)
            S.Service(self.shop, self.db, today=TODAY).work(feed, store)
            self.assertEqual((self.shop.sells("A"), len(self.shop.writes) - before), (want, on))

    def test_prices_the_site_does_not_take_are_worked_event_by_event(self):
        """One price of 120 that fails every time: its part of the page is taken event by event, the rest once."""
        for i in range(120):
            self.shop.put("BUY", f"I{i:03d}", 10.0, name=f"b{i:03d}")
        self.shop._check = lambda row: None
        real, asked = self.shop.rows_for, []

        def rows_for(plist, items):
            asked.append(len(items))
            if "I007" in items:
                raise S.F.FeedError("502 on Item Price")
            return real(plist, items)
        feed, store = Events([f"b{i:03d}" for i in range(120)]), S.F.Store(":memory:")
        with mock.patch.object(self.shop, "rows_for", rows_for), mock.patch.object(S.Service, "backfill", lambda self, rep: rep):
            self.svc.work(feed, store)
        self.assertEqual(({e["doc_name"] for e in feed.left}, len(feed.notes), len(self.shop.at_all("SELL"))), ({"b007"}, 2, 119))
        self.assertLess(len(asked), 110)                         # 49 alone with two reads each, once for both events of a save

    def test_a_pass_whose_time_is_up_leaves_the_rest_of_a_page_waiting(self):
        for i in range(120):
            self.shop.put("BUY", f"I{i:03d}", 10.0, name=f"b{i:03d}")
        self.shop._check = lambda row: None
        feed, store = Events([f"b{i:03d}" for i in range(120)]), S.F.Store(":memory:")
        stops = iter([False, False])
        with mock.patch.object(self.svc, "late", lambda: next(stops, True)):
            self.svc.work(feed, store)
        self.assertEqual((len(feed.left), len(self.shop.at_all("SELL")), feed.notes), (40, 100, []))
        self.svc.work(feed, store)
        self.assertEqual((feed.left, len(self.shop.at_all("SELL"))), ([], 120))

    def test_counting_what_is_left_works_nothing(self):
        self.shop.put("BUY", "A", 10.0, name="b1")

        class Door(Events):                                      # the feed client's own: what is left is a page of one
            def backlog(self):
                return self.events(limit=1)[2]
        with mock.patch.object(self.svc, "page", side_effect=lambda events, store: events) as page, mock.patch.object(self.svc, "handler"):
            self.svc.work(Door(["b1"]), S.F.Store(":memory:"))
        self.assertEqual(page.call_count, 1)


class Site:
    """The site's record API over a ``FakeShop``'s records: every filter is applied here, and every price row that leaves is kept."""

    def __init__(self, shop):
        self.shop, self.left, self.asked = shop, [], set()

    def _is(self, row, f):
        field, op, v = f
        got = row.get(field)
        return {"=": lambda: got == v, ">": lambda: str(got) > v, "in": lambda: got in v, "is": lambda: bool(got) == (v == "set"),
                "like": lambda: bool(re.fullmatch(".*".join(re.escape(p) for p in str(v).split("%")), str(got or "")))}[op]()

    def call(self, method, path, params=None, body=None):
        shop, path = self.shop, urllib.parse.unquote(path)
        dt, _, name = path[len("/api/resource/"):].partition("/")
        if path.endswith("get_logged_user"):
            return {"message": "svc"}
        if dt == "Item Price":
            if method == "POST":
                return {"data": shop.insert({k: v for k, v in body.items() if k != "doctype"})}
            if method == "PUT":
                return {"data": shop.update(name, body)}
            if name:
                self.left.append(shop.data[name])
                return {"data": dict(shop.data[name])}
        if method == "PUT":
            shop.say(name, body["service_note"])
            return {"data": {}}
        fields, filters = json.loads(params["fields"]), json.loads(params["filters"])
        any_of = json.loads(params.get("or_filters") or "[]")
        rows = {"Item Price": lambda: list(shop.data.values()), S.RULE: shop.rules, "Price List": lambda: [{"name": k, "currency": v} for k, v in shop.lists().items()],
                "Item Group": lambda: [{"name": k, "parent_item_group": v} for k, v in shop.groups().items()],
                "Item": lambda: [{"name": i, "item_group": shop.group.get(i, "Food"), "modified": "2026-10-16 09:00:00"} for i in {r["item_code"] for r in shop.data.values()}]}[dt]()
        rows = [r for r in rows if all(self._is(r, f) for f in filters) and (not any_of or any(self._is(r, f) for f in any_of))]
        rows = sorted(rows, key=lambda r: r["name"])[:params["limit_page_length"] or None]
        if dt == "Item Price":
            self.left += rows
            self.asked |= set(fields)
        return {"data": [{f: r.get(f) for f in fields} for r in rows]}


class NothingPrivateLeaves(unittest.TestCase):
    """Beside a general price, one for a customer, for another customer, for a supplier and for a lot: none is received, and no
    figure is other than with no such price at all."""

    WHO = ({"customer": "Cafe Lindgren"}, {"customer": "Cafe Osei"}, {"supplier": "Marlow Foods"}, {"batch_no": "LOT-7"})

    def world(self, seed, private):
        rnd = random.Random(seed)
        shop = FakeShop([rule("shelf"), rule("bread", factor="1.2", group="Bread"), rule("trade", "SELL", "WHOLESALE", factor="0.9")])
        api = Site(shop)
        db, store = sqlite3.connect(":memory:", isolation_level=None), S.F.Store(":memory:")
        names, others, changed = [], [], []
        for i in range(6):
            shop.group[f"I{i}"] = rnd.choice(["Bread", "Food"])
            names.append(shop.put("BUY", f"I{i}", float(rnd.randint(5, 40)), name=f"b{i}", valid_from=day(-9)))
        for turn in range(4):
            for n in rnd.sample(names, 3):
                do = rnd.choice(["rate", "end", "new", "hand"])
                if do == "rate" and n in shop.data:
                    shop.person(n, price_list_rate=float(rnd.randint(5, 40)))
                elif do == "end" and n in shop.data:
                    shop.person(n, valid_upto=day(rnd.randint(-2, 5)))
                elif do in ("new", "hand"):
                    k = f"{do}{turn}{n}"
                    shop.put("BUY" if do == "new" else "SELL", f"I{n[1:2]}", float(rnd.randint(5, 40)), name=k, valid_from=day(-turn))
                    n = k
                changed.append(n)
            extra = random.Random(seed * 100 + turn)
            for _ in range(5):
                who, plist, item = extra.choice(self.WHO), extra.choice(["BUY", "SELL", "WHOLESALE"]), f"I{extra.randint(0, 5)}"
                if private:
                    k = f"p{len(others)}"
                    # half of them a copy of the app's own row, its note and all, as Desk's Duplicate makes it
                    ours = [r for r in shop.at(plist, item) if general(r) and r["note"]]
                    note = ours[0]["note"] if ours and extra.random() < 0.5 else None
                    shop.put(plist, item, 1.11, name=k, valid_from=day(-extra.randint(0, 9)), note=note, **who)
                    others.append(k)
                    changed.append(k)
            S.Service(S.Shop(api), db, today=TODAY).work(Events(changed), store)
            store, changed = S.F.Store(":memory:"), []
        self.assertEqual({(shop.data[k]["price_list_rate"], shop.data[k]["modified_by"]) for k in others}, {(1.11, "person")} if private else set())
        fields = ("price_list", "item_code", "price_list_rate", "valid_from", "valid_upto", "modified_by")
        return api, sorted(tuple(str(r[f]) for f in fields) for r in shop.data.values() if general(r))

    def test_no_private_price_is_received_and_no_figure_moves(self):
        for seed in range(60):
            api, with_them = self.world(seed, True)
            self.assertEqual([r["name"] for r in api.left if not general(r)], [], seed)
            self.assertEqual(with_them, self.world(seed, False)[1], seed)

    def test_no_field_is_asked_for_that_names_anyone(self):
        api, _ = self.world(1, True)
        self.assertEqual(api.asked & {"customer", "supplier", "batch_no", "reference", "*"}, set())

    def test_a_cost_given_a_supplier_is_no_source_any_more(self):
        shop = FakeShop([rule()])
        shop.put("BUY", "A", 10.0, name="b1", valid_from=day(-9))
        shop.put("SELL", "B", 9.5, name="c1", customer="Cafe Lindgren", valid_from=day(-3))
        db = sqlite3.connect(":memory:", isolation_level=None)
        go = lambda *n: S.Service(S.Shop(Site(shop)), db, today=TODAY).work(Events(n), S.F.Store(":memory:"))      # noqa: E731
        go("b1", "c1")
        self.assertEqual((shop.sells("A"), len(shop.at("SELL", "B"))), ("15.00", 1))
        shop.person("b1", supplier="Marlow Foods")
        shop.person("c1", customer=None)                         # made everyone's: a person's price, and kept
        shop.put("BUY", "B", 10.0, name="b2", valid_from=day(-3))
        go("b1", "c1", "b2")
        self.assertEqual((shop.sells("A"), shop.sells("B")), (None, "9.5"))


if __name__ == "__main__":
    unittest.main()
