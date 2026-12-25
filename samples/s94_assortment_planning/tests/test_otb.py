"""Open to buy's sums and words, by the design's examples A and C and by hand: ``otb.py`` alone, with no retailer."""

import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE)]
import otb  # noqa: E402
import rng  # noqa: E402, F401

TODAY = datetime.date(2027, 3, 3)
GROUPS = [{"name": n, "lft": a, "rgt": b} for n, a, b in (("All", 1, 12), ("Footwear", 2, 9), ("Running shoes", 3, 6), ("Trail", 4, 5), ("Boots", 7, 8), ("Breakfast cereals", 10, 11))]
RUN, MAR, FEB, APR = "Running shoes", "2027-03", "2027-02", "2027-04"


def basis(arrived=None, due=None, past=None, planned=()):
    return otb.Basis("2027-01", arrived or {}, due or {}, past or {}, list(planned), "2027-03-03 09:40")


def opened(budgets, *a, **k):
    return otb.Open(otb.Tree(GROUPS), basis(*a, **k), budgets, TODAY)


class OpenTest(unittest.TestCase):
    def test_example_a_a_month_of_running_shoes(self):
        # 120,000 less 38,400 arrived, 52,300 still to come and an order of 6,100 that was due on 20 February
        o = opened({(RUN, MAR): 120000, (RUN, FEB): 90000}, {(RUN, MAR): 38400}, {(RUN, MAR): 52300, (RUN, FEB): 6100}, {FEB: {"PO-1": 6100}})
        self.assertEqual(o.at(RUN, MAR), otb.Cell(120000, 38400, 52300, 6100, 23200, 0.0, 23200))
        self.assertEqual((o.stands(RUN, MAR), o.older()), ("23,200 open", (0, 0)))

    def test_example_c_a_supermarkets_month(self):
        o = opened({("Breakfast cereals", MAR): 64000}, {("Breakfast cereals", MAR): 41250}, {("Breakfast cereals", MAR): 14900})
        self.assertEqual(o.at("Breakfast cereals", MAR).open, 7850)

    def test_an_orders_line_counts_the_part_not_received(self):
        self.assertEqual(otb.to_come({"qty": 300, "got": 100, "amount": 16200}), 10800)      # 300 pairs at 54, 100 of them in
        self.assertEqual([otb.to_come(x) for x in ({"qty": 10, "got": 12, "amount": 50}, {"qty": 0, "got": 0, "amount": 50})], [0, 0])      # over-received; a line of nothing

    def test_a_month_that_is_over_is_left_over_or_over_and_never_open(self):
        o = opened({(RUN, FEB): 50000, ("Boots", FEB): 10000}, {(RUN, FEB): 47000, ("Boots", FEB): 12500}, {(RUN, FEB): 800}, {FEB: {"PO-1": 800}})
        # what is still to come of February's orders is March's to pay
        self.assertEqual((o.at(RUN, FEB).open, o.at(RUN, FEB).to_come, o.stands(RUN, FEB), o.stands("Boots", FEB)), (3000, 0, "3,000 left over", "2,500 over"))
        self.assertEqual(o.at(RUN, MAR).late, 800)

    def test_what_was_due_before_the_first_budget_is_not_late_and_is_counted_apart(self):
        due, past = {(RUN, "2026-05"): 80000, ("Boots", "2026-06"): 2300, (RUN, FEB): 100}, {"2026-05": {"PO-1": 50000, "PO-2": 30000}, "2026-06": {"PO-2": 2300}, FEB: {"PO-3": 100}}
        o = opened({(RUN, FEB): 1000, (RUN, MAR): 1000}, None, due, past)
        self.assertEqual((o.at(RUN, MAR).late, o.older()), (100, (2, 82300)))      # an order due in two old months is one order
        o = opened({}, None, due, past)                      # no budget at all: nothing is late yet
        self.assertEqual((o.at(RUN, MAR).late, o.older()[0]), (0, 3))

    def test_a_category_counts_everything_under_it_and_the_total_nothing_twice(self):
        got = {("Trail", MAR): 100, (RUN, MAR): 10, ("Boots", MAR): 1}
        o = opened({("Footwear", MAR): 5000, (RUN, MAR): 3000, ("Trail", MAR): 700, ("Breakfast cereals", MAR): 400}, got)
        self.assertEqual([o.at(g, MAR).arrived for g in ("All", "Footwear", RUN, "Trail", "Boots")], [111, 111, 110, 100, 1])
        self.assertEqual((o.total(MAR).budget, o.total(MAR).arrived), (5400, 111))      # Footwear and the cereals
        self.assertEqual([o.inside(g, MAR) for g in ("All", "Footwear", RUN, "Trail")], [5400, 3000, 700, None])
        o = opened({("Trail", MAR): 700}, got)               # the child alone: neither twice nor dropped
        self.assertEqual((o.total(MAR).budget, o.total(MAR).arrived, o.at("Footwear", MAR).budget, o.total(APR)), (700, 100, None, None))

    def test_a_line_of_an_item_group_that_is_gone_is_in_no_category(self):
        self.assertEqual(opened({(RUN, MAR): 10}, {("Old group", MAR): 5}).at("All", MAR).arrived, 0)


