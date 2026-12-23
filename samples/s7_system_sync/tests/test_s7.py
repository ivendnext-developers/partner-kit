"""Laptop tests of S7, no bench: the sync's logic against an in-memory shop and an in-memory event feed.

    python3 -m unittest discover -s samples/s7_system_sync/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import sync as S  # noqa: E402
from erp import Erp  # noqa: E402

F = S.F


class FakeShop:
    """The Shop's methods, in memory. ``stock`` is only ever changed by a Stock Entry, as in the engine."""
    warehouse = "W"

    def __init__(self):
        self.items, self.prices, self.entries, self.invoices, self.writes = {}, {}, {}, {}, []

    def item(self, code):
        return self.items.get(code)

    def create_item(self, code, name, group):
        self.writes.append(("item", code))
        self.items[code] = {"item_name": name, "item_group": group, "disabled": 0}

    def update_item(self, code, **f):
        self.writes.append(("item", code))
        self.items[code].update(f)

    def item_price(self, code, plist):
        r = self.prices.get((code, plist))
        return {"name": f"{code}/{plist}", "price_list_rate": r} if r is not None else None

    def create_item_price(self, code, plist, rate):
        self.writes.append(("price", code))
        self.prices[(code, plist)] = rate

    def update_item_price(self, name, rate):
        self.writes.append(("price", name))
        code, plist = name.split("/")
        self.prices[(code, plist)] = rate

    def stock_entry_for(self, key):
        return key if key in self.entries else None

    def book_stock(self, key, code, qty, rate):
        self.writes.append(("stock", key))
        self.entries[key] = (code, qty)
        return key

    def bin_qty(self, code):
        q = sum(q for c, q in self.entries.values() if c == code)
        for inv in self.invoices.values():
            if inv["docstatus"] == 1:
                q -= sum(i["qty"] for i in inv["items"] if i["item_code"] == code)
        return float(q)

    def invoice(self, name):
        return self.invoices.get(name)

    def replaced_by(self, name):
        return next((i["name"] for i in self.invoices.values() if i["previous"] == name and i["mode"] == "Order"), None)

    def cancels_of(self, name):
        return [i["name"] for i in self.invoices.values() if i["is_return"] and i["mode"] == "Order" and i["return_against"] == name]

    def invoices_since(self, since):
        return [dict(i, is_return=i["is_return"]) for i in self.invoices.values() if i["docstatus"] == 1 and i["creation"] >= since]

    def sell(self, name, code, qty, price, day="2026-10-04", ret_against=None, mode="Sale", previous=None):
        sign = -1 if ret_against else 1
        self.invoices[name] = {"name": name, "is_return": 1 if ret_against else 0, "return_against": ret_against, "posting_date": day,
                               "customer": "c", "grand_total": sign * qty * price, "docstatus": 1, "mode": mode, "previous": previous, "creation": f"{day} 10:00:{len(self.invoices):02d}",
                               "items": [{"item_code": code, "qty": sign * qty, "amount": sign * qty * price}]}


class FakeFeed:
    """A door-shaped feed over a list of events: oldest not-done first."""

    def __init__(self):
        self.rows = []

    def add(self, event, doc):
        self.rows.append({"id": f"e{len(self.rows):03d}", "event": event, "doc_type": "POS Invoice", "doc_name": doc, "raw_event": "x",
                          "at": "t", "done": 0})

    def events(self, limit=100, page=None):
        todo = [r for r in self.rows if not r["done"]]
        return [dict(r) for r in todo[:limit]], (str(limit) if len(todo) > limit else None), len(todo)

    def backlog(self):
        return sum(1 for r in self.rows if not r["done"])

    def done(self, ids):
        for r in self.rows:
            if r["id"] in ids:
                r["done"] = 1
        return len(ids)

    def failed(self, id_, note):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.erp = Erp(os.path.join(self.tmp.name, "erp.sqlite"))
        self.store = F.Store(os.path.join(self.tmp.name, "sync.sqlite"))
        S.init_state(self.store.db)
        self.shop, self.feed = FakeShop(), FakeFeed()
        self.erp.add_item("A", "Cable", "Accessories")
        self.erp.set_price("A", "RETAIL", 100.0)
        self.erp.move_stock("A", 20, unit_cost=40.0)

    def tearDown(self):
        self.tmp.cleanup()

    def out(self, **k):
        return S.push_out(self.erp, self.store.db, self.shop, **k)

    def inn(self, **k):
        return F.poll(self.feed, self.store, S.make_handler(self.erp, self.shop), **k)


