"""S97's button on a campaign in Desk, *Check campaign*: what to put right before Start, which rewards make a till ask for a manager, and how the campaign goes."""

import unittest

import standin  # noqa: I001
import stc
from standin import World, campaign

CREAM = ("CREAM", "Skincare", 1, 10.0)
LIMIT = "Past the 15% discount limit as of 10 Jul 2026, the till asks for a manager: HALF6 (50% off) and HALF8 (50% off), unless enough else is on the sale; TEN11 on a sale under 66.67."


def known(limit, *campaigns) -> World:
    """A site whose stores' limit is on a card already: a customer of another campaign bought something."""
    w = World(campaign(name="Old", title="Old", steps=[{"stamps": 9, "coupon": "WELCOME", "reward": "x"}]))
    w.limit = limit
    w.sale(20)
    w.press()
    w.campaigns[0]["collect_until"] = w.campaigns[0]["swap_until"] = "2026-07-01"
    w.campaigns += campaigns
    w.at[0] += 100
    return w


def tills_of(w) -> list:
    return [{k: r[k] for k in ("till", "stamps_given", "rewards_used", "taken_off")} for r in w.card()["by_till"]]


def ten(**k) -> dict:
    return campaign(**{"steps": [{"stamps": 11, "coupon": "TEN11", "coupon_first": "TEN11", "reward": "10 off"}], **k})


