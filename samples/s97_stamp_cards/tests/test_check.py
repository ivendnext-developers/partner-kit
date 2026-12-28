"""S97's check before payment: a reward goes to a named customer who holds its stamps, once, and every refusal says what to do next."""

import json
import unittest

import standin  # noqa: I001
import app
import retailer
import stc
from standin import STORE_CUSTOMER, TILL_CUSTOMER, World, campaign

CREAM = ("CREAM", "Skincare", 1, 10.0)


def eight(*campaigns) -> World:
    w = World(*campaigns)
    for _ in range(4):
        w.sale(40)
    return w


class AllowTest(unittest.TestCase):
    def test_a_sale_with_no_coupon_and_a_refund_read_nothing(self):
        w = eight()
        self.assertEqual((w.ask(), w.ask("HALF6", stage="return"), w.calls), ("allow", "allow", []))

    def test_another_coupon_is_not_this_apps_to_judge(self):
        w = eight()
        self.assertEqual(w.ask("WELCOME"), "allow")
        self.assertEqual(len(w.calls), 1)                       # the list of campaigns, once a minute
        self.assertEqual((w.ask("WELCOME"), len(w.calls)), ("allow", 1))

    def test_the_stamps_held_let_a_reward_through(self):
        w = eight()
        self.assertEqual((w.ask("HALF6"), w.ask("HALF8", sale="another")), ("allow", "allow"))

    def test_the_site_says_the_customers_group_and_the_till(self):
        w = eight(campaign(customer_groups=[{"customer_group": "Retail"}], tills=[{"pos_profile": standin.TILL}]))
        self.assertEqual(w.ask("HALF6"), "allow")
        self.assertEqual(w.ask("HALF6", till="Airport Till"), "HALF6 is a reward of Spring stamps, which this till or customer is not part of. Remove the coupon.")
        w.customers["C-1"] = "Staff"
        self.assertEqual(w.ask("HALF6"), "HALF6 is a reward of Spring stamps, which this till or customer is not part of. Remove the coupon.")


