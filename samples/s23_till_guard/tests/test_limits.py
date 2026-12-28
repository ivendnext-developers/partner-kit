"""S23's *Limit per customer* (1.8.0): what a customer has bought already (``guard.held``), the refusal and its words
(``guard.over_limit``), and the service's reads. Each kind of till sale is written as the till books it on iVendNext POS (the
documents of our test bench): an order is one document, its hand-over a second, a changed order a new one beside the old.

    python3 -m unittest discover -s samples/s23_till_guard/tests -p 'test_*.py'
"""

import json
import sys
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "service"), str(HERE)]
import app  # noqa: E402
import guard  # noqa: E402
from test_guard import SETTINGS, context, line  # noqa: E402
from test_service import CHECK, ONE, REAL, Clock, Reader, at, call, raw_of, signed  # noqa: E402

DAY = "2026-12-24"
UNITS = {c: ("Nos", {"Nos": 1.0, "Case": 12.0, "Pair": 2.0}) for c in ("FRYER", "KETTLE", "COLA", "TEE-S", "TEE-M", "BREAD")}


def before(n):
    return guard.day_before(DAY, n)


def limits(*items, most=1, days=3, **k):
    return guard.limits_of([{"name": k.get("name", "Weekend offer"), "most": most, "days": days, "together": k.get("together", 0),
                             "from_date": k.get("start"), "to_date": k.get("end"), "item_code": c} for c in items or ("FRYER",)])


# the till's documents, by the listed items' lines and by the customer's orders
def doc(name, mode, qty, day=0, item="FRYER", **head):
    return {"name": name, "posting_date": before(day), "transaction_mode": mode, "custom_deliver_against": None, "return_against": None,
            "line_name": f"{name}-{item}", "line_item_code": item, "line_stock_qty": qty, **head}


def order(name, qty, day=0, was=None, **k):
    """An order; ``was``: ``(the order it replaces, the day of that one)``."""
    row = doc(name, "Order", qty, day, **k)
    row["placed"] = {"name": name, "posting_date": before(day), "custom_pos_recall_reference": was[0] if was else None,
                     "from_mode": (was[2] if len(was) > 2 else "Order") if was else None}
    return row


def hand_over(name, of, qty, day=0, **k):
    return doc(name, "Delivery", qty, day, custom_deliver_against=of, **k)


def back(name, of, qty, day=0, mode="Sale Return", **k):
    return doc(name, mode, -qty, day, return_against=of, **k)


def bought(rows, start=2, changes=""):
    """The units that count, of the documents dated ``start`` days ago or later, as the service reads them."""
    rows = [r for r in rows if r["posting_date"] >= before(start)]
    placed = {r["name"]: r["placed"] for r in rows if "placed" in r}
    return sum(r["line_stock_qty"] for r in guard.held([{k: v for k, v in r.items() if k != "placed"} for r in rows], placed, before(start), changes)[0])