class BeforeStartTest(unittest.TestCase):
    def test_a_coupon_of_another_campaign(self):
        w = World(campaign(giving=0), campaign(name="Winter", title="Winter stamps"))
        level, said = w.look()
        self.assertEqual((level, said), ("warning", "HALF6, HALF8 and TEN11 also belong to Winter stamps, which is running. Make other coupons for this campaign: where both run, the tills refuse them. Then check again."))
        w.campaigns[1]["giving"] = 0
        self.assertIn("which is not running.", w.look()[1])
        w.campaigns[0]["giving"] = 1                                                                       # this one runs: the draft beside it says so, and is the one to put right
        self.assertEqual((w.look()[0], w.look("Winter")[0]), ("info", "warning"))
        w.campaigns[0]["giving"] = 0
        w.campaigns[1].update(collect_until="2026-06-30", swap_until="2026-07-09")                         # over: last season's coupon may be used again
        self.assertEqual(w.look()[0], "info")

    def test_every_reward_a_cashier_can_give(self):
        w = known(100.0, ten(giving=0))
        self.assertEqual(w.look(), ("success", "No reward goes past the discount limit. Choose Start or Resume under Actions."))
        w.inactive.add("TEN11")
        self.assertEqual(w.look(), ("warning", "TEN11 is switched off, so no till takes it. Tick Active on the coupon."))

    def test_a_coupon_of_another_store(self):
        """The first walk: Keene's coupon in Brattleboro's campaign, refused at the counter with the customer waiting."""
        w = World(ten(giving=0, tills=[{"pos_profile": standin.TILL}]))
        w.stores["TEN11"] = ("Airport - NG",)
        self.assertEqual(w.look()[0], "warning")
        self.assertTrue(w.look()[1].startswith("TEN11 is not for Mall: put every store that takes part on the coupon, under Applicability. Past the 15%"), w.look())
        w.campaigns[0]["giving"] = 1                                            # and while it runs: the next cashier meets it
        self.assertEqual(w.look()[0], "warning")
        w.stores["TEN11"] = ("Airport - NG", "Mall - NG")
        self.assertEqual(w.look()[0], "info")

    def test_a_coupon_no_till_takes_any_more_has_no_store_to_put_right(self):
        w = World(ten(giving=0, tills=[{"pos_profile": standin.TILL}]))
        w.stores["TEN11"] = ("Airport - NG",)
        w.inactive.add("TEN11")
        self.assertEqual(w.look(), ("warning", "TEN11 is switched off, so no till takes it. Tick Active on the coupon."))
        w.inactive.clear()
        w.campaigns[0].update(collect_until="2026-06-01", swap_until="2026-06-10")
        self.assertEqual(w.look(), ("success", "It is over."))

    def test_coupons_of_other_stores_are_said_once(self):
        w = World(campaign(giving=0, tills=[{"pos_profile": n} for n in (standin.TILL, "Till 2", "Till 3")]))
        w.tills.append({**w.tills[0], "name": "Till 2", "warehouse": "Airport - NG", "warehouse.warehouse_name": "Airport"})
        w.tills.append({**w.tills[0], "name": "Till 3", "warehouse": "Closed - NG", "warehouse.warehouse_name": "Closed", "disabled": 1})
        for n in ("HALF6", "HALF8"):
            w.stores[n] = ("Other",)
        w.stores["TEN11"] = ("Mall - NG",)
        self.assertTrue(w.look()[1].startswith("HALF6 and HALF8 are not for Airport and 1 more: put every store that takes part on the coupon, under Applicability. TEN11 is not for Airport: put every store that takes part on the coupon, under Applicability."), w.look())

    def test_a_coupon_that_ends_before_the_last_day_for_rewards(self):
        w = known(100.0, ten(giving=0))
        w.ends["TEN11"] = "2026-08-14"                                         # the last day itself
        self.assertEqual(w.look()[0], "success")
        w.ends["TEN11"] = "2026-08-13"
        self.assertEqual(w.look(), ("warning", "TEN11 ends before 14 Aug 2026, the last day for rewards: change End Date on the coupon."))
        w.undated.add("TEN11")                                                 # Has Effective Date unticked: the old dates stand there and count for nothing
        self.assertEqual(w.look()[0], "success")

    def test_a_campaign_with_no_reward(self):
        self.assertEqual(World(campaign(giving=0, steps=[{}])).look(), ("warning", "Add a step under Rewards first."))

    def test_the_stores_limit(self):
        self.assertEqual(known(15.0, campaign(giving=0)).look(), ("info", f"{LIMIT} Choose Start or Resume under Actions."))
        self.assertEqual(known(15.0, ten(giving=0)).look()[1], "Past the 15% discount limit as of 10 Jul 2026, the till asks for a manager: TEN11 on a sale under 66.67. Choose Start or Resume under Actions.")

    def test_the_stores_limit_as_it_is_now(self):
        """Raised to 40% since the first card: the card written last says so."""
        w = known(15.0, ten(giving=0))
        w.campaigns[0]["collect_until"] = w.campaigns[0]["swap_until"] = "2026-07-31"
        w.limit = 40.0
        w.sale(20, customer="C-2")
        w.press("C-2")
        self.assertIn("Past the 40% discount limit as of 10 Jul 2026, the till asks for a manager: TEN11 on a sale under 25.00.", w.look()[1])

    def test_before_the_first_card_the_limit_is_not_known(self):
        self.assertEqual(World(ten(giving=0)).look()[1], "Past the 15% discount limit iVendNext ships with (your stores may have another), the till asks for a manager: TEN11 on a sale under 66.67. "
                                                         "Choose Start or Resume under Actions.")

    def test_a_tills_own_limit(self):
        """15.00 off at 15%: half of 100.00 is no more than 50%, and 10.00 is past 20% on a sale under 50.00."""
        w = World(ten(giving=0, tills=[{"pos_profile": n} for n in (standin.TILL, "Till 2", "Till 3")]))
        w.tills[0]["custom_mpos_aggregate_discount_threshold"] = 50
        w.tills += [{**w.tills[0], "name": n, "custom_mpos_aggregate_discount_threshold": 20} for n in ("Till 2", "Till 3", "Till 4")]
        self.assertEqual(w.look()[1], "Past the 20% discount limit at Till 2 and 1 more, the till asks for a manager: TEN11 on a sale under 50.00. Choose Start or Resume under Actions.")
        w.campaigns[0]["tills"] = [{"pos_profile": standin.TILL}]
        self.assertEqual(w.look()[1], "Past the 50% discount limit, the till asks for a manager: TEN11 on a sale under 20.00. Choose Start or Resume under Actions.")

    def test_a_limit_of_nothing(self):
        """The stores' limit set to 0: every discount asks for a manager."""
        self.assertEqual(known(0.0, ten(giving=0)).look()[1], "Past the 0% discount limit as of 10 Jul 2026, the till asks for a manager: TEN11. Choose Start or Resume under Actions.")

    def test_two_stores_with_no_till_in_common_may_share_a_coupon(self):
        w = known(100.0, ten(giving=0, tills=[{"pos_profile": standin.TILL}]), ten(name="Airport", title="Airport", tills=[{"pos_profile": "Airport Till"}]))
        self.assertEqual(w.look()[0], "success")
        w.campaigns[-1]["tills"].append({"pos_profile": standin.TILL})
        self.assertEqual(w.look()[0], "warning")

    def test_amounts_in_two_currencies_have_no_sum(self):
        w = World(ten(tills=[{"pos_profile": standin.TILL}, {"pos_profile": "Muscat"}]))
        w.tills.append({**w.tills[0], "name": "Muscat", "currency": "OMR"})
        w.sale(180), w.sale(40, pos_profile="Muscat")
        w.press()
        self.assertIn("So far 11 stamps given, 0 rewards used. Past", w.look()[1])

    def test_a_reward_taken_back_while_it_runs(self):
        """The old step stays with its coupon switched off, as the guide says: that is no fault to put right."""
        w = known(100.0, ten())
        w.inactive.add("TEN11")
        self.assertEqual(w.look(), ("success", "It is running. No stamps are given yet."))

    def test_what_had_no_room_is_said_at_the_next_press(self):
        w = World(campaign(giving=0), campaign(name="Winter garden stamps", title="Winter garden stamps"))
        said = w.look()[1]
        self.assertTrue(said.endswith("the tills refuse them. Then check again."), said)

    def test_one_that_is_over_is_not_to_be_started(self):
        self.assertEqual(known(15.0, ten(giving=0, collect_until="2026-06-01", swap_until="2026-06-10")).look(), ("success", "It is over."))

    def test_many_rewards_are_counted_and_the_advice_is_kept(self):
        w = known(15.0, campaign(giving=0, steps=[{"stamps": n, "coupon": f"SPRING-REWARD-{n:02d}", "reward": "x"} for n in range(1, 13)]))
        for n in range(1, 13):
            w.coupons[f"SPRING-REWARD-{n:02d}"] = f"SPRING-REWARD-{n:02d}"
            w.terms[f"SPRING-REWARD-{n:02d}"] = ("Percent", 50)
        said = w.look()[1]
        self.assertRegex(said, r"SPRING-REWARD-01 \(50% off\), SPRING-REWARD-02 \(50% off\), SPRING-REWARD-03 \(50% off\) and 9 others, unless enough else is on the sale\. Choose Start")

    def test_a_long_answer_is_cut_between_sentences(self):
        w = World(campaign(giving=0), campaign(name="W", title="W" * 90), campaign(name="V", title="V" * 90, giving=0))
        said = w.look()[1]
        self.assertLessEqual(len(said), 280)
        self.assertTrue(said.endswith("the tills refuse them. Then check again."), said)


