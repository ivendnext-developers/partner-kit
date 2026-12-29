"""S65 0.7: money that is bagged is not asked for again, and nothing goes out of the safe, or into it, twice. A week by hand
in a store whose crew comes on Monday and Thursday; a banking's date left as it was, put right too late, or typed ahead; a
till close cancelled and counted again; an audit while an earlier safe day is open; cash in a second currency.

    python3 -m unittest discover -s samples/s65_cash_office/tests -p 'test_*.py'
"""

import datetime
import json
import os
import unittest

from test_service import Base, app, cof
from fakeshop import FakeShop

HERE = os.path.dirname(os.path.abspath(__file__))
FRI = datetime.date(2026, 12, 11)


def date(n):
    return str(FRI + datetime.timedelta(n))


class Story(Base):
    """A store of its own: 500 to its till each morning, 500 and the takings back each night, 1,000 kept as change."""

    new = True                                   # the site has 0.7's fields

    def setUp(self):
        self.s = FakeShop()
        self.svc = app.Service({f"PP_{k.upper()}_SECRET": f"{k}-secret" for k in app.KEYS}, self.s)
        self.clock = 0

    def stamp(self, rec):
        """The site's own time on a save: later than every save before it."""
        self.clock += 1
        rec["modified"] = f"2026-12-29 10:{self.clock // 60:02d}:{self.clock % 60:02d}.000000"

    def till(self, n, takings, profile="Till 1", close=True):
        got = {"Cash": (500.0 + takings, 500.0 + takings)} if close else None
        self.s.till_day(f"OPE-{profile[-1]}-{n}", profile, day=date(n), float_=500.0, close=got)

    def safe_day(self, n, counted, opening=None, close=True, store=None):
        name = f"SAFE-{n}" if not store else f"SAFE-{store}-{n}"
        if name not in self.s.own.get(cof.SAFE, {}):
            self.s.safe_day(name, date(n), store=store or self.s.store, float_kept=1000.0, opening=opening, **({cof.SINCE_0_7: 0.0, "bank_now": 0.0} if self.new else {}),
                            **{cof.SINCE_0_2: 0, cof.SINCE_0_4: 0, cof.MARK: None})
        d = self.s.own[cof.SAFE][name]
        d.update(counted=counted, workflow_state=cof.S_OPEN, finished_as=None)       # made before: treasury reopened it
        code, out = self.press("safe", name)
        self.assertEqual(code, 200, out)
        self.said = out["message"]["body"]
        if close:
            d.update(workflow_state=cof.S_CLOSED, finished_as=cof.DAY_DONE)
        self.stamp(d)
        return d

    def bag(self, n, amount, made=None, name=None):
        name = name or f"BANK-{n}"
        day = self.s.own[cof.SAFE][f"SAFE-{n}"]
        b = self.s.record(cof.BANK, name, store=day["store"], safe_day=day["name"], workflow_state=cof.B_PREP, handed_over_on=date(n if made is None else made),
                          creation=f"2026-12-29 {len(self.s.own.get(cof.BANK, {})):05d}", notes=[{"value": 1.0, "denomination": "1", "count": amount}])
        b[cof.MARK] = None
        self.press("banking", name)
        self.stamp(b)
        return b

    def crew(self, name, on=None):
        b = self.s.own[cof.BANK][name]
        if on is not None:
            b["handed_over_on"] = date(on)
        b.update(workflow_state=cof.B_HANDED, finished_as=cof.BANK_GONE)
        self.stamp(b)

    def reopen(self, name):
        b = self.s.own[cof.BANK][name]
        b.update(workflow_state=cof.B_PREP, finished_as=None)
        self.stamp(b)

    def out(self, d):
        return [(x["source"], x["amount_out"]) for x in d["lines"] if x["kind"] == cof.BANKING and x["amount_out"]]

    def rows_waiting(self, d):
        return [(x["source"], x["note"]) for x in d["lines"] if x["source_row"] == cof.WAITS]


