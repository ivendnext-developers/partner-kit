"""S97's words at the till: the key, the line after payment and on the receipt, and the card each look leaves in Desk."""

import unittest

import standin  # noqa: I001
import stc
from standin import NOW, STORE_CUSTOMER, World, campaign

CREAM = ("CREAM", "Skincare", 1, 10.0)


def nine(*campaigns) -> World:
    w = World(*campaigns)
    w.sale(180)
    return w


class KeyTest(unittest.TestCase):
    def test_the_stamps_the_rewards_reached_and_the_next(self):
        self.assertEqual(nine().press(), "This customer holds 9 stamps. Enough for 6 (HALF6: Half price on a cream) or 8 (HALF8: Half price on a serum). 2 more stamps for: 10 off. Once paid, this sale adds 1 stamp for each 20.00. "
                                         "Rewards until 14 Aug 2026.")

    def test_a_customer_with_none_and_one_with_all(self):
        w = nine()
        self.assertEqual(w.press("C-2"), "This customer holds 0 stamps. 6 more stamps for: Half price on a cream. Once paid, this sale adds 1 stamp for each 20.00. Rewards until 14 Aug 2026.")
        w.sale(400)
        self.assertEqual(w.press(), "This customer holds 29 stamps. Enough for 6 (HALF6: Half price on a cream), 8 (HALF8: Half price on a serum) or 11 (TEN11: 10 off). Once paid, this sale adds 1 stamp for each 20.00. Rewards until 14 Aug 2026.")

    def test_between_the_last_day_to_collect_and_the_last_to_swap(self):
        w = nine(campaign(collect_until="2026-06-30", swap_until="2026-07-14"))
        self.assertEqual(w.press(), "This customer holds 9 stamps. Enough for 6 (HALF6: Half price on a cream) or 8 (HALF8: Half price on a serum). Collecting has ended. Rewards until 14 Jul 2026.")

    def test_nobody_on_the_sale(self):
        w = nine()
        for who in (None, "", STORE_CUSTOMER):
            self.assertEqual(w.press(who), "Add the customer to the sale first, then press this key again.")
        self.assertEqual(w.cards, [])

    def test_no_campaign_at_this_till(self):
        self.assertEqual(nine(campaign(giving=0)).press(), "No stamp campaign is running at this till today.")
        self.assertEqual(nine(campaign(tills=[{"pos_profile": "Airport Till"}])).press(), "No stamp campaign is running at this till today.")

    def test_a_customer_who_is_not_part_of_it(self):
        w = nine(campaign(customer_groups=[{"customer_group": "Staff"}]))
        self.assertEqual(w.press(), "This customer is not part of a stamp campaign at this till.")
        self.assertEqual(w.earn(w.sale(40)), {"verdict": "none"})

    def test_what_a_reward_is_comes_before_the_last_day(self):
        """The second walk: at 19 stamps the key named three codes and not what they are."""
        steps = [{"stamps": n, "coupon": c, "coupon_first": c, "reward": r} for n, c, r in ((6, "HALF6", "Half price on any one garden tool"), (10, "HALF8", "$15 off one piece of outdoor furniture"), (15, "TEN11", "$30 off one piece of outdoor furniture"))]
        w = World(campaign(steps=steps, goods=[{"item_group": "Gift cards"}]))
        w.sale(380)
        self.assertEqual(w.press(), "This customer holds 19 stamps. Enough for 6 (HALF6: Half price on any one garden tool), 10 (HALF8: $15 off one piece of outdoor furniture) or 15 (TEN11: $30 off one piece of outdoor furniture). "
                                       "Once paid, this sale adds 1 stamp for each 20.00 of the goods that count.")

    def test_in_the_last_two_weeks_the_last_day_stays(self):
        steps = [{"stamps": n, "coupon": c, "coupon_first": c, "reward": "$15 off one piece of outdoor furniture"} for n, c in ((6, "HALF6"), (10, "HALF8"), (15, "TEN11"))]
        w = World(campaign(steps=steps, goods=[{"item_group": "Gift cards"}], collect_until="2026-07-24", swap_until=None))
        w.sale(380)
        self.assertTrue(w.press().endswith("Rewards until 24 Jul 2026."), w.press())
        w.campaigns[0]["collect_until"] = "2026-07-25"
        w.at[0] += 100                                                                       # the campaigns are kept for a minute
        self.assertNotIn("Rewards until", w.press())
        w.campaigns[0].update(collect_until="2026-07-09", swap_until="2026-08-14", steps=[{**s, "reward": "x" * 55} for s in steps])       # collecting is over: only the last day is left to say
        w.at[0] += 100
        self.assertTrue(w.press().endswith("Collecting has ended. Rewards until 14 Aug 2026."), w.press())

    def test_seven_steps_and_long_codes_fit(self):
        steps = [{"stamps": n, "coupon": f"SPRING-CAMPAIGN-REWARD-{n}", "reward": "x"} for n in (6, 8, 11, 14, 19, 27, 50)]
        w = nine(campaign(steps=steps))
        w.sale(40 * 20)                                                                      # 9 + 40
        said = w.press()
        self.assertLessEqual(len(said), 280)
        self.assertIn(" or 27 (SPRING-CAMPAIGN-REW…). 1 more stamp for: x.", said)                    # the highest it is enough for is kept, the lowest goes first
        self.assertTrue(said.endswith("Rewards until 14 Aug 2026."))

    def test_a_reward_already_on_this_sale(self):
        """9 held, 6 of them for the coupon the check has let through on this sale: 3 are left to speak of, on this sale alone, and still after its two minutes."""
        w = nine()
        self.assertEqual(w.ask("HALF6", sale="A1"), "allow")
        said = "This customer holds 9 stamps. If HALF6 stays on this sale, 3 left. Without it, enough for 6 (HALF6) or 8 (HALF8). 3 more stamps for: Half price on a cream. Once paid, this sale adds 1 stamp for each 20.00. Rewards until 14 Aug 2026."
        self.assertEqual((w.press(sale="A1"), w.press(sale="sent:A1")), (said, said))
        w.at[0] += 600
        self.assertEqual(w.press(sale="A1"), said)
        self.assertIn("holds 9 stamps. Enough for 6 (HALF6", w.press(sale="B2"))
        self.assertIn("holds 9 stamps. Enough for 6 (HALF6", w.press(sale=""))

    def test_no_sale_named(self):
        """A note with no sale's name on it is nobody's sale."""
        w = nine()
        w.press()
        w.card()["in_use"] = '[{"sale": "", "place": "x", "stamps": 6, "at": 1}]'
        self.assertIn("holds 9 stamps. Enough for 6 (HALF6", w.press(sale=""))

    def test_two_rewards_on_this_sale_and_a_note_of_the_version_before(self):
        w = nine()
        w.sale(120)                                                                         # 15 held
        self.assertEqual(w.ask("HALF6", "HALF8", sale="A1"), "allow")
        self.assertIn("If HALF6 and HALF8 stay on this sale, 1 left. Without them, enough for 6 (HALF6) or 8 (HALF8) or 11 (TEN11).", w.press(sale="A1"))
        w.card()["in_use"] = '[{"sale": "A1", "place": "x", "stamps": 6, "at": 1}]'
        self.assertIn("If the reward stays on this sale, 9 left. Enough for 6 (HALF6", w.press(sale="A1"))

    def test_what_this_sale_adds(self):
        for k, said in (({"most_a_sale": 3}, "Once paid, this sale adds 1 stamp for each 20.00, at most 3."), ({"goods": [{"item": "RICE"}]}, "Once paid, this sale adds 1 stamp for each 20.00 of the goods that count."),
                        ({"count_by": stc.UNITS, "for_one": 5}, "Once paid, this sale adds 1 stamp for each 5 units."), ({"count_by": stc.UNITS, "for_one": 1}, "Once paid, this sale adds 1 stamp for each unit.")):
            self.assertIn(said, nine(campaign(**k)).press(), k)

    def test_two_campaigns(self):
        w = nine(campaign(), campaign(name="Coffee", title="Coffee club", count_by=stc.UNITS, for_one=5, swap_until="2026-08-01",
                                      steps=[{"stamps": 10, "coupon": "COFFEE", "reward": "A coffee"}]))
        self.assertEqual(w.press(), "Coffee club: This customer holds 0 stamps. 10 more stamps for: A coffee. Spring stamps: This customer holds 9 stamps. Enough for 6 (HALF6: Half price on a cream) or 8 (HALF8: Half price on a serum). "
                                    "2 more stamps for: 10 off.")

    def test_two_campaigns_keep_what_the_customer_has_earned(self):
        """Long words and high counts in both: each still says what the stamps are enough for, and no sentence is cut."""
        steps = [{"stamps": n, "coupon": c, "reward": "$15 off one piece of outdoor furniture of your choice"} for n, c in ((6, "TOOL50"), (10, "FURN15"), (15, "FURN30"), (99, "GARDEN100"))]
        w = nine(campaign(title="Winter garden stamps 2026 and 2027", steps=steps), campaign(name="B", title="Spring and summer bird seed stamps", steps=steps))
        w.sale(200)
        said = w.press()
        self.assertLessEqual(len(said), 280)
        self.assertEqual((said.count("15 (FURN30)."), said.count("80 more stamps for: "), said[-1]), (2, 2, "."), said)

    def test_a_customer_reads_only_the_campaigns_they_are_in(self):
        """Five campaigns, each for its own customers: the one this customer is in is told, however late it ends, as if it were the only one."""
        others = [campaign(name=f"Club {i}", title=f"Club {i}", swap_until=f"2026-08-0{i}", customer_groups=[{"customer_group": "Staff"}], steps=[{"stamps": 6, "coupon": f"C{i}", "reward": "x"}])
                  for i in range(1, 5)]
        w = nine(*others, campaign(customer_groups=[{"customer_group": "Retail"}]))
        self.assertTrue(w.press().startswith("This customer holds 9 stamps. Enough for 6 (HALF6: Half price on a cream) or 8 (HALF8: Half price on a serum)."), w.press())
        self.assertEqual(w.earn(w.sale(45)), {"verdict": "earned", "lines": ["+2 stamps. You hold 11."]})

    def test_a_press_makes_no_card_in_a_campaign_the_customer_is_not_in(self):
        w = nine(campaign(name="A", title="A", customer_groups=[{"customer_group": "Staff"}], swap_until="2026-08-01"), campaign(customer_groups=[{"customer_group": "Retail"}]))
        w.earn("S-001")                                                                     # their first sale made their card
        w.press()
        self.assertEqual([c["campaign"] for c in w.cards], ["Spring stamps"])

    def test_a_campaign_for_each_of_many_stores(self):
        own = [campaign(name=f"A store {i:02d}", title=f"A store {i:02d}", tills=[{"pos_profile": f"Till {i:02d}"}], steps=[{"stamps": 6, "coupon": f"C{i}", "reward": "x"}]) for i in range(30)]
        w = nine(*own, campaign(tills=[{"pos_profile": standin.TILL}]))
        self.assertTrue(w.press().startswith("This customer holds 9 stamps."), w.press())

    def test_a_reward_no_longer_given_is_not_offered(self):
        w = nine()
        w.inactive.add("HALF6")
        self.assertTrue(w.press().startswith("This customer holds 9 stamps. Enough for 8 (HALF8: Half price on a serum). 2 more stamps for: 10 off."))
        w.sale(10, lines=[CREAM], reward={"HALF6": [1]})
        self.assertIn("holds 3 stamps", w.press())                                          # one taken before still counts
        self.assertEqual([s["stamps"] for s in w.open(w.card()["page_link"])[1]["steps"]], [8, 11])

    def test_the_site_refuses_the_apps_user(self):
        w = nine()
        w.down = (403,)
        self.assertIn("press Connect again", w.press())
        w.down = (500,)
        self.assertEqual(w.press(), 503)


