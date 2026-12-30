"""S43's rules (copay.py): the add-on's co-pay rules in every combination, the price-list rule, who may buy on cover, returns.

    python3 -m unittest discover -s samples/s43_third_party_payer/tests -p 'test_*.py'

The add-on-shaped fixture: two covered lines, A (gross 600, the shop's discount 60, so 540) and B (gross 400, discount 40,
so 360, with extra-item pay of 2 a unit on 5 units). Covered before the discount 990, after it 890; the sale is 900.
Each case below is worked by hand from the add-on's own case comments (cases 1-8).
"""

import itertools
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import copay as C  # noqa: E402

TODAY = "2026-10-23"


def plan(**kw):
    p = dict(name="P1", title="Generic Plan", payer="GEN", active=1, copay_percent=0, invoice_upper_limit=0,
             max_patient_amount=0, discount_order=C.BEFORE_LIMIT, copay_order=C.BEFORE_DISCOUNT,
             covers=C.FORMULARY_ONLY, no_partial_refund=0,
             formulary=[{"item_code": "A", "covered": 1}, {"item_code": "B", "covered": 1, "extra_pay": 2}])
    p.update(kw)
    return p


MEMBER = dict(name="M1", customer="C1", plan="P1", active=1, valid_from="2026-01-01", valid_to="2026-12-31")


def shaped_sale(**kw):
    r = dict(sale_ref="S1", customer="C1", date=TODAY, precision=2,
             lines=[dict(line_id="1", item_code="A", item_group="Medicine", qty=6, conversion_factor=1, amount=540,
                         discount=60),
                    dict(line_id="2", item_code="B", item_group="Medicine", qty=5, conversion_factor=1, amount=360,
                         discount=40)])
    r.update(kw)
    return r


def split(**pkw):
    a = C.coverage(shaped_sale(), plan(**pkw), MEMBER, False)
    return a["answer"], a["totals"]["payer_share"], a["totals"]["patient_share"]


class AddOnCases(unittest.TestCase):
    """Each case's payer and patient shares, worked by hand (the module docstring's fixture)."""

    def test_case_1_no_copay_no_limit(self):          # the patient pays only the extra-item pay
        self.assertEqual(split(), ("cover", "890.00", "10.00"))

    def test_case_2_copay_before_the_discount(self):  # 20% of 990: the discount is wholly the payer's
        self.assertEqual(split(copay_percent=20), ("cover", "692.00", "208.00"))

    def test_case_3_maximum_patient_amount(self):     # 198 capped at 150
        self.assertEqual(split(copay_percent=20, max_patient_amount=150), ("cover", "740.00", "160.00"))

    def test_case_4_limit_on_the_amount_after_the_discount(self):
        # 700 inside the limit (after the discount) is 778.65 before it; 20% of that is 155.73
        self.assertEqual(split(copay_percent=20, invoice_upper_limit=700), ("cover", "544.27", "355.73"))

    def test_case_5_limit_on_the_amount_before_the_discount(self):
        # 700 before the discount is 629.29 after it; 20% of 700 is 140
        self.assertEqual(split(copay_percent=20, invoice_upper_limit=700, discount_order=C.AFTER_LIMIT),
                         ("cover", "489.29", "410.71"))

    def test_case_6_copay_after_the_discount(self):   # 20% of 890: the patient shares the discount
        self.assertEqual(split(copay_percent=20, copay_order=C.AFTER_DISCOUNT), ("cover", "712.00", "188.00"))

    def test_case_7_after_the_discount_with_a_maximum(self):
        self.assertEqual(split(copay_percent=20, copay_order=C.AFTER_DISCOUNT, max_patient_amount=150),
                         ("cover", "740.00", "160.00"))

    def test_case_8_after_the_discount_with_a_limit(self):
        self.assertEqual(split(copay_percent=20, copay_order=C.AFTER_DISCOUNT, invoice_upper_limit=700),
                         ("cover", "560.00", "340.00"))

    def test_a_limit_above_the_sale_changes_nothing(self):
        self.assertEqual(split(copay_percent=20, invoice_upper_limit=5000), split(copay_percent=20))

    def test_full_copay_leaves_the_payer_nothing(self):
        self.assertEqual(split(copay_percent=100, copay_order=C.AFTER_DISCOUNT), ("cover", "0.00", "900.00"))


GRID = dict(
    copay_percent=(0, 20, 100),
    invoice_upper_limit=(0, 300, 5000),
    max_patient_amount=(0, 25, 10000),
    discount=(0, 50),
    discount_order=(C.BEFORE_LIMIT, C.AFTER_LIMIT),
    copay_order=(C.BEFORE_DISCOUNT, C.AFTER_DISCOUNT),
    extra_pay=(0, Decimal("3.333")),
    uncovered=(0, 1),
    max_qty=(0, 2),
)