class Bagged(Story):
    def test_w1_what_is_bagged_is_not_asked_for_again(self):
        self.till(0, 2000), self.till(1, 1500)
        fri = self.safe_day(0, 3000.0, opening=1000.0)
        self.assertEqual((fri["to_bank"], fri["waiting"], fri["bank_now"]), (2000.0, 0.0, 2000.0))
        self.bag(0, 2000)
        sat = self.safe_day(1, 4500.0)
        self.assertEqual((sat["difference"], sat["waiting"], sat["bank_now"]), (0.0, 2000.0, 1500.0))
        self.assertEqual(sat["to_bank"], 3500.0)             # the close step's own sum: counted less the float
        self.assertEqual(self.rows_waiting(sat), [("BANK-0", "2,000.00 waits for the crew")])
        self.assertIn("To bank now 1,500.00 (2,000.00 is bagged already).", self.said)
        self.assertIn("2,000.00 is bagged and waits for the crew.", sat["summary"])
        self.assertNotIn("1 banking", sat["summary"])        # it did not go out
        b = self.bag(1, 1500)
        self.assertEqual((b["expected"], b["difference"]), (1500.0, 0.0))

    def test_w2_a_cancelled_banking_is_to_bank_again(self):
        self.till(0, 2000), self.till(1, 1500)
        self.safe_day(0, 3000.0, opening=1000.0)
        self.bag(0, 2000).update(workflow_state=cof.B_CANC, finished_as=cof.BANK_CANC)
        sat = self.safe_day(1, 4500.0)
        self.assertEqual((sat["waiting"], sat["bank_now"], self.rows_waiting(sat)), (0.0, 3500.0, []))

    def test_w3_a_week_by_hand_with_the_crew_on_monday_and_thursday(self):
        """Nobody touches a date. Expected, difference and to bank now, day by day, worked out by hand."""
        takings = [2000, 1500, 800, 1200, 700, 600, 900, 400]
        hand = [  # counted, to bank now, out that day
            (3000, 2000, []), (4500, 1500, []), (5300, 800, []),                              # Fri Sat Sun: nothing collected
            (2200 + 800, 1200, ["BANK-0", "BANK-1"]),                                         # Mon: 5,300 - 3,500 + 1,200
            (3700, 700, []), (4300, 600, []),                                                 # Tue Wed: Sunday's 800 waits too
            (4300 - 800 - 1200 - 700 + 900, 900, ["BANK-2", "BANK-3", "BANK-4"]), (2900, 400, [])]
        for n, t in enumerate(takings):
            self.till(n, t)
        for n, (counted, now, gone) in enumerate(hand):
            for b in gone:
                self.crew(b)
            d = self.safe_day(n, float(counted), opening=1000.0 if n == 0 else None)
            self.assertEqual((d["difference"], d["bank_now"], sorted(s for s, _ in self.out(d))), (0.0, float(now), gone), date(n))
            self.assertEqual(self.bag(n, now)["difference"], 0.0)

    def test_w4_two_stores_never_see_each_others_bags(self):
        self.till(0, 2000), self.till(1, 1500)
        self.safe_day(0, 3000.0, opening=1000.0)
        self.bag(0, 2000)
        other = self.safe_day(1, 1000.0, opening=1000.0, store="Other - QS")
        self.assertEqual((other["waiting"], self.rows_waiting(other), other["difference"]), (0.0, [], 0.0))

    def test_w5_a_bag_in_a_state_the_retailer_added_waits_and_one_moved_on_after_stays_gone(self):
        self.till(0, 2000), self.till(1, 1500), self.till(2, 800)
        self.safe_day(0, 3000.0, opening=1000.0)
        b = self.bag(0, 2000)
        b["workflow_state"] = "Area manager checked"
        self.assertEqual(self.safe_day(1, 4500.0)["waiting"], 2000.0)
        self.crew("BANK-0")
        b["workflow_state"] = "Bank confirmed"
        sun = self.safe_day(2, 3300.0)
        self.assertEqual((sun["difference"], sun["waiting"], self.out(sun)), (0.0, 0.0, [("BANK-0", 2000.0)]))


class NotYetUpdated(Story):
    new = False

    def test_u1_a_site_on_the_listed_version_keeps_its_to_bank_and_is_told(self):
        """Its close step compares To bank with counted less the float: the figure stays, or the day could not be closed."""
        self.till(0, 2000), self.till(1, 1500)
        self.safe_day(0, 3000.0, opening=1000.0)
        self.bag(0, 2000)
        sat = self.safe_day(1, 4500.0)
        self.assertEqual(sat["to_bank"], 3500.0)
        self.assertFalse({"waiting", "bank_now"} & set(sat))
        self.assertIn("To bank 3,500.00 (2,000.00 of it is bagged already).", self.said)
        self.assertEqual(self.bag(1, 1500)["expected"], 3500.0)

    def test_u2_and_its_banking_goes_out_once_whatever_its_date(self):
        for n, t in enumerate((2000, 1500, 800, 1200)):
            self.till(n, t)
        self.safe_day(0, 3000.0, opening=1000.0)
        self.bag(0, 2000)
        self.safe_day(1, 4500.0), self.safe_day(2, 5300.0)
        self.crew("BANK-0")
        mon = self.safe_day(3, 4500.0)
        self.assertEqual((mon["difference"], self.out(mon)), (0.0, [("BANK-0", 2000.0)]))


