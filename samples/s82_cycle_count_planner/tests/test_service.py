"""S82's service against a stand-in retailer, each case worked out by hand: the weekly list made once, on any night; a store
that names nobody; 40 stores in one run; a released list on the Handheld; what can't be counted; a refusal that mends
itself; the request cleared; the counters followed; the results; and the retailer's own steps (the change test).

    python3 -m unittest discover -s samples/s82_cycle_count_planner/tests -p 'test_*.py'
"""

import datetime
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakeshop import SR, Shop, app, ccp  # noqa: E402

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


class Case(unittest.TestCase):
    def setUp(self):
        app.PAGE = 1000
        self.at = datetime.datetime(2026, 12, 23, 2, 10, tzinfo=IST)         # a Wednesday, 02:10 on the site's clock
        self.shop = Shop(lambda: self.at.timestamp())
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop,
                               now=lambda: self.at.timestamp())
        self.shop.store("S1", "ann@s", "bob@s", many=4)
        for code, qty, value in (("NEG", -3, -30), ("BIG", 10, 900), ("MID", 1, 500), ("LOW", 4, 80), ("TINY", 2, 5)):
            self.shop.stock("S1", code, qty, value)

    def on(self, day, hour=2, minute=10):
        self.at = datetime.datetime(2026, 12, day, hour, minute, tzinfo=IST) if day <= 31 else \
            datetime.datetime(2027, 1, day - 31, hour, minute, tzinfo=IST)

    def night(self, day=None):
        if day:
            self.on(day)
        return self.svc.lists_site(self.shop)

    def go(self):
        return self.svc.pass_site(self.shop)

    def sent(self, day=23, hour=9):
        """A weekly list made in the night and released in the morning."""
        self.night(day)
        self.on(day, hour)
        name = [r for r in self.shop.lists("S1") if not r.get("sent_on")][0]["name"]
        self.shop.release(name)
        self.go()
        return self.shop.all(ccp.LIST)[name]