def grid_case(copay_percent, invoice_upper_limit, max_patient_amount, discount, discount_order, copay_order, extra_pay,
              uncovered, max_qty):
    p = plan(copay_percent=copay_percent, invoice_upper_limit=invoice_upper_limit,
             max_patient_amount=max_patient_amount, discount_order=discount_order, copay_order=copay_order,
             formulary=[{"item_code": "A", "covered": 1, "extra_pay": extra_pay, "max_qty": max_qty},
                        {"item_group": "Medicine", "covered": 1}, {"item_code": "U", "covered": 0}])
    lines = [dict(line_id="1", item_code="A", item_group="Medicine", qty=3, conversion_factor=1,
                  amount=Decimal("333.33") - discount, discount=discount),
             dict(line_id="2", item_code="B", item_group="Medicine", qty=1, conversion_factor=2,
                  amount=Decimal("120.01"), discount=0)]
    if uncovered:
        lines.append(dict(line_id="3", item_code="U", item_group="Medicine", qty=1, amount=Decimal("45.5"), discount=0))
    return p, shaped_sale(lines=lines)


class EveryCombination(unittest.TestCase):
    """DO-5's first *done when*: the split holds in every rule combination (3·3·3·2·2·2·2·2·2 = 1,728 sales)."""

    def test_every_combination_splits_the_sale_exactly_and_within_the_rules(self):
        n = 0
        for combo in itertools.product(*GRID.values()):
            kw = dict(zip(GRID, combo))
            p, req = grid_case(**kw)
            a = C.coverage(req, p, MEMBER, False)
            with self.subTest(**{k: str(v) for k, v in kw.items()}):
                self.assertEqual(a["answer"], "cover")
                tot = sum(Decimal(str(l["amount"])) for l in req["lines"])
                pay, pat = Decimal(a["totals"]["payer_share"]), Decimal(a["totals"]["patient_share"])
                self.assertEqual(pay + pat, tot)                                     # to the cent, always
                self.assertEqual(sum(Decimal(l["payer_share"]) for l in a["lines"]), pay)
                for l, r in zip(a["lines"], req["lines"]):
                    self.assertGreaterEqual(Decimal(l["payer_share"]), 0)
                    self.assertLessEqual(Decimal(l["payer_share"]), Decimal(str(r["amount"])))
                    self.assertEqual(Decimal(l["payer_share"]) + Decimal(l["patient_share"]), Decimal(str(r["amount"])))
                if uncov := [l for l in a["lines"] if l["item_code"] == "U"]:
                    self.assertEqual(uncov[0]["payer_share"], "0")                   # an uncovered line is the patient's
                    self.assertFalse(uncov[0]["covered"])
                    self.assertTrue(uncov[0]["sellable"])
                rules = a["rules"]
                if kw["max_patient_amount"]:
                    self.assertLessEqual(Decimal(rules["copay"]), Decimal(kw["max_patient_amount"]))
                if kw["invoice_upper_limit"]:
                    self.assertLessEqual(pay, Decimal(kw["invoice_upper_limit"]))
                self.assertLessEqual(pay, Decimal(rules["covered_net"]))
                if kw["copay_percent"] == 100 and not kw["max_patient_amount"]:
                    self.assertEqual(pay, 0)
                n += 1
        self.assertEqual(n, 1728)

    def test_a_higher_copay_never_raises_the_payers_share(self):
        for combo in itertools.product(*[v for k, v in GRID.items() if k != "copay_percent"]):
            kw = dict(zip([k for k in GRID if k != "copay_percent"], combo))
            shares = [Decimal(C.coverage(grid_case(copay_percent=c, **kw)[1], grid_case(copay_percent=c, **kw)[0],
                                         MEMBER, False)["totals"]["payer_share"]) for c in (0, 20, 100)]
            self.assertEqual(shares, sorted(shares, reverse=True), kw)

    def test_a_higher_limit_never_lowers_the_payers_share(self):
        keys = [k for k in GRID if k != "invoice_upper_limit"]
        for combo in itertools.product(*[GRID[k] for k in keys]):
            kw = dict(zip(keys, combo))
            shares = []
            for lim in (300, 5000):
                p, req = grid_case(invoice_upper_limit=lim, **kw)
                shares.append(Decimal(C.coverage(req, p, MEMBER, False)["totals"]["payer_share"]))
            self.assertLessEqual(shares[0], shares[1], kw)

    def test_a_line_at_zero_or_below_is_the_patients(self):
        p, req = grid_case(20, 0, 0, 0, C.BEFORE_LIMIT, C.BEFORE_DISCOUNT, 0, 0, 0)
        req["lines"][0].update(amount=-200, discount=0)
        a = C.coverage(req, p, MEMBER, False)
        self.assertEqual(a["lines"][0]["payer_share"], "0")
        for l in a["lines"]:
            self.assertGreaterEqual(Decimal(l["payer_share"]), 0)
        self.assertLessEqual(Decimal(a["totals"]["payer_share"]), Decimal("120.01"))

    def test_the_quantity_limit_covers_only_that_many_units(self):
        p, req = grid_case(0, 0, 0, 0, C.BEFORE_LIMIT, C.BEFORE_DISCOUNT, 0, 0, 2)
        line = C.coverage(req, p, MEMBER, False)["lines"][0]
        self.assertEqual((line["covered_qty"], line["qty_limit"], line["reason"]), ("2", "2", "over_limit"))
        self.assertEqual(line["payer_share"], "222.22")   # two of three units of 333.33


