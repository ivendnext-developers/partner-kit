"""S97's sums: what each sale gives, what a return takes back, what a reward takes, and an order once. Every figure is worked out by hand beside it."""

import unittest

import standin  # noqa: I001
import stc
from standin import World, campaign

CREAM, RICE, SERUM = ("CREAM", "Skincare", 1, 10.0), ("RICE", "Grocery", 10, 100.0), ("SERUM", "Serums", 1, 30.0)
G = "Goods"


def card(w: World, customer="C-1", **k) -> stc.Card:
    """The card as the service works it out, over the site's own answers."""
    svc = w.service()
    c = stc.campaign_of(w.campaigns[0])
    return svc.work_out(svc.site("https://northgate.example", "k:s"), c, customer, w.customers.get(customer, ""), lambda: 1, **k)[0]


def figures(w: World, **k) -> tuple:
    c = card(w, **k)
    return c.earned, c.swapped, c.held


class SpentTest(unittest.TestCase):
    def test_the_customers_own_example(self):
        """20 spent is 1 stamp, 40 is 2, 19 is none; two sales of 19 are none."""
        for total, n in ((20, 1), (40, 2), (19, 0), (39.99, 1), (59.5, 2)):
            w = World()
            w.sale(total)
            self.assertEqual(figures(w)[0], n, total)
        w = World()
        w.sale(19), w.sale(19)
        self.assertEqual(figures(w), (0, 0, 0))

    def test_a_store_that_rounds_cash_counts_what_was_paid(self):
        w = World()
        w.sale(39.99, base_rounded_total=40.0)
        self.assertEqual(figures(w)[0], 2)

    def test_the_most_a_sale_gives(self):
        w = World(campaign(most_a_sale=3))
        w.sale(500), w.sale(45)
        self.assertEqual(figures(w)[0], 3 + 2)

    def test_with_no_till_listed_another_companys_sale_is_not_in_it(self):
        w = World()
        w.sale(40), w.sale(40, company="Other Co"), w.sale(40, customer="C-2")
        self.assertEqual(figures(w)[0], 2)

    def test_its_days_its_tills_and_its_named_customers(self):
        w = World(campaign(tills=[{"pos_profile": "Mall Till 1"}], collect_until="2026-06-30"))
        w.sale(40, day="2026-05-01"), w.sale(40, day="2026-06-30")
        w.sale(40, day="2026-04-30"), w.sale(40, day="2026-07-01"), w.sale(40, pos_profile="Airport Till"), w.sale(40, customer="C-2"), w.sale(40, company="Other Co", pos_profile="Their Till")
        self.assertEqual(figures(w)[0], 4)

    def test_a_return_takes_back_what_the_kept_goods_no_longer_earn(self):
        """45 gives 2; 5 back: 40 left, still 2; 5 more back: 35 left, 1."""
        w = World()
        s = w.sale(45, lines=[("TEA", G, 9, 45.0)])
        w.back(s, {1: 1})
        self.assertEqual(figures(w)[0], 2)
        w.back(s, {1: 1})
        self.assertEqual(figures(w)[0], 1)

    def test_a_sale_returned_whole_gives_nothing_whatever_a_fee_kept(self):
        w = World()
        s = w.sale(100, lines=[("TEA", G, 5, 100.0)])
        w.back(s, {1: 5}, fee=25)
        self.assertEqual(figures(w), (0, 0, 0))

    def test_empties_handed_in_on_the_same_sale_are_not_goods_sold(self):
        """Three things for 115.00 and two empty crates back for 4.00: 111.00 paid, 5 stamps. One thing for 5.00 comes back: 106.00, 5 stamps still."""
        w = World()
        s = w.sale(111, lines=[("RICE", "Grocery", 1, 60.0), ("OIL", "Grocery", 1, 50.0), ("SALT", "Grocery", 1, 5.0), ("CRATE", "Grocery", -2, -4.0)])
        w.back(s, {3: 1})
        w.press()
        self.assertEqual(w.card()["stamps_held"], 5)

    def test_what_sells_nothing_new_gives_nothing(self):
        w = World()
        for mode in ("Quotation", "AR-SO", "AR / Advance Payment"):
            w.sale(400, mode=mode)
        self.assertEqual(figures(w)[0], 0)


