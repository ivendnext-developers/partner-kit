"""S36's count of what a passenger already bought (``dutyfree.counted``) and which passes are the passenger's
(``dutyfree.same_passenger``). Each case is written as the till books it on iVendNext POS (the documents of our test bench,
2026-12-22): an order is one document, its hand-over a second, a changed order a new one beside the old.

    python3 -m unittest discover -s samples/s36_duty_free/tests -p 'test_*.py'
"""

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import dutyfree  # noqa: E402
from test_rules import PASS, bcbp, leg  # noqa: E402


def doc(name, mode, qty, status="Open", item="WHISKY-1L", group="Whisky", **head):
    """One line of a till document, with its document's head, as ``ShopApi.earlier`` answers it."""
    return {"name": name, "transaction_mode": mode, "status": status, "custom_pos_recall_reference": None, "custom_deliver_against": None,
            "return_against": None, "line_name": f"{name}-{item}", "line_item_code": item, "line_item_group": group, "line_stock_qty": qty, **head}


def order(name, qty, replaces=None, status="Open", **k):
    return doc(name, "Order", qty, status, custom_pos_recall_reference=replaces, **k)


def hand_over(name, of, qty, **k):
    return doc(name, "Delivery", qty, "Consolidated", custom_pos_recall_reference=of, custom_deliver_against=of, **k)


def back(name, of, qty, mode="Sale Return", **k):
    return doc(name, mode, -qty, "Consolidated", return_against=of, custom_pos_recall_reference=of if mode == "Sale Return" else None, **k)


def litres(rows, change=False, elsewhere=(), changes=""):
    """``changes``: the order the till names (release 27.1.0). ``change``: as asked before a change is saved, with the open orders the shop answers: those on the pass, and ``elsewhere``."""
    is_open = [r["name"] for r in rows if r["transaction_mode"] == "Order" and not r["return_against"] and r["status"] not in ("Closed", "Cancelled")]
    return [sum(r["line_stock_qty"] for r in lines) for lines in dutyfree.counted(rows, [*dict.fromkeys(is_open), *elsewhere] if change else None, changes)]


class Counted(unittest.TestCase):
    def test_nothing_bought_is_one_empty_list(self):
        self.assertEqual(litres([]), [0])
        self.assertEqual(litres([], change=True), [0])

    def test_sales_over_the_counter_add_up_and_a_return_takes_its_goods_off(self):
        self.assertEqual(litres([doc("1", "Sale", 2), doc("2", "Sale", 3), back("3", "2", 1)]), [4])

    def test_a_return_with_no_receipt_takes_its_goods_off(self):
        """The till books it as a sale with quantities below zero, and it names no sale."""
        self.assertEqual(litres([doc("1", "Sale", 2), doc("2", "Sale", -1)]), [1])

    def test_a_hand_over_is_not_a_second_sale(self):
        self.assertEqual(litres([doc("1", "Sale", 2), hand_over("2", "1", 2)]), [2])                          # paid, collected later
        self.assertEqual(litres([order("1", 2, status="Closed"), hand_over("2", "1", 2)]), [2])
        self.assertEqual(litres([order("1", 3), hand_over("2", "1", 2), hand_over("3", "1", 1)]), [3])        # in two visits

    def test_a_hand_over_counts_when_its_order_is_not_on_the_pass(self):
        """The order was placed with no pass, and the pass was scanned when it was handed over: it counts there."""
        self.assertEqual(litres([hand_over("2", "1", 2)]), [2])

    def test_a_hand_over_counts_when_its_order_was_replaced(self):
        """The till refuses a change once goods are handed over; if one is ever booked, what was handed over still counts."""
        self.assertEqual(litres([order("1", 3, status="Closed"), hand_over("2", "1", 1), order("3", 2, "1")]), [3])

    def test_what_is_brought_back_after_a_hand_over_is_taken_off_once(self):
        self.assertEqual(litres([order("1", 2, status="Closed"), hand_over("2", "1", 2), back("3", "1", 2)]), [0])
        self.assertEqual(litres([doc("1", "Sale", 2), hand_over("2", "1", 2), back("3", "1", 1)]), [1])

    def test_a_changed_order_counts_as_it_stands(self):
        self.assertEqual(litres([order("1", 3, status="Closed"), order("2", 2, "1")]), [2])                   # down
        self.assertEqual(litres([order("1", 2, status="Closed"), order("2", 3, "1")]), [3])                   # up
        self.assertEqual(litres([order("1", 3, status="Closed"), order("2", 3, "1")]), [3])                   # its date alone
        self.assertEqual(litres([order("1", 2, status="Closed"), order("2", 3, "1", "Closed"), order("3", 1, "2")]), [1])

    def test_a_changed_order_handed_over_and_partly_brought_back(self):
        rows = [order("1", 3, status="Closed"), order("2", 2, "1", "Closed"), hand_over("3", "2", 2)]
        self.assertEqual(litres(rows), [2])
        self.assertEqual(litres(rows + [back("4", "2", 1)]), [1])

    def test_a_canceled_order_holds_nothing(self):
        self.assertEqual(litres([order("1", 2, status="Closed"), back("2", "1", 2, "Order")]), [0])
        self.assertEqual(litres([order("1", 3, status="Closed"), order("2", 2, "1", "Closed"), back("3", "2", 2, "Order")]), [0])

    def test_a_line_canceled_before_a_change_is_not_taken_off_twice(self):
        """2 and 1 ordered, the 1 canceled, the 2 then raised to 3: the change keeps only what was left."""
        self.assertEqual(litres([order("1", 2, status="Closed"), order("1", 1, status="Closed", item="VODKA-75"),
                                 back("2", "1", 1, "Order", item="VODKA-75"), order("3", 3, "1")]), [3])

    def test_a_change_that_leaves_no_limited_item_still_replaces_the_order(self):
        self.assertEqual([r["name"] for r in dutyfree.counted([order("1", 3, status="Closed"), order("2", 1, "1", item="BREAD", group="Food")])[0]], ["2"])

    def test_a_quotation_sells_nothing_and_the_order_made_from_it_counts(self):
        self.assertEqual(litres([doc("1", "Quotation", 2)]), [0])
        self.assertEqual(litres([doc("1", "Quotation", 2, "Converted"), order("2", 2, "1")]), [2])

    def test_a_sale_is_never_replaced(self):
        """Only an order replaces another document; a hand-over names what it hands over in the same field."""
        self.assertEqual(litres([doc("1", "Sale", 2), doc("2", "Sale", 1, custom_pos_recall_reference="1")]), [3])