class HowItGoesTest(unittest.TestCase):
    def test_before_the_first_stamp(self):
        self.assertEqual(known(100.0, ten()).look(), ("success", "It is running. No stamps are given yet."))

    def test_what_each_till_gave_and_took(self):
        """9 stamps for 180.00 and 2 for 40.00 at another till; a reward of 6, 10.00 off, there."""
        w = World()
        w.tills.append({**w.tills[0], "name": "Airport Till", "warehouse.warehouse_name": "Airport"})
        w.sale(180), w.sale(50, lines=[("RICE", "Grocery", 1, 40.0), CREAM], reward={"HALF6": [2]}, pos_profile="Airport Till")
        w.press()
        self.assertEqual(tills_of(w), [{"till": "Airport Till", "stamps_given": 2, "rewards_used": 1, "taken_off": 10.0}, {"till": standin.TILL, "stamps_given": 9, "rewards_used": 0, "taken_off": 0.0}])
        self.assertTrue(w.look()[1].startswith("So far 11 stamps given, 1 reward used, 10.00 off. Past the 15%"), w.look())
        w.limit = 100.0
        w.press()
        self.assertEqual(w.look()[1], f"So far 11 stamps given, 1 reward used, 10.00 off. Airport Till: 2 stamps given, 1 reward used, 10.00 off. {standin.TILL}: 9 stamps given, 0 rewards used, 0.00 off.")

    def test_a_busy_campaign_still_says_which_rewards_need_a_manager(self):
        w = World()
        w.tills.append({**w.tills[0], "name": "Airport Till"})
        w.sale(2_000_000), w.sale(3_000_000, pos_profile="Airport Till"), w.sale(15000, lines=[("SOFA", "Beauty", 1, 15000.0)], reward={"HALF6": [1]})
        w.press()
        self.assertRegex(w.look()[1], r"^So far 250,750 stamps given, 1 reward used, 15,000\.00 off\. Past the 15% discount limit .* HALF6 .* TEN11 on a sale under 66\.67\.$")

    def test_cards_from_before_the_update_are_named(self):
        """9 stamps on a card the version before worked out, with no line for a till; 2 on one worked out since."""
        w = World(ten())
        w.sale(180), w.sale(40, customer="C-2")
        w.press(), w.press("C-2")
        w.card()["by_till"] = []
        self.assertTrue(w.look()[1].startswith("So far 2 stamps given, 0 rewards used, 0.00 off. Past the 15%") and w.look()[1].endswith("Not in it yet: 9 stamps on cards from before the app's update."), w.look())
        w.card("C-2")["by_till"] = []
        self.assertTrue(w.look()[1].startswith("So far 0 stamps given, 0 rewards used, 0.00 off. ") and "Not in it yet: 11 stamps on cards" in w.look()[1], w.look())

    def test_a_reward_brought_back_costs_nothing(self):
        w = World()
        w.sale(180)
        s = w.sale(10, lines=[CREAM], reward={"HALF6": [1]})
        w.press()
        self.assertEqual(tills_of(w), [{"till": standin.TILL, "stamps_given": 9, "rewards_used": 1, "taken_off": 10.0}])
        w.back(s, {1: 1})
        w.press()
        self.assertEqual(tills_of(w), [{"till": standin.TILL, "stamps_given": 9, "rewards_used": 0, "taken_off": 0.0}])

    def test_a_site_on_the_version_before(self):
        """It has no such lines on a card, no limit on a campaign and no button: nothing is sent it does not know."""
        c = campaign()
        del c["pp_stc_rewards"]
        w = World(c)
        w.sale(180)
        self.assertEqual((w.ask("HALF6"), "holds 9 stamps" in w.press()), ("allow", True))
        self.assertNotIn("by_till", w.card())
        self.assertEqual(w.open(w.card()["page_link"])[1]["held"], 9)