class Held(unittest.TestCase):
    """What counts, kind by kind; the days are three: today and the two before."""

    def test_sales_add_up_and_what_comes_back_is_taken_off(self):
        self.assertEqual(bought([]), 0)
        self.assertEqual(bought([doc("1", "Sale", 2, 2), doc("2", "Sale", 3, 1), back("3", "2", 1)]), 4)

    def test_a_sale_before_the_days_does_not_count_nor_what_comes_back_of_it(self):
        self.assertEqual(bought([doc("1", "Sale", 2, 3), back("2", "1", 2), doc("3", "Sale", 1)]), 1)

    def test_a_piece_brought_back_with_no_receipt_comes_off(self):
        """The till books it as a sale with quantities below zero, and it names no sale."""
        self.assertEqual(bought([doc("1", "Sale", 2, 1), doc("2", "Sale", -1)]), 1)

    def test_a_hand_over_is_not_a_second_sale(self):
        self.assertEqual(bought([doc("1", "Sale", 2, 1), hand_over("2", "1", 2)]), 2)
        self.assertEqual(bought([order("1", 3, 2), hand_over("2", "1", 2, 1), hand_over("3", "1", 1)]), 3)

    def test_an_order_counts_on_the_day_it_was_placed_not_when_it_is_handed_over(self):
        self.assertEqual(bought([order("1", 2, 5), hand_over("2", "1", 2)]), 0)
        self.assertEqual(bought([order("1", 2, 5), hand_over("2", "1", 2), back("3", "1", 1)]), 0)

    def test_what_is_brought_back_after_a_hand_over_is_taken_off_once(self):
        """The till books it against the order, or the sale paid earlier, never against the hand-over."""
        self.assertEqual(bought([order("1", 2, 1), hand_over("2", "1", 2), back("3", "1", 2)]), 0)
        self.assertEqual(bought([doc("1", "Sale", 2, 1), hand_over("2", "1", 2), back("3", "1", 1)]), 1)

    def test_a_changed_order_counts_as_it_stands(self):
        self.assertEqual(bought([order("1", 3, 1), order("2", 2, 0, ("1", 1))]), 2)
        self.assertEqual(bought([order("1", 2, 1), order("2", 3, 1, ("1", 1)), order("3", 1, 0, ("2", 1))]), 1)

    def test_an_order_placed_before_the_days_and_changed_today_does_not_count(self):
        self.assertEqual(bought([order("1", 3, 5), order("2", 2, 0, ("1", 5))]), 0)
        self.assertEqual(bought([order("1", 3, 5), order("2", 2, 1, ("1", 5)), order("3", 1, 0, ("2", 1))]), 0)     # changed twice
        self.assertEqual(bought([order("1", 3, 5), order("2", 2, 1, ("1", 5)), hand_over("3", "2", 2)]), 0)

    def test_an_order_partly_handed_over_and_then_changed(self):
        """The change keeps only what was not handed over yet: those goods stand nowhere else."""
        rows = [order("1", 3, 1), hand_over("2", "1", 1, 1), order("3", 2, 0, ("1", 1))]
        self.assertEqual(bought(rows), 3)
        self.assertEqual(bought(rows + [back("4", "1", 1)]), 2)                    # and that piece brought back
        self.assertEqual(bought([order("1", 3, 5), *rows[1:2], order("3", 2, 0, ("1", 5))]), 0)

    def test_a_canceled_order_holds_nothing_and_a_canceled_line_is_not_taken_off_twice(self):
        self.assertEqual(bought([order("1", 2, 1), back("2", "1", 2, mode="Order")]), 0)
        self.assertEqual(bought([order("1", 3, 2), order("2", 2, 1, ("1", 2)), back("3", "2", 2, mode="Order")]), 0)
        self.assertEqual(bought([order("1", 3, 2), back("2", "1", 1, 1, mode="Order"), order("3", 3, 0, ("1", 2))]), 3)

    def test_a_quotation_sells_nothing_and_the_order_made_from_it_counts_on_its_own_day(self):
        self.assertEqual(bought([doc("1", "Quotation", 2)]), 0)
        self.assertEqual(bought([doc("1", "Quotation", 2, 1), order("2", 2, 0, ("1", 1, "Quotation"))]), 2)
        self.assertEqual(bought([order("2", 2, 0, ("1", 9, "Quotation"))]), 2)

    def test_the_order_that_a_change_names_is_left_out_with_what_was_canceled_on_it(self):
        self.assertEqual(bought([doc("9", "Sale", 1, 1), order("1", 3, 1), back("2", "1", 1, mode="Order")], changes="1"), 1)
        self.assertEqual(bought([order("1", 3, 1), hand_over("2", "1", 1)], changes="1"), 1)
        self.assertEqual(bought([order("1", 3, 1)], changes="7"), 3)


def over(lines, lims=None, rows=(), units=UNITS, **ctx):
    rows, c = list(rows), dict(context(lines), **ctx)
    out = guard.over_limit(c, lims or limits(), DAY, units, [{k: v for k, v in r.items() if k != "placed"} for r in rows], [r["placed"] for r in rows if "placed" in r])
    return out["reason"] if out else ""


def item(code, qty=1, uom="Nos", name=None, n=1):
    return dict(line(n, code, qty), uom=uom, item_name=name or code)


F = "Air Fryer 4 L"