class NightTest(Case):
    def test_a_store_gets_one_list_negative_stock_first_then_value(self):
        self.assertEqual(self.night()["made"], 1)
        (r,) = self.shop.lists()
        self.assertEqual((r["store"], r["week_of"], r["weekly"], r["workflow_state"]), ("S1", "2026-12-21", 1, ccp.PROPOSED))
        self.assertEqual([(x["item"], x["why"], x["stock_value"], x["last_asked"]) for x in r["items"]],
                         [("NEG", ccp.NEGATIVE, -30, None), ("BIG", ccp.VALUE, 900, None), ("MID", ccp.VALUE, 500, None),
                          ("LOW", ccp.VALUE, 80, None)])
        self.assertEqual(self.night()["waiting"], 1)
        self.assertEqual((len(self.shop.lists()), self.shop.requests()), (1, []))         # nothing sent until it is released

    def test_it_works_at_two_on_the_sites_clock(self):
        self.on(23, 4)
        self.assertEqual((self.night(), self.shop.lists()), ({"state": "not_the_hour"}, []))
        self.assertEqual(self.svc.lists_site(self.shop, now=True)["made"], 1)

    def test_the_hour_after_mends_what_failed_and_makes_nothing_twice(self):
        self.shop.broken.add(("POST", ccp.LIST))
        self.assertEqual(self.night()["failed"], 1)
        self.shop.broken.clear()
        self.on(23, 3)
        self.assertEqual((self.night()["made"], self.night()["waiting"], len(self.shop.lists())), (1, 1, 1))

    def test_a_store_that_names_no_counter_gets_none(self):
        self.shop.store("S2")
        self.shop.stock("S2", "BIG", 3, 300)
        self.night()
        self.assertEqual([r["store"] for r in self.shop.lists()], ["S1"])

    def test_a_disabled_store_gets_none(self):
        self.shop.all("Warehouse")["S1"]["disabled"] = 1
        self.night()
        self.assertEqual(self.shop.lists(), [])

    def test_forty_stores_in_one_run(self):
        for i in range(40):
            self.shop.store(f"T{i:02}", f"c{i}@s", many=2)
            self.shop.stock(f"T{i:02}", "BIG", 3, 300)
        self.assertEqual(self.night()["made"], 41)
        for r in self.shop.lists():
            self.shop.release(r["name"])
        self.assertEqual(self.go()["sent"], 41)
        self.assertEqual((len(self.shop.requests()), len(self.shop.on_handheld("c7@s"))), (41, 1))
        self.assertEqual((self.night()["done"], len(self.shop.lists())), (41, 41))

    def test_nothing_to_count_makes_no_list(self):
        self.shop.docs["Bin"] = {}
        self.assertEqual((self.night()["nothing"], self.shop.lists()), (1, []))

    def test_a_store_that_names_its_counter_midweek_has_a_list_the_next_morning(self):
        self.shop.store("S2")
        self.shop.stock("S2", "BIG", 3, 300)
        self.night(22)
        self.shop.store("S2", "cat@s")
        self.night(23)
        self.assertEqual([r["week_of"] for r in self.shop.lists("S2")], ["2026-12-21"])

    def test_an_unreleased_list_is_made_afresh_the_next_week_only(self):
        self.night(23)
        self.shop.lists()[0]["items"] = [{"item": "TINY"}]                                  # a controller's change
        self.night(27)
        self.assertEqual([x["item"] for x in self.shop.lists()[0]["items"]], ["TINY"])        # Sunday: still its week
        self.assertEqual(self.night(28)["afresh"], 1)                                         # Monday
        (r,) = self.shop.lists()
        self.assertEqual((r["week_of"], [x["item"] for x in r["items"]]), ("2026-12-28", ["NEG", "BIG", "MID", "LOW"]))

    def test_the_next_week_asks_for_others(self):
        self.sent(23)
        self.night(28)
        new = [r for r in self.shop.lists() if not r.get("sent_on")][0]
        # BIG, MID and LOW were asked five days ago and rest; NEG is still negative; TINY was never asked
        self.assertEqual([(x["item"], x["last_asked"]) for x in new["items"]], [("NEG", "2026-12-23"), ("TINY", None)])

    def test_an_item_the_store_counted_itself_rests_too(self):
        self.shop.count("S1", "2026-12-20", BIG=9, MID=1)                                # MID matched: no record is left of it
        self.night()
        self.assertEqual([x["item"] for x in self.shop.lists()[0]["items"]], ["NEG", "MID", "LOW", "TINY"])

    def test_an_item_not_sent_was_not_asked(self):
        self.night()
        self.shop.all("Item")["BIG"]["disabled"] = 1
        self.on(23, 9)
        self.shop.release(self.shop.lists()[0]["name"])
        self.go()
        self.shop.all("Item")["BIG"]["disabled"] = 0
        self.night(28)
        new = [r for r in self.shop.lists() if not r.get("sent_on")][0]
        self.assertEqual([x["item"] for x in new["items"]], ["NEG", "BIG", "TINY"])

    def test_what_a_list_leaves_out(self):
        for code, flag in (("SER", "has_serial_no"), ("LOT", "has_batch_no"), ("OFF", "disabled"), ("CUS", "is_customer_provided_item")):
            self.shop.stock("S1", code, 5, 9000, **{flag: 1})
            self.shop.stock("S1", code + "NEG", -5, -9000, **{flag: 1})
        self.shop.stock("S1", "END", 5, 9000, end_of_life="2026-12-01")
        self.night()
        self.assertEqual([x["item"] for x in self.shop.lists()[0]["items"]], ["NEG", "BIG", "MID", "LOW"])

    def test_the_stock_is_read_a_page_at_a_time_until_there_is_enough(self):
        app.PAGE = 10
        self.shop.docs["Bin"] = {}
        self.shop.store("S1", "ann@s", many=1)
        for i in range(60):
            self.shop.stock("S1", f"I{i:02}", 1, 1000 - i, has_batch_no=int(i < 15))        # the 15 highest are left out
        self.shop.calls.clear()
        self.night()
        self.assertEqual([x["item"] for x in self.shop.lists()[0]["items"]], ["I15"])
        # 27 are enough: rows 15 to 41, found on the fifth page of ten; then one read of the negative stock
        self.assertEqual(self.shop.calls.count(("GET", "Bin")), 6)

    def test_one_store_that_fails_never_stops_the_others(self):
        self.shop.store("S2", "cat@s")
        self.shop.stock("S2", "BIG", 3, 300)
        real, n = self.shop.insert, []

        def insert(dt, body):
            n.append(body["store"])
            if body["store"] == "S1":
                raise app.TenantError("POST -> TimeoutError")
            return real(dt, body)
        self.shop.insert = insert
        out = self.night()
        self.assertEqual((out["failed"], out["made"], [r["store"] for r in self.shop.lists()]), (1, 1, ["S2"]))
        self.shop.insert = real
        self.night(24)                                                                  # it mends itself the next night
        self.assertEqual(sorted(r["store"] for r in self.shop.lists()), ["S1", "S2"])


