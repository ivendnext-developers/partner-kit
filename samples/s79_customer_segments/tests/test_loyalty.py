"""S79 0.4.0: the three loyalty conditions and *What they buy*, against the stand-in retailer. Today is 16 December 2026.

    python3 -m unittest discover -s samples/s79_customer_segments/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from standin import BUYS_SECRET, SECRET, Shop, app, seg, service  # noqa: E402
from test_service import NOW, signed  # noqa: E402

TODAY = datetime.date(2026, 12, 16)
NEVER = seg.NEVER


class RulesTest(unittest.TestCase):
    def test_the_next_day_a_member_has_fewer_points_than_now(self):
        cases = [
            ([], None),
            ([("2027-01-10", 100), ("2027-02-10", 50)], "2027-01-10"),
            ([(NEVER, 100)], None),
            ([("2027-01-10", 100), ("2027-02-10", -80)], "2027-01-10"),                            # 20 now, none on the 11th
            ([("2027-01-10", 100), ("2027-02-10", -100), ("2027-03-10", 50)], "2027-01-10"),      # 50 now, none on the 11th: the till's own sum
            ([("2027-01-10", 0), ("2027-02-10", 40)], "2027-02-10"),                               # a sale brought back whole
            ([("2027-01-10", 100), ("2027-02-10", -100)], None),                                   # all spent
            ([("2027-01-10", -30), ("2027-02-10", 20)], None),                                     # below zero: nothing to lose
            ([("2027-01-10", -30), ("2027-02-10", 50)], "2027-02-10"),
            ([("2027-01-10", -30), ("2027-02-10", 20), (NEVER, 50)], None),                        # 40 now, 50 for ever after
        ]
        for lots, want in cases:
            self.assertEqual(seg.next_to_expire(list(reversed(lots))), want, lots)

    def test_days_of_grace_count_only_where_the_program_allows_them(self):
        self.assertEqual(seg.grace_of({"points_expiry_override_allowed": 0, "grace_period_allowed_for_points_expiry_date_override": 30}), 0)
        self.assertEqual(seg.grace_of({"points_expiry_override_allowed": 1, "grace_period_allowed_for_points_expiry_date_override": 30}), 30)
        self.assertEqual((seg.last_day("2026-12-31", 10), seg.last_day(None, 10)), ("2027-01-10", None))

    def test_the_level_the_points_reach(self):
        levels = [{"name": "Gold", "minimum_value_to_attain_this_level": 500}, {"name": "Silver", "minimum_value_to_attain_this_level": 0}]
        self.assertEqual([seg.level_by_points(p, levels) for p in (-5, None, 499, 500)], ["Silver", "Silver", "Silver", "Gold"])
        self.assertIsNone(seg.level_by_points(100, []))

    def test_the_loyalty_conditions_as_filters(self):
        got = seg.filters_of({"by_points_expiring": 1, "points_expire_days": 30, "loyalty_member": 1,
                              "loyalty_levels": [{"loyalty_level": "Silver"}, {"loyalty_level": "Gold"}]}, TODAY)
        self.assertEqual(got, [["loyalty_member", "=", 1], ["points_expire_on", ">=", "2026-12-16"], ["points_expire_on", "<=", "2027-01-15"],
                               ["loyalty_level", "in", ["Gold", "Silver"]]])
        self.assertEqual(seg.filters_of({"loyalty_member": 1, "by_last_visit": 1, "last_visit_min_days": 60}, TODAY)[:2],
                         [["last_visit", "is", "set"], ["last_visit", "<=", "2026-10-17"]])         # never bought: no last visit to compare

    def test_the_month_a_year_ago_over_the_turn_of_the_year(self):
        day = datetime.date
        self.assertEqual([seg.month_asked(c, day(2026, 12, 16)) for c in seg.MONTHS], [day(2025, 12, 1), day(2026, 1, 1)])
        self.assertEqual([seg.month_asked(c, day(2026, 1, 31)) for c in seg.MONTHS], [day(2025, 1, 1), day(2025, 2, 1)])
        self.assertEqual([seg.month_end(day(2025, m, 1)) for m in (12, 2, 4)], [day(2025, 12, 31), day(2025, 2, 28), day(2025, 4, 30)])

    def test_the_lines_add_up_to_the_totals_the_largest_first(self):
        lines, year, month = seg.spent({"Soap": [30.0, 0.0], "Tea": [70.0, 5.0], "Back": [0.004, 0.0]})
        self.assertEqual((lines, year, month), ([{"item_group": "Tea", "spent_year": 70.0, "share_pct": 70.0, "spent_month": 5.0},
                                                 {"item_group": "Soap", "spent_year": 30.0, "share_pct": 30.0, "spent_month": 0.0}], 100.0, 5.0))


class Base(unittest.TestCase):
    def setUp(self):
        seg.use_prefix("PP SEG")
        self.shop = Shop()
        self.shop.update_site()
        self.svc = service(self.shop, NOW)

    def run_pass(self, seconds=900):
        return self.svc.pass_all(seconds)[self.svc.site]

    def next_night(self):
        self.shop.settings["worked_out_on"] = "2026-12-15"
        return self.run_pass()

    def press(self, name, sub="buys", secret=None, **inputs):
        ctx = {"v": 1, "user": "crm@example.com", "records": [{"doctype": seg.SEGMENT, "name": name}]}
        raw = json.dumps({"point": "desk_action/1", "context": dict(ctx, inputs=inputs) if sub == "buys" else ctx}).encode()
        code, body, _ = self.svc.handle("POST", f"/seg/{sub}", signed(raw, secret or (BUYS_SECRET if sub == "buys" else SECRET)), raw)
        return code, json.loads(body)

    def count(self, name):
        return self.press(name, "count")[1]["message"]["body"]


class LoyaltyTest(Base):
    def setUp(self):
        super().setUp()
        s = self.shop
        s.program("CLUB", [("Silver", 0), ("Gold", 500)])
        # five members: two at Gold; IN loses points on day 30, AFTER on day 31; NONE holds no points; QUIET never bought at a till
        s.member("IN", "CLUB", "Gold", ("2027-01-15", 600))
        s.member("AFTER", "CLUB", "Gold", ("2027-01-16", 700))
        s.member("NONE", "CLUB", "Silver")
        s.member("SPENT", "CLUB", "Silver", ("2026-12-20", 100), ("2026-12-20", -100), ("2027-06-01", 40))
        s.member("QUIET", "CLUB", "Silver", ("2026-12-31", 50))
        s.customer("NOT")
        for i, c in enumerate(("IN", "AFTER", "NONE", "SPENT", "NOT")):
            s.sale(f"S-{i}", c, "2026-12-01", 10.0)

    def test_the_three_conditions_by_hand(self):
        s = self.shop
        a = s.segment("Members", loyalty_member=1)
        g = s.segment("Gold ones", loyalty_levels=[{"loyalty_level": "Gold"}])
        p = s.segment("Points going", by_points_expiring=1, points_expire_days=30)
        both = s.segment("Gold and going", by_points_expiring=1, points_expire_days=30, loyalty_levels=[{"loyalty_level": "Gold"}])
        every = s.segment("Everyone")
        self.run_pass()
        self.assertEqual(s.members(a), ["AFTER", "IN", "NONE", "QUIET", "SPENT"])
        self.assertEqual(s.members(g), ["AFTER", "IN"])
        self.assertEqual(s.members(p), ["IN", "QUIET"])                  # day 31 is out; SPENT's 100 are spent, and its 40 go in June
        self.assertEqual(s.members(both), ["IN"])
        self.assertEqual(s.members(every), ["AFTER", "IN", "NONE", "NOT", "SPENT"])      # who never bought is on no list without a loyalty condition
        act = s.activity()
        self.assertEqual({c: (r["loyalty_member"], r["loyalty_level"], r["points_expire_on"]) for c, r in act.items()},
                         {"IN": (1, "Gold", "2027-01-15"), "AFTER": (1, "Gold", "2027-01-16"), "NONE": (1, "Silver", None),
                          "SPENT": (1, "Silver", "2027-06-01"), "QUIET": (1, "Silver", "2026-12-31"), "NOT": (0, None, None)})
        self.assertEqual((act["QUIET"]["visits_365"], act["QUIET"].get("last_visit")), (0, None))
        self.assertTrue(self.count(p).startswith("2 customers fit Points going now."))
        self.assertEqual((s.settings["loyalty_read"], s.settings["loyalty_note"]), (1, ""))

    def test_the_next_night_over_the_same_records_writes_nothing(self):
        s = self.shop
        s.segment("Members", loyalty_member=1)
        self.run_pass()
        n = len(s.writes)
        self.next_night()
        self.assertEqual([w for w in s.writes[n:] if w[1] != seg.SETTINGS], [])

    def test_each_member_carries_the_day_for_the_letter_and_the_night_puts_it_right_on_a_paused_list_too(self):
        s = self.shop
        a, k = s.segment("Members", loyalty_member=1), s.segment("Kept", loyalty_member=1)
        self.run_pass()
        day = lambda n: {r["customer"]: r["points_expire_on"] for r in s.records.values() if r["_dt"] == seg.MEMBER and r["segment"] == n}  # noqa: E731
        hand = {"IN": "2027-01-15", "AFTER": "2027-01-16", "NONE": None, "SPENT": "2027-06-01", "QUIET": "2026-12-31"}
        self.assertEqual((day(a), day(k)), (hand, hand))
        s.records[k]["workflow_state"] = seg.PAUSED
        s.journal.append({"customer": "QUIET", "loyalty_program": "CLUB", "loyalty_points": -50, "expiry_date": "2026-12-31"})     # she spends them
        self.next_night()
        self.assertEqual((day(a)["QUIET"], day(k)["QUIET"], day(k)["IN"]), (None, None, "2027-01-15"))

    def test_days_of_grace_move_the_last_day(self):
        s = self.shop
        s.program("OLD CLUB", [("Bronze", 0)], grace=10)
        s.member("LATE", "OLD CLUB", "Bronze", ("2026-12-10", 80))       # expired six days ago; the till takes them until the 20th
        s.member("GONE", "OLD CLUB", "Bronze", ("2026-12-05", 80))
        s.member("CLUB LATE", "CLUB", "Silver", ("2026-12-10", 80))      # CLUB allows no grace, though 30 days are typed on it
        self.run_pass()
        self.assertEqual([s.activity()[c]["points_expire_on"] for c in ("LATE", "GONE", "CLUB LATE")], ["2026-12-20", None, None])

    def test_points_of_a_program_left_behind_are_not_counted(self):
        s = self.shop
        s.program("OTHER", [("First", 0)])
        s.journal.append({"customer": "IN", "loyalty_program": "OTHER", "loyalty_points": 5, "expiry_date": "2026-12-17"})
        self.run_pass()
        self.assertEqual(s.activity()["IN"]["points_expire_on"], "2027-01-15")

    def test_a_renamed_level_keeps_its_members_before_and_after_the_night(self):
        s = self.shop
        g = s.segment("Gold ones", loyalty_levels=[{"loyalty_level": "Gold"}])
        self.run_pass()
        s.journal = [r for r in s.journal if r["customer"] != "AFTER"]   # her points went since her last sale: still a Gold member
        next(x for x in s.levels if x["name"] == "Gold")["name"] = "Gold Plus"      # the site moves its links; the customer's own text stays
        s.records[g]["loyalty_levels"] = [{"loyalty_level": "Gold Plus"}]
        for r in s.activity().values():
            s.records[r["name"]]["loyalty_level"] = "Gold Plus" if r["loyalty_level"] == "Gold" else r["loyalty_level"]
        self.run_pass()
        self.assertEqual(s.members(g), ["AFTER", "IN"])
        self.next_night()
        self.assertEqual((s.customers["IN"]["custom_current_level"], s.members(g)), ("Gold", ["AFTER", "IN"]))

    def test_a_level_renamed_before_the_app_came_is_the_one_the_points_reach(self):
        s = self.shop
        next(x for x in s.levels if x["name"] == "Gold")["name"] = "Gold Plus"
        self.run_pass()
        self.assertEqual({c: s.activity()[c]["loyalty_level"] for c in ("IN", "AFTER", "NONE")}, {"IN": "Gold Plus", "AFTER": "Gold Plus", "NONE": "Silver"})

    def test_a_program_with_no_levels(self):
        s = self.shop
        s.program("PLAIN")
        s.member("P1", "PLAIN", None, ("2026-12-30", 10))
        s.member("P2", "PLAIN", "Taken away", ("2026-12-30", 10))
        a = s.segment("Members", loyalty_member=1)
        self.run_pass()
        self.assertEqual([s.activity()[c]["loyalty_level"] for c in ("P1", "P2")], [None, None])
        self.assertTrue({"P1", "P2"} <= set(s.members(a)))

    def test_a_member_erased_and_one_whose_only_order_was_cancelled(self):
        s = self.shop
        a = s.segment("Members", loyalty_member=1)
        s.member("ORD", "CLUB", "Silver")
        s.customer("PLAIN")
        for c in ("ORD", "PLAIN"):
            s.sale(f"O-{c}", c, "2026-12-14", 20.0, mode="Order")
        self.run_pass()
        for c in ("ORD", "PLAIN"):
            s.cancel(f"X-{c}", f"O-{c}", "2026-12-15", 20.0)
        s.customers["QUIET"]["disabled"] = 1
        self.next_night()
        act = s.activity()
        self.assertEqual((act["ORD"]["last_visit"], act["ORD"]["home_store"], act["ORD"]["visits_365"]), (None, None, 0))
        self.assertNotIn("PLAIN", act)                                    # no member and no visit: no activity, as before
        self.assertEqual(s.members(a), ["AFTER", "IN", "NONE", "ORD", "SPENT"])
        self.next_night()
        self.assertIn("ORD", s.activity())

    def test_a_site_not_updated_is_asked_for_nothing_new(self):
        s = self.shop
        for k in ("loyalty_read", "loyalty_note"):
            s.settings.pop(k)
        every = s.segment("Everyone")
        self.run_pass()
        self.assertEqual(sorted(s.activity()), ["AFTER", "IN", "NONE", "NOT", "SPENT"])
        self.assertEqual(s.members(every), ["AFTER", "IN", "NONE", "NOT", "SPENT"])
        self.assertFalse([c for c in s.calls if c[1].startswith("Loyalty") or c[1] == seg.BOUGHT])
        self.assertFalse(set(seg.LOYALTY_FIELDS) & set(s.activity()["IN"]))
        self.assertFalse([w for w in s.writes if w[1] == seg.MEMBER and "points_expire_on" in w[3]])
        self.assertNotIn("loyalty_read", s.settings)

    def test_a_site_just_updated_is_worked_out_again_the_same_day_and_a_list_waits_until_then(self):
        s = self.shop
        s.settings["worked_out_on"] = "2026-12-16"                        # tonight's work was done before the update
        p = s.segment("Points going", state=seg.DRAFT, by_points_expiring=1, points_expire_days=30)
        self.assertIn("being worked out for the first time", self.count(p))
        self.run_pass()
        self.assertEqual(s.settings["loyalty_read"], 1)
        self.assertEqual(self.count(p), "2 customers fit Points going now. Figures as of 2026-12-16.")

    def test_loyalty_records_that_cannot_be_read_leave_those_lists_as_they_were_and_the_others_go_on(self):
        s = self.shop
        a, every = s.segment("Members", loyalty_member=1), s.segment("Everyone")
        self.run_pass()
        s.customer("NEW")
        s.sale("S-9", "NEW", "2026-12-15", 10.0)
        s.loyalty_error = app.TenantError("x", 403)
        out = self.next_night()
        self.assertEqual((out["night"], s.settings["loyalty_read"]), ("done", 0))
        self.assertEqual((len(s.members(a)), "NEW" in s.members(every)), (5, True))
        self.assertIn("QUIET", s.activity())
        self.assertIn("Read on Loyalty Journal", s.records[a]["note"])
        self.assertIn("Read on Loyalty Journal", self.count(a))
        s.records[a].update(consent_purpose="Offers and news", consent_channel="SMS")          # one who says no leaves all the same
        for c in ("AFTER", "IN", "NONE", "QUIET"):
            s.consent(c, "SMS")
        self.run_pass()
        self.assertEqual((s.members(a), s.records[a]["size_now"]), (["AFTER", "IN", "NONE", "QUIET"], 4))
        s.consent_missing = True                                                                # consent unread too: nobody moves
        self.run_pass()
        self.assertEqual(len(s.members(a)), 4)
        s.consent_missing = False
        s.records[a].update(consent_purpose="", consent_channel="")
        n = len([c for c in s.calls if c[1] == "POS Invoice"])
        self.run_pass()                                                   # not again every hour: the next night
        self.assertEqual(len([c for c in s.calls if c[1] == "POS Invoice"]), n)
        s.loyalty_error = None
        self.next_night()
        self.assertEqual((s.records[a]["note"], s.settings["loyalty_note"], s.settings["loyalty_read"]), ("", "", 1))

    def test_a_slow_site_is_asked_again_at_the_next_pass(self):
        s = self.shop
        s.loyalty_error = app.TenantError("x")
        self.assertIn("error", self.run_pass())
        self.assertIsNone(s.settings["worked_out_on"])

    def test_no_customer_is_named_in_an_address(self):
        s = self.shop
        s.sale("O-1", "NOT", "2026-12-14", 20.0, mode="Order")                    # a last visit in doubt: read again by the customer's name
        s.cancel("X-1", "O-1", "2026-12-15", 20.0)
        self.run_pass()
        self.press(s.segment("Members", loyalty_member=1, state=seg.DRAFT), store="All stores")
        by_name = [c for c in s.calls if c[0] == "rows" and any(f[0] == "customer" and f[1] == "in" for f in c[2])]
        self.assertGreater(len(by_name), 5)
        self.assertTrue(all(c[5] for c in by_name))
        door, sent = app.Tenant("https://shop.example", "k", "s"), []
        door._open = lambda method, url, what, body: sent.append((method, url, json.loads(body) if body else None)) or {"data": []}
        door.rows("Loyalty Journal", ["customer"], [["customer", "in", ["Ann Smith"]]], named=True)
        self.assertEqual(sent, [("GET", "https://shop.example/api/resource/Loyalty%20Journal",
                                 {"fields": '["customer"]', "filters": '[["customer", "in", ["Ann Smith"]]]', "limit_page_length": 0})])

    def test_many_members_are_read_a_thousand_at_a_time(self):
        s, old = self.shop, app.NAMES_A_READ
        app.NAMES_A_READ = 2
        try:
            p = s.segment("Points going", by_points_expiring=1, points_expire_days=30)
            self.run_pass()
        finally:
            app.NAMES_A_READ = old
        self.assertEqual(s.members(p), ["IN", "QUIET"])
        self.assertTrue(all(len(f[2]) <= 2 for c in s.calls if c[1] == "Loyalty Journal" for f in c[2] if f[0] == "customer"))


class BoughtTest(Base):
    def setUp(self):
        super().setUp()
        s = self.shop
        for c in ("A", "B", "OTHER"):
            s.customer(c)
        s.profiles.append({"name": "Till D", "customer": None, "warehouse": "Store D"})
        s.sale("1", "A", "2026-03-01", 100.0, lines={"Soap": 60.0, "Tea": 40.0})
        s.sale("2", "A", "2026-05-01", 30.0, till="Till B", lines={"Tea": 30.0})                        # at a second store
        s.sale("3", "A", "2026-05-03", 10.0, ret=True, lines={"Soap": 10.0})                             # a return comes off
        s.sale("4", "B", "2026-06-01", 80.0, mode="Order", lines={"Shoes": 80.0})                        # an order, handed over later
        s.sale("5", "B", "2026-06-09", 80.0, mode="Delivery", lines={"Shoes": 80.0})
        s.sale("6", "B", "2026-07-01", 50.0, mode="Order", lines={"Hats": 50.0})                         # changed at the till
        s.sale("7", "B", "2026-07-02", 70.0, mode="Order", changes="6", lines={"Hats": 50.0, "Tea": 20.0})
        s.sale("8", "B", "2026-08-01", 25.0, mode="Order", lines={"Lamps": 25.0})                        # cancelled whole
        s.cancel("9", "8", "2026-08-02", 25.0)
        s.invoices[-1]["lines"] = {"Lamps": -25.0}
        s.sale("14", "B", "2025-11-28", 33.0, mode="Order", lines={"Vases": 33.0})                       # and one before December, cancelled in it
        s.cancel("15", "14", "2025-12-02", 33.0)
        s.invoices[-1]["lines"] = {"Vases": -33.0}
        s.sale("10", "A", "2025-12-20", 15.0, lines={"Candles": 15.0})                                   # inside both: the year and last December
        s.sale("11", "A", "2025-12-05", 12.0, lines={"Candles": 12.0})                                   # last December, before the year
        s.sale("16", "B", "2025-12-04", 6.0, lines={"Wreaths": 6.0})                                     # a group sold last December alone
        s.sale("12", "A", "2026-01-31", 9.0, lines={"Tea": 9.0})
        s.sale("13", "OTHER", "2026-03-01", 999.0)
        self.list = s.segment("A and B", groups=["Individual"], by_spend=1, spend_period="365 days", spend_min=1, spend_max=900)
        self.run_pass()

    def lines(self, store="All stores"):
        r = self.shop.bought()[("A and B", store)]
        return {x["item_group"]: (x["spent_year"], x["spent_month"]) for x in r["lines"]}, r

    def test_by_hand_over_every_store(self):
        code, got = self.press(self.list, store="All stores")
        lines, r = self.lines()
        self.assertEqual(lines, {"Soap": (50.0, 0.0), "Tea": (99.0, 0.0), "Shoes": (80.0, 0.0), "Hats": (50.0, 0.0), "Candles": (15.0, 27.0), "Wreaths": (0.0, 6.0)})
        self.assertEqual((r["spent_year"], r["spent_month"], r["customers"], r["month_shown"], r["status"]), (294.0, 33.0, 2, "December 2025", "Done"))
        self.assertEqual(r["spent_year"], sum(self.shop.activity()[c]["spend_365"] for c in ("A", "B")))        # it is their net spend
        self.assertEqual((code, got["open_record"]), (200, {"doctype": seg.BOUGHT, "name": r["name"]}))
        self.assertEqual(got["message"]["body"], "In the last 365 days most on Tea and Shoes. In December 2025 most on Candles and Wreaths.")
        self.assertIn("members, less returns", r["note"])

    def test_the_month_being_planned_may_be_the_next_one(self):
        self.press(self.list, store="All stores", month="Next month")
        lines, r = self.lines()
        self.assertEqual((r["month_shown"], r["spent_month"], lines["Tea"]), ("January 2026", 9.0, (99.0, 9.0)))

    def test_a_store_and_a_group_of_stores_count_their_own_tills_alone(self):
        self.press(self.list, store="Store B")
        self.press(self.list, store="North")
        for store in ("Store B", "North"):
            lines, r = self.lines(store)
            self.assertEqual((lines, r["spent_year"]), ({"Tea": (30.0, 0.0)}, 30.0))
        self.press(self.list, store="Store A")
        self.assertEqual(self.lines("Store A")[1]["spent_year"], 264.0)

    def test_nothing_sold_in_the_month_and_nothing_at_all(self):
        for i in [x for x in self.shop.invoices if x["posting_date"].startswith("2025-12")]:
            self.shop.invoices.remove(i)
        _, got = self.press(self.list, store="All stores")
        self.assertTrue(got["message"]["body"].endswith("Nothing in December 2025."))
        _, got = self.press(self.list, store="Store D")
        self.assertEqual(got["message"]["body"], "Nothing bought there in the last 365 days. Nothing in December 2025.")
        self.assertEqual(self.lines("Store D")[1]["lines"], [])

    def test_a_store_no_till_sells_at_and_a_list_with_nobody(self):
        _, got = self.press(self.list, store="Store E")
        self.assertIn("No till sells at Store E", got["message"]["body"])
        empty = self.shop.segment("Nobody", groups=["Gold"])
        _, got = self.press(empty, store="All stores")
        self.assertEqual((got["message"]["body"], got.get("open_record")), ("Nobody gets its members within the hour: press again then.", None))
        self.shop.records[empty]["refreshed_at"] = "2026-12-16 12:00:00"
        _, got = self.press(empty, store="All stores")
        self.assertEqual((got["message"]["body"], got.get("open_record")), ("No customer is on Nobody now, so there is nothing to add up.", None))
        self.shop.settings["loyalty_read"] = 0
        waits = self.shop.segment("Gold ones", state=seg.DRAFT, loyalty_levels=[{"loyalty_level": "Gold"}])
        self.assertIn("being worked out for the first time", self.press(waits, store="All stores")[1]["message"]["body"])
        self.assertNotIn("being worked out", self.count(self.list))                # a list with no loyalty condition waits for nothing
        self.assertEqual(self.shop.bought(), {})

    def test_pressed_twice_it_is_one_answer_and_the_same(self):
        self.press(self.list, store="All stores")
        first = self.lines()
        self.press(self.list, store="All stores")
        self.assertEqual((self.lines()[0], len([1 for r in self.shop.records.values() if r["_dt"] == seg.BOUGHT])), (first[0], 1))

    def test_a_draft_answers_for_who_fits_now_and_a_paused_list_for_its_members(self):
        s = self.shop
        d = s.segment("Try", state=seg.DRAFT, by_spend=1, spend_period="365 days", spend_min=900)
        self.press(d, store="All stores")
        r = s.bought()[("Try", "All stores")]
        self.assertEqual((r["customers"], r["spent_year"]), (1, 999.0))
        self.assertIn("who fit it now, before consent", r["note"])
        w = s.segment("Waiting", state="Marketing manager checked", by_spend=1, spend_period="365 days", spend_min=900)     # the retailer's own step before Active
        self.press(w, store="All stores")
        self.assertEqual((s.bought()[("Waiting", "All stores")]["spent_year"], "before consent" in s.bought()[("Waiting", "All stores")]["note"]), (999.0, True))
        s.records[self.list]["workflow_state"] = "Sent to the agency"                    # and one after it: the list as it is
        self.press(self.list, store="All stores")
        self.assertEqual((self.lines()[1]["spent_year"], "its members" in self.lines()[1]["note"]), (294.0, True))
        s.records[self.list].update(workflow_state=seg.PAUSED, spend_max=1)      # the rule moved on; the list did not
        self.press(self.list, store="All stores")
        self.assertEqual(self.lines()[1]["customers"], 2)

    def test_a_list_too_long_for_a_press_is_finished_by_the_pass(self):
        s, clock = self.shop, [0.0]
        self.svc = service(s, NOW, clock=lambda: clock[0])
        s.late = lambda: clock.__setitem__(0, clock[0] + 5)
        _, got = self.press(self.list, store="All stores", month="Next month")
        self.assertEqual(self.lines()[1]["status"], "Working")
        self.assertIn("within the hour", got["message"]["body"])
        self.assertIn("open_record", got)
        self.assertEqual(self.run_pass()["added_up"], 1)
        done = self.lines()
        self.assertEqual((done[1]["status"], done[1]["spent_year"], done[1]["month_shown"], done[1]["spent_month"]), ("Done", 294.0, "January 2026", 9.0))
        self.assertNotIn("added_up", self.run_pass())
        _, got = self.press(self.list, store="All stores", month="Next month")            # pressed again, as slow: the answer stays
        self.assertEqual((self.lines()[0], self.lines()[1]["status"], got["open_record"]["name"]), (done[0], "Done", done[1]["name"]))
        self.assertIn("the answer worked out today at 13:00", got["message"]["body"])
        self.press(self.list, store="All stores")                                         # another month is another question
        self.assertEqual(self.lines()[1]["status"], "Working")

    def test_a_list_that_cannot_even_be_read_in_time_is_left_to_the_pass(self):
        s, clock = self.shop, [0.0]
        self.svc = service(s, NOW, clock=lambda: clock[0])
        read, s.doc = s.doc, lambda dt, n: (clock.__setitem__(0, 9.0), read(dt, n))[1]
        s.calls.clear()
        self.press(self.list, store="All stores")
        self.assertEqual((self.lines()[1]["status"], self.lines()[1]["customers"]), ("Working", 2))
        self.assertFalse([c for c in s.calls if c[1] == seg.MEMBER])
        s.doc = read
        self.assertEqual(self.run_pass()["added_up"], 1)
        self.assertEqual(self.lines()[1]["spent_year"], 294.0)

    def test_a_site_slow_to_answer_leaves_it_to_the_pass_and_a_refusal_is_said(self):
        s = self.shop
        def slow():
            raise app.TenantError("x")
        s.late = slow
        self.press(self.list, store="All stores")
        self.assertEqual(self.lines()[1]["status"], "Working")
        def refused():
            raise app.TenantError("x", 403)
        s.late = refused
        self.assertIn("may not read", self.press(self.list, store="All stores")[1]["message"]["body"])

    def test_the_answers_of_a_segment_deleted_go_with_it(self):
        self.press(self.list, store="All stores")
        for n in [r["name"] for r in list(self.shop.records.values()) if r["_dt"] == seg.MEMBER]:
            self.shop.records.pop(n)
        self.shop.records.pop(self.list)
        self.run_pass()
        self.assertEqual(self.shop.bought(), {})

    def test_the_press_is_signed_with_its_own_secret_and_names_a_store(self):
        self.assertEqual(self.press(self.list, secret=SECRET, store="All stores")[0], 401)
        raw = b"{}"
        self.assertEqual(json.loads(self.svc.handle("POST", "/seg/buys", dict(signed(raw, BUYS_SECRET), **{"X-iVendNext-Test": "1"}), raw)[1]), {"test": "ok", "point": "buys"})
        self.assertEqual(self.press(self.list)[0], 400)
        self.assertEqual(self.press(self.list, store="All stores", month="Last month")[0], 400)

    def test_a_long_list_is_asked_for_in_parts_and_adds_up_the_same(self):
        old, app.NAMES_A_READ = app.NAMES_A_READ, 1
        try:
            self.press(self.list, store="All stores")
        finally:
            app.NAMES_A_READ = old
        self.assertEqual(self.lines()[1]["spent_year"], 294.0)


if __name__ == "__main__":
    unittest.main()