class LimitOverTheWholeSale(unittest.TestCase):
    """*Most units on a sale* is over the sale: two lots of a medicine, or two units of it, are two lines of the till."""

    def answer(self, *lines, rows=None, costs=None, **pkw):
        """Each line (stock units, conversion factor, what it costs) of item A at 10.00 a unit, a limit of 3."""
        req = shaped_sale(lines=[dict(line_id=str(i), item_code=code, item_group="Medicine", qty=Decimal(n) / cf, conversion_factor=cf,
                                      amount=Decimal(costs[i - 1]) if costs else Decimal(n) * 10, discount=0) for i, (code, n, cf) in enumerate(lines, 1)])
        a = C.coverage(req, plan(formulary=rows or [{"item_code": "A", "covered": 1, "max_qty": 3}], **pkw), MEMBER, False)
        return a["totals"], [(l["covered"], l["covered_qty"], l["payer_share"], l["patient_share"], l["reason"]) for l in a["lines"]]

    def test_two_lots_take_the_limit_once(self):
        t, lines = self.answer(("A", 3, 1), ("A", 3, 1))
        self.assertEqual((t["payer_share"], t["patient_share"]), ("30.00", "30.00"))
        self.assertEqual(lines, [(True, "3", "30.00", "0.00", None), (False, "0", "0", "30.00", "over_limit")])

    def test_the_limit_runs_out_inside_a_line_and_counts_stock_units(self):
        t, lines = self.answer(("A", 2, 2), ("A", 2, 1), ("A", 1, 1))              # a box of two, two loose, one more
        self.assertEqual((t["payer_share"], t["patient_share"]), ("30.00", "20.00"))
        self.assertEqual([(l[1], l[2], l[3]) for l in lines], [("2", "20.00", "0.00"), ("1", "10.00", "10.00"), ("0", "0", "10.00")])

    def test_with_a_copay_a_maximum_and_a_limit_on_the_amount(self):
        sale = (("A", 3, 1), ("A", 3, 1))
        self.assertEqual(self.answer(*sale, copay_percent=20)[0]["payer_share"], "24.00")                   # 30 less 6
        self.assertEqual(self.answer(*sale, copay_percent=20, max_patient_amount=4)[0]["payer_share"], "26.00")
        self.assertEqual(self.answer(*sale, copay_percent=20, invoice_upper_limit=20)[0]["payer_share"], "16.00")
        row = [{"item_code": "A", "covered": 1, "max_qty": 3, "extra_pay": 2}]
        self.assertEqual(self.answer(*sale, rows=row)[0]["payer_share"], "24.00")           # 2.00 on each of three units

    def test_a_line_is_never_paid_more_than_it_costs(self):
        """Full pay, one unit of four paid twice: 100.00 + 1.0025 + 1.0025 is 102.005, so 102.01 to spread. The cent left over
        went to the 100.00 line, 100.01 of it, and the till refused the whole answer."""
        t, lines = self.answer(("A", 1, 1), ("B", 4, 1), ("C", 4, 1), costs=("100.00", "4.01", "4.01"),
                               rows=[{"item_code": c, "covered": 1, "max_qty": 1} for c in "BC"] + [{"item_group": "Medicine", "covered": 1}])
        self.assertEqual([(l[2], l[3]) for l in lines], [("100.00", "0.00"), ("1.01", "3.00"), ("1.00", "3.01")])
        self.assertEqual((t["payer_share"], t["patient_share"]), ("102.01", "6.01"))

    def test_a_group_rows_limit_is_each_items_own(self):
        rows = [{"item_group": "Medicine", "covered": 1, "max_qty": 3}]
        t, lines = self.answer(("A", 3, 1), ("B", 4, 1), ("A", 1, 1), rows=rows)
        self.assertEqual((t["payer_share"], [l[1] for l in lines]), ("60.00", ["3", "3", "0"]))

    def test_however_the_till_splits_an_item_the_payer_pays_the_same(self):
        for limit, copay, whole in itertools.product((0, 1, 3, 7), (0, 15), (1, 4, 6)):
            rows = [{"item_code": "A", "covered": 1, "max_qty": limit}]
            once = self.answer(("A", whole, 1), rows=rows, copay_percent=copay)[0]
            for first in range(1, whole):
                self.assertEqual(self.answer(("A", first, 1), ("A", whole - first, 1), rows=rows, copay_percent=copay)[0], once)