class BookStock(unittest.TestCase):
    def test_a_movement_with_no_cost_lets_the_engine_value_it(self):
        sent = []

        class Api:
            def call(self, method, path, body=None, **k):
                sent.append(body["items"][0])
                return {"data": {"name": "STE-1"}}
        shop = S.Shop(Api(), "Main", "Co")
        shop.book_stock("k1", "A", 5, None)
        shop.book_stock("k2", "A", 5, 40.0)
        self.assertNotIn("basic_rate", sent[0])
        self.assertEqual(sent[1]["basic_rate"], 40.0)


class PriceForEveryone(unittest.TestCase):
    """The ERP's price goes on the price everyone pays, whatever else the item has: the site's answer is by its own filters here."""

    TODAY = datetime.date.today()

    def shop(self, *rows):
        test, self.left, self.writes = self, [], []

        class Api:
            def call(self, method, path, params=None, body=None):
                if method != "GET":
                    test.writes.append((method, path.rsplit("/", 1)[-1], body.get("price_list_rate")))
                    return {"data": {}}
                is_ = {"=": lambda a, b: a == b, "is": lambda a, b: bool(a) == (b == "set")}
                got = [r for r in rows if all(is_[op](r.get(f), v) for f, op, v in json.loads(params["filters"]))]
                test.left += got
                if params.get("order_by") == "valid_from desc":
                    got.sort(key=lambda r: r["valid_from"], reverse=True)
                return {"data": [{f: r.get(f) for f in json.loads(params["fields"])} for r in got]}
        return S.Shop(Api(), "W", "Co")

    def row(self, name, rate, start=-9, end=None, **k):
        day = lambda n: str(self.TODAY + datetime.timedelta(days=n))      # noqa: E731
        return {"name": name, "item_code": "A", "price_list": "Retail", "selling": 1, "uom": "Nos", "packing_unit": 0, "price_list_rate": rate,
                "valid_from": day(start), "valid_upto": None if end is None else day(end), **k}

    def test_a_private_price_first_in_the_list_is_neither_read_nor_written(self):
        private = [self.row("p1", 7.0, -1, customer="Cafe Lindgren"), self.row("p2", 7.2, -2, customer="Cafe Osei"),
                   self.row("p3", 5.0, -1, batch_no="LOT-7"), self.row("p4", 6.0, -1, supplier="Marlow Foods")]
        shop = self.shop(*private, self.row("everyone", 10.0))
        self.assertEqual(shop.item_price("A", "Retail")["name"], "everyone")
        self.assertEqual([r["name"] for r in self.left], ["everyone"])
        self.assertIsNone(self.shop(*private).item_price("A", "Retail"))          # the item has no price for everyone yet: one is made

    def test_the_price_that_sells_today_in_the_items_own_unit(self):
        shop = self.shop(self.row("ended", 8.0, -30, -10), self.row("next week", 12.0, 7), self.row("box", 100.0, -1, uom="Box"),
                         self.row("pack", 9.0, -1, packing_unit=12), self.row("older", 9.5, -20), self.row("now", 10.0, -5))
        self.assertEqual(shop.item_price("A", "Retail")["name"], "now")

    def test_a_weeks_offer_keeps_its_price_and_its_end(self):
        everyday, offer = self.row("everyday", 10.0), self.row("offer", 7.0, -2, 4)
        self.assertEqual(self.shop(offer, everyday).item_price("A", "Retail")["name"], "everyday")
        self.assertEqual(self.shop(offer).item_price("A", "Retail")["name"], "offer")

    def test_the_new_price_goes_on_it(self):
        erp = mock.Mock(item=lambda i: {"deleted": 0}, prices_of=lambda i: [{"price_list": "Retail", "price": 11.0}])
        shop = self.shop(self.row("cafe", 7.0, -1, customer="Cafe Lindgren"), self.row("everyone", 10.0))
        shop.item = lambda code: {"item_name": "A"}
        n = {"prices": 0, "already_there": 0, "skipped_deleted": 0}
        with mock.patch.object(S, "PREFIX", ""):
            S._price(erp, shop, "A|Retail", n)
        self.assertEqual((self.writes, n["prices"]), ([("PUT", "everyone", 11.0)], 1))