class RefuseTest(unittest.TestCase):
    def test_a_short_card(self):
        w = World()
        w.sale(80)
        self.assertEqual(w.ask("HALF6"), "This customer holds 4 stamps; HALF6 needs 6. Stamps of this sale count once it is paid. Remove the coupon.")
        self.assertEqual(w.ask("HALF6", customer="C-2"), "This customer holds 0 stamps; HALF6 needs 6. Stamps of this sale count once it is paid. Remove the coupon.")

    def test_two_rewards_need_the_stamps_of_both(self):
        w = eight()
        self.assertEqual(w.ask("HALF6", "HALF8"), "This customer holds 8 stamps; these rewards need 14. Stamps of this sale count once it is paid. Remove a coupon.")

    def test_a_card_below_zero(self):
        w = eight()
        w.sale(10, lines=[CREAM], reward={"TEN11": [1]})
        self.assertEqual(w.ask("HALF6"), "This customer has 3 stamps to make up; HALF6 needs 6. Stamps of this sale count once it is paid. Remove the coupon.")

    def test_nobody_named_on_the_sale(self):
        w = eight()
        for who in ("", STORE_CUSTOMER, TILL_CUSTOMER):
            self.assertEqual(w.ask("HALF6", customer=who), "HALF6 is a stamp-card reward. Add the customer, or remove the coupon.", who)

    def test_the_code_is_the_one_the_cashier_typed(self):
        w = World()
        w.coupons["HALF6"] = "CREAM50"
        self.assertIn("; CREAM50 needs 6.", w.ask("HALF6"))

    def test_a_campaign_that_is_not_giving(self):
        said = "HALF6 is a reward of Spring stamps, which is not giving rewards now. Remove the coupon."
        for k in ({"giving": 0}, {"swap_until": "2026-07-08", "collect_until": "2026-06-30"}, {"collect_from": "2026-07-12"}):
            self.assertEqual(eight(campaign(**k)).ask("HALF6"), said, k)

    def test_the_last_day_holds_in_every_time_zone(self):
        """It is 10 July by UTC: a campaign that ended on the 9th, or begins on the 11th, is open somewhere."""
        for k in ({"swap_until": "2026-07-09", "collect_until": "2026-06-30"}, {"swap_until": "2026-07-10", "collect_until": "2026-06-30"}):
            self.assertEqual(eight(campaign(**k)).ask("HALF6"), "allow", k)

    def test_two_campaigns_and_one_coupon(self):
        copy = campaign(name="Autumn", title="Autumn", giving=0)
        self.assertEqual(eight(campaign(), copy).ask("HALF6"), "allow")                                    # a draft or a finished one blocks nothing
        self.assertEqual(eight(campaign(), {**copy, "giving": 1}).ask("HALF6"), "HALF6 is a reward in two running stamp campaigns. Remove the coupon and tell the office.")

    def test_two_companies_on_one_site(self):
        w = eight()
        self.assertEqual(w.ask("HALF6", company="Other Co"), "HALF6 is a reward of Spring stamps, which this till or customer is not part of. Remove the coupon.")
        w = eight(campaign(), campaign(name="Theirs", title="Theirs", company="Other Co"))
        self.assertEqual(w.ask("HALF6"), "allow")                                                          # each company's own campaign, one coupon

    def test_the_tills_listed_say_whose_campaign_it_is(self):
        """A group with two companies: another one's name stands on the campaign, which lists this company's till. It is this till's, and its sales count."""
        w = eight(campaign(company="Other Co", tills=[{"pos_profile": standin.TILL}]))
        w.sale(400, company="Other Co", pos_profile="Their Till")
        w.sale(10, lines=[CREAM], reward={"HALF6": [1]}, company="Other Co", pos_profile="Their Till")      # the same coupon in their own campaign takes their stamps
        self.assertEqual((w.ask("HALF6"), w.press().split(".")[0]), ("allow", "This customer holds 8 stamps"))
        said = "HALF6 is a reward of Spring stamps, which this till or customer is not part of. Remove the coupon."
        self.assertEqual(w.ask("HALF6", company="Other Co", till="Their Till"), said)
        both = eight(campaign(company="Other Co", tills=[{"pos_profile": standin.TILL}]), campaign(name="Theirs", title="Theirs", company="Other Co"))
        self.assertEqual(both.ask("HALF6"), "allow")                                                       # theirs runs beside it, at their own tills

    def test_a_campaign_for_each_store_and_one_coupon(self):
        """8 stamps at the mall, 6 at the airport. HALF6 swapped at the airport takes the airport's 6 and leaves the mall's 8."""
        w = World(campaign(tills=[{"pos_profile": standin.TILL}]), campaign(name="Airport", title="Airport", tills=[{"pos_profile": "Airport Till"}]))
        w.sale(160), w.sale(120, pos_profile="Airport Till")
        self.assertEqual(w.ask("HALF6", till="Airport Till", sale="A"), "allow")
        w.sale(10, lines=[CREAM], reward={"HALF6": [1]}, pos_profile="Airport Till", custom_mpos_sale_ref="a")
        self.assertIn("holds 0 stamps", w.ask("HALF6", till="Airport Till", sale="B"))
        self.assertEqual(w.ask("HALF6", sale="C"), "allow")
        self.assertIn("holds 8 stamps", w.press())

    def test_start_reaches_the_next_customer(self):
        w = eight(campaign(giving=0))
        self.assertIn("not giving", w.ask("HALF6"))
        w.campaigns[0]["giving"] = 1
        w.at[0] += 5
        self.assertEqual(w.ask("HALF6"), "allow")
        w.campaigns[0]["giving"] = 0                                                                       # and Pause, though the list of campaigns is kept a minute
        self.assertIn("not giving", w.ask("HALF6"))

    def test_a_service_that_rested_reads_the_list_again(self):
        """A hosted function stands still between two calls, and its running clock with it: the list's minute is a minute of the day."""
        w = World(campaign(giving=0, steps=[]))
        w.service()
        w.svc.clock = lambda: 0.0                                                                          # no running time passes
        self.assertEqual(w.ask("HALF6"), "allow")                                                          # nobody's coupon yet
        w.campaigns[0] = campaign()
        w.at[0] += 1200                                                                                    # twenty minutes later
        self.assertIn("holds 0 stamps", w.ask("HALF6"))

    def test_every_refusal_fits_with_the_longest_names(self):
        long, title = "W" * 130, "Spring and summer stamp campaign of every store " * 2
        for words in (stc.ADD_CUSTOMER, stc.NOT_GIVING, stc.NOT_HERE, stc.TWO_RUNNING, stc.IN_USE):
            said = stc.refuse(words, code=long, title=title)["reason"]
            self.assertLessEqual(len(said), 140)
            self.assertEqual(said[-20:], words[-20:])                                                      # what to do next is never cut
        for held in (0, -123456, 1234567):
            said = stc.too_few(held, [long], 1234)["reason"]
            self.assertLessEqual(len(said), 140)
            self.assertIn("needs 1,234. Stamps of this sale count once it is paid. Remove the coupon.", said)


