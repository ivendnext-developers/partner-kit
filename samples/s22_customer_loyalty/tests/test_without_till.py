"""The rule of service/without_till.py by itself: which goods of a till's order left without the till. Quantities are counted by
hand. tests/canaries.py breaks each condition and expects a failure here."""

import json
import os
import random
import sys
import unittest
import urllib.parse
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service")]
import shop as shop_client  # noqa: E402
import without_till  # noqa: E402
from fake_shop import FakeShop  # noqa: E402

D = Decimal


def note(name, at, *lines, so="SO1", **kw):
    """``lines``: (the order's line, item, quantity in the stock unit)."""
    return [dict({"name": name, "creation": at, "is_return": 0, "return_against": None, "sales_order": so, "so_detail": d, "item_code": i,
                  "stock_qty": q}, **kw) for d, i, q in lines]


def back(name, at, of, *lines, **kw):
    return note(name, at, *[(d, i, -q) for d, i, q in lines], is_return=1, return_against=of, **kw)


def hand(name, at, *lines, so="SO1"):
    return [{"name": name, "creation": at, "sales_order": so, "so_detail": d, "item_code": i, "stock_qty": q} for d, i, q in lines]


def left(notes, hands=()):
    out = {}
    for ln in without_till.without_the_till(list(notes), list(hands)):
        out[ln["name"]] = out.get(ln["name"], D(0)) + ln["left"]
    return out


class Rule(unittest.TestCase):
    def test_a_note_with_no_hand_over_left_without_the_till(self):
        self.assertEqual(left(note("N1", "10:00", ("a", "A", 2), ("b", "B", 1))), {"N1": D(3)})

    def test_a_hand_overs_own_note_is_never_counted_again(self):
        self.assertEqual(left(note("N1", "10:01", ("a", "A", 2)), hand("D1", "10:00", ("a", "A", 2))), {})

    def test_one_line_by_each_and_one_line_split(self):
        self.assertEqual(left(note("N1", "10:01", ("a", "A", 1)) + note("N2", "11:00", ("b", "B", 1)), hand("D1", "10:00", ("a", "A", 1))), {"N2": D(1)})
        self.assertEqual(left(note("N1", "09:00", ("a", "A", 1)) + note("N2", "10:01", ("a", "A", 1)), hand("D1", "10:00", ("a", "A", 1))), {"N1": D(1)})

    def test_a_note_keeps_its_goods_and_its_day_whatever_the_till_hands_over_later(self):
        first = note("N1", "09:00", ("a", "A", 2))
        self.assertEqual(left(first), {"N1": D(2)})
        self.assertEqual(left(first + note("N2", "10:01", ("a", "A", 1)), hand("D1", "10:00", ("a", "A", 1))), {"N1": D(2)})
        self.assertEqual(left(note("N1", "10:01", ("a", "A", 1)) + note("N2", "12:00", ("a", "A", 2)), hand("D1", "10:00", ("a", "A", 1))), {"N2": D(2)})

    def test_a_hand_over_line_that_names_no_line_of_the_order_is_matched_by_item(self):
        notes = note("N1", "10:01", ("a", "A", 1), ("b", "B", 1)) + note("N2", "11:00", ("c", "A", 1))
        self.assertEqual(left(notes, hand("D1", "10:00", (None, "A", 1), ("b", "B", 1))), {"N2": D(1)})
        # the other order's lines are still matched by its own lines
        other = note("N3", "10:01", ("x", "A", 1), so="SO2") + note("N4", "11:00", ("y", "A", 1), so="SO2")
        self.assertEqual(left(notes + other, hand("D1", "10:00", (None, "A", 1), ("b", "B", 1)) + hand("D2", "10:00", ("y", "A", 1), so="SO2")),
                         {"N2": D(1), "N3": D(1)})

    def test_the_till_never_takes_more_than_the_notes_hold_and_never_from_another_order(self):
        self.assertEqual(left(note("N1", "10:01", ("a", "A", 1)) + note("N2", "11:00", ("a", "A", 5), so="SO2"), hand("D1", "10:00", ("a", "A", 3))), {"N2": D(5)})

    def test_goods_returned_to_the_back_office_come_off_the_note_they_name(self):
        n = note("N1", "09:00", ("a", "A", 2)) + note("N2", "09:30", ("a", "A", 2))
        self.assertEqual(left(n + back("R1", "10:00", "N2", ("a", "A", 1))), {"N1": D(2), "N2": D(2), "R1": D(-1)})
        self.assertEqual(sum(left(n + back("R1", "10:00", "N2", ("a", "A", 5))).values()), D(2))     # never more than the note held

    def test_a_return_of_a_note_the_till_made_is_the_tills(self):
        n = note("N1", "10:01", ("a", "A", 1)) + note("N2", "11:00", ("b", "B", 1))
        self.assertEqual(left(n + back("R1", "12:00", "N1", ("a", "A", 1)), hand("D1", "10:00", ("a", "A", 1))), {"N2": D(1)})
        self.assertEqual(left(n + back("R1", "12:00", None, ("b", "B", 1)), hand("D1", "10:00", ("a", "A", 1))), {"N2": D(1)})

    def test_any_order_of_hand_overs_and_notes_adds_up(self):
        """Every mix of visits of one order, against a count kept beside it: what is left is what the back office delivered."""
        rnd = random.Random(46)
        for _ in range(400):
            notes, hands, desk, at = [], [], {}, 0
            linked = rnd.random() < 0.7
            for visit in range(rnd.randint(1, 6)):
                at += 10
                lines = [(d, d.upper()[0], rnd.randint(1, 4)) for d in rnd.sample(["a1", "a2", "b1"], rnd.randint(1, 3))]
                notes += note(f"N{visit}", f"{at + 1:05d}", *lines)
                if rnd.random() < 0.5:
                    hands += hand(f"D{visit}", f"{at:05d}", *[(d if linked else None, i, q) for d, i, q in lines])
                else:
                    desk[f"N{visit}"] = D(sum(q for _d, _i, q in lines))
            rnd.shuffle(notes)
            rnd.shuffle(hands)
            self.assertEqual(left(notes, hands), desk)