class Collected(Story):
    def weekend(self):
        """Friday's 2,000 bagged on Friday; Friday to Sunday closed; the crew on Monday."""
        for n, t in enumerate((2000, 1500, 800, 1200, 700)):
            self.till(n, t)
        self.safe_day(0, 3000.0, opening=1000.0)
        self.bag(0, 2000)
        self.safe_day(1, 4500.0), self.safe_day(2, 5300.0)

    def test_c1_the_date_left_as_it_was(self):
        self.weekend()
        self.crew("BANK-0")
        mon = self.safe_day(3, 4500.0)
        self.assertEqual((mon["expected"], mon["difference"], self.out(mon)), (4500.0, 0.0, [("BANK-0", 2000.0)]))
        tue = self.safe_day(4, 5200.0)
        self.assertEqual((tue["difference"], self.out(tue)), (0.0, []))              # once

    def test_c2_the_date_put_right_after_a_safe_day_counted_it(self):
        self.weekend()
        self.crew("BANK-0", on=3)
        self.safe_day(3, 4500.0)
        self.reopen("BANK-0")
        tue = self.safe_day(4, 5200.0, close=False)
        self.assertEqual((tue["difference"], tue["waiting"]), (0.0, 0.0))            # open for a correction: the money is gone
        self.crew("BANK-0", on=4)
        tue = self.safe_day(4, 5200.0)
        self.assertEqual((tue["difference"], self.out(tue)), (0.0, []))

    def test_c3_a_date_after_the_safe_day_is_still_in_the_safe(self):
        """Monday's safe day worked out on Tuesday, after the crew came that morning."""
        self.weekend()
        self.crew("BANK-0", on=4)
        mon = self.safe_day(3, 6500.0)
        self.assertEqual((mon["difference"], mon["waiting"], self.rows_waiting(mon)), (0.0, 2000.0, [("BANK-0", "2,000.00 handed over after this day")]))
        tue = self.safe_day(4, 5200.0)
        self.assertEqual((tue["difference"], self.out(tue)), (0.0, [("BANK-0", 2000.0)]))

    def test_c4_a_day_the_retailer_moved_on_after_the_crew_came(self):
        """The area manager checks Sunday's closed day on Monday afternoon: it was saved after the crew came, and its lines
        still say the bag was in its count."""
        self.weekend()
        self.crew("BANK-0")
        sun = self.s.own[cof.SAFE]["SAFE-2"]
        sun["workflow_state"] = "Area manager checked"
        self.stamp(sun)
        mon = self.safe_day(3, 4500.0)
        self.assertEqual((mon["difference"], self.out(mon)), (0.0, [("BANK-0", 2000.0)]))

    def test_c5_before_the_update_a_bag_that_waited_goes_out_on_the_next_day(self):
        """Sunday's safe day was worked out by the version before: it has no line for the bag."""
        self.weekend()
        for n in (1, 2):
            d = self.s.own[cof.SAFE][f"SAFE-{n}"]
            d["lines"] = [x for x in d["lines"] if x["source_row"] != cof.WAITS]
        self.crew("BANK-0")
        mon = self.safe_day(3, 4500.0)
        self.assertEqual((mon["difference"], self.out(mon)), (0.0, [("BANK-0", 2000.0)]))

    def test_c6_before_the_update_one_a_day_closed_short_by_is_never_taken_out_again(self):
        """Monday closed short by the bag on the version before, with a reason: its count is without the money."""
        self.weekend()
        self.crew("BANK-0")
        mon = self.safe_day(3, 4500.0)
        mon["lines"] = [x for x in mon["lines"] if x["kind"] != cof.BANKING]
        tue = self.safe_day(4, 5200.0)
        self.assertEqual((tue["difference"], tue["waiting"], self.out(tue)), (0.0, 0.0, []))

    def test_c7_a_safe_day_reopened_after_its_own_bag_went_the_same_evening(self):
        self.till(0, 2000), self.till(1, 1500)
        self.safe_day(0, 3000.0, opening=1000.0)
        self.bag(0, 2000)
        self.crew("BANK-0")
        fri = self.safe_day(0, 3000.0)                       # its own banking came after its count
        self.assertEqual((fri["difference"], fri["waiting"], fri["bank_now"], self.out(fri)), (0.0, 0.0, 2000.0, []))
        sat = self.safe_day(1, 2500.0)
        self.assertEqual((sat["difference"], self.out(sat)), (0.0, [("BANK-0", 2000.0)]))

    def test_c8_an_older_safe_day_reopened_after_later_ones_closed(self):
        self.weekend()
        self.bag(1, 1500)
        self.crew("BANK-0")
        self.safe_day(3, 4500.0)
        self.bag(3, 1200)                                    # Monday's own, waiting: no part of what Saturday held
        sat = self.safe_day(1, 4500.0)                       # Monday counted Friday's bag out; Saturday's own is its own
        self.assertEqual((sat["difference"], sat["waiting"], sat["bank_now"], self.out(sat)), (0.0, 2000.0, 1500.0, []))


