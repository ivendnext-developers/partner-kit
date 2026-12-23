"""S83's laptop tests: the real service on a stand-in for the retailer's record API (``fakeshop.py``), and presses signed as the
retailer signs them. The figures were worked out by hand. The week is Monday 28 December 2026 to Sunday 3 January 2027.

    python3 -m unittest discover -s samples/s83_tip_sharing/tests -p 'test_*.py'
"""

import base64
import datetime
import hashlib
import hmac
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fakeshop import CO, STORE, Shop  # noqa: E402
import app  # noqa: E402
import tip  # noqa: E402

SECRET = "s83-send-secret"
CONF = {"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s", "IVN_SEND_SECRET": SECRET}
WEEK = f"TIP-{STORE}-2026-12-28"
CARD, CASH = "Credit Card", "Cash"
CREW = [("ana", "Yes", "Server"), ("ben", "Yes", "Server"), ("cleo", "Yes", "Bar"), ("dev", "Yes", "Kitchen"), ("eli", "Yes", "Kitchen"), ("maya", "No", None)]
HOURS = {"ana": 30, "ben": 20, "cleo": 25, "dev": 40, "eli": 35, "maya": 12}
PARTS = [("Bar", 5), ("Kitchen", 10)]


def at(day, hour=9):
    """The service's clock at ``hour`` on ``day`` in the site's own zone (New York, five hours behind UTC)."""
    return datetime.datetime.fromisoformat(f"{day}T{hour:02d}:00:00+00:00").timestamp() + 5 * 3600