class Reading(unittest.TestCase):
    """``delivered``: the reads, over the stand-in for the site's record API."""

    def setUp(self):
        self.t = FakeShop()

    def test_a_changed_order_is_one_with_the_order_it_replaced_and_a_box_counts_in_its_stock_unit(self):
        self.t.put("POS Invoice", "O1", creation="1", docstatus=1, is_return=0, transaction_mode="Order", custom_sale_order_reference_number="SO1", items=[])
        self.t.put("POS Invoice", "O2", creation="2", docstatus=1, is_return=0, transaction_mode="Order", custom_sale_order_reference_number="SO1", items=[])
        self.t.put("POS Invoice", "D1", creation="3", docstatus=1, is_return=0, transaction_mode="Delivery", custom_deliver_against="O2",
                   items=[{"so_detail": "a", "item_code": "A", "qty": 1, "stock_qty": 6}])
        self.t.put("POS Invoice", "X1", creation="3", docstatus=2, is_return=0, transaction_mode="Delivery", custom_deliver_against="O2",      # canceled
                   items=[{"so_detail": "a", "item_code": "A", "qty": 1, "stock_qty": 6}])
        self.t.put("POS Invoice", "R1", creation="3", docstatus=1, is_return=1, transaction_mode="Order", custom_sale_order_reference_number="SO1", custom_deliver_against="O2",
                   items=[{"so_detail": "a", "item_code": "A", "qty": 1, "stock_qty": 6}])
        self.t.put("POS Invoice", "O0", creation="0", docstatus=2, is_return=0, transaction_mode="Order", custom_sale_order_reference_number="SO9", items=[])
        for n, at, qty, state in (("N1", "4", 1, 1), ("N2", "5", 2, 1), ("N3", "6", 9, 2)):
            self.t.put("Delivery Note", n, creation=at, docstatus=state, is_return=0, posting_date="2026-12-22", items=[
                {"name": f"{n}-a", "against_sales_order": "SO1", "so_detail": "a", "item_code": "A", "qty": qty, "stock_qty": 6 * qty},
                {"name": f"{n}-z", "against_sales_order": "SO9", "so_detail": "z", "item_code": "A", "qty": 1, "stock_qty": 1}])
        orders, lines = without_till.delivered(self.t, ["SO1", "SO9"])
        self.assertEqual({so: [o["name"] for o in those] for so, those in orders.items()}, {"SO1": ["O2", "O1"]})     # SO9 is not a till's
        self.assertEqual([(ln["name"], ln["line"], ln["left"]) for ln in lines], [("N2", "N2-a", D(12))])

    def test_every_address_stays_under_the_sites_limit(self):
        sizes = []

        class Site(FakeShop):
            def list(self, dt, filters=None, fields=("name",), order_by="creation asc", limit=0):
                q = urllib.parse.urlencode({"filters": json.dumps(filters or []), "fields": json.dumps(list(fields)), "order_by": order_by, "limit_page_length": limit})
                sizes.append(len("GET " + shop_client.Shop._q(dt) + "?" + q + " HTTP/1.1"))
                return super().list(dt, filters, fields, order_by, limit)
        t = Site()
        for i in range(400):                                                  # a site's own numbering, long and with an accent
            so, o = f"COMMANDE-ÉTÉ-PARIS-2026-{i:05d}", f"TICKET-PARIS-RIVOLI-2026-{i:05d}"
            t.put("POS Invoice", o, creation="1", docstatus=1, is_return=0, transaction_mode="Order", custom_sale_order_reference_number=so, items=[])
            t.put("Delivery Note", f"BL-{i:05d}", creation="2", docstatus=1, is_return=0, items=[{"name": f"L{i}", "against_sales_order": so, "so_detail": "a", "item_code": "A", "stock_qty": 1}])
        orders, lines = without_till.delivered(t, [f"COMMANDE-ÉTÉ-PARIS-2026-{i:05d}" for i in range(400)])
        self.assertEqual((len(orders), len(lines)), (400, 400))
        self.assertLess(max(sizes), 4094)


if __name__ == "__main__":
    unittest.main()