class EarnTest(unittest.TestCase):
    def test_what_the_sale_gave_and_what_the_customer_holds(self):
        w = nine()
        s = w.sale(45)
        self.assertEqual(w.earn(s), {"verdict": "earned", "lines": ["+2 stamps. You hold 11."]})
        self.assertEqual(w.earn(w.sale(25))["lines"], ["+1 stamp. You hold 12."])

    def test_a_sale_that_gives_none(self):
        w = nine()
        self.assertEqual(w.earn(w.sale(19)), {"verdict": "none", "lines": ["You hold 9 stamps."]})
        self.assertEqual(w.earn(w.sale(19, customer="C-2")), {"verdict": "none"})

    def test_the_sale_that_takes_a_reward(self):
        w = nine()
        s = w.sale(20, lines=[CREAM, ("RICE", "Grocery", 1, 10.0)], reward={"HALF6": [1]})
        self.assertEqual(w.earn(s)["lines"], ["+1, -6 stamps. You hold 4."])

    def test_a_card_to_make_up(self):
        w = nine()
        self.assertEqual(w.earn(w.sale(10, lines=[CREAM], reward={"TEN11": [1]}))["lines"], ["-11 stamps. 2 stamps to make up."])

    def test_nobody_named(self):
        w = nine()
        s = w.sale(40, customer=STORE_CUSTOMER)
        self.assertEqual(w.earn(s, walk_in=True), {"verdict": "none", "lines": ["No stamps: no customer on this sale."]})
        for quiet in (campaign(giving=0), campaign(tills=[{"pos_profile": "Airport Till"}]), campaign(collect_until="2026-06-30", swap_until="2026-07-14")):
            self.assertEqual(World(quiet).post("earn", {"point": "earn/1", "context": {"walk_in": True, "company": standin.CO, "pos_profile": standin.TILL}}), (200, {"verdict": "none"}))

    def test_a_customer_who_is_not_part_of_it_reads_nothing(self):
        w = nine(campaign(customer_groups=[{"customer_group": "Staff"}]))
        self.assertEqual((w.earn(w.sale(40)), w.cards), ({"verdict": "none"}, []))

    def test_two_campaigns_fit_the_receipt(self):
        w = nine(campaign(title="The long spring and summer campaign"), campaign(name="B", title="Coffee club", for_one=10))
        lines = w.earn(w.sale(40))["lines"]
        self.assertEqual(lines[0], "Coffee club: +4 stamps. You hold 22.")
        self.assertTrue(all(len(x) <= 48 for x in lines))