class OverTheLimit(unittest.TestCase):
    def test_up_to_the_most_is_allowed_and_one_more_is_refused_in_words(self):
        one = [doc("1", "Sale", 1, 1)]
        self.assertEqual(over([item("FRYER")]), "")
        self.assertEqual(over([item("FRYER", name=F)], rows=one), "Air Fryer 4 L: 1 per customer in 3 days, and this customer has bought 1. Take 1 off.")
        self.assertEqual(over([item("FRYER", 2, name=F)]), "Air Fryer 4 L: 1 per customer. Take 1 off.")
        self.assertEqual(over([item("FRYER", name=F)], limits(days=1), [doc("1", "Sale", 1)]), "Air Fryer 4 L: 1 per customer a day, and this customer has bought 1 today. Take 1 off.")
        self.assertEqual(over([item("BREAD", 9)], rows=one), "")

    def test_a_price_does_not_matter_and_the_lines_of_an_item_add_up(self):
        self.assertIn("Take 1 off.", over([dict(item("FRYER"), rate_minor=0), item("FRYER", n=2)]))

    def test_it_never_asks_for_more_off_than_the_sale_holds(self):
        self.assertIn("has bought 3. Take 1 off.", over([item("FRYER")], rows=[doc("1", "Sale", 3)]))

    def test_the_days_and_the_offers_own_dates(self):
        old = [doc("1", "Sale", 1, 2)]
        self.assertTrue(over([item("FRYER")], limits(days=3), old))
        self.assertEqual(over([item("FRYER")], limits(days=2), old), "")
        self.assertEqual(over([item("FRYER")], limits(days=3, start=before(1)), old), "")           # bought the day before From
        self.assertTrue(over([item("FRYER")], limits(days=3, start=before(2)), old))
        for k in ({"start": guard.day_before(DAY, -1)}, {"end": before(1)}):
            self.assertEqual(over([item("FRYER", 9)], limits(**k)), "")
        self.assertTrue(over([item("FRYER", 9)], limits(start=DAY, end=DAY)))

    def test_several_items_over(self):
        self.assertEqual(over([item("FRYER", 2, name=F), item("KETTLE", 3, name="Kettle 1.7 L", n=2), item("COLA", 1, n=3)], limits("FRYER", "KETTLE", "COLA")),
                         "Over the limit per customer. Take off: Air Fryer 4 L (1), Kettle 1.7 L (2).")
        many = [f"I{n}" for n in range(9)]
        said = over([item(c, 2, name=f"A rather long item name {c}", n=n) for n, c in enumerate(many)], limits(*many), units={c: ("Nos", {"Nos": 1.0}) for c in many})
        self.assertRegex(said, r"^Over the limit per customer\. Take off: .* \(1\) and [1-9] more\.$")
        self.assertLessEqual(len(said), 140)

    def test_all_the_items_together(self):
        lims = limits("FRYER", "KETTLE", most=6, together=1)
        rows = [doc("1", "Sale", 3, 1), doc("2", "Sale", 1, 1, item="KETTLE")]
        self.assertEqual(over([item("FRYER", name=F), item("KETTLE", 3, name="Kettle 1.7 L", n=2)], lims, rows),
                         "Weekend offer: 6 per customer in 3 days, and this customer has bought 4. Take 2 off: Air Fryer 4 L, Kettle 1.7 L.")
        self.assertEqual(over([item("FRYER"), item("KETTLE", n=2)], lims, rows), "")

    def test_a_case_counts_what_it_holds(self):
        cola = lambda q, u="Case": [item("COLA", q, u, "Cola 33 cl")]       # noqa: E731
        self.assertEqual(over(cola(1), limits("COLA", most=6)), "Cola 33 cl: 6 per customer, and a Case holds 12. Take 1 Case off and ring up to 6 singly.")
        self.assertEqual(over(cola(1), limits("COLA", most=6), [doc("1", "Sale", 6, item="COLA")]),
                         "Cola 33 cl: 6 per customer in 3 days, and this customer has bought 6, and a Case holds 12. Take 1 Case off.")
        self.assertEqual(over(cola(3), limits("COLA", most=24)), "Cola 33 cl: 24 per customer, and a Case holds 12. Take 1 Case off.")
        self.assertEqual(over(cola(1), limits("COLA", most=12)), "")
        self.assertEqual(over(cola(1) + [item("COLA", 2, n=2)], limits("COLA", most=12)), "Cola 33 cl: 12 per customer. Take 2 off.")
        self.assertEqual(over(cola(1) + [item("COLA", 4, n=2)], limits("COLA", most=2)), "Cola 33 cl: 2 per customer, and a Case holds 12. Take 1 Case and 2 off.")
        self.assertEqual(over(cola(2) + [item("COLA", 1, n=2)], limits("COLA", most=11)), "Cola 33 cl: 11 per customer, and a Case holds 12. Take 2 Case off.")
        self.assertEqual(over(cola(1) + cola(2, "Pair"), limits("COLA", most=1)), "Cola 33 cl: 1 per customer. Take 15 off.")            # cases of two sizes

    def test_a_unit_the_item_does_not_have_is_never_guessed(self):
        with self.assertRaises(ValueError):
            over([item("FRYER", 1, "Pallet")])

    def test_a_style_covers_its_sizes_as_one_item(self):
        lims = guard.with_sizes(limits("TEE"), [{"name": "TEE-S", "variant_of": "TEE"}, {"name": "TEE-M", "variant_of": "TEE"}, {"name": "X", "variant_of": "OTHER"}])
        self.assertEqual(over([item("TEE-M")], lims, [doc("1", "Sale", 1, item="TEE-S")]), "TEE-M: 1 per customer in 3 days, and this customer has bought 1 of this style. Take 1 off.")
        self.assertTrue(over([item("TEE-M"), item("TEE-S", n=2)], lims))
        self.assertEqual(over([item("TEE-M")], lims), "")

    def test_two_limits_on_one_item_are_each_judged(self):
        lims = limits(most=5, days=30, name="Month") + limits(most=2, days=1, name="Day")
        self.assertIn("2 per customer", over([item("FRYER", 3)], lims))
        self.assertIn("5 per customer in 30 days, and this customer has bought 5.", over([item("FRYER")], lims, [doc("1", "Sale", 5, 9)]))
        self.assertIn("FRYER (4), KETTLE (1)", over([item("FRYER", 6), item("KETTLE", 2, n=2)], lims + limits("KETTLE")))             # the one that takes more off

    def test_a_swap_in_one_basket_and_a_piece_brought_back_beside_a_new_one(self):
        held = [doc("1", "Sale", 1, 1)]
        self.assertEqual(over([item("FRYER", -1), item("FRYER", n=2)], rows=held, stage="return"), "")
        self.assertTrue(over([item("FRYER", -1), item("FRYER", 2, n=2)], rows=held))
        self.assertTrue(over([item("FRYER", -3), item("FRYER", 2, n=2)]))              # never below nothing: it opens no room
        self.assertTrue(over([item("FRYER", 2)], rows=[doc("1", "Sale", -5)]))

    def test_an_exchange_gives_back_what_the_count_holds(self):
        """From release 27.1.0 the till sends the lines coming back and the sale they come from."""
        swap = lambda inv, q=-1: {"exchange_of": {"invoice": inv, "lines": [item("FRYER", q)]}}     # noqa: E731
        held = [doc("1", "Sale", 1, 1)]
        self.assertEqual(over([item("FRYER")], rows=held, **swap("1")), "")
        self.assertTrue(over([item("FRYER", 2)], rows=held, **swap("1")))
        self.assertTrue(over([item("FRYER")], rows=held, **swap("7")))                  # bought before the days: nothing back
        self.assertTrue(over([item("FRYER")], rows=held))                               # release 26.12.0 does not say it
        self.assertEqual(over([item("FRYER")], rows=[order("1", 1, 1), hand_over("2", "1", 1)], **swap("2")), "")      # named by its hand-over
        self.assertTrue(over([item("FRYER")], rows=[order("1", 1, 5), hand_over("2", "1", 1), doc("3", "Sale", 1)][1:], **swap("2")))
        self.assertEqual(over([item("FRYER")], rows=[order("1", 1, 1), hand_over("2", "1", 1, 1), order("3", 1, 0, ("1", 1), item="KETTLE")], **swap("2")), "")

    def test_a_changed_order_is_judged_without_itself(self):
        placed = [order("1", 2, 1)]
        self.assertEqual(over([item("FRYER", 2)], limits(most=2), placed, changes_order="1"), "")
        self.assertTrue(over([item("FRYER", 3)], limits(most=2), placed, changes_order="1"))
        self.assertTrue(over([item("FRYER", 2)], limits(most=2), [order("1", 1, 1), doc("2", "Sale", 1)], changes_order="1"))
        self.assertEqual(over([item("FRYER", 3)], limits(most=2), [], changes_order="1"), "")       # placed before the days
        self.assertEqual(over([item("FRYER", 3)], limits(most=2), [order("2", 2, 1, ("1", 5))], changes_order="2"), "")

    def test_items_of_two_limits_are_named_as_they_were_rung(self):
        lims = limits("KETTLE", name="A limit") + limits("FRYER", name="B limit")
        self.assertEqual(over([item("FRYER", 2), item("KETTLE", 2, n=2)], lims), "Over the limit per customer. Take off: FRYER (1), KETTLE (1).")

    def test_one_who_is_over_already_may_swap_like_for_like_and_nothing_more(self):
        """Head office set the limit, or lowered it, after they bought; or their sale was rung offline."""
        six, swap = [doc("1", "Sale", 6, 1)], {"exchange_of": {"invoice": "1", "lines": [item("FRYER", -1)]}}
        two = limits(most=2, days=7)
        self.assertEqual(over([item("FRYER")], two, six, **swap), "")
        self.assertEqual(over([item("FRYER", 2)], two, six, **swap), "FRYER: 2 per customer in 7 days, and this customer has bought 5. Take 1 off.")
        self.assertEqual(over([item("FRYER")], two, six), "FRYER: 2 per customer in 7 days, and this customer has bought 6. Take 1 off.")
        self.assertEqual(over([item("FRYER", -1), item("FRYER", n=2)], two, six), "")                       # the same with no receipt
        self.assertTrue(over([item("FRYER")], two, [doc("9", "Sale", 6, 9), doc("2", "Sale", 2)], exchange_of={"invoice": "9", "lines": [item("FRYER", -1)]}))

    def test_an_order_over_the_limit_already_may_be_changed_but_never_raised(self):
        three = [order("1", 3, 1)]
        for qty, want in ((3, False), (2, False), (4, True)):
            self.assertEqual(bool(over([item("FRYER", qty)], rows=three, changes_order="1")), want, qty)
        part = three + [hand_over("2", "1", 1), back("3", "1", 1, mode="Order")]                               # 1 collected, 1 canceled, 1 waiting
        self.assertEqual(over([item("FRYER", 1)], rows=part, changes_order="1"), "")
        self.assertTrue(over([item("FRYER", 2)], rows=part, changes_order="1"))

    def test_two_items_of_one_name_are_both_said(self):
        self.assertEqual(over([item("FRYER", 2, name="Tee"), item("KETTLE", 3, name="Tee", n=2)], limits("FRYER", "KETTLE")),
                         "Over the limit per customer. Take off: Tee (1), Tee (2).")

    def test_the_days_left_blank_are_the_whole_offer(self):
        """The natural way to fill the form in: the offer's dates, and one per customer."""
        offer = limits(days=0, start=before(2), end=DAY)
        self.assertEqual(over([item("FRYER")], offer, [doc("1", "Sale", 1, 2)]), "FRYER: 1 per customer on this offer, and this customer has bought 1. Take 1 off.")
        self.assertEqual(over([item("FRYER")], offer, [doc("1", "Sale", 1, 3)]), "")
        self.assertEqual(over([item("FRYER")], limits(days=None), [doc("1", "Sale", 1, 1)]), "")                # no dates: today alone
        self.assertIn(" a day, and this customer has bought 1 today.", over([item("FRYER")], limits(days=None), [doc("1", "Sale", 1)]))

    def test_a_limit_with_no_most_or_a_very_long_look_back(self):
        self.assertEqual(limits(most=0), [])
        self.assertTrue(over([item("FRYER")], limits(days=10 ** 9), [doc("1", "Sale", 1, 900)]))               # *ever*

    def test_every_sentence_is_plain_and_at_most_140(self):
        long, rows = "W<b>" * 60, [doc("1", "Sale", 123.456, 1)]
        for lines in ([item("FRYER", 999, name=long)], [item("FRYER", 9, "Case", long)]):
            for lims in (limits(name=long, most=1.5), limits(name=long, together=1, days=365), limits(days=1)):
                for r in (rows, []):
                    said = over(lines, lims, r)
                    self.assertTrue(0 < len(said) <= 140 and "<" not in said, said)
                    self.assertRegex(said, r"Take [\d.]+( Case)? off")