class PlannedTest(unittest.TestCase):
    def test_example_a_a_buy_that_passes_the_budget_and_then_becomes_an_order(self):
        budgets, came, late = {(RUN, MAR): 120000, (RUN, FEB): 1}, {(RUN, MAR): 38400}, {(RUN, FEB): 6100}
        buy = otb.Buy("RNG-1", "Trail", MAR, 28512, "TR2-9", 528)      # 528 pairs at 54
        o = opened(budgets, came, {(RUN, MAR): 52300, **late}, None, [buy])
        self.assertEqual((o.at(RUN, MAR).open, o.at(RUN, MAR).planned, o.at(RUN, MAR).after), (23200, 28512, -5312))
        self.assertEqual(otb.against(o, "RNG-1", "USD", str), ["Running shoes, March 2027: this change buys 28,512 USD. 23,200 is open. It passes the budget by 5,312."])
        # 300 of the pairs are ordered: 16,200 moves over, no dollar twice and none lost
        o = opened(budgets, came, {(RUN, MAR): 68500, **late}, None, [buy._replace(value=12312, units=228)])
        self.assertEqual((o.at(RUN, MAR).open, o.at(RUN, MAR).planned, o.at(RUN, MAR).after), (7000, 12312, -5312))

    def test_what_other_changes_plan_is_taken_off_first_and_each_level_with_a_budget_is_said(self):
        plans = [otb.Buy("A", "Trail", MAR, 300, "x", 3), otb.Buy("B", "Trail", MAR, 600, "y", 6)]
        o = opened({(RUN, MAR): 1000, ("Footwear", MAR): 700}, planned=plans)
        self.assertEqual(otb.against(o, "B", "USD", str), ["Footwear, March 2027: this change buys 600 USD. 400 is open after what other changes plan. It passes the budget by 200.", "Running shoes, March 2027: this change buys 600 USD. 700 is open after what other changes plan. It fits: 100 stays open."])

    def test_nothing_is_said_where_no_budget_is_typed_and_a_budget_of_nothing_is_one(self):
        plans = [otb.Buy("A", "Boots", APR, 300, "x", 3)]
        self.assertEqual(otb.against(opened({(RUN, APR): 5, ("Boots", MAR): 5}, planned=plans), "A", "USD", str), [])
        self.assertEqual(otb.against(opened({("Boots", APR): 0}, planned=plans), "A", "USD", str), ["Boots, April 2027: this change buys 300 USD. 0 is open. It passes the budget by 300."])

    def test_a_budget_that_is_passed_already(self):
        o = opened({("Boots", MAR): 100}, {("Boots", MAR): 150}, planned=[otb.Buy("A", "Boots", MAR, 300, "x", 3)])
        self.assertEqual(otb.against(o, "A", "USD", str), ["Boots, March 2027: this change buys 300 USD. It is 50 over already. It passes the budget by 350."])

    def test_an_item_with_no_buying_price_is_named_once_and_not_counted(self):
        plans = [otb.Buy("A", "Trail", MAR, None, "TR2", 500), otb.Buy("A", "Trail", MAR, None, "TR2", 28), otb.Buy("A", "Trail", MAR, 100, "x", 1)]
        o = opened({(RUN, MAR): 1000, ("Footwear", MAR): 1000}, planned=plans)
        self.assertEqual(otb.against(o, "A", "USD", lambda i: "Trail Runner 2")[2:], ["Trail Runner 2 has no buying price: the 528 it would buy are not counted. Put a price on the site's buying price list."])
        self.assertEqual(otb.against(opened({("Boots", MAR): 1}, planned=plans), "A", "USD", str), [])

    def test_a_buy_whose_month_is_over_comes_in_the_running_one(self):
        o = opened({("Boots", MAR): 1000}, planned=[otb.Buy("A", "Boots", FEB, 300, "x", 3)])
        self.assertEqual((o.at("Boots", MAR).planned, o.at("Boots", FEB).planned), (300, 0))


class PriceTest(unittest.TestCase):
    def test_what_one_stock_unit_costs(self):
        row = lambda rate, uom="Nos", since=None, until=None: {"price_list_rate": rate, "uom": uom, "valid_from": since, "valid_upto": until}      # noqa: E731
        case = {"Case": 12, "Nos": 1}
        for want, rows, last in ((54, [row(54)], 9), (10, [row(120, "Case")], 9), (54, [row(120, "Case", "2027-03-01"), row(54, since="2026-01-01")], 9),
                                 (56, [row(54, since="2026-01-01"), row(56, since="2027-02-01"), row(60, since="2027-05-01"), row(1, until="2027-01-01", since="2027-01-01")], 9),      # the newest in force: not next season's, nor one that ran out
                                 (9, [], 9), (9, [row(0)], 9), (9, [row(120, "Pallet")], 9), (None, [], 0)):
            self.assertEqual(otb.price(rows, last, case, "Nos", TODAY), want, rows)