class CardInDeskTest(unittest.TestCase):
    def test_the_first_sale_makes_a_card_and_the_next_one_writes_on_it(self):
        w = nine()
        w.earn("S-001")
        first = dict(w.card())
        self.assertEqual({k: first[k] for k in ("customer", "campaign", "stamps_earned", "stamps_swapped", "stamps_held", "worked_out_at", "worked_out_from")},
                         {"customer": "C-1", "campaign": "Spring stamps", "stamps_earned": 9, "stamps_swapped": 0, "stamps_held": 9, "worked_out_at": "10 Jul 2026 09:30 UTC",
                          "worked_out_from": "1 Jun 2026  S-001  +9 (180)"})
        self.assertRegex(first["page_link"], r"^https://stamps\.partner\.example/#s=northgate\.example&t=[A-Z2-7]{10}\.[\w-]{22}$")
        w.earn(w.sale(20))
        self.assertEqual((len(w.cards), w.card()["stamps_held"], w.card()["page_link"]), (1, 10, first["page_link"]))

    def test_a_customer_renamed_and_another_who_took_the_old_name(self):
        w = nine()
        w.press()
        w.card()["customer"] = "C-9"                                                       # renamed in Desk
        w.press()
        self.assertEqual({(c["customer"], c["stamps_held"]) for c in w.cards}, {("C-9", 9), ("C-1", 9)})
        self.assertNotEqual(*(c["name"] for c in w.cards))

    def test_the_group_is_read_from_the_card_as_the_site_writes_it(self):
        w = nine(campaign(customer_groups=[{"customer_group": "Retail"}]))
        self.assertIn("holds 9", w.press())
        w.customers["C-1"] = "Staff"
        self.assertIn("not part of", w.press())
        w.customers["C-1"] = "Retail"
        self.assertIn("holds 9", w.press())

    def test_a_card_another_call_is_saving_costs_no_answer(self):
        """The line after payment and the cashier's key save the same card at the same moment: the site refuses one of them, and both are answered."""
        w = nine()
        w.press()
        real = w.answer
        w.answer = lambda path, query, body: {"message": {"failed_docs": [{"exc": "x\nframework.exceptions.TimestampMismatchError: changed"}]}} if path.endswith("bulk_update") else real(path, query, body)
        self.assertTrue(w.press().startswith("This customer holds 9 stamps."))

    def test_a_link_is_written_again_when_the_sites_secret_changes(self):
        w = nine()
        w.press()
        old = w.card()["page_link"]
        w.svc.one["check"] = "a new secret"
        self.assertEqual(w.open(old)[0], 404)
        w.press()
        self.assertNotEqual(w.card()["page_link"], old)
        self.assertEqual(w.open(w.card()["page_link"])[1]["held"], 9)


    def test_the_link_is_signed_for_one_site(self):
        link = stc.link_of(standin.PAGE, "a.example", "ABCDEFGHIJ", b"one secret")
        self.assertNotEqual(link.replace("a.example", "b.example"), stc.link_of(standin.PAGE, "b.example", "ABCDEFGHIJ", b"one secret"))