class Site:
    """The reads' stand-in: one site, its limits, sales and clock; what was asked is noted, and each read can be slow or fail."""

    def __init__(self):
        self.asked, self.down, self.slow, self.rows, self.not_updated, self.today = [], set(), {}, [], False, DAY
        self.limits = [{"name": "Weekend offer", "most": 1, "days": 3, "together": 0, "from_date": None, "to_date": None, "item_code": "FRYER"}]
        self.sizes = []

    def reads(self):
        def read(name, answer):
            def run(url, key, *a):
                self.asked.append((name, a[:-1]))
                time.sleep(self.slow.get(name, 0))
                if name in self.down:
                    raise app.ShopUnreadable("down")
                return answer(*a[:-1])
            return run
        def limits(prefix):
            if self.not_updated:
                raise app.ShopUnreadable("the shop answered 403")
            return self.limits
        return {"limits": read("limits", limits), "updated": read("updated", lambda p: not self.not_updated), "day": read("day", lambda: self.today),
                "sizes": read("sizes", lambda items: self.sizes), "units": read("units", lambda items: {i: UNITS[i] for i in items if i in UNITS}),
                "sales": read("sales", lambda who, items, since: [{k: v for k, v in r.items() if k != "placed"} for r in self.rows if r["posting_date"] >= since and r["line_item_code"] in items]),
                "orders": read("orders", lambda who, since: [r["placed"] for r in self.rows if "placed" in r and r["posting_date"] >= since])}

    def names(self):
        return [n for n, _ in self.asked]