class OutTests(Base):
    def test_full_cycle_writes_item_price_stock_once(self):
        n = self.out()
        self.assertEqual((n["items"], n["prices"], n["stock_entries"]), (1, 1, 1))
        self.assertEqual(self.shop.items["PP-SYN-A"]["item_name"], "Cable")
        self.assertEqual(self.shop.prices[("PP-SYN-A", "RETAIL")], 100.0)
        self.assertEqual(self.shop.bin_qty("PP-SYN-A"), 20.0)
        self.assertEqual(self.out()["changes"], 0)          # nothing changed since the cursor: nothing is written

    def test_only_what_changed_since_the_cursor(self):
        self.out()
        self.shop.writes.clear()
        self.erp.set_price("A", "RETAIL", 110.0)
        self.out()
        self.assertEqual(self.shop.writes, [("price", "PP-SYN-A/RETAIL")])

    def test_crash_after_the_write_before_the_cursor_nothing_doubled(self):
        self.erp.move_stock("A", 5, unit_cost=40.0)
        self.erp.move_stock("A", 7, unit_cost=40.0)
        real = S._movement

        def write_then_stop(*a):                             # the write is done, the cursor is not
            real(*a)
            raise SystemExit("stopped after the write, before the cursor")
        with mock.patch.object(S, "_movement", write_then_stop), self.assertRaises(SystemExit):
            self.out()                                       # item, price, first movement written; cursor behind by one
        self.out()                                           # restart
        me = self.erp.identity()
        self.assertEqual(sorted(self.shop.entries), [f"PP-SYNC {me} mv:1", f"PP-SYNC {me} mv:2", f"PP-SYNC {me} mv:3"])
        self.assertEqual(self.shop.bin_qty("PP-SYN-A"), 32.0)
        self.assertEqual(len([w for w in self.shop.writes if w[0] == "stock"]), 3)    # each entry written once
        self.assertEqual(self.erp.on_hand("A"), 32.0)

    def test_a_deleted_item_is_disabled_never_deleted(self):
        self.out()
        self.erp.delete_item("A")
        self.out()
        self.assertEqual(self.shop.items["PP-SYN-A"]["disabled"], 1)
        self.assertIn("PP-SYN-A", self.shop.items)

    def test_an_item_added_and_deleted_before_a_pass_does_not_stall_the_ones_after_it(self):
        """The reviewer's scenario: Z added, priced, stocked, deleted — all before the sync ran — then NEXT added."""
        self.out()
        self.erp.add_item("Z", "gone", "G")
        self.erp.set_price("Z", "RETAIL", 5.0)
        self.erp.move_stock("Z", 3, unit_cost=1.0)
        self.erp.delete_item("Z")
        self.erp.add_item("NEXT", "next", "G")
        n = self.out()
        self.assertEqual(n["skipped_deleted"], 2)
        self.assertIsNotNone(self.shop.item("PP-SYN-NEXT"))
        self.assertIsNone(self.shop.item("PP-SYN-Z"))
        self.assertEqual(S.cursor_of(self.store.db), self.erp.db.execute("select max(seq) from changes").fetchone()[0])

    def test_a_price_before_its_item_stops_the_run_and_the_cursor_stays(self):
        self.erp.db.execute("delete from changes where kind='item'")            # a scrambled feed
        with self.assertRaises(RuntimeError):
            self.out()
        self.assertEqual(S.cursor_of(self.store.db), 0)