class SendTest(Case):
    def test_a_released_list_is_on_each_counters_handheld_and_never_a_count(self):
        r = self.sent()
        (q,) = self.shop.requests()
        self.assertEqual((q["company"], q["purpose"], q["set_warehouse"], q[ccp.field("list")]), ("Co", SR, "S1", r["name"]))
        self.assertEqual([(x["item_code"], x["warehouse"], x["qty"], x["valuation_rate"]) for x in q["items"]],
                         [("BIG", "S1", 1, 0), ("LOW", "S1", 1, 0), ("MID", "S1", 2, 0), ("NEG", "S1", 1, 0)])
        self.assertEqual([self.shop.on_handheld(u) for u in ("ann@s", "bob@s")], [[q["name"]], [q["name"]]])
        self.assertEqual((r["sent_on"], r["items_sent"], r["problem"]), ("2026-12-23 09:10:00", 4, ""))
        self.go()
        self.assertEqual((len(self.shop.requests()), len(self.shop.all("ToDo"))), (1, 2))

    def test_the_app_never_saves_or_submits_a_request(self):
        self.sent()
        self.night(31)
        self.go()
        self.assertEqual([c for c in self.shop.calls if c[1] == SR and c[0] not in ("GET", "POST", "DELETE")], [])
        with open(app.__file__, encoding="utf-8") as f:
            self.assertFalse(re.search(r'"docstatus": *1|"submit"|"cancel"', f.read()))

    def test_a_list_of_chosen_items_an_item_twice_is_sent_once(self):
        self.on(23, 11)
        made = self.shop.insert(ccp.LIST, {"store": "S1", "items": [{"item": "TINY"}, {"item": "LOW"}, {"item": "TINY"}]})
        self.go()
        self.assertEqual(self.shop.requests(), [])                                       # not released
        self.shop.release(made["name"])
        self.go()
        self.assertEqual([x["item_code"] for x in self.shop.requests()[0]["items"]], ["LOW", "TINY"])
        self.assertEqual(self.shop.all(ccp.LIST)[made["name"]]["items_sent"], 2)
        self.night(24)
        self.assertEqual(len([r for r in self.shop.lists() if r.get("weekly")]), 1)      # it never takes the weekly list's place

    def test_what_cannot_be_counted_is_not_sent_and_says_why(self):
        self.night()
        self.shop.all("Item")["BIG"]["has_batch_no"] = 1
        self.shop.all("Item")["LOW"]["disabled"] = 1
        self.on(23, 9)
        r = self.shop.lists()[0]
        self.shop.release(r["name"])
        self.go()
        self.assertEqual([x["item_code"] for x in self.shop.requests()[0]["items"]], ["MID", "NEG"])
        self.assertEqual({x["item"]: x["result"] for x in r["items"]},
                         {"NEG": "", "BIG": "Not sent: tracked by serial or batch", "MID": "", "LOW": "Not sent: disabled"})
        self.assertEqual(r["items_sent"], 2)

    def test_none_left_says_so_and_is_sent_once_mended(self):
        made = self.shop.insert(ccp.LIST, {"store": "S1", "items": [{"item": "LOW"}]})
        self.shop.all("Item")["LOW"]["disabled"] = 1
        self.shop.release(made["name"])
        self.go()
        r = self.shop.all(ccp.LIST)[made["name"]]
        self.assertEqual((r["problem"], r["items"][0]["result"], self.shop.requests()), (ccp.NOTHING_LEFT, "Not sent: disabled", []))
        n = self.shop.calls.count(("PUT", ccp.LIST))
        self.go()
        self.assertEqual(self.shop.calls.count(("PUT", ccp.LIST)), n)                    # said once, never every 15 minutes
        self.shop.all("Item")["LOW"]["disabled"] = 0
        self.go()
        self.assertEqual((r["problem"], r["items"][0]["result"], len(self.shop.requests())), ("", "", 1))

    def test_a_store_with_no_counter_says_so_and_is_sent_once_named(self):
        self.night()
        r = self.shop.lists()[0]
        self.shop.store("S1")
        self.shop.release(r["name"])
        self.go()
        self.assertEqual((r["problem"], self.shop.requests()), (ccp.NO_COUNTER, []))
        self.shop.store("S1", "ann@s")
        self.go()
        self.assertEqual((r["problem"], len(self.shop.on_handheld("ann@s"))), ("", 1))

    def test_the_sites_refusal_is_shown_in_its_own_words_and_mends_itself(self):
        self.night()
        r = self.shop.lists()[0]
        self.shop.release(r["name"])
        self.shop.refused[("POST", SR)] = "Please set Stock Adjustment Account for Co"
        self.assertEqual(self.go()["refused"], 1)
        self.assertEqual((r["problem"], r.get("sent_on")), ("Please set Stock Adjustment Account for Co", None))
        self.shop.refused.clear()
        self.go()
        self.assertEqual((r["problem"], bool(r["sent_on"])), ("", True))

    def test_a_slow_site_is_no_problem(self):
        self.night()
        r = self.shop.lists()[0]
        self.shop.release(r["name"])
        self.shop.broken.add(("POST", SR))
        self.assertEqual(self.go()["failed"], 1)
        self.assertFalse(r.get("problem"))

    def test_a_lost_answer_never_makes_two_requests(self):
        self.night()
        r = self.shop.lists()[0]
        self.shop.release(r["name"])
        self.shop.broken.add(("POST", "ToDo"))                                          # the request is made, then the site is gone
        self.go()
        self.assertEqual((len(self.shop.requests()), r.get("sent_on")), (1, None))
        self.shop.broken.clear()
        self.go()
        self.assertEqual((len(self.shop.requests()), len(self.shop.all("ToDo")), r["items_sent"]), (1, 2, 4))

    def test_a_lost_answer_never_asks_a_person_twice(self):
        self.night()
        r = self.shop.lists()[0]
        self.shop.release(r["name"])
        self.shop.broken.add(("PUT", ccp.LIST))                                         # asked, then the site is gone
        self.go()
        self.shop.broken.clear()
        self.go()
        self.assertEqual((len(self.shop.requests()), len(self.shop.all("ToDo")), r["items_sent"]), (1, 2, 4))

    def test_a_list_released_late_is_still_sent(self):
        self.night(23)
        r = self.shop.lists()[0]
        self.on(23 + 15, 9)
        self.shop.release(r["name"])
        self.go()
        self.assertEqual(r["sent_on"], "2027-01-07 09:10:00")

    def test_one_refused_list_never_stops_the_others(self):
        self.shop.store("S0", "cat@s")
        made = self.shop.insert(ccp.LIST, {"store": "S0", "items": [{"item": "LOW"}]})
        self.shop.release(made["name"])
        self.night()
        self.shop.release(self.shop.lists("S1")[0]["name"])
        self.shop.store("S0")
        out = self.go()
        self.assertEqual((out["refused"], out["sent"]), (1, 1))