class BeforeAChange(unittest.TestCase):
    def test_the_order_as_it_was_is_left_out(self):
        self.assertEqual(litres([order("1", 3)], change=True), [0])
        self.assertEqual(litres([doc("9", "Sale", 1), order("1", 3)], change=True), [1])
        self.assertEqual(litres([order("1", 3, status="Closed"), order("2", 2, "1")], change=True), [0])

    def test_with_what_was_canceled_on_it(self):
        self.assertEqual(litres([doc("9", "Sale", 1), order("1", 3), back("2", "1", 1, "Order")], change=True), [1])

    def test_any_other_question_counts_it(self):
        self.assertEqual(litres([order("1", 3)]), [3])

    def test_an_order_nothing_can_change_on_counts(self):
        """Handed over (at the till, or by the back office with a Delivery Note) or canceled: it is not the one."""
        self.assertEqual(litres([order("1", 2, status="Closed"), hand_over("2", "1", 2), order("3", 1)], change=True), [2])
        self.assertEqual(litres([order("1", 2, status="Closed"), order("3", 1)], change=True), [2])
        self.assertEqual(litres([order("1", 2, status="Closed"), back("2", "1", 2, "Order"), order("3", 1)], change=True), [0])

    def test_an_order_partly_handed_over_counts(self):
        """Its status stays *Open*, and the till refuses to change it: it is not the one."""
        self.assertEqual(litres([order("1", 2), hand_over("2", "1", 1), order("3", 3)], change=True), [2])

    def test_of_two_orders_that_can_change_each_is_tried_so_neither_opens_room(self):
        self.assertEqual(sorted(litres([order("1", 1), order("2", 2)], change=True)), [1, 2])

    def test_no_order_on_the_pass_leaves_nothing_out(self):
        self.assertEqual(litres([doc("1", "Sale", 3), doc("2", "Sale", 1)], change=True), [4])

    def test_an_open_order_that_is_not_on_the_pass_opens_no_room(self):
        """An order placed with no pass, or on another one, may be the one that changes: the pass is added to it now. So the
        passenger's own order is tried in full too, and nobody is let past."""
        self.assertEqual(litres([order("1", 3)], change=True, elsewhere=["7"]), [0, 3])
        self.assertEqual(litres([doc("9", "Sale", 3)], change=True, elsewhere=["7"]), [3])
        self.assertEqual(litres([order("1", 2), hand_over("2", "1", 1)], change=True, elsewhere=["7"]), [2])