class GoodsTest(unittest.TestCase):
    def test_only_the_goods_listed_with_the_groups_under_them(self):
        """Beauty holds Skincare and Serums: 40.00 of the 140.00 counts."""
        w = World(campaign(goods_are=stc.ONLY, goods=[{"item_group": "Beauty"}]))
        w.sale(140, lines=[RICE, CREAM, SERUM])
        self.assertEqual(figures(w)[0], 2)

    def test_goods_left_out_and_one_item_by_name(self):
        """A gift card earns when its value is spent, never when it is sold; the rice is left out by name: 40.00 of 190.00."""
        w = World(campaign(goods=[{"item_group": "Gift cards"}, {"item": "RICE", "item_group": "Skincare"}]))
        w.sale(190, lines=[RICE, CREAM, SERUM, ("GC50", "Gift cards", 1, 50.0)])
        self.assertEqual(figures(w)[0], 2)

    def test_tax_on_top_of_mixed_rates(self):
        """38.00 at 0% and 62.00 at 20%, tax on top: 112.40 is paid, the listed goods are 38.00, one stamp. By a share of the total they would be 42.71, two."""
        w = World(campaign(goods_are=stc.ONLY, goods=[{"item_group": "Skincare"}]))
        w.sale(112.4, base_net_total=100, lines=[("CREAM", "Skincare", 1, 38.0), ("WINE", "Grocery", 1, 62.0)])
        self.assertEqual(figures(w)[0], 1)

    def test_a_discount_on_the_whole_bill_comes_off_each_line(self):
        """10% off 100.00: 44.45 of listed goods is 40.01, two stamps; 44.43 is 39.99, one."""
        for amount, n in ((44.45, 2), (44.43, 1)):
            w = World(campaign(goods_are=stc.ONLY, goods=[{"item_group": "Skincare"}]))
            w.sale(90, base_discount_amount=10, lines=[("CREAM", "Skincare", 1, amount), ("RICE", "Grocery", 1, round(100 - amount, 2))])
            self.assertEqual(figures(w)[0], n, amount)

    def test_a_share_of_a_discount_is_worked_to_the_cent_as_the_receipt_shows_it(self):
        """33.33 less 10% is 30.00 on the receipt, not 29.997: a stamp for each 30.00."""
        w = World(campaign(goods_are=stc.ONLY, goods=[{"item_group": "Skincare"}], for_one=30))
        w.sale(90, base_discount_amount=10, lines=[("CREAM", "Skincare", 1, 33.33), ("RICE", "Grocery", 1, 66.67)])
        self.assertEqual(figures(w)[0], 1)

    def test_a_currency_of_three_places_keeps_them(self):
        """5.550 less 10% is 4.995, not 5.00: no stamp where one takes 5.000."""
        w = World(campaign(goods_are=stc.ONLY, goods=[{"item_group": "Beauty"}], for_one=5))
        w.sale(4.995, lines=[("CREAM", "Skincare", 1, 5.55)], base_discount_amount=0.555)
        w.press()
        self.assertEqual(w.card()["stamps_held"], 0)

    def test_a_discount_on_the_net_total_with_tax_on_top(self):
        """100.00 before tax, 10.00 off it: the goods stand at nine tenths, 36.00 of 40.00, whatever the tax makes of the total."""
        for per, n in ((36, 1), (36.5, 0)):
            w = World(campaign(goods_are=stc.ONLY, goods=[{"item_group": "Skincare"}], for_one=per))
            w.sale(108, base_net_total=90, base_discount_amount=10, apply_discount_on="Net Total", lines=[("CREAM", "Skincare", 1, 40.0), ("RICE", "Grocery", 1, 60.0)])
            self.assertEqual(figures(w)[0], n, per)

    def test_an_even_exchange_on_one_document_gives_nothing_and_no_error(self):
        w = World(campaign(goods_are=stc.ONLY, goods=[{"item_group": "Skincare"}]))
        w.sale(0, lines=[("CREAM", "Skincare", 1, 40.0), ("CREAM", "Skincare", -1, -40.0)])
        w.sale(0, base_discount_amount=0, lines=[])
        self.assertEqual(figures(w)[0], 0)

    def test_a_bill_given_away_whole(self):
        """100% off the whole bill: nothing is left of any line, and nothing divides by it."""
        w = World(campaign(goods_are=stc.ONLY, goods=[{"item_group": "Skincare"}]))
        w.sale(0, base_net_total=0, base_discount_amount=100, lines=[("CREAM", "Skincare", 1, 100.0)])
        w.sale(5, base_discount_amount=-5, lines=[("CREAM", "Skincare", 1, 0.0)])
        self.assertEqual(figures(w)[0], 0)

    def test_units_and_a_free_one(self):
        """One stamp for each 5 coffees: 12 is 2; a free unit never counts; 3 back leaves 9, 1."""
        w = World(campaign(count_by=stc.UNITS, for_one=5, goods_are=stc.ONLY, goods=[{"item_group": "Grocery"}]))
        s = w.sale(36, lines=[("COFFEE", "Grocery", 12, 36.0), ("COFFEE", "Grocery", 3, 0), CREAM])
        self.assertEqual(figures(w)[0], 2)
        w.back(s, {1: 3})
        self.assertEqual(figures(w)[0], 1)