class ClearTest(Case):
    def test_a_request_goes_after_seven_days(self):
        r = self.sent(23, 9)
        self.on(30, 9, 0)
        self.go()
        self.assertEqual(len(self.shop.requests()), 1)                                   # 6 days, 23 hours and 50 minutes
        self.on(30, 9, 10)
        self.assertEqual(self.go()["cleared"], 1)
        self.assertEqual((self.shop.requests(), self.shop.all("ToDo"), bool(r["sent_on"])), ([], {}, True))

    def test_the_next_weekly_list_takes_its_place_a_list_made_by_hand_stays(self):
        self.sent(23)
        hand = self.shop.insert(ccp.LIST, {"store": "S1", "items": [{"item": "TINY"}]})
        self.shop.release(hand["name"])
        self.on(26, 9)
        self.go()
        self.assertEqual(len(self.shop.requests()), 2)
        new = self.sent(28)
        self.assertEqual(sorted(q[ccp.field("list")] for q in self.shop.requests()), sorted([hand["name"], new["name"]]))

    def test_a_count_of_someones_own_is_never_deleted(self):
        self.shop.all(SR)["DRAFT"] = {"name": "DRAFT", "docstatus": 0, "purpose": SR, "items": [], "creation": "2026-01-01 00:00:00"}
        self.sent(23)
        self.on(31)
        self.go()
        self.assertEqual([q["name"] for q in self.shop.requests()], ["DRAFT"])

    def test_a_request_a_person_deleted_is_not_made_again(self):
        self.sent()
        self.shop.delete(SR, self.shop.requests()[0]["name"])
        self.go()
        self.assertEqual(self.shop.requests(), [])

    def test_the_to_dos_follow_counts_go_to(self):
        self.sent()
        self.shop.store("S1", "ann@s", "cat@s", many=4)
        out = self.go()
        self.assertEqual((out["asked"], out["dropped"]), (1, 1))
        self.assertEqual([len(self.shop.on_handheld(u)) for u in ("ann@s", "bob@s", "cat@s")], [1, 0, 1])
        self.shop.store("S1", "ann@s", "bob@s", many=4)                                  # and back
        self.go()
        self.assertEqual([len(self.shop.on_handheld(u)) for u in ("ann@s", "bob@s", "cat@s")], [1, 1, 0])

    def test_a_to_do_its_counter_closed_stays_closed(self):
        self.sent()
        mine = [t for t in self.shop.all("ToDo").values() if t["allocated_to"] == "ann@s"][0]
        mine["status"] = "Closed"
        self.go()
        self.assertEqual((self.shop.on_handheld("ann@s"), len(self.shop.all("ToDo"))), ([], 2))