class TheService(unittest.TestCase):
    def setUp(self):
        self.site, self.clock, self.walk_down = Site(), Clock(), False
        self.reader = Reader({"https://shop.example": dict(SETTINGS, approval_from=0)})
        self.start()

    def start(self, conf=ONE, clock=None):
        self.svc = app.Service(conf, reader=self.reader, clock=clock or self.clock, walk=self.walk, reads=self.site.reads(), now=lambda: at(DAY + "T12:00"),
                               zone=lambda *a: "", prices=lambda *a: self.price_rows)
        self.price_rows = []

    def walk(self, *a):
        if self.walk_down:
            raise app.ShopUnreadable("down")
        return "Walk-in", ""

    def check(self, lines=None, path="/tgr/check", **over):
        raw = raw_of("check/1", dict(context(lines or [item("FRYER")]), **over))
        return call(self.svc, path, raw, signed(raw, CHECK))

    def verdict(self, *a, **k):
        code, out = self.check(*a, **k)
        return out.get("verdict") or code

    def test_a_customer_at_the_limit_is_refused_and_another_is_not(self):
        self.site.rows = [doc("1", "Sale", 1, 1)]
        self.assertEqual(self.check()[1], {"verdict": "refuse", "reason": "FRYER: 1 per customer in 3 days, and this customer has bought 1. Take 1 off."})
        self.site.rows = []
        self.assertEqual(self.verdict(), "allow")

    def test_a_limit_is_held_with_no_settings_saved_yet(self):
        self.reader = lambda *a: None
        self.start()
        self.site.rows = [doc("1", "Sale", 1, 1)]
        self.assertEqual(self.verdict(), "refuse")
        self.site.rows = []
        self.assertEqual(self.verdict(), "allow")

    def test_the_sales_are_asked_by_customer_listed_items_and_first_day(self):
        self.site.limits = [dict(self.site.limits[0], item_code=c) for c in ("FRYER", "KETTLE")]
        self.check()
        self.assertIn(("sales", ("CUST-1", ["FRYER"], before(2))), self.site.asked)       # the other listed item is not asked for
        self.assertIn(("orders", ("CUST-1", before(2))), self.site.asked)

    def test_together_asks_for_every_listed_item(self):
        self.site.limits = [dict(self.site.limits[0], item_code=c, together=1, from_date=before(1)) for c in ("FRYER", "KETTLE")]
        self.check()
        self.assertIn(("sales", ("CUST-1", ["FRYER", "KETTLE"], before(1))), self.site.asked)

    def test_a_sale_with_no_listed_item_reads_nothing_more(self):
        self.assertEqual(self.verdict([item("BREAD", 9)]), "allow")
        self.assertEqual(sorted(self.site.names()), ["limits", "sizes", "updated"])
        self.check([item("BREAD", 9)])
        self.assertEqual(len(self.site.asked), 3)                       # and the limits are kept a minute
        self.clock.t += app.SETTINGS_TTL + 1
        self.check([item("BREAD", 9)])
        self.assertEqual(len(self.site.asked), 6)

    def test_a_site_that_has_not_updated_has_no_limits_and_no_sale_is_flagged(self):
        self.site.not_updated = True
        for _ in range(2):
            self.assertEqual(self.check([item("FRYER", 9)]), (200, {"verdict": "allow"}))
            self.clock.t += app.SETTINGS_TTL + 1
        self.assertEqual(sorted(set(self.site.names())), ["limits", "updated"])

    def test_limits_that_an_updated_site_refuses_are_unread_never_none(self):
        self.site.down = {"limits"}
        self.assertEqual(self.check()[0], 503)

    def test_limits_that_were_read_count_though_the_other_question_failed(self):
        self.site.down = {"updated"}
        self.assertEqual(self.verdict([item("FRYER", 2)]), "refuse")

    def test_the_last_limits_stand_in_for_ten_minutes(self):
        self.check()
        self.site.down = {"limits", "updated"}
        self.clock.t += app.SETTINGS_TTL + 1
        self.assertEqual(self.verdict([item("FRYER", 2)]), "refuse")
        self.clock.t += app.SETTINGS_STALE
        self.reader.by_url = {"https://shop.example": dict(SETTINGS, approval_from=0)}
        self.assertEqual(self.check([item("FRYER", 2)])[0], 503)

    def test_a_walk_in_is_held_to_it_on_each_sale_alone(self):
        self.site.rows = [doc("1", "Sale", 1, 1)]
        for who in ("Walk-in", None, ""):
            self.assertEqual(self.verdict(customer=who), "allow")
            self.assertEqual(self.check([item("FRYER", 2)], customer=who)[1]["reason"], "FRYER: 1 per customer. Take 1 off.")
        self.assertNotIn("sales", self.site.names())

    def test_a_walk_in_that_cannot_be_known_is_not_judged(self):
        """Or the walk-ins' own sales would be added up as one person's."""
        self.walk_down = True
        self.assertEqual(self.check([item("FRYER", 9)])[0], 503)
        self.assertNotIn("sales", self.site.names())

    def test_what_cannot_be_read_is_never_a_refusal_and_the_other_rules_still_answer(self):
        for part in ("day", "units", "sales", "orders", "sizes"):
            self.site.down = {part}
            self.start()
            self.assertEqual(self.check([item("FRYER", 9)])[0], 503, part)
            self.assertEqual(self.verdict([dict(item("FRYER"), rate_minor=1)]), "refuse", part)          # the placeholder price
        self.reader.by_url = {"https://shop.example": dict(SETTINGS, approval_from=10)}
        self.start()
        self.assertEqual(self.check([item("FRYER", 1)])[1], {"verdict": "approve", "reason": "The sale is 10.00 AED or more. Its limit per customer could not be checked. "
                                                                                            "It needs a manager's approval."})

    def test_an_item_the_site_does_not_show_is_not_judged(self):
        self.site.limits[0]["item_code"] = "GONE"
        self.assertEqual(self.check([item("GONE")])[0], 503)

    def test_a_slow_site_is_answered_from_the_last_limits(self):
        """The site takes longer than a read may: the limits read before stand in while there is time to answer (1.7.0's settings did)."""
        self.start(clock=time.monotonic)
        self.check()

        def late(url, key, *a):
            time.sleep(min(a[-1], 3))                                   # a read gives up at the time it was given
            raise app.ShopUnreadable("timed out")
        self.svc.reads.update(limits=late, updated=late)
        self.svc.limits_cache["-"] = (self.svc.limits_cache["-"][0] - app.SETTINGS_TTL - 1, self.svc.limits_cache["-"][1])
        self.assertEqual(self.check([item("BREAD")]), (200, {"verdict": "allow"}))
        self.assertEqual(self.verdict([item("FRYER", 2)]), "refuse")

    def test_every_read_slow_at_once_still_answers_inside_the_tills_time(self):
        self.site.rows = [doc("1", "Sale", 1, 1)]
        self.site.slow = dict.fromkeys(app.READS, 0.9)
        self.start(clock=time.monotonic)
        t0 = time.monotonic()
        code, _ = self.check([item("FRYER", 9)])
        self.assertEqual(code, 503)
        self.assertLess(time.monotonic() - t0, 2.6)

    def test_the_order_of_the_answers(self):
        self.site.rows = [doc("1", "Sale", 1, 1)]
        self.reader.by_url = {"https://shop.example": dict(SETTINGS, approval_from=1, walk_in_question="Walk-in?")}
        self.assertEqual(self.verdict([dict(item("FRYER"), rate_minor=1)]), "refuse")
        self.assertNotIn("sales", self.site.names())                    # a refusal of the settings needs nothing read
        self.assertIn("per customer", self.check()[1]["reason"])        # then the limit, before the approval
        self.site.rows = []
        self.assertEqual(self.verdict(), "approve")

    def test_a_changed_order_on_a_till_that_does_not_name_it_is_not_judged(self):
        self.site.rows = [order("1", 1, 1)]
        self.assertEqual(self.verdict(sale_ref="foc-1a2b"), "allow")                          # release 26.12.0
        self.assertEqual(self.verdict([item("FRYER", 2)], sale_ref="foc-1a2b", changes_order="1"), "refuse")     # 27.1.0
        self.assertEqual(self.verdict(sale_ref="foc-1a2b", changes_order="1"), "allow")

    def test_an_exchange_asks_for_the_units_of_what_comes_back(self):
        self.site.rows = [doc("1", "Sale", 1, 1)]
        self.assertEqual(self.verdict(exchange_of={"invoice": "1", "lines": [item("FRYER", -1)]}), "allow")
        self.start()
        self.site.limits = [dict(self.site.limits[0], item_code=c, together=1) for c in ("FRYER", "KETTLE")]             # another item comes back
        self.assertEqual(self.verdict([item("KETTLE")], exchange_of={"invoice": "1", "lines": [item("FRYER", -1)]}), "allow")
        self.assertIn(("units", (["FRYER", "KETTLE"],)), self.site.asked)

    def test_two_limits_are_read_from_the_earlier_first_day(self):
        self.site.limits = [dict(self.site.limits[0], name=n, most=m, days=d) for n, m, d in (("A day", 2, 1), ("A month", 5, 30))]
        self.site.rows = [doc("1", "Sale", 5, 20)]
        self.assertIn("5 per customer in 30 days", self.check()[1]["reason"])
        self.assertIn(("sales", ("CUST-1", ["FRYER"], before(29))), self.site.asked)

    def test_a_size_sold_is_its_style(self):
        self.site.limits[0]["item_code"], self.site.sizes = "TEE", [{"name": "TEE-S", "variant_of": "TEE"}, {"name": "TEE-M", "variant_of": "TEE"}]
        self.site.rows = [doc("1", "Sale", 1, 1, item="TEE-S")]
        self.assertEqual(self.verdict([item("TEE-M")]), "refuse")
        self.assertIn(("sizes", (["TEE"],)), self.site.asked)
        self.assertIn(("sales", ("CUST-1", ["TEE", "TEE-M", "TEE-S"], before(2))), self.site.asked)

    def test_the_day_is_the_sites_own(self):
        self.site.limits[0].update(from_date=guard.day_before(DAY, -1))      # an offer that starts tomorrow in UTC
        self.assertEqual(self.verdict([item("FRYER", 9)]), "allow")
        self.site.today = guard.day_before(DAY, -1)                             # where it is tomorrow already
        self.clock.t += app.WALK_TTL + 1
        self.assertEqual(self.verdict([item("FRYER", 9)]), "refuse")
        self.site.today = ""                                                   # no sale can say: UTC's day
        self.clock.t += app.WALK_TTL + 1
        self.assertEqual(self.verdict([item("FRYER", 9)]), "allow")

    def test_an_offer_long_past_reads_nothing(self):
        self.site.limits[0].update(to_date=before(5))
        self.assertEqual(self.verdict([item("FRYER", 9)]), "allow")
        self.assertEqual(sorted(self.site.names()), ["limits", "updated"])

    def test_the_scan_asks_nothing_about_limits(self):
        from test_guard import scan
        raw = raw_of("capture/1", scan("FRYER"))
        call(self.svc, "/tgr/scan", raw, signed(raw, "scan-secret-1"))
        self.assertEqual(self.site.asked, [])

    def test_a_lowest_price_in_a_store_with_no_time_zone_goes_by_the_sites_day(self):
        self.site.limits, self.reader.by_url = [], {"https://shop.example": dict(SETTINGS, approval_from=0, lowest_price_list="Lowest")}
        self.price_rows = [{"item_code": "BREAD", "uom": "Nos", "price_list_rate": 9, "currency": "AED", "valid_upto": DAY},
                           {"item_code": "BREAD", "uom": "Nos", "price_list_rate": 8, "currency": "AED", "valid_from": guard.day_before(DAY, -1)}]
        loaf = [dict(item("BREAD"), rate_minor=850)]
        self.assertEqual(self.verdict(loaf), "approve")
        self.site.today = guard.day_before(DAY, -1)
        self.clock.t += app.WALK_TTL + 1
        self.assertEqual(self.verdict(loaf), "allow")
        self.site.down = {"day"}                                               # not updated: no right to a sale, so UTC's day
        self.clock.t += app.WALK_TTL + 1
        self.assertEqual(self.verdict(loaf), "approve")