class CountedAgain(Story):
    def again(self, n, takings, on, name="AGAIN"):
        """Day ``n``'s close cancelled and counted again on day ``on``."""
        next(c for c in self.s.closes if c["pos_opening_entry"] == f"OPE-1-{n}" and c["docstatus"] == 1)["docstatus"] = 2
        self.s.shut(f"OPE-1-{n}", name, "Till 1", date(on), {"Cash": (500.0 + takings, 500.0 + takings), "Card": (70.0, 70.0)})

    def test_r1_after_its_safe_day_closed_it_is_not_added_a_second_time(self):
        self.till(0, 1990), self.till(1, 1500)
        self.s.expenses.append({"name": "SEXP-1", "posting_date": date(0), "owner": "c", "expense_type": "Fuel", "amount": 40.0, "pos_opening_entry": "OPE-1-0", "docstatus": 1})
        fri = self.safe_day(0, 2990.0, opening=1000.0)
        self.assertEqual(fri["till_expenses"], 40.0)
        self.again(0, 2000, on=1)
        sat = self.safe_day(1, 4490.0)
        self.assertEqual((sat["expected"], sat["difference"]), (4490.0, 0.0))
        self.assertEqual([(x["source"], x["amount_in"], x["note"]) for x in sat["lines"] if x["kind"] == cof.CLOSE],
                         [("AGAIN", 0.0, "Counted again: in SAFE-0 already"), ("OPE-1-1-CL", 2000.0, "")])
        self.assertEqual((sat["till_expenses"], sat["methods"]), (0.0, []))          # its expenses and its card were Friday's too
        self.till(2, 800)
        self.assertEqual(self.safe_day(2, 5290.0)["difference"], 0.0)
        self.again(0, 2010, on=2, name="THIRD")                                      # and a third time
        self.assertEqual(self.safe_day(2, 5290.0)["difference"], 0.0)

    def test_r2_before_its_safe_day_closed_it_is_that_days(self):
        """Counted again the next morning, before the clerk works Friday out: dated Saturday, and Friday's."""
        self.till(0, 1990), self.till(1, 1500)
        self.again(0, 2000, on=1)
        fri = self.safe_day(0, 3000.0, opening=1000.0)
        self.assertEqual((fri["difference"], [x["source"] for x in fri["lines"] if x["kind"] == cof.CLOSE]), (0.0, ["AGAIN"]))
        self.assertEqual(self.safe_day(1, 4500.0)["difference"], 0.0)

    def test_r3_its_safe_day_reopened_takes_the_new_count(self):
        self.till(0, 1990), self.till(1, 1500)
        self.safe_day(0, 2990.0, opening=1000.0)
        self.again(0, 2000, on=1)
        self.assertEqual(self.safe_day(0, 3000.0)["difference"], 0.0)
        self.assertEqual(self.safe_day(1, 4500.0)["difference"], 0.0)

    def test_r4_a_late_first_close_is_still_the_next_days(self):
        self.till(0, 2000, close=False), self.till(1, 1500)
        self.safe_day(0, 500.0, opening=1000.0)
        self.s.shut("OPE-1-0", "LATE", "Till 1", date(1), {"Cash": (2500.0, 2500.0)})
        self.assertEqual(self.safe_day(0, 500.0)["difference"], 0.0)                 # dated after it, and no count of it was cancelled
        self.assertEqual(self.safe_day(1, 4500.0)["difference"], 0.0)

    def test_r5_a_new_count_with_a_difference_still_has_its_review(self):
        self.till(0, 2000), self.till(1, 1500)
        self.safe_day(0, 3000.0, opening=1000.0)
        self.s.closes[0]["docstatus"] = 2
        self.s.shut("OPE-1-0", "AGAIN", "Till 1", date(1), {"Cash": (2500.0, 2490.0)})
        self.safe_day(1, 4500.0)
        self.assertEqual([r["close"] for r in self.s.own[cof.REV].values()], ["AGAIN"])