class PressTest(unittest.TestCase):
    def test_it_writes_nothing(self):
        w = World()
        w.look()
        self.assertFalse([c for c in w.calls if c[2]])

    def test_a_site_that_cannot_be_read(self):
        w = World()
        w.down = (403,)
        self.assertEqual(w.look(), ("warning", standin.app.REFUSED))
        w.down = (500,)
        self.assertEqual(w.look(), 503)

    def test_a_service_with_no_secret_for_the_button(self):
        """A partner's own server set up for the version before: it starts, and the button alone does not answer."""
        w = World()
        w.service(IVN_LOOK_SECRET="")
        self.assertEqual((w.look(), w.ask("WELCOME")), (401, "allow"))

    def test_a_press_that_names_no_campaign(self):
        w = World()
        for body in ({}, {"point": "desk_action/1"}, {"point": "desk_action/1", "context": {"records": []}}, {"point": "desk_action/1", "context": {"records": [{"name": 3}]}}):
            self.assertEqual(w.post("look", body)[0], 400, body)

    def test_a_campaign_named_too_long(self):
        w = World(ten(), ten(name="T" * 90, title="T" * 90))
        w.coupons["TEN11"] = "C" * 90
        self.assertRegex(w.look()[1], r"^C+… also belongs to T+…, which is running\. Make another coupon for this campaign: where both run, the tills refuse it\.")


if __name__ == "__main__":
    unittest.main()