class Case(unittest.TestCase):
    made = "2026-12-22 10:00:00"        # a Tuesday: the first whole week starts on Monday 28 December

    def setUp(self):
        tip.use_prefix("PP TIP")
        self.shop, self.now = Shop(self.made), at("2027-01-04", 10)
        self.svc = app.Service(CONF, tenant=self.shop, now=lambda: self.now)

    def crew(self, how=tip.HOURS, **kw):
        return self.shop.rule(how=how, people=CREW, roles=PARTS if how == tip.ROLES else (), **kw)

    def worked(self, hours=None, **more):
        """Each person's hours of the example, in shifts of at most ten hours from Monday on."""
        for who, h in {**(HOURS if hours is None else hours), **more}.items():
            for n in range(0, h, 10):
                self.shop.shift(who, f"2026-12-{28 + n // 10}T09:00:00", min(10, h - n))

    def tips(self, close=True, **taken):
        """What each took by card, on Monday's till day."""
        o = self.shop.open("2026-12-28")
        for who, amount in taken.items():
            self.shop.sell(o, who, [(CARD, amount)])
        if close:
            self.shop.close(o)
        return o

    def run_pass(self):
        out = self.svc.pass_all()["shop.example"]
        self.assertFalse(out.get("failed") or out.get("error"), out)
        return out

    def press(self, name=WEEK, user="mia@shop.example"):
        raw = json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": user, "records": [{"doctype": tip.SHEET, "name": name}]}}).encode()
        ts = str(int(time.time()))
        sig = base64.b64encode(hmac.new(SECRET.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        code, body, _ = self.svc.handle("POST", "/tip/send", {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}, raw)
        self.assertEqual(code, 200, body)
        said = json.loads(body)["message"]["body"]
        self.assertLess(len(said), 280, said)
        return said

    def sheet(self, name=WEEK):
        return self.shop.sheets[name]

    def got(self, name=WEEK):
        s = self.sheet(name)
        self.assertAlmostEqual(sum(r["total"] for r in s["shares"]) + s["not_shared"], s["to_share"], 6)
        return {r["person"]: r["total"] for r in s["shares"] if r["total"]}

    def state(self, name=WEEK):
        return tip.state_words(self.sheet(name))

    def sent(self, name=WEEK):
        said = self.press(name)
        self.assertTrue(said.startswith("Sent: "), said)
        self.assertEqual(self.state(name), "Waiting for approval")
        return said


class Amounts(Case):
    def test_the_five_examples_through_the_service(self):
        for how, taken, hours, want, left in (
                (tip.HOURS, {"ana": 1200}, HOURS, {"ana": 240, "ben": 160, "cleo": 200, "dev": 320, "eli": 280}, 0),
                (tip.HOURS, {"ben": 1000}, HOURS, {"ana": 200, "ben": 133.33, "cleo": 166.66, "dev": 266.68, "eli": 233.33}, 0),
                (tip.ROLES, {"ana": 700, "ben": 400, "maya": 100}, HOURS, {"ana": 646, "ben": 374, "cleo": 60, "dev": 64, "eli": 56}, 0),
                (tip.ROLES, {"ana": 700, "ben": 400, "maya": 100}, {k: v for k, v in HOURS.items() if k not in ("dev", "eli")}, {"ana": 646, "ben": 374, "cleo": 60}, 120),
                (tip.ROLES, {"ana": 701.13, "ben": 399.9, "cleo": 55.55, "maya": 100.01}, HOURS, {"ana": 646.99, "ben": 373.92, "cleo": 110.03, "dev": 67.02, "eli": 58.63}, 0)):
            self.setUp()
            self.crew(how)
            self.worked(hours)
            self.tips(**taken)
            self.run_pass()
            self.assertEqual((self.got(), self.sheet()["not_shared"]), (want, left))
            self.sent()
            self.assertEqual((self.got(), self.sheet()["not_shared"]), (want, left))

    def test_equal_hours_with_a_cent_left_over_go_to_the_first_by_name(self):
        self.shop.rule(people=[(p, "Yes", None) for p in ("zoe", "ana", "ben")])
        self.worked({"zoe": 10, "ana": 10, "ben": 10})
        self.tips(zoe=10)
        self.run_pass()
        self.assertEqual(self.got(), {"ana": 3.34, "ben": 3.33, "zoe": 3.33})

    def test_a_round_up_and_a_till_expense_are_no_tips(self):
        self.crew()
        self.worked()
        o = self.shop.open("2026-12-28")
        self.shop.sell(o, "ana", [(CARD, 150), (CARD, 0.4)], kinds=["Tip", "Round-up"])
        self.shop.t["Journal Entry"].append({"name": "X", "custom_reference_1": "INV-1", "custom_reference_2": "Expense", "custom_reference_3": CASH, "total_debit": 9, "posting_date": "2026-12-28", "docstatus": 1})
        self.shop.close(o)
        self.run_pass()
        self.assertEqual(self.sheet()["to_share"], 150)

    def test_a_split_between_card_and_cash_and_the_cash_switch(self):
        self.crew(tip.ROLES)
        self.worked()
        o = self.shop.open("2026-12-28")
        self.shop.sell(o, "ana", [(CARD, 80), (CASH, 20)])
        self.shop.close(o)
        self.run_pass()
        s = self.sheet()
        self.assertEqual((s["other_tips"], s["cash_tips"], s["cash_left_out"], s["to_share"]), (80, 20, 20, 80))
        self.assertIn("Cash tips left out", s["how_shared"])
        self.assertEqual(self.got(), {"ana": 68, "cleo": 4, "dev": 4.27, "eli": 3.73})      # 5% and 10% of 80.00
        self.shop.rules[STORE]["share_cash"] = 1                                            # after the week ended, before the next pass
        self.assertEqual(self.press(), app.MOVED)
        self.assertEqual((self.got(), self.sheet()["cash_left_out"]), ({"ana": 85, "cleo": 5, "dev": 5.34, "eli": 4.66}, 0))
        self.sent()

    def test_a_cancelled_sales_tip_is_shared_until_its_journal_is_cancelled(self):
        self.crew()
        self.worked()
        o = self.shop.open("2026-12-28")
        self.shop.sell(o, "ana", [(CARD, 100)])
        self.shop.sell(o, "ben", [(CARD, 50)], docstatus=2)
        self.shop.close(o)
        self.run_pass()
        self.assertEqual(self.sheet()["to_share"], 150)
        self.shop.t["Journal Entry"][1]["docstatus"] = 2
        self.run_pass()
        self.assertEqual(self.sheet()["to_share"], 100)

    def test_a_tip_journal_made_again_on_another_date_still_finds_its_sale(self):
        self.crew()
        self.worked()
        self.tips(ana=100)
        self.shop.t["Journal Entry"][0]["posting_date"] = "2027-01-02"
        self.run_pass()
        self.assertEqual((self.sheet()["to_share"], self.sheet()["days"][0]["day"]), (100, "2026-12-28"))

    def test_each_tip_day_is_what_that_day_took(self):
        self.crew()
        self.worked()
        for d, legs in (("2026-12-28", [(CARD, 10), (CASH, 5)]), ("2026-12-30", [(CARD, 7.5)])):
            o = self.shop.open(d)
            self.shop.sell(o, "ana", legs)
            self.shop.close(o)
        self.shop.open("2026-12-31")
        self.run_pass()
        self.assertEqual([(d["day"], d["other_tips"], d["cash_tips"], d["open_days"]) for d in self.sheet()["days"]],
                         [("2026-12-28", 10, 5, 0), ("2026-12-30", 7.5, 0, 0), ("2026-12-31", 0, 0, 1)])

    def test_lines_added_by_hand(self):
        self.crew()
        self.worked()
        self.tips(ana=1200)
        self.run_pass()
        for lines, want, left in (([("ben", 10), ("ana", -10)], {"ana": 230, "ben": 170, "cleo": 200, "dev": 320, "eli": 280}, 0),
                                  ([(None, 150)], {"ana": 270, "ben": 180, "cleo": 225, "dev": 360, "eli": 315}, 0)):
            self.shop.by_hand(WEEK, *lines)
            self.assertEqual(self.press(), app.MOVED)
            self.assertEqual((self.got(), self.sheet()["not_shared"], self.sheet()["added_by_hand"]), (want, left, lines[0][1] if not lines[0][0] else 0))
        self.shop.by_hand(WEEK, ("ben", 10))
        self.assertEqual(self.press(), "Not sent. The lines added by hand give out 10.00 more than there is. For a tip the till did not take, leave Staff member empty. To move money between people, add a minus line too.")
        self.shop.by_hand(WEEK, ("ben", -200), ("ana", 200))
        self.assertEqual(self.press(), "Not sent. Ben's total is -40.00. Make the minus line smaller.")

    def test_a_line_pays_a_cook_whose_shifts_are_missing(self):
        self.crew(tip.ROLES)
        self.worked({"ana": 30, "ben": 20, "cleo": 25})
        self.tips(ana=700, ben=400, maya=100)
        self.run_pass()
        self.assertIn("120.00 is on Not shared. Kitchen has a part and nobody with hours: if they worked, add their shift instead.", self.sheet()["worth_knowing"])
        self.shop.by_hand(WEEK, ("dev", 120))
        self.assertEqual(self.press(), app.MOVED)
        self.assertEqual((self.got()["dev"], self.sheet()["not_shared"]), (120, 0))
        self.assertEqual(self.sent(), "Sent: 1,200.00 shared among 4 people, waiting for approval.")
        self.assertIn("dev", {r["person"] for r in self.sheet()["shares"] if not r["hours"]})      # the report reads these rows

    def test_yen_are_whole_and_dinars_have_three_places(self):
        for cur, settings, amount, want in (("JPY", {"number_format": "#,###.##"}, 1000, {"ana": 334, "ben": 333, "zoe": 333}),
                                            ("KWD", {"currency_precision": "3"}, 10, {"ana": 3.334, "ben": 3.333, "zoe": 3.333})):
            self.setUp()
            self.shop.t["Company"][0]["default_currency"] = cur
            self.shop.settings.update(settings)
            self.shop.rule(people=[(p, "Yes", None) for p in ("ana", "ben", "zoe")])
            self.worked({"ana": 10, "ben": 10, "zoe": 10})
            self.tips(ana=amount)
            self.run_pass()
            self.assertEqual(self.got(), want)


    def test_each_stores_company_has_its_own_currency(self):
        self.crew()
        self.worked()
        self.tips(ana=1000)
        self.shop.t["Company"].append({"name": "Harbor Japan", "default_currency": "JPY"})
        self.shop.t["POS Profile"].append({"name": "Tokyo-1", "warehouse": "Tokyo - HJ", "company": "Harbor Japan"})
        self.shop.rule("Tokyo - HJ", people=[("kei", "Yes", None), ("rin", "Yes", None), ("yui", "Yes", None)])
        for p in ("kei", "rin", "yui"):
            self.shop.shift(p, "2026-12-29T09:00:00", 8, "Tokyo - HJ")
        o = self.shop.open("2026-12-29", "Tokyo-1")
        self.shop.sell(o, "kei", [(CARD, 1000)])
        self.shop.close(o)
        self.run_pass()
        tokyo = "TIP-Tokyo - HJ-2026-12-28"
        self.assertEqual((self.sheet()["currency"], self.sheet(tokyo)["currency"], self.got(tokyo)), ("USD", "JPY", {"kei": 334, "rin": 333, "yui": 333}))


class Days(Case):
    def test_a_tip_after_midnight_is_the_evenings(self):
        self.crew()
        self.worked()
        o = self.shop.open("2027-01-03")
        self.shop.sell(o, "ana", [(CARD, 30)], on="2027-01-04")
        self.shop.close(o)
        self.run_pass()
        self.assertEqual((list(self.shop.sheets), self.sheet()["to_share"], self.sheet()["days"][0]["day"]), ([WEEK], 30, "2027-01-03"))

    def test_a_rule_made_midweek_pays_no_earlier_day(self):
        self.crew()
        o = self.shop.open("2026-12-23")
        self.shop.sell(o, "ana", [(CARD, 99)])
        self.shop.close(o)
        self.now = at("2026-12-28")
        self.run_pass()
        self.assertEqual((self.shop.sheets, self.shop.rules[STORE]["first_sheet_from"]), ({}, "2026-12-28"))

    def test_a_changed_first_day_counts_no_day_twice_and_loses_none(self):
        self.crew()
        self.worked()
        self.tips(ana=10)
        self.now = at("2026-12-29")
        self.run_pass()
        self.shop.rules[STORE]["week_starts_on"] = "Wednesday"
        for d, a in (("2027-01-03", 20), ("2027-01-04", 40), ("2027-01-05", 80), ("2027-01-06", 160)):
            o = self.shop.open(d)
            self.shop.sell(o, "ana", [(CARD, a)])
            self.shop.close(o)
        self.now = at("2027-01-07")
        self.run_pass()
        self.assertEqual({(s["week_from"], s["week_to"]): s["to_share"] for s in self.shop.sheets.values()},
                         {("2026-12-28", "2027-01-03"): 30, ("2027-01-04", "2027-01-05"): 120, ("2027-01-06", "2027-01-12"): 160})

    def test_the_pass_twice_writes_once(self):
        self.crew()
        self.worked()
        self.tips(ana=1200)
        self.run_pass()
        n, was = len(self.shop.writes), dict(self.got())
        self.assertEqual(self.run_pass()["unchanged"], 1)
        self.assertEqual((len(self.shop.writes), self.got()), (n, was))

    def test_a_pass_stopped_half_way_is_taken_up_again(self):
        self.crew()
        self.worked()
        self.shop.till("Pier - HG", "Pier-1")
        self.shop.rule("Pier - HG", people=[("ana", "Yes", None)])
        self.shop.shift("ana", "2026-12-28T21:00:00", 2, "Pier - HG")
        self.tips(ana=1200)
        o = self.shop.open("2026-12-28", "Pier-1")
        self.shop.sell(o, "ana", [(CARD, 5)])
        self.shop.close(o)
        self.shop.refuse = lambda w: w[0] == "insert" and len(self.shop.sheets) == 1
        self.svc.pass_all()
        self.assertEqual(len(self.shop.sheets), 1)
        self.shop.refuse = None
        self.run_pass()
        self.assertEqual({s["store"]: s["to_share"] for s in self.shop.sheets.values()}, {STORE: 1200, "Pier - HG": 5})

    def test_weeks_missed_are_made_and_a_week_with_no_tip_is_not(self):
        self.crew()
        for d in ("2026-12-28", "2027-01-12"):
            o = self.shop.open(d)
            self.shop.sell(o, "ana", [(CARD, 5)])
            self.shop.close(o)
        self.now = at("2027-01-19")
        self.run_pass()
        self.assertEqual(sorted(s["week_from"] for s in self.shop.sheets.values()), ["2026-12-28", "2027-01-11"])
        o = self.shop.open("2027-01-06")                                        # a till day left open all along takes its first tip
        self.shop.sell(o, "ana", [(CARD, 7)], on="2027-01-19")
        self.run_pass()
        self.assertEqual(sorted(s["week_from"] for s in self.shop.sheets.values()), ["2026-12-28", "2027-01-04", "2027-01-11"])

    def test_the_first_week_takes_its_first_tip_after_a_later_sheet_was_made(self):
        self.crew()
        late = self.shop.open("2026-12-30")
        o = self.shop.open("2027-01-04")
        self.shop.sell(o, "ana", [(CARD, 5)])
        self.now = at("2027-01-05")
        self.run_pass()
        self.assertEqual([s["week_from"] for s in self.shop.sheets.values()], ["2027-01-04"])
        self.shop.sell(late, "ana", [(CARD, 7)], on="2027-01-05")
        self.run_pass()
        self.assertEqual(self.sheet()["to_share"], 7)

    def test_the_last_day_closed_and_the_button_pressed_before_the_next_pass(self):
        self.crew()
        self.worked()
        o = self.tips(close=False, ana=100)
        self.run_pass()
        self.assertEqual(self.press(), "Not sent. 1 till day is still open: Grill-1, Monday 28 December. Close it, then press Check and send again in an hour.")
        self.shop.sell(o, "ben", [(CARD, 50)])
        self.shop.close(o)
        self.assertEqual(self.press(), "Not sent. The last till day's tips are still coming in. Press Check and send again in an hour.")
        self.run_pass()
        self.assertEqual(self.sheet()["to_share"], 150)
        self.sent()

    def test_a_closing_cancelled_while_in_draft(self):
        self.crew()
        self.worked()
        o = self.tips(ana=100)
        self.run_pass()
        self.shop.reopen(o)
        self.assertIn("1 till day is still open", self.press())
        self.shop.sell(o, "ana", [(CARD, 11)])
        self.shop.close(o)                              # closed again within the hour: another closing, so the tips are read again first
        self.assertIn("still coming in", self.press())
        self.run_pass()
        self.assertEqual(self.sheet()["to_share"], 111)
        self.sent()

    def test_a_complete_sheet_is_read_for_five_weeks_and_its_button_works_after(self):
        self.crew()
        self.worked()
        self.tips(ana=100)
        self.run_pass()
        self.now, n = at("2027-03-01"), len(self.shop.writes)
        self.shop.calls.clear()
        self.run_pass()
        self.assertEqual((len(self.shop.writes), ("doc", tip.SHEET, WEEK) in self.shop.calls), (n, False))
        self.sent()

    def test_an_old_sheet_whose_day_is_still_open_goes_on_being_read(self):
        self.crew()
        self.worked()
        o = self.tips(close=False, ana=100)
        self.now = at("2027-01-05")
        self.run_pass()
        self.now = at("2027-03-01")
        self.shop.calls.clear()
        self.run_pass()                                             # months open: the pass does not read every date since
        self.assertLess(len([c for c in self.shop.calls if c[1] == "POS Invoice"]), 45)
        self.shop.close(o)
        self.run_pass()
        self.sent()

    def test_one_record_the_site_refuses_does_not_stop_the_ones_after_it(self):
        self.crew()
        self.worked()
        self.tips(zed=100)
        self.shop.refuse = lambda w: w[:2] == ("update", tip.RULE)
        out = self.svc.pass_all()["shop.example"]
        self.assertEqual((out["failed"], out["made"]), (1, 1))

    def test_a_sheet_sent_while_the_pass_runs_is_left_alone(self):
        self.crew()
        self.worked()
        self.tips(ana=1200)
        self.run_pass()
        self.shop.t["Retail Time Clock Entry"][0]["hours"] = 5

        def sent_now(w):
            if w == ("doc", tip.SHEET, WEEK):
                self.sheet()["workflow_state"] = tip.WAITING
        self.shop.refuse = sent_now
        self.assertEqual((self.run_pass()["worked"], self.got()["ana"]), (0, 240))


class People(Case):
    def test_the_rule_lists_who_worked_or_took_a_tip_in_the_last_14_days(self):
        r = self.shop.rule(people=[("ana", "Yes", "Server")])
        self.shop.shift("old", "2026-12-20T09:00:00", 8)
        self.shop.shift("ben", "2026-12-22T09:00:00", 8)
        self.shop.shift("far", "2026-12-30T09:00:00", 8, "Pier - HG")
        self.tips(cleo=5)
        self.run_pass()
        self.assertEqual([(p["person"], p["in_pool"], p["tip_role"]) for p in r["people"]], [("ana", "Yes", "Server"), ("ben", None, None), ("cleo", None, None)])

    def test_another_stores_long_week_lists_nobody_who_left_and_reads_no_other_stores_hours(self):
        self.shop.till("Pier - HG", "Pier-1")
        self.shop.rule("Pier - HG", people=[("ana", "Yes", None)])
        o = self.shop.open("2026-12-28", "Pier-1")
        self.shop.sell(o, "ana", [(CARD, 5)])                       # a week still in Draft at the Pier pulls the reads back
        self.now = at("2027-01-20")
        self.shop.made = "2027-01-18 09:00:00"
        r = self.shop.rule()
        self.shop.shift("left", "2026-12-29T09:00:00", 8)
        self.shop.shift("here", "2027-01-19T09:00:00", 8)
        self.shop.shift("other", "2027-01-19T09:00:00", 8, "No rule here - HG")
        self.run_pass()
        self.assertEqual([p["person"] for p in r["people"]], ["here"])
        asked = [json.loads(c[2])[-1] for c in self.shop.calls if c[1] == "Retail Time Clock Entry"]
        self.assertEqual(asked, [["store", "in", [STORE, "Pier - HG"]], ["store", "is", "not set"]])

    def test_on_duty_now_is_nothing_to_put_right(self):
        self.crew()
        self.shop.shift("ana", "2026-12-29T18:00:00")
        self.shop.shift("ben", "2026-12-30T09:00:00")
        self.tips(ana=10)
        self.now = at("2026-12-30", 12)
        self.run_pass()
        self.assertEqual([r["person"] for r in self.sheet()["shifts"]], ["ana"])            # since yesterday: forgotten

    def test_who_gets_nothing_and_who_has_no_hours_is_said(self):
        self.crew(tip.ROLES)
        self.worked({"ana": 30, "ben": 20, "cleo": 25, "dev": 40})
        self.tips(ana=100)
        self.run_pass()
        self.assertEqual(self.sheet()["worth_knowing"], "Ben has 20 hours and gets nothing: Ben took no tips, and Server is not under Roles that get a share.\n"
                                                        "In the pool with no hours this week: Eli. If they worked, add the shift in Retail Time Clock Entry.")

    def test_a_manager_saving_the_rule_in_the_same_second_is_not_written_over(self):
        self.shop.rule()
        self.shop.shift("ben", "2026-12-29T09:00:00", 8)
        self.shop.before = lambda: self.shop.rules[STORE].update(modified="later", week_starts_on="Friday")
        self.run_pass()
        self.assertEqual((self.shop.rules[STORE]["people"], self.shop.rules[STORE]["week_starts_on"]), ([], "Friday"))
        self.run_pass()
        self.assertEqual(len(self.shop.rules[STORE]["people"]), 1)

    def test_a_taker_with_no_shift(self):
        for how, want in ((tip.HOURS, {"ben": 90}), (tip.ROLES, {"ana": 60, "ben": 30})):
            self.setUp()
            self.shop.rule(how=how, people=[("ana", "Yes", "Server"), ("ben", "Yes", "Server")])
            self.shop.shift("ben", "2026-12-28T09:00:00", 8)
            self.tips(ana=60, ben=30)
            self.run_pass()
            self.assertEqual(self.got(), want)
            self.assertIn("Ana took tips on Monday 28 December and has no shift then.", self.sheet()["worth_knowing"])
            self.assertNotIn("Ben took", self.sheet()["worth_knowing"])
            self.sent()

    def test_a_taker_not_on_the_list_stops_it(self):
        self.crew()
        self.worked()
        self.tips(zed=60)
        self.run_pass()
        self.assertEqual(self.press(), "Not sent. Zed needs a Yes or No under In the pool, in the Tip rule.")
        self.shop.rules[STORE]["people"][-1]["in_pool"] = "Yes"                 # the pass had listed zed
        self.assertTrue(self.press().startswith("Sent: 60.00 shared among 5 people"))

    def test_a_shift_with_no_store_on_one_list_two_and_none(self):
        self.crew()
        self.worked()
        self.shop.till("Pier - HG", "Pier-1")
        self.shop.rule("Pier - HG", people=[("ana", "Yes", None)])
        o = self.shop.open("2026-12-28", "Pier-1")
        self.shop.sell(o, "ana", [(CARD, 5)])
        self.shop.close(o)
        self.tips(ben=150)
        one, both, none = (self.shop.shift(w, "2027-01-02T09:00:00", 8, None) for w in ("ben", "ana", "nia"))
        self.run_pass()
        said = "Not sent. {} you: see Shifts to put right. Enter the missing Clocked out time, or correct the time or the store. Untick Needs review, then press Check and send."
        self.assertEqual(self.press(), said.format("2 shifts need"))
        self.assertTrue(self.press("TIP-Pier - HG-2026-12-28").startswith("Not sent. 1 shift needs you"))
        for s in (self.sheet(), self.sheet("TIP-Pier - HG-2026-12-28")):
            self.assertIn("1 shift this week names no store, and its person is on no Tip rule", s["worth_knowing"])
        one["store"] = both["store"] = STORE
        self.assertEqual(self.press(), app.MOVED)
        self.sent()

    def test_the_shift_of_someone_not_in_the_pool_stops_nothing(self):
        self.crew()
        self.worked()
        self.shop.shift("maya", "2027-01-03T18:00:00")
        self.shop.shift("maya", "2027-01-02T18:00:00", 20, None, review=1)
        self.tips(ana=150)
        self.run_pass()
        self.sent()

    def test_the_server_of_the_check_else_who_rang_it(self):
        self.crew(tip.ROLES)
        self.worked()
        o = self.shop.open("2026-12-28")
        self.shop.sell(o, "maya", [(CARD, 100)], server="ana")
        self.shop.sell(o, "ben", [(CARD, 100)])
        self.shop.close(o)
        self.run_pass()
        self.assertEqual({r["person"]: r["other_tips"] for r in self.sheet()["shares"] if r["other_tips"]}, {"ana": 100, "ben": 100})
        self.assertEqual(self.got(), {"ana": 85, "ben": 85, "cleo": 10, "dev": 10.67, "eli": 9.33})

    def test_the_way_changed_after_the_last_pass_goes_by_the_server_too(self):
        self.crew()
        self.worked()
        o = self.shop.open("2026-12-28")
        self.shop.sell(o, "maya", [(CARD, 100)], server="ana")
        self.shop.close(o)
        self.run_pass()
        self.shop.rules[STORE].update(how=tip.ROLES, roles=[{"tip_role": r, "percent": x} for r, x in PARTS])
        self.assertEqual(self.press(), app.MOVED)
        self.assertEqual(self.got(), {"ana": 85, "cleo": 5, "dev": 5.34, "eli": 4.66})

    def test_nobody_outside_the_pool_gets_what_nobody_can_take(self):
        """Maya's 100.00 when no server has hours: its 85.00 left after the roles' parts stays on Not shared, not on Ana."""
        self.crew(tip.ROLES)
        self.worked({"cleo": 25, "dev": 40, "eli": 35})
        self.tips(ana=100, maya=100)
        self.run_pass()
        self.assertEqual((self.got(), self.sheet()["not_shared"]), ({"ana": 85, "cleo": 10, "dev": 10.67, "eli": 9.33}, 85))


class Sending(Case):
    def test_1_the_week_has_not_ended(self):
        self.crew()
        self.worked()
        self.tips(ana=100)
        self.now = at("2027-01-03", 23)
        self.run_pass()
        self.assertEqual(self.press(), "Not sent. The week ends on Sunday 3 January. The figures grow until then: press Check and send after that day.")
        self.assertEqual(self.state(), "Draft")

    def test_4_a_shift_still_running_or_to_be_reviewed(self):
        self.crew()
        self.worked()
        self.tips(ana=150)
        a, b = self.shop.shift("ben", "2027-01-03T18:00:00"), self.shop.shift("ana", "2027-01-02T18:00:00", 20, review=1)
        self.run_pass()
        self.assertTrue(self.press().startswith("Not sent. 2 shifts need you"))
        self.assertEqual([(r["shift"], r["why"]) for r in self.sheet()["shifts"]], [(a["name"], "Still clocked in"), (b["name"], "Needs review")])
        a.update(clock_out="2027-01-03 23:00:00", hours=5, status="Clocked out")
        b.update(clock_out="2027-01-02 23:00:00", hours=5, needs_review=0)
        self.assertEqual(self.press(), app.MOVED)       # 160 hours
        self.assertEqual((self.got()["ana"], self.got()["dev"], self.sheet()["shifts"]), (32.81, 37.52, []))      # 35/160 and 40/160, two cents over to Dev
        self.sent()

    def test_5_no_answer_and_no_role(self):
        self.crew(tip.ROLES)
        self.worked()
        self.tips(ana=100)
        for r, k in ((1, "in_pool"), (2, "in_pool"), (3, "tip_role")):
            self.shop.rules[STORE]["people"][r][k] = None
        self.run_pass()
        self.assertEqual(self.press(), "Not sent. Ben and Cleo need a Yes or No under In the pool, in the Tip rule. And 1 more: see What to do next.")
        self.assertIn("\nDev needs a tip role, in the Tip rule.", self.sheet()["what_next"])
        self.shop.rules[STORE]["people"] = [self.shop._person(*c) for c in CREW]
        self.press()
        self.sent()

    def test_6_nobody_in_the_pool_has_hours(self):
        self.crew()
        self.tips(maya=100)
        self.run_pass()
        self.assertEqual(self.press(), "Not sent. Nobody in the pool has hours this week. Add the shifts in Retail Time Clock Entry, then press again.")
        self.worked({"ana": 8})
        self.assertEqual(self.press(), app.MOVED)
        self.assertEqual(self.sent(), "Sent: 100.00 shared among 1 person, waiting for approval.")

    def test_7_more_than_a_hundred_percent(self):
        self.crew(tip.ROLES)
        self.worked()
        self.shop.rules[STORE]["roles"] = [{"tip_role": "Bar", "percent": 60}, {"tip_role": "Kitchen", "percent": 55}]
        self.tips(ana=100)
        self.run_pass()
        self.assertEqual(self.press(), "Not sent. The percents under Roles that get a share add up to 115%. Lower them in the Tip rule.")
        self.assertEqual((self.got(), self.sheet()["not_shared"]), ({}, 100))
        self.shop.rules[STORE]["roles"][1]["percent"] = 40
        self.press()
        self.sent()
        self.assertEqual(self.got(), {"cleo": 60, "dev": 21.34, "eli": 18.66})

    def test_an_input_changed_after_the_last_work_out_holds_the_first_press_only(self):
        for change in (lambda: self.shop.t["Retail Time Clock Entry"][0].update(hours=5), lambda: self.shop.by_hand(WEEK, (None, 1)),
                       lambda: self.shop.rules[STORE]["people"][1].update(in_pool="No")):
            self.setUp()
            self.crew()
            self.worked()
            self.tips(ana=1200)
            self.run_pass()
            change()
            self.assertEqual(self.press(), app.MOVED)
            self.assertEqual(self.state(), "Draft")
            self.sent()

    def test_reject_correct_and_send_again(self):
        self.crew()
        self.worked()
        self.tips(ana=1200)
        self.run_pass()
        self.assertEqual(self.sent(), "Sent: 1,200.00 shared among 5 people, waiting for approval.")
        self.assertEqual((self.sheet()["sent_by"], self.sheet()["checked_move"]), ("mia@shop.example", None))
        self.assertIn("is at Waiting for approval", self.press())
        self.shop.person(WEEK, "Reject", "PP TIP Approver")
        self.shop.by_hand(WEEK, ("ben", 10), ("ana", -10))
        self.assertEqual(self.press(), app.MOVED)
        self.sent()
        self.shop.person(WEEK, "Approve", "PP TIP Approver")
        n = len(self.shop.writes)
        self.assertEqual(self.press(), app.APPROVED_ALREADY)
        self.run_pass()
        self.assertEqual((len(self.shop.writes), self.sheet()["finished_as"], self.got()["ben"]), (n, "Approved", 170))

    def test_a_double_click_sends_once(self):
        self.crew()
        self.worked()
        self.tips(ana=1200)
        self.run_pass()
        self.shop.before = lambda: self.press()
        self.assertEqual(self.press(), app.TWICE)
        self.assertEqual(self.state(), "Waiting for approval")

    def test_someone_saving_a_line_meanwhile_is_not_written_over(self):
        self.crew()
        self.worked()
        self.tips(ana=1200)
        self.run_pass()
        self.shop.before = lambda: self.shop.by_hand(WEEK, (None, 5))
        self.assertEqual(self.press(), app.CHANGED)
        self.assertEqual((self.state(), len(self.sheet()["by_hand"])), ("Draft", 1))

    def test_the_press_reads_no_sale(self):
        self.crew()
        self.worked()
        self.tips(ana=1200)
        self.run_pass()
        self.shop.calls.clear()
        self.sent()
        self.assertFalse({c[1] for c in self.shop.calls} & {"POS Invoice", "Journal Entry"})

    def test_no_rule_any_more(self):
        self.crew()
        self.tips(ana=1)
        self.run_pass()
        self.shop.rules.clear()
        self.assertEqual(self.press(), app.NO_RULE.format(STORE))

    def test_who_is_refused(self):
        raw = b"{}"
        self.assertEqual(self.svc.handle("POST", "/tip/send", {"X-iVendNext-Timestamp": str(int(time.time())), "X-iVendNext-Signature": "no"}, raw)[0], 401)
        self.crew()
        self.tips(ana=1)
        self.run_pass()
        self.shop.refuse = lambda w: w[1] == "Retail Time Clock Entry"
        self.assertTrue(self.press().startswith("Tip sharing may not read the shifts"))


    def test_a_press_with_no_time_left_writes_nothing(self):
        self.crew()
        self.worked()
        self.tips(ana=1200)
        self.run_pass()
        clock = [0.0]
        self.svc.clock = lambda: clock[0]
        n = len(self.shop.writes)
        for spent in (app.BUDGET_S - 1, app.BUDGET_S + 1):          # too little for the saves; nothing left for a read

            def slow(w):
                if w[1] == "POS Opening Entry":
                    clock[0] = spent
            clock[0], self.shop.refuse = 0.0, slow
            self.assertEqual(self.press(), app.LATE)
        self.assertEqual((len(self.shop.writes), self.state()), (n, "Draft"))

    def test_four_long_till_names_fit_the_answer(self):
        self.crew()
        for n in range(4):
            till = f"Las Vegas Hotel Restaurant - Terrace bar till number {n}"
            self.shop.till(STORE, till)
            self.shop.open("2026-12-30", till)
        self.tips(ana=1200)
        self.run_pass()
        self.assertTrue(self.press().endswith("and 2 more. Close them, then press Check and send again in an hour. And 1 more: see What to do next."))


class RetailersSteps(Case):
    """The change test: the retailer changes the workflow as an administrator does in its form; every amount stays."""
    CHECKED, PAID, AREA = "Area manager checked", "Paid", "Area Manager"

    def ready(self):
        self.crew()
        self.worked()
        self.tips(ana=1200)
        self.run_pass()
        self.want = dict(self.got())

    def step(self, state, action, to, role):
        self.shop.flow.append({"state": state, "action": action, "next_state": to, "allowed": role})

    def test_a_another_role_on_approve(self):
        self.ready()
        next(s for s in self.shop.flow if s["action"].endswith("Approve"))["allowed"] = self.AREA
        self.sent()
        with self.assertRaises(AssertionError):
            self.shop.person(WEEK, "Approve", "PP TIP Approver")
        self.shop.person(WEEK, "Approve", self.AREA)
        self.assertEqual((self.got(), self.sheet()["finished_as"]), (self.want, "Approved"))

    def test_b_a_step_before_approved(self):
        self.ready()
        next(s for s in self.shop.flow if s["action"].endswith("Approve"))["state"] = self.CHECKED
        self.step(tip.WAITING, "Review", self.CHECKED, self.AREA)
        self.step(self.CHECKED, "Reject", tip.DRAFT, "PP TIP Approver")
        self.shop.locked["states"].add(self.CHECKED)
        self.sent()
        self.shop.person(WEEK, "Review", self.AREA)
        n = len(self.shop.writes)
        self.shop.t["Retail Time Clock Entry"][0]["hours"] = 1
        self.run_pass()                                             # the pass and the button leave it where it is, and make no second one
        self.assertIn("is at Area manager checked", self.press())
        self.assertEqual((len(self.shop.writes), len(self.shop.sheets), self.got()), (n, 1, self.want))
        self.shop.person(WEEK, "Approve", "PP TIP Approver")
        self.assertEqual((self.got(), self.sheet()["finished_as"]), (self.want, "Approved"))

    def test_c_a_state_after_approved_stays_approved(self):
        self.ready()
        self.step(tip.APPROVED, "Pay", self.PAID, "Accounts User")
        self.sent()
        self.shop.person(WEEK, "Approve", "PP TIP Approver")
        self.shop.person(WEEK, "Pay", "Accounts User")
        n = len(self.shop.writes)
        o = self.shop.open("2027-01-04")                            # the store's next week goes on as ever
        self.shop.sell(o, "ana", [(CARD, 5)])
        self.run_pass()
        self.assertEqual(self.press(), app.APPROVED_ALREADY)
        self.assertEqual((len(self.shop.writes) - n, sorted(self.shop.sheets)[-1], self.got(), self.sheet()["finished_as"]), (1, f"TIP-{STORE}-2027-01-04", self.want, "Approved"))

    def test_d_a_step_before_the_apps_own_is_not_gone_round(self):
        self.ready()
        next(s for s in self.shop.flow if s["next_state"] == tip.WAITING)["state"] = self.CHECKED
        self.step(tip.DRAFT, "Review", self.CHECKED, self.AREA)
        self.assertEqual(self.press(), app.OWN_STEP)
        self.assertEqual((self.state(), self.sheet()["checked_move"], self.sheet().get("sent_by")), ("Draft", None, None))


class Addresses(unittest.TestCase):
    def test_a_long_list_of_names_is_cut_so_the_address_stays_short(self):
        names = [f"Las Vegas Hotel Restaurant {n:03d} - Terrace bar - DR" for n in range(130)]
        cut = app.chunks(names)
        self.assertEqual([n for c in cut for n in c], names)
        self.assertLess(max(len(app.urllib.parse.quote(json.dumps(c))) for c in cut), 2600)


class ManyRetailers(unittest.TestCase):
    def test_the_library_app_needs_its_prefix(self):
        with self.assertRaisesRegex(SystemExit, "TIP_PREFIX"):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_tip"})

    def tearDown(self):
        tip.use_prefix("PP TIP")


if __name__ == "__main__":
    unittest.main()