class ResultsTest(Case):
    def result(self, r):
        return {x["item"]: (x.get("result") or "", x.get("difference") or "") for x in r["items"]}

    def test_a_difference_shows_its_units_and_the_rest_once_the_request_is_cleared(self):
        r = self.sent(23)
        self.shop.count("S1", "2026-12-23", BIG=7, MID=1)                                # 10 to 7; one that matched
        self.night(24)
        self.assertEqual(self.result(r), {"NEG": ("", ""), "BIG": (ccp.POSTED, "-3"), "MID": ("", ""), "LOW": ("", "")})
        self.assertEqual(r["differences"], 1)
        self.on(30, 9)
        self.go()
        self.night(31)
        self.assertEqual(self.result(r), {"NEG": (ccp.NOT_POSTED, ""), "BIG": (ccp.POSTED, "-3"), "MID": (ccp.NOT_POSTED, ""),
                                          "LOW": (ccp.NOT_POSTED, "")})

    def test_counts_go_by_their_own_date(self):
        r = self.sent(23)
        self.shop.count("S1", "2026-12-22", NEG=0)                                      # the day before it was sent
        self.shop.count("S1", "2026-12-30", LOW=6)                                      # the seventh day, 4 to 6
        self.shop.count("S1", "2026-12-31", BIG=1)                                      # the day after
        self.night(32)
        self.assertEqual({k: v for k, v in self.result(r).items() if v[1]}, {"LOW": (ccp.POSTED, "+2")})
        self.assertEqual(r["differences"], 1)

    def test_a_count_the_next_one_puts_right_is_no_difference(self):
        r = self.sent(23)
        self.shop.count("S1", "2026-12-23", BIG=7)
        self.shop.count("S1", "2026-12-24", BIG=10)
        self.night(25)
        self.assertEqual((self.result(r)["BIG"], r.get("differences") or 0), (("", ""), 0))

    def test_a_held_count_that_posts_late_still_shows(self):
        r = self.sent(23)
        self.on(30, 10)
        self.go()
        self.night(31)
        self.assertEqual(self.result(r)["LOW"], (ccp.NOT_POSTED, ""))
        self.shop.count("S1", "2026-12-29", LOW=3)                                      # dated in the week, posted on the 1st
        self.night(32)
        self.assertEqual((self.result(r)["LOW"], r["differences"]), ((ccp.POSTED, "-1"), 1))

    def test_a_draft_is_never_read_as_a_count(self):
        r = self.sent(23)                                                                 # its own request is a dated draft
        self.night(24)
        self.assertEqual((self.result(r)["BIG"], r.get("differences") or 0), (("", ""), 0))
        self.shop.delete(SR, self.shop.requests()[0]["name"])
        draft = self.shop.insert(SR, {"purpose": SR, "items": [{"item_code": "TINY", "warehouse": "S1", "qty": 9, "valuation_rate": 1}]})
        draft = self.shop.all(SR)[draft["name"]]
        self.night(28)
        new = [x for x in self.shop.lists() if not x.get("sent_on")][0]
        self.assertIn("TINY", [x["item"] for x in new["items"]])                          # nor as the day it was last counted
        self.assertEqual(draft["docstatus"], 0)

    def test_two_counts_of_an_item_add_up_and_another_stores_count_is_not_ours(self):
        r = self.sent(23)
        self.shop.stock("S9", "MID", 5, 50)
        self.shop.count("S9", "2026-12-23", MID=1)
        self.shop.count("S1", "2026-12-23", BIG=7)
        self.shop.count("S1", "2026-12-24", BIG=9)
        self.night(25)
        self.assertEqual((self.result(r)["BIG"], self.result(r)["MID"], r["differences"]), ((ccp.POSTED, "-1"), ("", ""), 1))

    def test_a_night_with_nothing_new_writes_nothing(self):
        self.sent(23)
        self.night(24)
        n = self.shop.calls.count(("PUT", ccp.LIST))
        self.night(25)
        self.assertEqual(self.shop.calls.count(("PUT", ccp.LIST)), n)

    def test_an_item_not_sent_keeps_its_reason(self):
        self.night(23)
        r = self.shop.lists()[0]
        self.shop.all("Item")["BIG"]["disabled"] = 1
        self.on(23, 9)
        self.shop.release(r["name"])
        self.go()
        self.shop.count("S1", "2026-12-23", BIG=7)
        self.night(24)
        self.assertEqual((self.result(r)["BIG"], r.get("differences") or 0), (("Not sent: disabled", ""), 0))