class ChangeAndExchangeTest(unittest.TestCase):
    def test_an_order_changed_keeps_its_reward(self):
        """The till names the order a change replaces, so its own reward is not in the way."""
        w = eight()
        o = w.sale(30, mode="Order", lines=[("RICE", "Grocery", 2, 20.0), CREAM], reward={"HALF6": [2]})
        self.assertIn("holds 3 stamps", w.ask("HALF6"))
        self.assertEqual(w.ask("HALF6", changes_order=o), "allow")

    def test_and_it_is_not_judged_again(self):
        """The till asks at every change, a new pickup day too, and its change screen has no coupon to remove: paused, over, or short after a return, the order keeps
        the reward it took. A coupon the order did not take is judged as any."""
        w = eight()
        o = w.sale(30, mode="Order", lines=[("RICE", "Grocery", 2, 20.0), CREAM], reward={"HALF6": [2]})
        w.campaigns[0]["giving"] = 0
        self.assertEqual(w.ask("HALF6", changes_order=o), "allow")
        self.assertIn("HALF8 is a reward of Spring stamps, which is not giving", w.ask("HALF6", "HALF8", changes_order=o))

    def test_a_faulty_reward_swapped_for_the_same_one(self):
        """The new cream is asked about first, while the old one still stands: its 6 stamps are coming back with it."""
        w = eight()
        s = w.sale(30, lines=[("RICE", "Grocery", 2, 20.0), CREAM], reward={"HALF6": [2]})
        coming = {"invoice": s, "channel": "pos", "paid_by": [], "lines": [{"item_code": "CREAM", "item_group": "Skincare", "qty_milli": -1000, "amount_minor": -1000}]}
        self.assertIn("holds 3 stamps", w.ask("HALF6"))
        self.assertEqual(w.ask("HALF6", exchange_of=coming), "allow")
        coming["lines"][0].update(item_code="RICE", qty_milli=-2000, amount_minor=-2000)                   # the rice comes back: the cream's stamps stay spent
        self.assertIn("holds 2 stamps", w.ask("HALF6", exchange_of=coming, sale="other"))

    def test_and_one_handed_over_later(self):
        w = eight()
        o = w.sale(30, mode="Order", lines=[("RICE", "Grocery", 2, 20.0), CREAM], reward={"HALF6": [2]})
        d = w.handed_over(o)
        coming = {"invoice": d, "channel": "order", "paid_by": [], "lines": [{"item_code": "CREAM", "item_group": "Skincare", "qty_milli": -1000, "amount_minor": -1000}]}
        self.assertEqual(w.ask("HALF6", exchange_of=coming), "allow")