class Audited(Story):
    def test_a1_while_an_earlier_day_is_open_the_safe_is_not_compared(self):
        self.till(0, 2000), self.till(1, 1500)
        self.safe_day(0, 3000.0, opening=1000.0, close=False)
        self.s.safe_day("SAFE-1", date(1), expected=0.0, **{cof.SINCE_0_4: 0})
        a = self.s.record(cof.AUDIT, "AUDIT-1", store=self.s.store, date=date(1), safe_counted=4500.0)
        _, out = self.press("audit", "AUDIT-1")
        self.assertEqual((a["safe_expected"], a["safe_difference"]), (0.0, 0.0))
        self.assertIn(f"The safe is not compared yet. Safe day SAFE-0 of {date(0)} is still open. Close it first", out["message"]["body"])


class SecondCurrency(Story):
    def dollars(self, n, mode="Dollars", cur="USD"):
        if not any(m["name"] == mode for m in self.s.modes):
            self.s.modes.append({"name": mode, "type": "Cash", "custom_counted": 1})
        self.s.opening_rows.append({"parent": f"OPE-1-{n}", "mode_of_payment": mode, "opening_amount": 50.0})
        self.s.close_rows.append({"parent": f"OPE-1-{n}-CL", "mode_of_payment": mode, "expected_amount": 150.0, "closing_amount": 150.0, "difference": 0.0,
                                  "custom_is_counted": 1, "custom_currency": cur})

    def test_d1_dollars_are_listed_apart_in_their_own_currency(self):
        self.till(0, 2000)
        self.dollars(0)
        d = self.safe_day(0, 3000.0, opening=1000.0)
        self.assertEqual((d["difference"], d["total_out"]), (0.0, 500.0))
        self.assertEqual([(m["mode_of_payment"], m["counted"], m["currency"]) for m in d["methods"]], [("Dollars", 150.0, "USD")])

    def test_d2_a_second_cash_method_in_the_stores_money_is_in_the_safe(self):
        self.till(0, 2000)
        self.dollars(0, "Coins", "KES")
        self.assertEqual(self.safe_day(0, 3100.0, opening=1000.0)["difference"], 0.0)

    def test_d3_the_tills_own_cash_is_the_stores_money_whatever_the_close_names(self):
        """The close names its account's currency, the company's: a store that sells in another keeps its cash in the safe."""
        self.till(0, 2000)
        self.dollars(0)
        for r in self.s.close_rows:
            r["custom_currency"] = "USD"
        d = self.safe_day(0, 3000.0, opening=1000.0)
        self.assertEqual((d["difference"], [m["mode_of_payment"] for m in d["methods"]]), (0.0, ["Dollars"]))

    def test_d4_one_cash_method_asks_the_site_nothing_more(self):
        self.till(0, 2000)
        self.safe_day(0, 3000.0, opening=1000.0)
        self.assertFalse([r for r in self.s.reads if r[1] == "POS Payment Method" or "custom_currency" in r[2]])


class Package(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(HERE, "..", "manifest.json")) as f:
            self.m = json.load(f)
        self.day = {f["fieldname"]: f for d in self.m["doctypes"] if d["name"] == "PP COF Safe Day" for f in d["fields"]}

    def test_p1_the_form_shows_one_figure_to_bank(self):
        self.assertEqual([self.day[f].get("depends_on") for f in ("to_bank", "waiting", "bank_now")], ["eval:doc.waiting==0 || doc.waiting==null", "waiting", "waiting"])
        self.assertTrue(all(self.day[f]["read_only"] for f in ("to_bank", "waiting", "bank_now")))

    def test_p2_the_close_step_asks_what_it_asked(self):
        """A retailer's own change to the steps stays through this update: the version changes no workflow. The step holds
        To bank to counted less the float, so what is bagged has a field of its own."""
        close = [t["condition"] for w in self.m["workflows"] for t in w["transitions"] if t["action"] == "PP COF Close"]
        self.assertEqual(len(close), 3)
        for c in close:
            self.assertIn("(doc.counted or 0) - (doc.float_kept or 0) - (doc.to_bank or 0) < 0.005", c)
            self.assertNotIn("waiting", c)
        lock = next(r for r in self.m["save_rules"] if r["rule_name"] == "PP COF safe day locked once closed")
        self.assertFalse({"waiting", "bank_now"} & set(lock["locked_fields"]))        # nor a rule: they are read only on the form


if __name__ == "__main__":
    unittest.main()
