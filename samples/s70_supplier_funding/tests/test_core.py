"""S70's core: the funding's terms, the promotion's dates, items and stores, the claim (returns taken off, the cap), the
results and the clashes.

    python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE)]
import spf  # noqa: E402

A, B = "Gateway - R1", "Sandton - R1"
MILK, BREAD, JUICE = "MILK-1L", "BREAD-WHITE", "JUICE-1L"
D = datetime.date
TODAY = D(2026, 12, 10)
MASTER = {"name": "P-MILK", "description": "Milk 20% off", "has_valid_date": 1, "start_date": "2026-12-01",
          "end_date": "2026-12-07", "active": 1}
ROWS = [{"source_type": "Item", "source_key": MILK}, {"source_type": "Item Group", "source_key": "Bakery"},
        {"source_type": "Coupon", "source_key": "C-10"}]
SUMS = [{"store": A, "item": MILK, "units": "10", "discount": "40.00"},
        {"store": B, "item": MILK, "units": "5", "discount": "20.00"},
        {"store": A, "item": BREAD, "units": "4", "discount": "8"},
        {"store": A, "item": "", "units": "0", "discount": "15"},          # a sale-level discount: no item
        {"store": A, "item": JUICE, "units": "3", "discount": "6"}]         # another supplier's item on the promotion


def terms(**kw):
    doc = {"name": "SPF-1", "promotion": "P-MILK", "supplier": "Dairy Co", "basis": spf.PER_UNIT, "per_unit": 1.5,
           "cap": 0, "items": [{"item": MILK}]}
    doc.update(kw)
    return spf.terms_of(doc)


class Terms(unittest.TestCase):
    def test_each_basis_takes_its_own_rate(self):
        self.assertEqual(terms()["rate"], 1.5)
        self.assertEqual(terms(basis=spf.SHARE, share=50)["rate"], 50)
        self.assertEqual(terms(basis=spf.FIXED, fixed_sum=1000)["rate"], 1000)

    def test_what_is_missing_is_said(self):
        self.assertIn("choose the supplier", terms(supplier="")[0:60])
        self.assertIn("how the supplier pays", terms(basis="")[0:80])
        self.assertIn("the amount a unit", terms(per_unit=0))
        self.assertIn("the share of the discount", terms(basis=spf.SHARE, share=None))

    def test_our_own_promotion_needs_no_supplier_rate_or_cap(self):
        t = terms(basis=spf.OWN, supplier="", per_unit=None, cap=500)
        self.assertEqual((t["basis"], t["supplier"], t["rate"], t["cap"], t["items"]), (spf.OWN, "", 0.0, 0.0, [MILK]))
        self.assertEqual(terms(basis=spf.OWN, supplier="Dairy Co")["supplier"], "")      # a supplier left over is not kept
        self.assertIn("choose the promotion", terms(basis=spf.OWN, promotion=""))

    def test_the_funded_items_are_read_from_the_table(self):
        self.assertEqual(terms(items=[{"item": BREAD}, {"item": MILK}, {"item": ""}])["items"], [BREAD, MILK])
        self.assertEqual(terms(items=[])["items"], [])


class Promotion(unittest.TestCase):
    def test_dates_and_whether_it_ended(self):
        p = spf.promotion_of(MASTER, TODAY)
        self.assertEqual((p["start"], p["end"], p["ended"], p["title"]), (D(2026, 12, 1), D(2026, 12, 7), True, "Milk 20% off"))
        self.assertFalse(spf.promotion_of(MASTER, D(2026, 12, 7))["ended"])     # its last day is still on

    def test_a_promotion_with_no_dates_says_so(self):
        self.assertIn("has no start and end dates", spf.promotion_of({**MASTER, "has_valid_date": 0}, TODAY))
        self.assertIn("ends before it starts", spf.promotion_of({**MASTER, "end_date": "2026-11-30"}, TODAY))

    def test_items_by_code_and_by_group_and_a_coupon_is_not_an_item(self):
        groups = {BREAD: "Bakery", "ROLLS": "Bakery", JUICE: "Drinks"}
        self.assertEqual(spf.promoted_items(ROWS, groups, []), [BREAD, MILK, "ROLLS"])
        self.assertEqual(spf.promoted_items(ROWS, groups, [MILK, JUICE]), [MILK])     # the funding's own, on the promotion

    def test_stores_and_every_store(self):
        self.assertEqual(spf.stores_of([{"source_type": "Warehouse", "source": B}, {"source_type": "Warehouse", "source": A}]), [A, B])
        self.assertEqual(spf.stores_of([]), [])


class Claim(unittest.TestCase):
    def test_per_unit_sold_on_the_funded_items_by_store(self):
        c = spf.claim_of(terms(), SUMS, {}, [MILK])
        self.assertEqual([(x["store"], x["item"], x["units"], x["amount"]) for x in c["lines"]],
                         [(A, MILK, 10.0, 15.0), (B, MILK, 5.0, 7.5)])
        self.assertEqual((c["units"], c["discount"], c["claim_amount"], c["capped"]), (15.0, 60.0, 22.5, 0))

    def test_a_share_of_the_discount(self):
        c = spf.claim_of(terms(basis=spf.SHARE, share=50), SUMS, {}, [MILK, BREAD])
        self.assertEqual((c["discount"], c["claim_amount"]), (68.0, 34.0))

    def test_a_fixed_sum_with_its_units_shown(self):
        c = spf.claim_of(terms(basis=spf.FIXED, fixed_sum=500), SUMS, {}, [MILK])
        self.assertEqual((c["units"], c["claim_amount"], c["amount_before_cap"]), (15.0, 500.0, 500.0))

    def test_the_cap_holds_and_the_lines_keep_what_each_would_have_been(self):
        c = spf.claim_of(terms(cap=20), SUMS, {}, [MILK])
        self.assertEqual((c["amount_before_cap"], c["claim_amount"], c["capped"]), (22.5, 20.0, 1))
        self.assertEqual(sum(x["amount"] for x in c["lines"]), 22.5)
        self.assertEqual(spf.claim_of(terms(cap=30), SUMS, {}, [MILK])["capped"], 0)

    def test_another_suppliers_item_and_a_sale_level_row_are_not_claimed(self):
        c = spf.claim_of(terms(), SUMS, {}, [MILK])
        self.assertNotIn(JUICE, {x["item"] for x in c["lines"]})
        self.assertNotIn("", {x["item"] for x in c["lines"]})

    def test_units_returned_are_taken_off(self):
        back = {(A, MILK): [2.0, 8.0]}
        c = spf.claim_of(terms(), SUMS, back, [MILK])
        line = c["lines"][0]
        self.assertEqual((line["units"], line["discount"], line["returned_units"], line["amount"]), (8.0, 32.0, 2.0, 12.0))
        self.assertEqual((c["returned_units"], c["claim_amount"]), (2.0, 19.5))


class Returned(unittest.TestCase):
    LINES = [{"parent": "S1", "name": "L1", "idx": 1, "qty": 4, "rate": 96, "list_rate": 100},
             {"parent": "S1", "name": "L2", "idx": 2, "qty": 2, "rate": 98, "list_rate": 100}]
    ROWS = [{"parent": "S1", "line": 1, "promotion": "P-MILK", "store": A, "item": MILK, "units": "4", "discount": "16"},
            {"parent": "S1", "line": 2, "promotion": "P-OTHER", "store": A, "item": BREAD, "units": "2", "discount": "4"}]

    def test_part_of_a_line_takes_back_that_part(self):
        back = spf.returned([{"return_against": "S1", "source_line": "L1", "qty": -1}], self.LINES, self.ROWS, "P-MILK")
        self.assertEqual(back, {(A, MILK): [1.0, 4.0]})

    def test_another_promotions_line_and_a_line_of_another_sale_take_nothing(self):
        rets = [{"return_against": "S1", "source_line": "L2", "qty": -2}, {"return_against": "S9", "source_line": "L1", "qty": -1},
                {"return_against": "S1", "source_line": "", "qty": -1}]
        self.assertEqual(spf.returned(rets, self.LINES, self.ROWS, "P-MILK"), {})

    def test_never_more_than_the_line(self):
        back = spf.returned([{"return_against": "S1", "source_line": "L1", "qty": -9}], self.LINES, self.ROWS, "P-MILK")
        self.assertEqual(back, {(A, MILK): [4.0, 16.0]})


    def test_a_line_the_promotion_did_not_price_takes_nothing_back(self):
        lines = [{**self.LINES[0], "rate": 85}]                              # sold at the staff rate: never claimed
        self.assertEqual(spf.returned([{"return_against": "S1", "source_line": "L1", "qty": -1}], lines, self.ROWS, "P-MILK"), {})


    def test_two_rows_on_one_line_take_back_no_more_than_was_claimed(self):
        # a recalled basket can merge two promoted lines into one: each row alone does not price it, so neither is claimed
        rows = [{**self.ROWS[0], "units": "2", "discount": "8"}] * 2
        self.assertEqual(spf.returned([{"return_against": "S1", "source_line": "L1", "qty": -1}], self.LINES, rows, "P-MILK"), {})


class Counted(unittest.TestCase):
    """0.4: which sales count."""

    def line(self, **kw):
        return {"qty": 2, "rate": 90, "list_rate": 100, "typed_rate": 0, "rules": "", **kw}

    def test_a_line_at_the_promotions_own_price(self):
        self.assertTrue(spf.priced_by_the_promotion(self.line(), 20))
        self.assertTrue(spf.priced_by_the_promotion(self.line(qty=3, rate=33.33, list_rate=50), 50))     # to a cent a unit
        self.assertTrue(spf.priced_by_the_promotion(self.line(rate=100), 0))      # the bought item of a two-item deal
        self.assertTrue(spf.priced_by_the_promotion(self.line(typed_rate=85, rate=76.5), 17))     # a price typed below the list
        for kw, cut in (({"rate": 86}, 20), ({"rate": 85}, 20), ({"rate": 90}, 10), ({"list_rate": 0}, 20),
                        ({"typed_rate": 85, "rate": 76.5, "rules": "PR-1"}, 17)):
            self.assertFalse(spf.priced_by_the_promotion(self.line(**kw), cut), kw)

    def test_a_row_counts_with_its_own_line_once_a_sale(self):
        row = {"store": A, "item": MILK, "line": 2, "units": "2.0", "discount": "20.0", **self.line(), "line_item": MILK}
        got = spf.sums_of([{**row, "idx": 2, "n": 3}, {**row, "idx": 1, "n": 3}, {**row, "idx": 2, "n": 5, "line_item": BREAD},
                           {**row, "idx": 2, "n": -1}, {**row, "idx": 2, "n": 4, "rate": 86}])
        self.assertEqual(got, [{"store": A, "item": MILK, "units": 4.0, "discount": 40.0}])

    DURING, BEFORE = (D(2026, 12, 1), D(2026, 12, 7)), (D(2026, 11, 24), D(2026, 11, 30))

    def moved(self, changes, placed=None):
        return spf.order_changes([dict(zip(("name", "previous", "day"), c)) for c in changes], placed or {}, self.DURING, self.BEFORE)

    def test_a_changed_order_counts_once(self):
        self.assertEqual(self.moved([("O2", "O1", "2026-12-04"), ("O3", "O2", "2026-12-05")]),
                         {"out": ["O1", "O2"], "during": [], "before": []})
        self.assertEqual(self.moved([]), {"out": [], "during": [], "before": []})

    def test_an_order_changed_after_the_end_counts_where_it_was_placed(self):
        late = [("O2", "O1", "2026-12-09"), ("O3", "O2", "2026-12-10")]
        self.assertEqual(self.moved(late, {"O1": "2026-12-03"}), {"out": ["O1", "O2"], "during": ["O3"], "before": []})
        self.assertEqual(self.moved(late, {"O1": "2026-11-25"})["before"], ["O3"])
        self.assertEqual(self.moved(late, {"O1": "2026-12-08"}), {"out": ["O1", "O2"], "during": [], "before": []})
        # placed before the promotion and changed in it, then again after it: the promotion's days first
        self.assertEqual(self.moved([("O2", "O1", "2026-12-02"), ("O3", "O2", "2026-12-09")], {"O1": "2026-11-25"})["during"], ["O3"])

    def test_what_is_taken_out_and_put_in_only_where_the_sums_have_it(self):
        row = {"line": 1, "store": A, "item": MILK, "units": "2", "discount": "20"}
        x = {"is_return": 0, "idx": 1, "item": MILK, "store": A, "sales": 156.52, **self.line()}
        lines = [{**x, "parent": "O1", "day": "2026-12-03"}, {**x, "parent": "O2", "day": "2026-12-09"},
                 {**x, "parent": "O0", "day": "2026-11-25"}, {**x, "parent": "O1", "day": "2026-12-03", "item": BREAD, "idx": 2}]
        rows = [{**row, "parent": n} for n in ("O1", "O2", "O0")]

        def right(out, late=(), before=(), stores=()):
            return spf.put_right(lines, rows, set(out), {"during": set(late), "before": set(before)}, self.DURING, self.BEFORE,
                                 [MILK], list(stores))
        got = right({"O1"}, late={"O2"})
        self.assertEqual((sorted(r["units"] for r in got["during"]), got["before"], got["transactions"]), ([-2.0, 2.0], [], 0))
        self.assertEqual(spf.sums_of(got["shapes"]), [{"store": A, "item": MILK, "units": 0.0, "discount": 0.0}])
        got = right({"O0"}, before={"O2"})
        self.assertEqual((sorted(r["units"] for r in got["before"]), got["during"], got["shapes"], got["transactions"]), ([-2.0, 2.0], [], [], 0))
        self.assertEqual(right({"O2"}), {"shapes": [], "during": [], "before": [], "transactions": 0})    # its day is in neither
        self.assertEqual(right({"O1"}, stores=[B])["during"], [])

    def test_an_order_cancelled_whole_goes_with_its_return_and_one_cancelled_in_part_stays(self):
        ordered = [{"name": "O1", "item": MILK, "units": 2}, {"name": "O2", "item": MILK, "units": 2},
                   {"name": "O2", "item": BREAD, "units": 1}]
        cancels = [{"name": "X1", "sale": "O1", "item": MILK, "units": -2}, {"name": "X2", "sale": "O2", "item": MILK, "units": -2}]
        self.assertEqual(spf.cancelled_orders(cancels, ordered), {"O1", "X1"})


class Results(unittest.TestCase):
    DURING = [{"item": MILK, "store": A, "units": 10, "sales": 800}, {"item": MILK, "store": B, "units": 5, "sales": 400}]

    def test_the_results_and_the_lift(self):
        c = spf.claim_of(terms(), SUMS, {}, [MILK])
        costs = spf.costs_of([{"item_code": MILK, "warehouse": A, "valuation_rate": 60}],
                             [{"name": MILK, "valuation_rate": 50}])
        r = spf.results_of(self.DURING, [{"units": 6}, {"units": 4}], 12, costs, c, {"units": 12, "funding": 18})
        self.assertEqual((r["units"], r["sales"], r["discount"], r["funding"], r["net_cost"]), (15.0, 1200.0, 60.0, 22.5, 37.5))
        more = spf.results_of(self.DURING + [{"item": MILK, "store": A, "units": 128, "sales": 9000}], [], 12, costs, c, None)
        self.assertEqual((more["units"], more["promo_units"], more["funding"]), (143.0, 15.0, 22.5))    # 128 off it
        self.assertEqual((r["cost"], r["margin"], r["transactions"]), (850.0, 372.5, 12))       # A at 60, B at the item's 50
        self.assertEqual((r["lift"], r["forecast_units"], r["forecast_funding"]), (50.0, 12.0, 18.0))
        self.assertEqual(r["lift_words"], "+50%")

    def test_our_own_promotion_costs_its_discount_and_claims_nothing(self):
        c = spf.claim_of(terms(basis=spf.OWN), SUMS, {(A, MILK): [1.0, 4.0]}, [MILK])
        self.assertEqual((c["units"], c["discount"], c["returned_units"], c["claim_amount"], c["capped"]),
                         (14.0, 56.0, 1.0, 0.0, 0))
        self.assertEqual({x["amount"] for x in c["lines"]}, {0.0})
        r = spf.results_of(self.DURING, [{"units": 10}], 12, {(MILK, ""): 50}, c, None)
        self.assertEqual((r["funding"], r["net_cost"], r["cost"], r["margin"], r["lift"]), (0.0, 56.0, 750.0, 450.0, 50.0))
        r = spf.results_of(self.DURING, [], 12, {}, c, {"units": 12, "funding": 18})     # a funded like promotion
        self.assertEqual((r["forecast_units"], r["forecast_funding"]), (12.0, None))       # no funding forecast on our own

    def test_a_unit_with_no_cost_leaves_the_margin_blank_and_no_units_before_no_lift(self):
        c = spf.claim_of(terms(), SUMS, {}, [MILK])
        r = spf.results_of(self.DURING, [], 12, {(MILK, A): 60}, c, None)
        self.assertEqual((r["cost"], r["margin"], r["lift"], r["forecast_units"]), (None, None, None, None))
        # 0.3 (the walk of 19 Dec, V1): the number field would read 0%, so the words say there is nothing to compare
        self.assertEqual(r["lift_words"], "No sales before")

    def test_a_site_not_yet_updated_keeps_its_answers(self):
        # the record API leaves out a field the site lacks: the lift's words are never compared there, so an unchanged
        # press still says No change; on an updated site they are (the field's default is never blank)
        doc = {"units": 7.0, "lift": 0}
        self.assertFalse(spf.changed(doc, {"units": 7.0, "lift_words": "No sales before"}, spf.RESULTS, ()))
        doc["lift_words"] = "Press Work out"
        self.assertTrue(spf.changed(doc, {"units": 7.0, "lift_words": "No sales before"}, spf.RESULTS, ()))

    def test_the_lift_in_words(self):
        self.assertEqual([spf.lift_words(x) for x in (12.5, -20.0, 0.0, None, -0.0, -0.04, 1999900.0)],
                         ["+12.5%", "-20%", "+0%", "No sales before", "+0%", "+0%", "+1,999,900%"])
        self.assertIn("lift_words", spf.RESULTS)       # the press writes them
        self.assertIn("promo_units", spf.RESULTS)

    def test_as_many_days_before(self):
        self.assertEqual(spf.window_before(D(2026, 12, 1), D(2026, 12, 7)), (D(2026, 11, 24), D(2026, 11, 30)))
        self.assertEqual(spf.window_before(D(2026, 12, 1), D(2026, 12, 3)), (D(2026, 11, 28), D(2026, 11, 30)))


class Clashes(unittest.TestCase):
    PROMO = {"name": "P-MILK", "start": D(2026, 12, 1), "end": D(2026, 12, 7)}

    def other(self, **kw):
        o = {"name": "P-2", "title": "Dairy week", "start": D(2026, 12, 5), "end": D(2026, 12, 12), "items": [MILK],
             "groups": [], "stores": [A]}
        o.update(kw)
        return o

    def test_an_overlap_on_an_item_and_a_store(self):
        (c,) = spf.clashes_of(self.PROMO, [MILK], {MILK: "Dairy"}, [A, B], [self.other()])
        self.assertEqual((c["promotion"], c["items"], c["stores"], c["starts"]), ("P-2", MILK, A, "2026-12-05"))

    def test_by_group_with_no_dates_at_every_store(self):
        (c,) = spf.clashes_of(self.PROMO, [MILK], {MILK: "Dairy"}, [A], [self.other(items=[], groups=["Dairy"], start=None,
                                                                                          end=None, stores=[])])
        self.assertEqual((c["items"], c["stores"], c["starts"]), (MILK, A, None))

    def test_no_clash_on_other_days_other_stores_other_items_or_itself(self):
        others = [self.other(start=D(2026, 12, 8)), self.other(stores=["Elsewhere"]), self.other(items=[JUICE]),
                  self.other(name="P-MILK")]
        self.assertEqual(spf.clashes_of(self.PROMO, [MILK], {MILK: "Dairy"}, [A, B], others), [])


class Words(unittest.TestCase):
    def test_the_summary_and_the_claims_words(self):
        p = spf.promotion_of(MASTER, TODAY)
        c = spf.claim_of(terms(cap=20), SUMS, {(A, MILK): [1.0, 4.0]}, [MILK])
        r = spf.results_of([{"item": MILK, "store": A, "units": 14, "sales": 1100}], [{"units": 10}], 9, {}, c, None)
        s = spf.summary_of(p, r, c, [{"promotion": "P-2"}], "KES", 7)
        self.assertEqual(s, "14.00 units sold (14.00 on the promotion), 1,100.00 KES before tax, 56.00 KES discount given, +40% units on the 7 days "
                            "before. Funding 20.00 KES (capped: 21.00 before the cap), net cost 36.00 KES. 1 other promotion "
                            "clashes: P-2.")
        self.assertEqual(spf.claim_summary(p, terms(cap=20), c, "KES"),
                         "Dairy Co pays 1.50 KES a unit on 14.00 units for Milk 20% off, 2026-12-01 to 2026-12-07 (1.00 "
                         "units returned taken off): 20.00 KES, capped at 20.00 KES.")

    def test_our_own_promotions_summary_names_no_funding(self):
        p = spf.promotion_of(MASTER, TODAY)
        c = spf.claim_of(terms(basis=spf.OWN), SUMS, {}, [MILK])
        r = spf.results_of([{"item": MILK, "store": A, "units": 15, "sales": 1200}], [{"units": 10}], 9,
                           {(MILK, ""): 50}, c, None)
        self.assertEqual(spf.summary_of(p, r, c, [], "KES", 7),
                         "15.00 units sold (15.00 on the promotion), 1,200.00 KES before tax, 60.00 KES discount given, +50% units on the 7 days "
                         "before. No supplier funds it: net cost 60.00 KES, margin 450.00 KES.")
        r = spf.results_of([{"item": MILK, "store": A, "units": 15, "sales": 1200}], [], 9, {}, c, None)
        self.assertTrue(spf.summary_of(p, r, c, [], "KES", 7).endswith("No supplier funds it: net cost 60.00 KES."))

    def test_the_lift_names_the_days_it_was_measured_on(self):
        p = spf.promotion_of({**MASTER, "end_date": "2026-12-31"}, TODAY)
        c = spf.claim_of(terms(), SUMS, {}, [MILK])
        r = spf.results_of([{"item": MILK, "store": A, "units": 14, "sales": 1100}], [{"units": 10}], 9, {}, c, None)
        self.assertIn("+40% units on the 10 days before", spf.summary_of(p, r, c, [], "KES", 10))
        self.assertIn("+40% units on the day before.", spf.summary_of(p, r, c, [], "KES", 1))

    def test_the_lines_are_rounded_to_the_cent_and_the_claim_is_their_sum(self):
        sums = [{"store": s, "item": MILK, "units": "1", "discount": "0.09"} for s in ("S1", "S2", "S3", "S4", "S5")]
        c = spf.claim_of(terms(basis=spf.SHARE, share=50), sums, {}, [MILK])
        self.assertEqual([x["amount"] for x in c["lines"]], [0.04] * 5)       # 0.045 each, to the cent as stored
        self.assertEqual(c["claim_amount"], 0.2)

    def test_an_unchanged_result_is_not_written_again(self):
        self.assertFalse(spf.changed({"units": 1.0, "summary": "x", "clashes": [{"promotion": "P"}]},
                                     {"units": 1, "summary": "x", "clashes": [{"promotion": "P"}]}, ("units", "summary"), ("clashes",)))
        self.assertTrue(spf.changed({"units": 1.0}, {"units": 2}, ("units",), ()))


class Press(unittest.TestCase):
    def body(self, records, point="desk_action/1"):
        return {"point": point, "context": {"v": 1, "records": records, "user": "u@x"}}

    def test_one_funding_a_press(self):
        self.assertEqual(spf.record_of_press(self.body([{"doctype": spf.FUNDING, "name": "SPF-1"}])), ("SPF-1", "u@x"))
        for bad in (self.body([]), self.body([{"doctype": spf.CLAIM, "name": "X"}]),
                    self.body([{"doctype": spf.FUNDING, "name": "A"}, {"doctype": spf.FUNDING, "name": "B"}]),
                    self.body([{"doctype": spf.FUNDING, "name": "A"}], point="check/1")):
            with self.assertRaises(ValueError):
                spf.record_of_press(bad)


if __name__ == "__main__":
    unittest.main()