class TheOrderNamed(unittest.TestCase):
    """From release 27.1.0 the till names the order that a change replaces: that one is left out, and nothing is guessed."""

    def test_the_named_order_alone_is_left_out(self):
        self.assertEqual(litres([doc("9", "Sale", 1), order("1", 3)], changes="1"), [1])
        self.assertEqual(litres([order("1", 1), order("2", 2)], changes="2"), [1])

    def test_with_what_was_canceled_on_it_and_the_order_it_replaced(self):
        self.assertEqual(litres([doc("9", "Sale", 1), order("1", 3), back("2", "1", 1, "Order")], changes="1"), [1])
        self.assertEqual(litres([order("1", 3, status="Closed"), order("2", 2, "1")], changes="2"), [0])

    def test_an_order_that_is_not_on_the_pass_leaves_nothing_out(self):
        self.assertEqual(litres([order("1", 3)], changes="7"), [3])

    def test_no_name_is_any_other_question(self):
        self.assertEqual(litres([order("1", 3)], changes=""), [3])


class ComingBack(unittest.TestCase):
    """An exchange's lines come off the count only while the count still holds the sale they come from."""

    def of(self, rows, invoice="1"):
        lines = [{"item_code": "WHISKY-1L", "item_group": "Whisky", "uom": "Nos", "qty_milli": -1000}]
        return len(dutyfree.coming_back({"exchange_of": {"invoice": invoice, "lines": lines}}, rows))

    def test_a_sale_on_this_pass_gives_its_lines_back(self):
        self.assertEqual(self.of([doc("1", "Sale", 4)]), 1)
        self.assertEqual(self.of([order("1", 2), hand_over("2", "1", 2)], "2"), 1)       # brought back on its hand-over

    def test_a_sale_on_another_pass_or_never_read_gives_nothing(self):
        self.assertEqual(self.of([doc("2", "Sale", 4)]), 0)
        self.assertEqual(self.of([]), 0)

    def test_a_question_with_no_exchange_gives_nothing(self):
        self.assertEqual(dutyfree.coming_back({}, [doc("1", "Sale", 4)]), [])


def matches(like, text):
    """The database's own ``like``: ``%`` any run, ``_`` any one character, ``\\`` before one of them as written; no case."""
    out, i = "", 0
    while i < len(like):
        c = like[i]
        if c == "\\":
            i += 1
            out += re.escape(like[i])
        else:
            out += {"%": ".*", "_": "."}.get(c, re.escape(c))
        i += 1
    return bool(re.fullmatch(out, text, re.I | re.S))


def seat(text, new="014C", number="0001 ", cabin="Y"):
    return text[:47] + cabin + new + number + text[57:]


class SamePassenger(unittest.TestCase):
    def same(self, a, b):
        return matches(dutyfree.same_passenger(a), b)

    def test_a_pass_printed_again_is_the_same_passenger(self):
        for b in (PASS, seat(PASS), seat(PASS, "002A", cabin="J"), bcbp(leg(cond="100 W5AB")),
                  "M2" + PASS[2:], PASS[:22] + " " + PASS[23:]):
            self.assertTrue(self.same(PASS, b), b)
            self.assertTrue(self.same(b, PASS), b)

    def test_another_passenger_flight_day_or_booking_is_not(self):
        for b in (bcbp(name="DOE/JACK"), bcbp(name="DOE/JANET"), bcbp(leg(flight="0003")), bcbp(leg(day=296)), bcbp(leg(pnr="XYZ789")),
                  bcbp(leg(to="CDG")), bcbp(leg(carrier="BA"))):
            self.assertFalse(self.same(PASS, b), b)

    def test_two_passengers_of_one_name_on_one_booking_are_told_apart_by_the_check_in_number(self):
        for a in (bcbp(name="KUMAR/A"), bcbp(name="GARCIARODRIGUEZ/MARI")):          # father and son; a name cut at 20
            self.assertFalse(self.same(a, seat(a, "012B", "0002 ")))
            self.assertTrue(self.same(a, seat(a, "030C", "0001 ")))

    def test_what_the_first_60_characters_matched_still_matches(self):
        """Never a passenger refused before and let past now: every pass that opened with the same 60 characters."""
        for a in (PASS, bcbp(name="GARCIARODRIGUEZ/MARI"), bcbp(name="O_NEIL%/SEAN")):
            self.assertTrue(self.same(a, a[:60] + "anything 123"))

    def test_the_pass_is_matched_as_written(self):
        a = bcbp(name="O_NEIL%/SEAN")
        self.assertTrue(self.same(a, a))
        self.assertFalse(self.same(a, bcbp(name="OXNEIL%/SEAN")))
        self.assertFalse(self.same(a, bcbp(name="O_NEILX/SEAN")))
        self.assertFalse(self.same(bcbp(name="B\\/JO"), bcbp(name="B//JO")))


if __name__ == "__main__":
    unittest.main()