class OverTheWire(unittest.TestCase):
    """The reads as a site receives them, and its answers read back."""

    @classmethod
    def setUpClass(cls):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                cls.seen.append((urllib.parse.unquote(self.path), json.loads(raw or b"null"), self.headers.get("Authorization")))
                code, out = cls.answers.pop(0)
                data = json.dumps(out).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def ask(self, name, *a, answers):
        type(self).seen, type(self).answers = [], list(answers)
        return REAL[name](self.url, "k:s", *a, 1.0)

    def test_a_customers_name_and_the_items_travel_in_the_body_never_in_the_address(self):
        row = {"name": "1", "line_name": "l1", "line_item_code": "FRYER", "line_stock_qty": 1.0}
        self.assertEqual(self.ask("sales", "Mercy A.", ["FRYER"], before(2), answers=[(200, {"data": [row, dict(row)]})]), [row])
        (path, body, auth), = self.seen
        self.assertEqual((path, auth), ("/api/resource/POS Invoice", "token k:s"))
        self.assertEqual(json.loads(body["filters"]), [["customer", "=", "Mercy A."], ["docstatus", "=", 1], ["posting_date", ">=", before(2)],
                                                       ["POS Invoice Item", "item_code", "in", ["FRYER"]]])
        self.assertEqual((json.loads(body["fields"]), body["limit_page_length"]), (
            ["name", "posting_date", "transaction_mode", "custom_deliver_against", "return_against", "items.name as line_name",
             "items.item_code as line_item_code", "items.stock_qty as line_stock_qty"], 0))
        self.ask("orders", "Mercy A.", before(2), answers=[(200, {"data": []})])
        (path, body, _), = self.seen
        self.assertEqual(path, "/api/resource/POS Invoice")
        self.assertEqual(json.loads(body["filters"]), [["customer", "=", "Mercy A."], ["docstatus", "=", 1], ["posting_date", ">=", before(2)],
                                                       ["transaction_mode", "=", "Order"], ["is_return", "=", 0]])
        self.assertEqual((json.loads(body["fields"]), body["limit_page_length"]), (
            ["name", "posting_date", "custom_pos_recall_reference", "custom_pos_recall_reference.transaction_mode as from_mode"], 0))

    def test_what_is_asked_of_the_limits_and_the_items(self):
        for name, a, path, fields, filters in (
                ("limits", ("PP TGR",), "/api/resource/PP TGR Customer Limit", ["name", "most", "days", "together", "from_date", "to_date", "items.item_code as item_code"], []),
                ("sizes", (["TEE"],), "/api/resource/Item", ["name", "variant_of"], [["variant_of", "in", ["TEE"]]]),
                ("units", (["COLA"],), "/api/resource/Item", ["name", "stock_uom", "uoms.uom as unit", "uoms.conversion_factor as holds"], [["name", "in", ["COLA"]]])):
            self.ask(name, *a, answers=[(200, {"data": []})])
            (got, body, _), = self.seen
            self.assertEqual((got, json.loads(body["fields"]), json.loads(body["filters"]), body["limit_page_length"]), (path, fields, filters, 0))
        self.ask("updated", "PP TGR", answers=[(200, {"data": []})])
        self.assertIn('/api/resource/PP TGR Settings?fields=["name",+"with_limits"]', self.seen[0][0])

    def test_rows_without_what_was_asked_for_are_unreadable(self):
        """A request that lost its body on the way: the site answers the names of any records."""
        for name, a in (("sales", ("C", ["F"], DAY)), ("orders", ("C", DAY)), ("units", (["F"],)), ("sizes", (["F"],)), ("limits", ("PP TGR",))):
            with self.assertRaises(app.ShopUnreadable):
                self.ask(name, *a, answers=[(200, {"data": [{"name": "X"}]})])

    def test_the_units_come_a_row_for_each(self):
        rows = [{"name": "COLA", "stock_uom": "Nos", "unit": u, "holds": h} for u, h in (("Nos", 1), ("Case", 12))]
        self.assertEqual(self.ask("units", ["COLA"], answers=[(200, {"data": rows})]), {"COLA": ("Nos", {"Nos": 1.0, "Case": 12.0})})

    def test_a_site_that_has_not_updated_is_told_by_the_kind_of_its_refusal(self):
        self.assertTrue(self.ask("updated", "PP TGR", answers=[(200, {"data": []})]))
        self.assertFalse(self.ask("updated", "PP TGR", answers=[(417, {"exc_type": "DataError", "exception": "Champ non permis"})]))
        for code, kind in ((417, "ValidationError"), (403, "PermissionError"), (404, "DoesNotExistError"), (401, "AuthenticationError"), (500, "DataError")):
            with self.assertRaises(app.ShopUnreadable):
                self.ask("updated", "PP TGR", answers=[(code, {"exc_type": kind})])

    def test_the_sites_day_is_asked_of_its_own_sales(self):
        self.assertEqual(self.ask("day", answers=[(200, {"data": [{"posting_date": DAY}]})]), DAY)
        self.assertEqual(json.loads(self.seen[0][1]["filters"]), [["posting_date", "Timespan", "today"]])
        self.assertEqual(self.ask("day", answers=[(200, {"data": []}), (200, {"data": [{"posting_date": before(1)}]})]), DAY)      # before the day's first sale
        self.assertEqual(self.ask("day", answers=[(200, {"data": []}), (200, {"data": []})]), "")


if __name__ == "__main__":
    unittest.main()