class TwoSystems(unittest.TestCase):
    def test_a_second_erp_with_the_same_movement_numbers_is_not_mistaken_for_the_first(self):
        """The scar of the first bench run: a rebuilt ERP restarts its movement ids at 1; a key that held only the id found the earlier
        system's entry and wrote no stock at all."""
        with tempfile.TemporaryDirectory() as tmp:
            shop = FakeShop()
            for n in ("one", "two"):
                erp = Erp(os.path.join(tmp, f"{n}.sqlite"))
                db = F.Store(os.path.join(tmp, f"{n}-sync.sqlite")).db
                S.init_state(db)
                erp.add_item(n.upper(), n, "G")
                erp.move_stock(n.upper(), 5, unit_cost=1.0)
                S.push_out(erp, db, shop)
            self.assertEqual(len(shop.entries), 2)
            self.assertEqual((shop.bin_qty("PP-SYN-ONE"), shop.bin_qty("PP-SYN-TWO")), (5.0, 5.0))


class InTests(Base):
    def setUp(self):
        super().setUp()
        self.out()

    def test_sale_arrives_once_even_if_the_event_is_delivered_twice(self):
        self.shop.sell("S1", "PP-SYN-A", 2, 100.0)
        self.feed.add("sale.booked", "S1")
        self.feed.add("sale.booked", "S1")                   # a second delivery under another event id
        n = self.inn()
        self.assertEqual(n["handled"], 2)
        self.assertEqual(self.erp.db.execute("select count(*) from documents").fetchone()[0], 1)
        self.assertEqual(self.erp.on_hand("A"), 18.0)

    def test_crash_mid_batch_then_restart_nothing_lost_nothing_doubled(self):
        for i in range(5):
            self.shop.sell(f"S{i}", "PP-SYN-A", 1, 100.0)
            self.feed.add("sale.booked", f"S{i}")
        with self.assertRaises(SystemExit):
            self.inn(crash_after=3)
        self.assertEqual(self.feed.backlog(), 5)             # nothing was marked done
        n = self.inn()
        self.assertEqual((n["skipped_seen"], n["handled"], n["backlog"]), (3, 2, 0))
        self.assertEqual(self.erp.db.execute("select count(*) from documents").fetchone()[0], 5)
        self.assertEqual(self.erp.on_hand("A"), 15.0)

    def test_a_return_arrives_once_and_links_to_its_sale(self):
        self.shop.sell("S1", "PP-SYN-A", 2, 100.0)
        self.feed.add("sale.booked", "S1")
        self.shop.sell("R1", "PP-SYN-A", 1, 100.0, ret_against="S1")
        self.feed.add("return.booked", "R1")
        self.inn()
        r = self.erp.document_by_shop("R1")
        self.assertEqual(r["kind"], "return")
        self.assertEqual(r["return_of"], self.erp.document_by_shop("S1")["erp_doc_id"])
        self.assertEqual(self.erp.on_hand("A"), 19.0)        # 20 − 2 + 1
        self.feed.add("return.booked", "R1")
        self.inn()
        self.assertEqual(self.erp.db.execute("select count(*) from documents where kind='return'").fetchone()[0], 1)

    def order_and_all(self):
        """An order of 2, changed to 3, a payment on it, its hand-over; then 1 brought back (named against the order)."""
        for name, qty, mode, previous in (("O1", 2, "Order", None), ("O2", 3, "Order", "O1"), ("P1", 0, "AR-SO", None), ("D1", 3, "Delivery", "O1")):
            self.shop.sell(name, "PP-SYN-A", qty, 100.0, mode=mode, previous=previous)
        self.shop.sell("R1", "PP-SYN-A", 1, 100.0, ret_against="O2", mode="Sale Return", previous="O1")

    def test_an_order_is_one_order_in_the_erp_as_it_was_last_changed(self):
        self.order_and_all()
        for e in ("O1", "O2", "P1", "D1"):
            self.feed.add("sale.booked", e)
        self.feed.add("return.booked", "R1")
        self.assertEqual(self.inn()["handled"], 5)
        docs = self.erp.db.execute("select shop_invoice, cancelled from documents order by 1").fetchall()
        self.assertEqual([tuple(d) for d in docs], [("O1", 1), ("O2", 0), ("R1", 0)])
        self.assertEqual(self.erp.on_hand("A"), 18.0)                                    # 20 - 3 + 1
        self.assertEqual(self.erp.document_by_shop("R1")["return_of"], self.erp.document_by_shop("O2")["erp_doc_id"])

    def test_an_order_whose_event_comes_after_its_changes_is_replaced_already(self):
        self.order_and_all()
        for e in ("O2", "O1"):
            self.feed.add("sale.booked", e)
        self.inn()
        self.assertEqual(self.erp.on_hand("A"), 17.0)

    def test_a_line_cancelled_and_the_rest_changed_after_whichever_event_comes_first(self):
        for names in (("O1", "C1", "O2"), ("O2", "C1", "O1")):
            self.setUp()
            self.shop.sell("O1", "PP-SYN-A", 2, 100.0, mode="Order")
            self.shop.sell("C1", "PP-SYN-A", 1, 100.0, ret_against="O1", mode="Order")
            self.shop.sell("O2", "PP-SYN-A", 3, 100.0, mode="Order", previous="O1")
            for n in names:
                self.feed.add("return.booked" if n == "C1" else "sale.booked", n)
            self.inn()
            self.assertEqual(self.erp.on_hand("A"), 17.0, names)

    def test_an_order_cancelled_at_the_till_is_a_return_of_it(self):
        self.shop.sell("O1", "PP-SYN-A", 2, 100.0, mode="Order")
        self.shop.sell("C1", "PP-SYN-A", 2, 100.0, ret_against="O1", mode="Order")
        self.feed.add("sale.booked", "O1")
        self.feed.add("return.booked", "C1")
        self.inn()
        self.assertEqual(self.erp.on_hand("A"), 20.0)

    def test_the_invoice_is_read_with_its_mode_and_the_order_it_replaces(self):
        asked = []

        class Api:
            def call(self, method, path, params=None, body=None):
                if params is None:
                    return {"data": {"name": "O2", "is_return": 0, "posting_date": "d", "grand_total": 1, "docstatus": 1, "creation": "c",
                                     "transaction_mode": "Order", "custom_pos_recall_reference": "O1", "items": []}}
                asked.append(json.loads(params["filters"]))
                return {"data": [{"name": "X"}]}
        shop = S.Shop(Api(), "W", "Co")
        self.assertEqual([shop.invoice("O2")[k] for k in ("mode", "previous")], ["Order", "O1"])
        self.assertEqual((shop.replaced_by("O1"), shop.cancels_of("O1")), ("X", ["X"]))
        self.assertIn(["custom_pos_recall_reference", "=", "O1"], asked[0])
        self.assertIn(["is_return", "=", 0], asked[0])
        self.assertIn(["return_against", "=", "O1"], asked[1])
        self.assertTrue(all(["transaction_mode", "=", "Order"] in f for f in asked))

    def test_the_nights_report_asks_for_no_hand_over_and_leaves_a_replaced_order_out(self):
        asked = []

        class Api:
            def call(self, method, path, params=None, body=None):
                asked.append(json.loads(params["filters"]))
                row = {"is_return": 0, "return_against": None, "grand_total": 1, "transaction_mode": "Order", S.PREVIOUS: None}
                return {"data": [{**row, "name": "O1"}, {**row, "name": "O2", S.PREVIOUS: "O1"}, {**row, "name": "S1", "transaction_mode": "Sale"},
                                 {**row, "name": "R1", "is_return": 1, "transaction_mode": "Sale Return", S.PREVIOUS: "S1", "return_against": "S1"},
                                 {**row, "name": "C1", "is_return": 1, "return_against": "O1"}]}
        got = S.Shop(Api(), "W", "Co").invoices_since("2026-10-04")
        self.assertEqual([r["name"] for r in got], ["O2", "S1", "R1"])
        self.assertIn(["transaction_mode", "not in", ["Delivery", "AR-SO", "AR / Advance Payment", "Quotation"]], asked[0])

    def test_a_cancelled_sale_is_no_longer_a_sale(self):
        self.shop.sell("S1", "PP-SYN-A", 2, 100.0)
        self.feed.add("sale.booked", "S1")
        self.inn()
        self.shop.invoices["S1"]["docstatus"] = 2
        self.feed.add("sale.cancelled", "S1")
        self.inn()
        self.assertEqual(self.erp.on_hand("A"), 20.0)

    def test_identity_map_pairs_both_ways(self):
        self.shop.sell("S1", "PP-SYN-A", 1, 100.0)
        self.feed.add("sale.booked", "S1")
        self.inn()
        m = dict(((k, e), s) for k, e, s in self.store.db.execute("select kind, erp_id, shop_name from id_map"))
        self.assertEqual(m[("item", "A")], "PP-SYN-A")
        self.assertEqual(m[("document", self.erp.document_by_shop("S1")["erp_doc_id"])], "S1")