class TwoTillsTest(unittest.TestCase):
    BUSY = "HALF6 is being used for this customer at another till. Try again in two minutes, or remove the coupon."

    def test_one_reward_once(self):
        w = eight()
        self.assertEqual((w.ask("HALF6", sale="A"), w.ask("HALF6", sale="B", terminal="Counter 2")), ("allow", self.BUSY))

    def test_two_at_the_same_moment(self):
        """Both read the card before either writes it: the second's write is refused, so it reads again and finds the first."""
        w = eight()
        w.ask("HALF6", sale="warm")                                                                        # the card stands
        w.at[0] += 200
        first = []
        w.meanwhile = lambda: first.append(w.ask("HALF6", sale="A", terminal="Counter 1"))
        self.assertEqual((w.ask("HALF6", sale="B", terminal="Counter 2"), first), (self.BUSY, ["allow"]))

    def test_the_first_look_of_all_at_two_tills(self):
        w = eight()
        real, once = retailer.Site.new_card, []

        def slow(door, body, left):
            if not once:
                once.append("")
                once[0] = w.ask("HALF6", sale="A", terminal="Counter 1")
            return real(door, body, left)
        retailer.Site.new_card = slow
        try:
            self.assertEqual((w.ask("HALF6", sale="B", terminal="Counter 2"), once, len(w.cards)), (self.BUSY, ["allow"], 1))
        finally:
            retailer.Site.new_card = real

    def test_the_same_counter_begins_again_and_another_waits_two_minutes(self):
        w = eight()
        w.ask("HALF6", sale="A")
        self.assertEqual((w.ask("HALF6", sale="A"), w.ask("HALF6", sale="begun again")), ("allow", "allow"))
        self.assertEqual(w.ask("HALF6", sale="B", terminal="Counter 2"), self.BUSY)
        w.at[0] += stc.HOLD_S
        self.assertEqual(w.ask("HALF6", sale="B", terminal="Counter 2"), "allow")

    def test_two_tills_with_no_terminal(self):
        """Told apart by the POS day each has open: the same cashier's name at both, or none sent at all, makes no difference."""
        for who in ("ann@northgate.example", ""):
            w = eight()
            self.assertEqual((w.ask("HALF6", sale="A", terminal="", day="DAY-1", operator=who), w.ask("HALF6", sale="B", terminal="", day="DAY-1", operator=who)), ("allow", "allow"))
            self.assertEqual(w.ask("HALF6", sale="C", terminal="", day="DAY-2", operator=who), self.BUSY)

    def test_a_basket_sent_from_a_phone_is_the_same_sale_at_the_till(self):
        w = eight()
        self.assertEqual(w.ask("HALF6", sale="Ab12", terminal="Phone 4"), "allow")
        self.assertEqual(w.ask("HALF6", sale="sent:Ab12"), "allow")
        self.assertEqual(w.ask("HALF6", sale="C", terminal="Counter 2"), self.BUSY)

    def test_a_reward_paid_for_is_counted_once_not_twice(self):
        """14 held; one till takes 6 and is paid: 8 are left at once, for the other till's reward of 8."""
        w = eight()
        w.sale(120)
        self.assertEqual(w.ask("HALF6", sale="A"), "allow")
        self.assertEqual(w.ask("HALF8", sale="B", terminal="Counter 2"), "allow")                          # 14 less the 6 in use: 8
        w.sale(10, lines=[CREAM], reward={"HALF6": [1]}, custom_mpos_sale_ref="a")
        self.assertEqual(w.ask("HALF8", sale="B", terminal="Counter 2"), "allow")


class DownTest(unittest.TestCase):
    def test_a_site_that_cannot_be_read_and_one_that_refuses_the_apps_user(self):
        """Neither is the coupon's fault: the retailer's down answer applies, and another coupon is not refused."""
        for down in ((None,), (401,), (403,), (500,)):
            w = eight()
            w.down = down
            self.assertEqual((w.ask("HALF6"), w.ask("WELCOME"), w.ask()), (503, 503, "allow"), down)

    def test_the_whole_answer_is_inside_the_tills_time(self):
        """Every read is asked for no longer than what is left; with none left nothing more is asked."""
        w, t = eight(), []
        svc = w.service()
        left = svc.left("check")
        w.at[0] += 2.0
        t.append(round(left(), 2))
        w.at[0] += 1.2
        with self.assertRaises(retailer.SiteError):
            left()
        self.assertEqual(t, [1.2])
        with open(standin.SAMPLE + "/manifest.json", encoding="utf-8") as f:
            m = json.load(f)
        waits = {s["key"]: s["timeout_seconds"] for s in m["extension_subscriptions"]} | {"card": m["remote_keys"][0]["timeout_seconds"]}
        for point, s in waits.items():
            self.assertLessEqual(app.BUDGET[point], s - 0.8, point)


class DoorTest(unittest.TestCase):
    def test_a_call_that_is_not_the_retailers(self):
        w = eight()
        code, out = w.post("check", {"point": "check/1"}, secret="another")
        self.assertEqual((code, w.calls), (401, []))
        self.assertEqual(w.post("card", {}, secret=standin.SECRETS["check"])[0], 401)                      # each point has its own secret

    def test_the_test_call_does_no_work(self):
        w = eight()
        self.assertEqual((w.post("check", {"test": 1}, headers={"X-iVendNext-Test": "1"}), w.calls), ((200, {"test": "ok", "point": "check"}), []))

    def test_a_call_it_does_not_know(self):
        w = eight()
        for body in ({}, {"point": "check/2", "context": {}}, {"point": "check/1", "context": {"v": 1, "stage": "sale", "coupon_codes": "HALF6"}}):
            self.assertEqual(w.post("check", body)[0], 400)

    def test_a_card_is_never_received_with_its_contact_fields(self):
        w = eight()
        w.ask("HALF6"), w.press()
        for path, query, _b in w.calls:
            self.assertFalse(any(x in json.dumps(query or {}) for x in ("mobile", "email", "phone", "customer_name")), path)
            self.assertNotIn(f"/api/resource/{stc.CARD}/", path)                                           # a record opened whole would bring them


if __name__ == "__main__":
    unittest.main()