class PriceList(unittest.TestCase):
    """A pharmacy's insurer rule: on a plan with a price list, an item off it or at zero on it is not the plan's: the
    customer pays it in full on the same sale, and the plan pays its share of the others."""

    def answer(self, prices, **pkw):
        return C.coverage(shaped_sale(), plan(price_list="Generic Insurer Prices", **pkw), MEMBER, False, prices,
                          {"title": "Generic Insurer", "active": 1})

    def test_both_items_listed_and_priced_is_covered(self):
        self.assertEqual(self.answer({"A": 100, "B": 80})["answer"], "cover")

    def test_an_item_off_the_list_is_the_customers_in_the_payers_words(self):
        a = self.answer({"A": 100})
        self.assertEqual(a["answer"], "cover")
        b = a["lines"][1]
        self.assertEqual((b["covered"], b["sellable"], b["reason"]), (False, True, "not_on_list"))
        self.assertEqual(b["message"], "B is not on Generic Insurer's list: the customer pays it.")       # VR-29
        self.assertEqual((b["payer_share"], b["patient_share"]), ("0", "360.00"))

    def test_an_item_at_zero_on_the_list_is_the_customers(self):
        a = self.answer({"A": 100, "B": 0})
        self.assertEqual((a["answer"], a["lines"][1]["reason"]), ("cover", "zero_on_list"))
        self.assertEqual(a["lines"][1]["message"], "B has no price on Generic Insurer's list: the customer pays it.")
        self.assertEqual((a["lines"][1]["payer_share"], a["lines"][1]["patient_share"]), ("0", "360.00"))

    def test_the_lines_own_rate_never_counts(self):
        # the till keeps the line's price when the plan's list has a zero row: the line carries 360, the list says 0
        self.assertEqual(self.answer({"A": 100, "B": 0})["lines"][1]["covered"], False)

    def test_the_listed_line_is_split_exactly_as_if_it_were_alone(self):
        # A alone: the plan pays 540 less 20% of 600 (the co-pay before the discount), the customer 120; B is all hers
        alone = C.coverage(shaped_sale(lines=shaped_sale()["lines"][:1]), plan(price_list="Generic Insurer Prices",
                           copay_percent=20), MEMBER, False, {"A": 100})
        mixed = self.answer({"A": 100}, copay_percent=20)
        self.assertEqual((alone["lines"][0]["payer_share"], alone["lines"][0]["patient_share"]), ("420.00", "120.00"))
        self.assertEqual([(l["payer_share"], l["patient_share"]) for l in mixed["lines"]],
                         [("420.00", "120.00"), ("0", "360.00")])
        self.assertEqual(mixed["totals"], {"payer_share": "420.00", "patient_share": "480.00", "total": "900.00"})

    def test_off_list_and_zero_on_list_split_the_same(self):
        off, zero = self.answer({"A": 100}, copay_percent=20), self.answer({"A": 100, "B": 0}, copay_percent=20)
        self.assertEqual([(l["payer_share"], l["patient_share"]) for l in off["lines"]],
                         [(l["payer_share"], l["patient_share"]) for l in zero["lines"]])
        self.assertEqual(off["totals"], zero["totals"])

    def test_a_sale_with_no_line_on_the_list_pays_nothing(self):
        a = self.answer({})
        self.assertEqual((a["answer"], a["totals"]["payer_share"], a["totals"]["patient_share"]),
                         ("cover", "0.00", "900.00"))      # the door's answer turns this into no_cover (test_service)

    def test_a_plan_without_a_price_list_never_judges_the_list(self):
        self.assertEqual([l["reason"] for l in C.coverage(shaped_sale(), plan(), MEMBER, False, {})["lines"]],
                         [None, None])


class WhoMayBuyOnCover(unittest.TestCase):
    def test_a_barred_customer_is_refused_in_the_brds_words(self):
        a = C.coverage(shaped_sale(), plan(), MEMBER, True, None, {"title": "Generic Insurer", "active": 1})
        self.assertEqual((a["answer"], a["code"]), ("no_cover", "barred"))
        self.assertEqual(a["message"], "C1 cannot buy on Generic Insurer.")                       # VR-30

    def test_no_member_record_is_no_cover(self):
        self.assertEqual(C.coverage(shaped_sale(), plan(), None, False)["code"], "no_member")

    def test_a_member_out_of_date_is_no_cover(self):
        self.assertEqual(C.coverage(shaped_sale(date="2027-01-01"), plan(), MEMBER, False)["code"], "no_member")

    def test_a_member_of_another_plan_is_no_cover(self):
        self.assertEqual(C.coverage(shaped_sale(), plan(name="P2"), MEMBER, False)["code"], "no_member")

    def test_an_inactive_plan_or_payer_is_no_cover(self):
        self.assertEqual(C.coverage(shaped_sale(), plan(active=0), MEMBER, False)["code"], "plan_off")
        self.assertEqual(C.coverage(shaped_sale(), plan(), MEMBER, False, None, {"active": 0})["code"], "plan_off")

    def test_no_cover_puts_the_whole_sale_on_the_patient(self):
        a = C.coverage(shaped_sale(), plan(), None, False)
        self.assertEqual(a["totals"], {"payer_share": "0", "patient_share": "900.00"})

    def test_the_claim_reference_is_the_same_on_every_press(self):
        r1 = C.coverage(shaped_sale(), plan(), MEMBER, False)["claim_ref"]
        self.assertEqual(r1, C.coverage(shaped_sale(), plan(copay_percent=20), MEMBER, False)["claim_ref"])
        self.assertEqual(r1, "GEN-S1")


TWO = [{"item_group": "Local", "covered": 1, "copay_percent": 10}, {"item_group": "Imported", "covered": 1, "copay_percent": 40}]