class ReconcileTests(Base):
    def setUp(self):
        super().setUp()
        self.out()
        for i in range(3):
            self.shop.sell(f"S{i}", "PP-SYN-A", 1, 100.0)
            self.feed.add("sale.booked", f"S{i}")
        self.inn()
        self.since = "2026-10-04 00:00:00"

    def rec(self, queued=None):
        return S.reconcile(self.erp, self.store.db, self.shop, self.since, queued)

    def test_clean_when_both_sides_agree(self):
        r = self.rec()
        self.assertTrue(r["clean"], r["differences"])
        self.assertEqual((r["shop_documents"], r["erp_documents"]), (3, 3))

    def test_a_lost_sale_is_named(self):
        self.erp.db.execute("delete from documents where shop_invoice='S1'")
        self.erp.db.execute("delete from lines where erp_doc_id not in (select erp_doc_id from documents)")
        names = [d.get("name") for d in self.rec()["differences"] if d["what"].startswith("booked in the shop")]
        self.assertEqual(names, ["S1"])

    def test_a_wrong_total_is_named_with_both_figures(self):
        self.erp.db.execute("update documents set grand_total=99 where shop_invoice='S2'")
        d = [x for x in self.rec()["differences"] if x["what"] == "total differs"]
        self.assertEqual((d[0]["name"], d[0]["shop_total"], d[0]["erp_total"]), ("S2", 100.0, 99.0))

    def test_stock_that_differs_is_named_and_nothing_is_fixed(self):
        self.shop.entries["by hand"] = ("PP-SYN-A", 4)           # a stock entry made by hand in the shop
        before = (self.erp.on_hand("A"), dict(self.shop.entries))
        d = [x for x in self.rec()["differences"] if x["what"] == "stock on hand differs"]
        self.assertEqual((d[0]["shop"], d[0]["erp"]), (21.0, 17.0))
        self.assertEqual(before, (self.erp.on_hand("A"), dict(self.shop.entries)))   # the report changed nothing

    def test_an_item_the_erp_has_and_the_sync_never_pushed_is_named(self):
        self.erp.add_item("LATE", "late", "G")
        d = [x for x in self.rec()["differences"] if x["what"].startswith("item in the ERP, never pushed")]
        self.assertEqual([x["name"] for x in d], ["PP-SYN-LATE"])

    def test_a_queued_event_is_not_a_difference(self):
        self.shop.sell("S9", "PP-SYN-A", 1, 100.0)
        r = self.rec({"S9"})
        self.assertEqual(r["still_queued"], ["S9"])
        self.assertFalse([d for d in r["differences"] if d.get("name") == "S9"])


if __name__ == "__main__":
    unittest.main()