class RetailersStepTest(Case):
    """The change test: the retailer's own steps, in the states the service has never heard of."""
    CHECKED = "Area manager checked"

    def test_a_state_before_released_keeps_the_list_waiting_and_makes_no_second_one(self):
        self.night(23)
        r = self.shop.lists()[0]
        self.shop.release(r["name"], state=self.CHECKED, mark=False)                     # the added step writes no mark
        self.shop.lists()[0]["items"] = [{"item": "TINY"}]
        for day in (24, 28, 35):
            self.night(day)
            self.go()
        self.assertEqual((len(self.shop.lists()), [x["item"] for x in r["items"]], self.shop.requests()), (1, ["TINY"], []))
        self.shop.release(r["name"])
        self.go()
        self.assertEqual((len(self.shop.requests()), r["items_sent"]), (1, 1))

    def test_a_state_after_released_changes_nothing(self):
        plain = self.sent(23)
        plain["workflow_state"] = "Filed"
        self.go()
        self.night(24)
        self.assertEqual((len(self.shop.requests()), len(self.shop.lists())), (1, 1))
        self.on(30, 9)
        self.assertEqual(self.go()["cleared"], 1)
        self.night(28)
        self.assertEqual(len(self.shop.lists()), 2)

    def test_a_list_moved_on_before_the_pass_is_sent_all_the_same(self):
        self.night(23)
        r = self.shop.lists()[0]
        self.shop.release(r["name"], state="Filed")                                      # Released, then Filed, within minutes
        self.go()
        self.assertEqual(len(self.shop.requests()), 1)

    def test_a_list_sent_back_afterwards_is_not_sent_again(self):
        r = self.sent(23)
        r.update(workflow_state=ccp.PROPOSED, released="")
        self.go()
        self.shop.release(r["name"])
        self.go()
        self.assertEqual((len(self.shop.requests()), len(self.shop.lists())), (1, 1))