class PageTest(unittest.TestCase):
    def setUp(self):
        self.w = nine()
        self.w.press()
        self.link = self.w.card()["page_link"]

    def test_what_the_customer_reads(self):
        self.assertEqual(self.w.open(self.link), (200, {
            "state": "open", "title": "Spring stamps", "held": 9, "owed": 0, "company": "Northgate", "stores": [], "more_stores": 0, "all_stores": True, "currency": "USD",
            "collect_until": "2026-07-31", "swap_until": "2026-08-14", "one_for": 20.0, "units": False, "some_goods": False,
            "steps": [{"stamps": 6, "reward": "Half price on a cream", "more": 0}, {"stamps": 8, "reward": "Half price on a serum", "more": 0},
                      {"stamps": 11, "reward": "10 off", "more": 2, "to_go": 40.0}]}))

    def test_the_stores_it_is_for(self):
        """With tills listed, their stores by name, a store with two tills once; twelve at most, and the rest counted. A store's own code is not a name."""
        self.w.tills += [{**self.w.tills[0], "name": f"Till {i}", "warehouse.warehouse_name": f"Store {i:02d}"} for i in range(20)]
        self.w.tills.append({**self.w.tills[0], "name": "Mall Till 2"})
        c = self.w.campaigns[0]
        c["tills"] = [{"pos_profile": n} for n in (standin.TILL, "Mall Till 2", "Till 3")]
        got = self.w.open(self.link)[1]
        self.assertEqual((got["stores"], got["more_stores"]), (["Mall", "Store 03"], 0))
        c["tills"] = [{"pos_profile": x["name"]} for x in self.w.tills]
        got = self.w.open(self.link)[1]
        self.assertEqual((len(got["stores"]), got["more_stores"]), (12, 9))

    def test_a_closed_tills_store_is_not_named(self):
        self.w.tills.append({**self.w.tills[0], "name": "Old till", "warehouse.warehouse_name": "Old Mall", "disabled": 1})
        self.w.campaigns[0]["tills"] = [{"pos_profile": standin.TILL}, {"pos_profile": "Old till"}]
        self.assertEqual(self.w.open(self.link)[1]["stores"], ["Mall"])

    def test_the_stamps_are_shown_when_the_stores_cannot_be_read(self):
        real = self.w.answer

        def no_tills(path, query, body):
            if path.endswith("POS%20Profile") and "warehouse" in str(query):
                raise standin.retailer.SiteError("slow")
            return real(path, query, body)
        self.w.answer = no_tills
        got = self.w.open(self.link)[1]
        self.assertEqual((got["held"], got["stores"], got["currency"], got["company"]), (9, [], "", "Northgate"))

    def test_with_no_till_listed_one_till_is_read(self):
        n = len(self.w.calls)
        self.w.open(self.link)
        self.assertEqual([q["limit_page_length"] for p, q, _b in self.w.calls[n:] if p.endswith("POS Profile") and "warehouse" in q["fields"]], [1])

    def test_tills_of_two_currencies_name_none(self):
        self.w.tills.append({**self.w.tills[0], "name": "Abroad", "currency": "EUR"})
        self.w.campaigns[0]["tills"] = [{"pos_profile": standin.TILL}, {"pos_profile": "Abroad"}]
        self.assertEqual(self.w.open(self.link)[1]["currency"], "")

    def test_what_is_still_to_spend_only_while_stamps_are_given(self):
        self.w.campaigns[0].update(collect_until="2026-07-01")
        self.assertEqual(self.w.open(self.link)[1]["steps"][2], {"stamps": 11, "reward": "10 off", "more": 2})

    def test_no_person_no_purchase_and_no_code(self):
        said = str(self.w.open(self.link))
        for private in ("C-1", "HALF6", "TEN11", "S-001", "180", "northgate"):
            self.assertNotIn(private, said)

    def test_the_figures_are_of_now_and_the_card_follows(self):
        self.w.sale(60)
        self.assertEqual((self.w.open(self.link)[1]["held"], self.w.card()["stamps_held"]), (12, 12))
        n = len(self.w.calls)
        self.w.open(self.link)
        self.assertFalse([c for c in self.w.calls[n:] if c[2]], "nothing changed, so nothing is written")

    def test_after_a_return(self):
        self.w.sale(10, lines=[CREAM], reward={"TEN11": [1]})
        got = self.w.open(self.link)[1]
        self.assertEqual((got["held"], got["owed"], got["steps"][0]["more"]), (0, 2, 8))

    def test_a_link_opens_for_as_long_as_the_till_gives_the_reward(self):
        self.w.at[0] = NOW + 36 * 86400                                                     # 15 August: the last day, and the one of grace
        self.assertEqual(self.w.open(self.link)[1]["state"], "open")
        self.w.at[0] += 86400
        self.assertEqual(self.w.open(self.link), (200, {"state": "closed", "title": "Spring stamps"}))

    def test_a_campaign_that_is_paused(self):
        self.w.campaigns[0]["giving"] = 0
        self.assertEqual(self.w.open(self.link)[1]["state"], "paused")

    def test_a_link_that_is_not_ours(self):
        n = len(self.w.calls)
        for over in ({"t": "AAAAAAAAAA." + "x" * 22}, {"s": "another.example"}, {"t": ""}):
            self.assertEqual(self.w.open(self.link, **over), (404, {"state": "unknown"}))
        self.assertEqual(len(self.w.calls), n)                                              # nothing is read

    def test_the_page_itself(self):
        for path, kind in (("/", "text/html"), ("/page.js", "text/javascript"), ("/page.css", "text/css")):
            code, body, headers = self.w.svc.handle("GET", path, {}, b"")
            self.assertEqual((code, headers["Content-Type"].split(";")[0], headers["Referrer-Policy"]), (200, kind, "no-referrer"))
            self.assertTrue(body)


if __name__ == "__main__":
    unittest.main()