class RewardTest(unittest.TestCase):
    def setUp(self):
        self.w = World()
        for _ in range(4):
            self.w.sale(40)                                     # 8 stamps

    def test_a_reward_that_took_money_off_three_lines_is_one_reward(self):
        self.w.sale(45, lines=[CREAM, SERUM, ("MASK", "Skincare", 1, 5.0)], reward={"HALF6": [1, 2, 3]})
        self.assertEqual(figures(self.w), (8 + 2, 6, 4))

    def test_a_reward_on_an_order_is_taken_once_however_it_is_changed_and_handed_over(self):
        o = self.w.sale(30, mode="Order", lines=[("RICE", G, 2, 20.0), CREAM], reward={"HALF6": [2]})
        self.assertEqual(figures(self.w), (8 + 1, 6, 3))
        o = self.w.changed(o, 60, [("RICE", G, 5, 50.0), CREAM], {"HALF6": [2]})
        self.assertEqual(figures(self.w), (8 + 3, 6, 5))
        o = self.w.changed(o, 80, [("RICE", G, 5, 50.0), ("CREAM", "Skincare", 3, 30.0)], {"HALF6": [2]})
        self.w.handed_over(o)
        self.assertEqual(figures(self.w), (8 + 4, 6, 6))

    def test_the_reward_taken_off_an_order_gives_its_stamps_back(self):
        o = self.w.sale(30, mode="Order", lines=[("RICE", G, 2, 20.0), CREAM], reward={"HALF6": [2]})
        self.w.changed(o, 20, [("RICE", G, 2, 20.0)])
        self.assertEqual(figures(self.w), (8 + 1, 0, 9))

    def test_a_canceled_order_gives_nothing_and_takes_nothing(self):
        o = self.w.sale(30, mode="Order", lines=[("RICE", G, 2, 20.0), CREAM], reward={"HALF6": [2]})
        self.w.back(o, {1: 2, 2: 1}, mode="Order")
        self.assertEqual(figures(self.w), (8, 0, 8))

    def test_an_order_first_placed_before_the_campaign_is_not_in_it(self):
        self.w.sale(200, "2026-05-02", mode="Order", **{stc.PREVIOUS: "OLD-1"})
        self.w.docs.append({**self.w.doc("S-005"), "name": "OLD-1", "posting_date": "2026-04-20", stc.PREVIOUS: None})
        self.assertEqual(figures(self.w)[0], 8)
        self.w.doc("OLD-1")["transaction_mode"] = "Quotation"             # an order made from a quote names its quote in the same field: it counts
        self.assertEqual(figures(self.w)[0], 8 + 10)

    def test_the_rewards_own_goods_come_back(self):
        """Ten groceries and a half-price cream. A bag of rice comes back: the 6 stay spent. The cream comes back: they are the customer's again."""
        s = self.w.sale(110, lines=[RICE, CREAM], reward={"HALF6": [2]})
        self.assertEqual(figures(self.w), (8 + 5, 6, 7))
        self.w.back(s, {1: 3})
        self.assertEqual(figures(self.w), (8 + 4, 6, 6))
        self.w.back(s, {2: 1})
        self.assertEqual(figures(self.w), (8 + 3, 0, 11))

    def test_the_cream_in_two_part_returns(self):
        s = self.w.sale(30, lines=[("RICE", G, 1, 10.0), ("CREAM", "Skincare", 2, 20.0)], reward={"HALF6": [2]})
        self.w.back(s, {2: 1})
        self.assertEqual(figures(self.w), (8 + 1, 6, 3))
        self.w.back(s, {2: 1})
        self.assertEqual(figures(self.w), (8, 0, 8))

    def test_a_return_after_the_swap_reads_below_zero_and_the_customer_is_told(self):
        big = self.w.sale(80, name="BIG", lines=[("TV", G, 1, 80.0)])         # 12 in all
        self.w.sale(10, lines=[CREAM], reward={"TEN11": [1]})
        self.assertEqual(figures(self.w), (12, 11, 1))
        self.w.back(big, {1: 1})
        self.assertEqual(figures(self.w), (8, 11, -3))
        self.assertIn("This customer has 3 stamps to make up.", self.w.press())

    def test_a_reward_at_another_companys_till_takes_nothing_here(self):
        self.w.sale(10, lines=[CREAM], reward={"HALF6": [1]}, company="Other Co")
        self.assertEqual(figures(self.w), (8, 0, 8))

    def test_another_coupon_takes_nothing(self):
        self.w.sale(10, lines=[CREAM], reward={"WELCOME": [1]})
        self.assertEqual(figures(self.w), (8, 0, 8))

    def test_two_rewards_on_one_sale(self):
        for _ in range(4):
            self.w.sale(40)
        self.w.sale(40, lines=[CREAM, SERUM], reward={"HALF6": [1], "HALF8": [2]})
        self.assertEqual(figures(self.w), (16 + 2, 14, 4))

    def test_a_coupon_renamed_in_the_season_keeps_the_rewards_already_taken(self):
        self.w.sale(10, lines=[CREAM], reward={"HALF6": [1]})
        self.w.coupons["CREAM HALF"] = self.w.coupons.pop("HALF6")
        self.w.campaigns[0]["steps"][0]["coupon"] = "CREAM HALF"
        self.w.sale(10, lines=[CREAM], reward={"CREAM HALF": [1]})
        self.assertEqual(figures(self.w), (8, 12, -4))

    def test_a_coupon_swapped_for_another_on_a_draft_is_not_the_steps(self):
        """The step's first coupon still stands under its own name, so it was another coupon, and it is nobody's stamps."""
        self.w.campaigns[0]["steps"][0]["coupon"] = "WELCOME"
        self.w.sale(10, lines=[CREAM], reward={"HALF6": [1]})
        self.assertEqual(figures(self.w), (8, 0, 8))

    def test_worked_out_from_says_where_each_stamp_came_from(self):
        self.w.sale(45, "2026-06-20", lines=[CREAM, ("RICE", G, 1, 35.0)], reward={"HALF6": [1]}, name="LAST")
        lines = card(self.w).words().split("\n")
        self.assertEqual((len(lines), lines[0], lines[-1]), (5, "20 Jun 2026  LAST  +2 (45), -6 HALF6", "1 Jun 2026  S-001  +2 (40)"))
        for _ in range(70):
            self.w.sale(20)
        lines = card(self.w).words().split("\n")
        self.assertEqual((len(lines), lines[-1]), (61, "and 15 earlier sales"))