class TypedTest(unittest.TestCase):
    def test_a_figure_as_people_and_spreadsheets_write_it(self):
        for words in ("120,000", "120000.00", "120 000", "120\u00a0000", "120\u202f000", "$120,000", "120.000", "120.000,00", "1,20,000", "120'000", "USD 120,000", "120000 EUR", " 120000 ", "R 120,000", "Rs. 120000", "€120.000"):
            self.assertEqual(otb.figure(words), 120000, words)
        self.assertEqual([otb.figure(w) for w in ("20000.00", "1,200,000.5", "1.200.000,50", "0", "12.5")], [20000, 1200000.5, 1200000.5, 0, 12.5])

    def test_what_is_no_figure_is_left(self):
        for words in ("", "tbc", "-500", "(500)", "120k", "1.5M", "50%", "12,34,5", "1,2,3", "1234,567", "1,234.567", "1.2.3,4", "=B2", "Apr 2027", "Mar 27"):
            self.assertIsNone(otb.figure(words), words)

    def test_a_month_as_a_heading_writes_it(self):
        for words in ("2027-03", "2027-03-01", "Mar 2027", "March 2027", "Mar-27", "Mar '27", "03/2027", "3/2027"):
            self.assertEqual(otb.month_typed(words), MAR, words)
        self.assertEqual([otb.month_typed(w) for w in ("Q1", "13/2027", "Marble 27", "2027", "")], [""] * 5)
        self.assertEqual((otb.plus("2026-12", 1), otb.plus("2027-01", -1), otb.plus(MAR, 12), otb.last_day("2028-02").day), ("2027-01", "2026-12", "2028-03", 29))

    def test_a_block_goes_down_from_the_cell_or_by_its_own_names_and_months(self):
        every = [g["name"] for g in GROUPS]
        self.assertEqual(otb.pasted([["1", "2"], ["3", ""], ["", ""]], [RUN, "Boots"], [MAR, APR], every), ([(RUN, MAR, "1"), (RUN, APR, "2"), ("Boots", MAR, "3")], []))
        got = [("Boots", APR, "5"), ("Boots", MAR, "6"), (RUN, APR, "7")]
        self.assertEqual(otb.pasted([["", "Apr 2027", "Mar 2027"], ["boots", "5", "6"], ["Running shoes", "7", ""]], [RUN], [FEB], every), (got, []))
        self.assertEqual(otb.pasted([["Hats", "5"], ["Boots", "6"]], [RUN], [MAR], every), ([("Boots", MAR, "6")], ["There is no category called Hats"]))
        self.assertEqual(otb.pasted([["1,000", "-"], ["\u2013", "4"]], [RUN, "Boots"], [MAR, APR], every), ([(RUN, MAR, "1,000"), ("Boots", APR, "4")], []))      # an accountant's nothing
        self.assertEqual(otb.pasted([["1", "2"], ["3", "4"]], [RUN], [MAR], every), ([(RUN, MAR, "1")], ["More columns were pasted than there are months on the screen", "More rows were pasted than there are categories below that cell"]))

    def test_a_block_whose_names_or_months_cannot_be_read_is_never_placed_by_guess(self):
        every, shown = [g["name"] for g in GROUPS], [FEB, MAR, APR]
        # headings with no year are the months from the cell on; the figures under them stand where they belong
        self.assertEqual(otb.pasted([["Feb", "Apr"], ["1", "2"], ["3", "4"]], [RUN, "Boots"], shown, every), ([(RUN, FEB, "1"), (RUN, APR, "2"), ("Boots", FEB, "3"), ("Boots", APR, "4")], []))
        self.assertEqual(otb.pasted([["Jan"], ["9"]], [RUN], shown, every)[0], [(RUN, "2028-01", "9")])
        for heads in (["01/02/2027", "01/03/2027"], ["Q1", "Q2"]):
            got, wrong = otb.pasted([heads, ["1", "2"]], [RUN, "Boots"], shown, every)
            self.assertEqual((got, wrong[0][:42]), ([], "The first row has no month this page knows"))
        self.assertEqual(otb.pasted([["Sneakers", "1", "2"], ["Wellies", "3", "4"]], [RUN, "Boots"], shown, every), ([], ["There is no category called Sneakers", "There is no category called Wellies"]))
        self.assertEqual(otb.pasted([["", "Feb 2027", "Total"], ["Boots", "5", "5"], ["Total", "5", "5"]], [RUN], shown, every), ([("Boots", FEB, "5")], ["Total is no month: its column was left out", "There is no category called Total"]))

    def test_what_could_not_be_read_is_named(self):
        self.assertEqual(otb.unread([("Boots", MAR, "tbc")]), "1 figure could not be read and was left as it was: Boots, March 2027 (tbc). Write an amount, as 120,000.")


class CellsTest(unittest.TestCase):
    def test_three_cells_of_a_spreadsheet_are_no_one_figure(self):
        self.assertEqual([otb.figure(w) for w in ("1000\t1200\t1300", "1000\n1200", "1000\t", " 1 000 ")], [None, None, 1000, 1000])


if __name__ == "__main__":
    unittest.main()