class ShareByProduct(unittest.TestCase):
    """A formulary row's own co-pay %. The sale: a local medicine of 300.00 at 10%, an imported one of 200.00 at 40%."""

    def answer(self, rows=TWO, lines=(("LOC", "Local", 300, 0), ("IMP", "Imported", 200, 0)), **pkw):
        req = shaped_sale(lines=[dict(line_id=str(i), item_code=c, item_group=g, qty=1, amount=a, discount=d) for i, (c, g, a, d) in enumerate(lines, 1)])
        a = C.coverage(req, plan(**dict(dict(formulary=rows, copay_percent=20, copay_order=C.AFTER_DISCOUNT), **pkw)), MEMBER, False)
        self.assertEqual(sum(Decimal(l["payer_share"]) for l in a["lines"]), Decimal(a["totals"]["payer_share"]))
        return [l["payer_share"] for l in a["lines"]]

    def test_each_line_has_its_own(self):
        self.assertEqual(self.answer(), ["270.00", "120.00"])

    def test_an_empty_one_is_the_plans_and_no_copay_is_none(self):
        self.assertEqual(self.answer([{"item_group": "Local", "covered": 1, "copay_percent": 0}, TWO[1]]), ["240.00", "120.00"])
        self.assertEqual(self.answer([{"item_group": "Local", "covered": 1, "no_copay": 1}, TWO[1]]), ["300.00", "120.00"])

    def test_an_items_own_row_wins_over_its_groups_and_a_parent_group_does_not_match(self):
        self.assertEqual(self.answer([*TWO, {"item_code": "IMP", "covered": 1, "copay_percent": 50}]), ["270.00", "100.00"])
        self.assertEqual(self.answer([*TWO, {"item_code": "IMP", "covered": 1}]), ["270.00", "160.00"])          # its own row, with the plan's 20%
        self.assertEqual(self.answer([{"item_group": "All Item Groups", "covered": 1, "copay_percent": 40}], covers=C.EVERY_ITEM), ["240.00", "160.00"])

    def test_on_a_plan_of_every_item_the_rows_say_what_differs(self):
        self.assertEqual(self.answer(TWO[1:], covers=C.EVERY_ITEM), ["240.00", "120.00"])

    def test_the_limit_is_shared_by_what_each_costs(self):
        # 400 of 500: 240 of the local, 160 of the imported; co-pay 24 and 64; the 100 past the limit is the customer's
        self.assertEqual(self.answer(invoice_upper_limit=400), ["216.00", "96.00"])

    def test_the_maximum_copay_takes_each_down_alike(self):
        self.assertEqual(self.answer(invoice_upper_limit=400, max_patient_amount=66), ["222.00", "112.00"])      # 88 of co-pay becomes 66: 18 and 48
        self.assertEqual(self.answer(invoice_upper_limit=400, max_patient_amount=88), ["216.00", "96.00"])

    def test_before_the_discount_each_lines_copay_is_of_its_own_price(self):
        lines = (("LOC", "Local", 270, 30), ("IMP", "Imported", 100, 100))                      # 30 of 300, and 80 of 200
        self.assertEqual(self.answer(lines=lines, copay_order=C.BEFORE_DISCOUNT), ["240.00", "20.00"])

    def test_a_copay_never_passes_its_own_line(self):
        rows = [TWO[0], {"item_group": "Imported", "covered": 1, "copay_percent": 100}]        # 200 of a line that costs 100: 100, and none of the other's
        lines = (("LOC", "Local", 300, 0), ("IMP", "Imported", 100, 100))
        self.assertEqual(self.answer(rows, lines=lines, copay_order=C.BEFORE_DISCOUNT), ["270.00", "0.00"])

    def test_one_share_on_the_sale_splits_as_a_plan_with_that_share(self):
        """Every rule combination: rows that all say 20% split to the cent as the plan's own 20% does."""
        for combo in itertools.product(*[v for k, v in GRID.items() if k != "copay_percent"]):
            kw = dict(zip([k for k in GRID if k != "copay_percent"], combo))
            p, req = grid_case(copay_percent=20, **kw)
            q = dict(p, copay_percent=70, formulary=[dict(r, copay_percent=20) for r in p["formulary"]])
            self.assertEqual(C.coverage(req, q, MEMBER, False)["lines"], C.coverage(req, p, MEMBER, False)["lines"], kw)

    def test_every_combination_with_two_shares_and_free_units_adds_up(self):
        n = 0
        for combo in itertools.product(*GRID.values(), (0, 5, 40), (0, 1)):
            kw, own, program = dict(zip(GRID, combo)), combo[-2], combo[-1]
            p, req = grid_case(**kw)
            p["formulary"][0]["copay_percent"] = own
            p.update(buy_units=2 * program, free_units=program)
            a = C.coverage(req, p, MEMBER, False)
            pay = Decimal(a["totals"]["payer_share"])
            with self.subTest(**{k: str(v) for k, v in kw.items()}, own=own, program=program):
                self.assertEqual(sum(Decimal(l["payer_share"]) for l in a["lines"]), pay)
                self.assertEqual(pay + Decimal(a["totals"]["patient_share"]), sum(Decimal(str(l["amount"])) for l in req["lines"]))
                for l, r in zip(a["lines"], req["lines"]):
                    self.assertTrue(0 <= Decimal(l["payer_share"]) <= Decimal(str(r["amount"])))
                if kw["invoice_upper_limit"]:
                    self.assertLessEqual(pay, kw["invoice_upper_limit"])
                if kw["max_patient_amount"]:
                    self.assertLessEqual(Decimal(a["rules"]["copay"]), kw["max_patient_amount"])
            n += 1
        self.assertEqual(n, 1728 * 6)

    def test_an_exact_half_cent_rounds_up_as_it_does_for_one_share(self):
        # 41.85 less 10% and 52.00 less 20% is 37.665 + 41.60 = 79.265, whatever the discount and the order it is compared in
        rows = [{"item_code": "A", "covered": 1, "copay_percent": 10}, {"item_group": "Medicine", "covered": 1}]
        for da, db in ((0, 0), ("0.37", "20.34"), ("0.74", "21.47"), ("1.48", "23.73")):
            lines = (("A", "Medicine", Decimal("41.85"), Decimal(da)), ("B", "Medicine", Decimal("52.00"), Decimal(db)))
            for order in (C.BEFORE_LIMIT, C.AFTER_LIMIT):
                self.assertEqual(sum(map(Decimal, self.answer(rows, lines=lines, discount_order=order))), Decimal("79.27"), (da, db, order))

    def test_a_line_with_no_copay_costs_the_customer_not_one_cent(self):
        rows = [{"item_code": "A", "covered": 1, "no_copay": 1}, {"item_group": "Medicine", "covered": 1}]
        for a, b, c in itertools.product(("0.01", "33.33", "100.00"), ("7.77", "33.35", "4.01"), ("0.05", "12.34", "9.99")):
            lines = [(k, "Medicine", Decimal(v), 0) for k, v in (("A", a), ("B", b), ("C", c))]
            self.assertEqual(self.answer(rows, lines=lines, copay_percent=33)[0], a)