class GroupTest(unittest.TestCase):
    def test_who_takes_part_is_the_customers_own_group_today(self):
        """Out of the group nothing is earned; back in it, every sale counts again."""
        w = World(campaign(customer_groups=[{"customer_group": "Retail"}]))
        w.customers["C-1"] = "Members"                       # a group under Retail
        w.sale(40)
        self.assertEqual(figures(w)[0], 2)
        w.customers["C-1"] = "Staff"
        self.assertEqual(figures(w)[0], 0)
        w.customers["C-1"] = "Retail"
        self.assertEqual(figures(w)[0], 2)


class CampaignTest(unittest.TestCase):
    def test_what_cannot_be_worked_out_is_named(self):
        for wrong, k in (("its days", {"collect_until": "2026-04-01"}), ("its days", {"swap_until": "2026-07-01"}), ("what one stamp takes", {"for_one": 0}),
                         ("its steps", {"steps": []}), ("", {}), ("", {"swap_until": None})):
            self.assertEqual(stc.campaign_of(campaign(**k)).wrong, wrong, k)

    def test_the_last_day_to_swap_is_the_last_day_to_collect_when_left_blank(self):
        self.assertEqual(stc.campaign_of(campaign(swap_until=None)).swap, stc.date_of("2026-07-31"))


if __name__ == "__main__":
    unittest.main()