class ManyRetailersTest(unittest.TestCase):
    """The hosted function works for every retailer in one run of 15 minutes at most: a big chain never uses it all up."""

    def test_each_retailer_gets_an_equal_share_of_what_is_left(self):
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=object())
        at, stops, real = [1000.0], [], (app.time.monotonic, app.function.Claimed)

        class Claimed:
            def __init__(self, *a, **k):
                pass

            def sites(self):
                return ["a", "b", "c"]

            def release(self, site):
                pass

        def work(door, stop):
            stops.append(round(stop - 1000))
            at[0] = stop + 60                                                             # it runs a little over its share
            return {}
        app.time.monotonic, app.function.Claimed = (lambda: at[0]), Claimed
        svc.app, svc.store, svc.door, svc.pass_site = "ivendnext_ccp", None, lambda site, claimed: object(), work
        try:
            svc.pass_all(900)
        finally:
            app.time.monotonic, app.function.Claimed = real
        self.assertEqual(stops, [270, 570, 810])           # 810 to share: 270; then 480 for two: 240; then 180 for the last

    def test_nothing_new_is_started_once_the_share_is_used(self):
        at = datetime.datetime(2026, 12, 23, 2, 10, tzinfo=IST)
        shop = Shop(lambda: at.timestamp())
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=shop, now=lambda: at.timestamp())
        shop.store("S1", "ann@s")
        shop.stock("S1", "BIG", 3, 300)
        self.assertEqual((svc.lists_site(shop, stop=0)["later"], shop.lists()), (1, []))
        svc.lists_site(shop)
        shop.release(shop.lists()[0]["name"])
        self.assertEqual((svc.pass_site(shop, stop=0)["later"], shop.requests()), (1, []))
        svc.pass_site(shop)
        at += datetime.timedelta(days=9)
        self.assertEqual((svc.pass_site(shop, stop=0)["cleared"], len(shop.requests())), (0, 1))
        self.assertEqual(svc.pass_site(shop)["cleared"], 1)


class SettingsTest(unittest.TestCase):
    def test_the_library_copy_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_ccp"}, store=object())

    def test_a_reads_address_stays_short(self):
        parts = []
        app.Service.batched(lambda b: parts.append(b) or [], [f"المنتج رقم {i}" for i in range(300)])
        self.assertEqual(sum(map(len, parts)), 300)
        self.assertLess(max(len(app.urllib.parse.quote_plus(app.json.dumps(p))) for p in parts), 2001)

    def test_the_sites_last_words_are_the_refusal(self):
        said = [app.json.dumps({"message": "Row #1: zero rate"}), app.json.dumps({"message": "Item <b>X</b> is not  allowed"})]
        self.assertEqual(app._words({"_server_messages": app.json.dumps(said)}), "Item X is not allowed")


if __name__ == "__main__":
    unittest.main()
