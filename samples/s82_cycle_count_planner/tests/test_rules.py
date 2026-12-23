"""S82's rules, by hand to the unit: the week's first day, the store's figure, who can be counted, the half for negative
stock, stock value by weeks, the fortnight's rest, the placeholder quantity, the results.

    python3 -m unittest discover -s samples/s82_cycle_count_planner/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ccp  # noqa: E402

TODAY = datetime.date(2026, 12, 23)          # a Wednesday


def ago(days):
    return TODAY - datetime.timedelta(days=days)


def row(item, qty, value):
    return {"item": item, "qty": qty, "value": value}


class RulesTest(unittest.TestCase):
    def test_the_week_starts_on_the_sites_first_day(self):
        got = {d: ccp.week_start(TODAY, d).isoformat() for d in ("Sunday", "Monday", "Wednesday", "Thursday", "")}
        self.assertEqual(got, {"Sunday": "2026-12-20", "Monday": "2026-12-21", "Wednesday": "2026-12-23",
                               "Thursday": "2026-12-17", "": "2026-12-20"})

    def test_a_blank_figure_is_25(self):
        self.assertEqual([ccp.size(v) for v in (None, 0, "", 7, 40)], [25, 25, 25, 7, 40])

    def test_what_cannot_be_counted_from_a_list(self):
        why = {"has_serial_no": "tracked by serial or batch", "has_batch_no": "tracked by serial or batch", "disabled": "disabled",
               "is_customer_provided_item": "provided by a customer", "has_variants": "not a stock item"}
        for k, words in why.items():
            self.assertEqual(ccp.not_countable({"is_stock_item": 1, k: 1}, TODAY), words)
        self.assertEqual(ccp.not_countable({"is_stock_item": 0}, TODAY), "not a stock item")
        self.assertEqual([ccp.not_countable({"end_of_life": d}, TODAY) for d in ("2026-12-23", "2026-12-24", None)],
                         ["past its end of life", "", ""])

    def test_negative_stock_first_at_most_half_the_longest_since_asked_first(self):
        low = [row("N1", -1, -5), row("N2", -9, -90), row("N3", -2, -4), row("N4", -3, -3)]
        got = ccp.propose(low, [row("V1", 5, 100)], {"N2": ago(7), "N1": ago(70)}, 5, TODAY)
        # 5 items: 3 places (half, rounded up) for negative stock. Never asked first (N4 at -3 before N3 at -2), then N1.
        self.assertEqual([(x["item"], x["why"]) for x in got], [("N4", ccp.NEGATIVE), ("N3", ccp.NEGATIVE), ("N1", ccp.NEGATIVE),
                                                                 ("V1", ccp.VALUE)])
        self.assertEqual(got[2]["last_asked"], ago(70).isoformat())

    def test_negative_stock_asked_last_week_is_asked_again(self):
        got = ccp.propose([row("N1", -1, -5)], [], {"N1": ago(3)}, 25, TODAY)
        self.assertEqual([x["item"] for x in got], ["N1"])

    def test_the_most_value_left_the_longest(self):
        valued = [row("A", 1, 1000), row("B", 1, 400), row("C", 1, 90), row("D", 1, 5000), row("E", 1, 0)]
        last = {"A": ago(21), "B": ago(56), "D": ago(13)}
        # A 1,000 x 3 weeks = 3,000 · B 400 x 8 = 3,200 · C 90 x 26 (never) = 2,340 · D asked 13 days ago rests · E has no value
        self.assertEqual([x["item"] for x in ccp.propose([], valued, last, 25, TODAY)], ["B", "A", "C"])
        self.assertEqual([x["item"] for x in ccp.propose([], valued, {**last, "D": ago(14)}, 1, TODAY)], ["D"])   # 10,000

    def test_a_year_counts_as_26_weeks(self):
        got = ccp.propose([], [row("OLD", 1, 100), row("NEVER", 1, 101)], {"OLD": ago(364)}, 1, TODAY)
        self.assertEqual([x["item"] for x in got], ["NEVER"])

    def test_a_request_line_differs_from_the_balance_and_has_a_rate_of_nothing_written_out(self):
        items = [{"item": "Z", "qty": 1, "item_group": "B", "item_name": "a"}, {"item": "Y", "qty": 7, "item_group": "A", "item_name": "b"},
                 {"item": "X", "qty": None, "item_group": "A", "item_name": "a"}, {"item": "W", "qty": -3, "item_group": "C", "item_name": "a"}]
        self.assertEqual([(ln["item_code"], ln["qty"], ln["valuation_rate"], ln["warehouse"]) for ln in ccp.request_lines(items, "S")],
                         [("X", 1, 0, "S"), ("Y", 1, 0, "S"), ("Z", 2, 0, "S"), ("W", 1, 0, "S")])
        self.assertNotIn("allow_zero_valuation_rate", ccp.request_lines(items, "S")[0])

    def test_the_results(self):
        lines = [{"item": "A"}, {"item": "B"}, {"item": "C", "result": "Not sent: disabled"}, {"item": "D"}]
        counts = [{"item": "A", "qty": 4, "was": 6}, {"item": "A", "qty": 5, "was": 4}, {"item": "B", "qty": 3, "was": 3},
                  {"item": "C", "qty": 1, "was": 9}]
        got, found = ccp.results(lines, counts, False)
        self.assertEqual([(x["result"], x.get("difference")) for x in got],
                         [(ccp.POSTED, "-1"), ("", ""), ("Not sent: disabled", None), ("", "")])
        self.assertEqual(found, 1)
        self.assertEqual([x["result"] for x in ccp.results(lines, counts, True)[0]],
                         [ccp.POSTED, ccp.NOT_POSTED, "Not sent: disabled", ccp.NOT_POSTED])

    def test_a_difference_reads_as_units(self):
        self.assertEqual([ccp.units(v) for v in (-3, 2, 0.25, 100, -0.1 - 0.2)], ["-3", "+2", "+0.25", "+100", "-0.3"])


if __name__ == "__main__":
    unittest.main()