class Program(unittest.TestCase):
    """*After 2 units bought, 1 is free*, on packs of 100.00; ``held`` is what the service counted before the sale."""

    def answer(self, *lines, held=None, **pkw):
        req = shaped_sale(program=held, lines=[dict(line_id=f"L{i}", item_code=c, item_group="Medicine", qty=Decimal(q) / cf, conversion_factor=cf,
                                                    amount=Decimal(q) * 100, discount=0) for i, (c, q, cf) in enumerate(lines, 1)])
        p = plan(**dict(dict(covers=C.EVERY_ITEM, formulary=[], copay_percent=100, buy_units=2, free_units=1), **pkw))
        return C.coverage(req, p, MEMBER, False)["lines"]

    def shares(self, *lines, **kw):
        return [(l["payer_share"], str(l["free_qty"])) for l in self.answer(*lines, **kw)]

    def test_the_third_is_free_and_the_count_starts_again(self):
        got = [self.shares(("A", 1, 1), held={"A": {"bought": b, "free": f}})[0] for b, f in ((0, 0), (1, 0), (2, 0), (2, 1), (3, 1), (4, 1), (4, 2))]
        self.assertEqual([g[0] for g in got], ["0", "0", "100.00", "0", "0", "100.00", "0"])

    def test_three_at_once_and_seven_at_once(self):
        self.assertEqual(self.shares(("A", 3, 1)), [("100.00", "1")])
        self.assertEqual(self.shares(("A", 7, 1)), [("200.00", "2")])
        self.assertEqual(self.shares(("A", 2, 1), ("A", 1, 1), ("B", 2, 1)), [("0", "0"), ("100.00", "1"), ("0", "0")])       # each item by itself

    def test_what_is_bought_pays_its_copay_and_the_free_one_none(self):
        self.assertEqual(self.shares(("A", 3, 1), copay_percent=20), [("260.00", "1")])
        rows = [{"item_code": "A", "covered": 1, "extra_pay": 5}]
        self.assertEqual(self.shares(("A", 3, 1), copay_percent=20, formulary=rows)[0][0], "252.00")              # 5 of each of the two, then 20% of 190

    def test_a_full_copay_with_a_maximum_is_not_the_customers_whole(self):
        # three packs, one free: 100% of the two is 200, and the customer pays 66 of it at most
        self.assertEqual(self.shares(("A", 3, 1), max_patient_amount=66), [("234.00", "1")])

    def test_the_count_is_in_stock_units(self):
        self.assertEqual(self.shares(("A", 30, 10), buy_units=20, free_units=10), [("1000.00", "10")])            # three strips of ten

    def test_a_free_pack_obeys_the_plans_ceilings(self):
        self.assertEqual(self.shares(("A", 1, 1), held={"A": {"bought": 2}}, invoice_upper_limit=60)[0][0], "60.00")

    def test_the_most_units_of_a_customer(self):
        def got(used, qty=2, **kw):
            (l,) = self.answer(("A", qty, 1), held={"A": {"used": used}}, copay_percent=20, buy_units=0, patient_units=3, patient_days=30, **kw)
            return l["payer_share"], l["covered_qty"], l["reason"], l["message"]
        said = "Generic Plan covers 3 of A for one customer in 30 days: the customer pays the rest."
        self.assertEqual(got(1), ("160.00", "2", None, None))
        self.assertEqual(got(2), ("80.00", "1", "over_limit", said))
        self.assertEqual(got(3)[1:], ("0", "over_limit", said))
        self.assertEqual(got(5)[0], "0")

    def test_where_the_customer_pays_what_they_buy_the_limit_counts_the_free_ones(self):
        kw = dict(patient_units=1, patient_days=0)
        self.assertEqual(self.shares(("A", 3, 1), held={"A": {"used": 0}}, **kw), [("100.00", "1")])
        (l,) = self.answer(("A", 1, 1), held={"A": {"bought": 4, "free": 1, "used": 1}}, **kw)
        self.assertEqual((l["payer_share"], l["message"]), ("0", "Generic Plan covers 1 of A for one customer: the customer pays the rest."))
        self.assertEqual(self.shares(("A", 6, 1), **kw), [("100.00", "1")])

    def test_the_cashier_reads_how_many_are_left_to_buy(self):
        def said(qty=1, **held):
            return self.answer(("A", qty, 1), held={"A": held})[0]["message"]
        self.assertEqual(said(), "1 more of A to buy on Generic Plan before one is free: the customer pays it.")
        self.assertEqual(said(bought=1), "The next A is free on Generic Plan: the customer pays this one.")
        self.assertEqual(said(bought=2, free=1), "1 more of A to buy on Generic Plan before one is free: the customer pays it.")

    def test_the_till_promises_no_other_free_one_past_the_most_units(self):
        kw = dict(patient_units=4, patient_days=365, held={"A": {"bought": 8, "free": 4, "used": 4}})
        said = "Generic Plan covers 4 of A for one customer in 365 days: the customer pays the rest."
        for qty in (1, 2, 3):
            (l,) = self.answer(("A", qty, 1), **kw)
            self.assertEqual((l["payer_share"], l["reason"], l["message"], l["why"]), ("0", "over_limit", said, said), qty)

    def test_a_large_quantity_is_counted_at_once(self):
        self.assertEqual(self.shares(("A", 3_000_001, 1), buy_units=2)[0][1], "1000000")

    def test_counted_unit_by_unit_or_at_once_it_is_the_same(self):
        for buy, gift, qty, bought in itertools.product((1, 2, 5), (1, 2, 3), (1, 4, 11, 23), (0, 1, 3)):
            one, all_ = ({"bought": Decimal(bought), "free": Decimal(0)} for _ in "ab")
            each = sum(C.take_free(one, Decimal(buy), Decimal(gift), Decimal(1)) for _ in range(qty))
            self.assertEqual((each, one), (C.take_free(all_, Decimal(buy), Decimal(gift), Decimal(qty)), all_))
            self.assertLessEqual(one["free"], one["bought"] // buy * gift)

    def test_what_comes_back_is_whole_units_and_all_of_them_with_the_last(self):
        self.assertEqual([C.give_back(1, 3, n) for n in (0, 1, 2, 3)], [0, 0, 1, 1])
        self.assertEqual([C.give_back(1, 2, n) for n in (1, 2)], [0, 1])

    def test_the_answers_code_names_the_free_units_and_fits_the_door(self):
        ctx = dict(currency_exponent=2, tax_included=True, customer="C1", currency="EGP", sale_ref="S1", date=TODAY, total_minor=30000 * 12,
                   lines=[dict(line_id=f"L{i}", item_code=f"I{i}", item_group="M", qty=3, uom="Nos", conversion_factor=1, rate_minor=10000,
                               discount_minor=0, amount_minor=30000) for i in range(1, 13)])
        out = C.door_coverage(ctx, plan(covers=C.EVERY_ITEM, formulary=[], copay_percent=100, buy_units=2, free_units=1), MEMBER, False)
        self.assertLessEqual(len(out["code"]), 140)
        self.assertEqual(C.free_of(out["code"]), {i: 1 for i in range(1, C.FREE_LINES + 1)})        # the others' stay owed
        self.assertEqual(C.free_of("allowance;free:L1=1,L12=0.5"), {1: 1, 12: Decimal("0.5")})
        self.assertEqual([C.free_of(c) for c in (None, "", "allowance")], [{}, {}, {}])


CLAIM = [{"line_id": "1", "qty": 6, "amount": "540", "payer_share": "427.86"},
         {"line_id": "2", "qty": 5, "amount": "360", "payer_share": "264.14"}]


class Returns(unittest.TestCase):
    def test_a_whole_return_gives_back_every_share(self):
        r = C.return_split(CLAIM, [{"line_id": "1", "qty": 6}, {"line_id": "2", "qty": 5}])
        self.assertEqual(r["totals"], {"payer_back": "692.00", "patient_back": "208.00"})

    def test_a_partial_return_gives_back_its_own_part(self):
        r = C.return_split(CLAIM, [{"line_id": "1", "qty": 3}])
        self.assertEqual(r["lines"][0], {"line_id": "1", "qty": "3", "amount_back": "270.00", "payer_back": "213.93",
                                         "patient_back": "56.07"})

    def test_returns_one_unit_at_a_time_add_up_to_the_sale(self):
        earlier, pay = [], Decimal(0)
        for _ in range(6):
            r = C.return_split(CLAIM, [{"line_id": "1", "qty": 1}], earlier)
            line = r["lines"][0]
            earlier.append(dict(line_id="1", qty=1, payer_back=line["payer_back"], amount_back=line["amount_back"]))
            pay += Decimal(line["payer_back"])
        self.assertEqual(pay, Decimal("427.86"))
        self.assertEqual(sum(Decimal(e["amount_back"]) for e in earlier), Decimal(540))

    def test_three_returns_of_a_third_add_up_to_the_cent(self):
        claim = [{"line_id": "1", "qty": 3, "amount": "100", "payer_share": "100"}]
        earlier = []
        for _ in range(3):
            line = C.return_split(claim, [{"line_id": "1", "qty": 1}], earlier)["lines"][0]
            earlier.append(dict(line_id="1", qty=1, payer_back=line["payer_back"], amount_back=line["amount_back"]))
        self.assertEqual([e["payer_back"] for e in earlier], ["33.33", "33.33", "33.34"])

    def test_no_partial_refund_refuses_part_of_a_sale(self):
        r = C.return_split(CLAIM, [{"line_id": "1", "qty": 6}], no_partial_refund=True)
        self.assertEqual((r["answer"], r["code"]), ("refuse", "partial_return"))
        r = C.return_split(CLAIM, [{"line_id": "1", "qty": 3}, {"line_id": "2", "qty": 5}], no_partial_refund=True)
        self.assertEqual(r["code"], "partial_return")

    def test_no_partial_refund_lets_the_whole_sale_back(self):
        r = C.return_split(CLAIM, [{"line_id": "1", "qty": 6}, {"line_id": "2", "qty": 5}], no_partial_refund=True)
        self.assertEqual(r["answer"], "cover")

    def test_whole_return_counts_only_the_lines_the_plan_paid(self):
        # POS build 2.1.0.749: a plan's *Returned whole* counts only the lines it paid a share of. Line 3 is a medicine
        # off the plan's list, paid in full by the customer (payer share 0): it comes back alone, all of it to the customer.
        claim = CLAIM + [{"line_id": "3", "qty": 2, "amount": "80", "payer_share": "0"}]
        r = C.return_split(claim, [{"line_id": "3", "qty": 2}], no_partial_refund=True)
        self.assertEqual(r["answer"], "cover")
        self.assertEqual(r["totals"], {"payer_back": "0", "patient_back": "80"})
        r = C.return_split(claim, [{"line_id": "3", "qty": 1}], no_partial_refund=True)
        self.assertEqual((r["answer"], r["totals"]), ("cover", {"payer_back": "0.00", "patient_back": "40.00"}))
        # the lines the plan paid, whole, without the customer's own line: every share back, to the cent
        r = C.return_split(claim, [{"line_id": "1", "qty": 6}, {"line_id": "2", "qty": 5}], no_partial_refund=True)
        self.assertEqual(r["answer"], "cover")
        self.assertEqual(r["totals"], {"payer_back": "692.00", "patient_back": "208.00"})
        # any paid line taken in part, or left behind, refuses the return, the customer's own line with it or not
        for back in ([{"line_id": "1", "qty": 6}],
                     [{"line_id": "1", "qty": 6}, {"line_id": "2", "qty": 4}],
                     [{"line_id": "3", "qty": 2}, {"line_id": "1", "qty": 3}],
                     [{"line_id": "3", "qty": 2}, {"line_id": "2", "qty": 5}]):
            r = C.return_split(claim, back, no_partial_refund=True)
            self.assertEqual((r["answer"], r["code"], r["lines"]), ("refuse", "partial_return", []), back)
        self.assertEqual(r["message"], "A sale the payer paid part of is returned whole: return every line it paid for.")
        # everything at once is a whole return too
        r = C.return_split(claim, [{"line_id": "1", "qty": 6}, {"line_id": "2", "qty": 5}, {"line_id": "3", "qty": 2}],
                           no_partial_refund=True)
        self.assertEqual(r["totals"], {"payer_back": "692.00", "patient_back": "288.00"})
        # the customer's own line back today, the paid lines whole next week: each passes, every share back once
        earlier = [dict(line_id="3", qty=2, payer_back="0", amount_back="80")]
        r = C.return_split(claim, [{"line_id": "1", "qty": 6}, {"line_id": "2", "qty": 5}], earlier, no_partial_refund=True)
        self.assertEqual((r["answer"], r["totals"]), ("cover", {"payer_back": "692.00", "patient_back": "208.00"}))
        # a paid line already returned in part is not whole any more: the rest of it, with every other paid line, is
        # refused, as the till refuses it (whole counts the line's own quantity, never what is left of it)
        earlier = [dict(line_id="1", qty=2, payer_back="142.62", amount_back="180.00")]
        r = C.return_split(claim, [{"line_id": "1", "qty": 4}, {"line_id": "2", "qty": 5}], earlier, no_partial_refund=True)
        self.assertEqual((r["answer"], r["code"]), ("refuse", "partial_return"))
        # without the rule, a part of a paid line comes back in proportion, as before
        r = C.return_split(claim, [{"line_id": "1", "qty": 3}])
        self.assertEqual(r["totals"], {"payer_back": "213.93", "patient_back": "56.07"})

    def test_more_than_the_sale_holds_is_refused(self):
        earlier = [dict(line_id="1", qty=6, payer_back="427.86", amount_back="540")]
        self.assertEqual(C.return_split(CLAIM, [{"line_id": "1", "qty": 1}], earlier)["code"], "over_return")
        self.assertEqual(C.return_split(CLAIM, [{"line_id": "9", "qty": 1}])["code"], "unknown_line")


class PlanCheck(unittest.TestCase):
    def test_a_good_plan_passes(self):
        self.assertEqual(C.check_plan(plan()), [])

    def test_each_bad_setting_is_named(self):
        bad = C.check_plan(plan(copay_percent=120, invoice_upper_limit=-1, discount_order="x", copay_order="y",
                                covers="z", formulary=[{"item_code": "A", "item_group": "G"}, {"item_code": "B",
                                                                                                "extra_pay": -1}]))
        self.assertEqual(len(bad), 7)
        bad = C.check_plan(plan(buy_units=2, patient_units=-1, formulary=[{"item_code": "A", "copay_percent": 120},
                                                                          {"item_code": "B", "copay_percent": 5, "no_copay": 1}]))
        self.assertEqual(len(bad), 4)


if __name__ == "__main__":
    unittest.main()
