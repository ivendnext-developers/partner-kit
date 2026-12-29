"""S96's service on the stand-in site: the check before payment, the page, the button, the pass, the night, the signed calls.

    python3 -m unittest discover -s samples/s96_bill_payments/tests -p 'test_*.py'
"""

import base64
import contextlib
import datetime
import hashlib
import hmac
import io
import json
import os
import sys
import threading
import time
import unittest

import scenarios

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools", "contracts"))
from reading_point import ReadingPoint  # noqa: E402

app, bills, billers = scenarios.app, scenarios.bills, scenarios.billers
ONE = {"IVN_SHOP_URL": "https://a.example", "IVN_SHOP_KEY": "k:s", **{v: f"secret-{k}" for k, v in app.SECRETS.items()}}


class Quiet(unittest.TestCase):
    def setUp(self):
        self.out = io.StringIO()
        held = contextlib.redirect_stdout(self.out)
        held.__enter__()
        self.addCleanup(held.__exit__, None, None, None)
        bills.use_prefix("PP BIL")
        self.w = scenarios.stand_in()
        self.site, self.boss = self.w.site, self.w.boss
        self.clock = [0.0]
        self.svc = app.Service(ONE, tenant=self.w.service, now=lambda: self.site.at.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=4))).timestamp(),
                               clock=lambda: self.clock[0], sides=lambda c, *_: billers.Simulator() if c["kind"] == bills.SIMULATOR else scenarios.Side(self.w.partner))

    def post(self, path, body, secret=None, headers=None, stamp=None, svc=None, site=None):
        raw, stamp = json.dumps(body).encode(), stamp or str(int(self.svc.now()))
        key = (secret or f"secret-{app.KEYS[path]}").encode()
        sig = base64.b64encode(hmac.new(key, stamp.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        return (svc or self.svc).handle("POST", path, {"X-iVendNext-Timestamp": stamp, "X-iVendNext-Signature": sig, **({"X-iVendNext-Site": site} if site else {}), **(headers or {})}, raw)

    def biller(self):
        return self.site.kept[bills.BILLER][self.w.biller]


class CheckTest(Quiet):
    def ask(self, lookup=None, amount=25037, detail=True, lines=None, **ctx):
        lookup = lookup or self.w.look()
        c = {"v": 1, "stage": "sale", "sale_ref": lookup["sale_ref"], "pos_profile": "Till 1", "pos_opening": "DAY-1", "currency": "AED", "currency_exponent": 2, "customer": "Aisha", "operator": "thabo",
             "lines": lines or [{"item_code": self.w.item, "item_name": "Power bill", "qty_milli": 1000, "amount_minor": amount, "discount_minor": 0, "promo_qty_milli": 0}, {"item_code": "MILK", "qty_milli": 1000, "amount_minor": 900}],
             "totals": {"discount_minor": 0, "tax_minor": 43}, "offered_tenders": ["Cash", "Card"], "sale_attributes": [{"name": bills.DETAIL, "value": bills.detail(lookup)}] if detail else [], **ctx}
        code, out = self.post(app.CHECK, {"context": c})
        self.assertEqual(code, 200)
        return out

    def test_a_sale_as_agreed_is_allowed(self):
        self.assertEqual(self.ask(), {"verdict": "allow"})

    def test_a_sale_with_no_bill_reads_nothing_once_the_list_is_kept(self):
        goods = [{"item_code": "MILK", "qty_milli": 1000, "amount_minor": 900}]
        self.assertEqual(self.ask(detail=False, lines=goods), {"verdict": "allow"})
        self.assertEqual([a[2] for a in self.site.asked if a[0] == "service"], [bills.BILLER])
        self.site.asked.clear()
        self.ask(detail=False, lines=goods)
        self.assertEqual([a for a in self.site.asked if a[0] == "service"], [])
        self.clock[0] = app.KEEP_S + 1
        self.ask(detail=False, lines=goods)
        self.assertEqual(len([a for a in self.site.asked if a[0] == "service"]), 1)

    def test_a_biller_added_a_minute_ago_is_known_on_a_sale_that_names_a_bill(self):
        self.site.kept[bills.BILLER].clear()
        self.assertEqual(self.ask(detail=False), {"verdict": "allow"})
        self.boss.insert(bills.BILLER, {"biller_name": "New", "item": self.w.item, "account": "x", "ready": 0})
        self.assertEqual(self.ask()["verdict"], "refuse")

    def test_a_refund_is_allowed_and_a_bill_beside_goods_coming_back_is_not(self):
        back = {"item_code": self.w.item, "qty_milli": -1000, "amount_minor": -25037}
        self.assertEqual(self.ask(stage="return", lines=[back]), {"verdict": "allow"})
        self.assertEqual(self.ask(lines=[back, {"item_code": "MILK", "qty_milli": 1000, "amount_minor": 9}]), {"verdict": "allow"})
        self.assertEqual(self.ask(stage="return", lines=[{**back, "qty_milli": 1000}])["reason"], bills.APART)

    def test_the_newest_lookup_of_this_sale_and_no_other(self):
        first = self.w.look()
        self.assertEqual(self.ask(first)["verdict"], "allow")
        self.w.look(sale_ref=first["sale_ref"], account="55509999")
        self.assertEqual(self.ask(first)["reason"], bills.LOOK_AGAIN)
        self.assertEqual(self.ask(self.w.look(), sale_ref="another")["reason"], bills.LOOK_AGAIN)
        used = self.w.look(state=bills.PAID)
        self.assertEqual(self.ask(used)["reason"], bills.LOOK_AGAIN)

    def test_a_till_whose_profile_names_an_income_account_is_stopped_before_its_first_bill(self):
        self.site.kept["POS Profile"]["Till 1"]["income_account"] = "Sales - DXB"
        self.assertIn("can't be taken on this till", self.ask()["reason"])

    def test_a_till_that_booked_a_bill_wrongly_waits_for_its_day_to_close(self):
        self.w.ask(self.w.line(income_account="Sales - DXB"))
        self.biller().update(ready=1, booked_wrong="")
        self.assertIn("again once its day is closed", self.ask()["reason"])
        self.assertEqual(self.ask(pos_opening="DAY-2")["verdict"], "allow")


class BookedTest(Quiet):
    def test_a_refused_line_pays_nobody_and_says_why(self):
        for more, want in (({"income_account": "Sales - DXB"}, bills.WRONG_ACCOUNT), ({"net_amount": 200}, bills.DISCOUNTED), ({"qty": 2}, bills.NOT_ONE)):
            line = self.w.line(**more)
            self.assertEqual([self.w.ask(line), self.w.ask(line)], [("refuse", want)] * 2)
            self.assertEqual(self.w.cancel(line), ("voided", ""))                       # so that the line can be refunded
        self.assertEqual([c for c in self.w.partner.calls if c[0] == "pay"], [])

    def test_a_wrong_account_or_tax_stops_the_biller_and_a_discount_does_not(self):
        self.w.ask(self.w.line(net_amount=200))
        self.assertEqual((self.biller()["ready"], self.biller().get("booked_wrong")), (1, None))
        line = self.w.line(income_account="Sales - DXB")
        self.w.ask(line)
        self.assertEqual(self.biller()["ready"], 0)
        self.assertTrue(line["sale"] in self.biller()["booked_wrong"] and "Sales - DXB" in self.biller()["booked_wrong"])
        self.w.quarter()
        self.assertEqual(self.biller()["ready"], 0)                                      # only a person's press takes it as put right

    def test_the_account_that_was_looked_up_is_paid_the_booked_amount(self):
        line = self.w.line(100, self.w.look("55509999", owed=0, least=5, most=1000))
        self.assertEqual(self.w.ask(line), ("issued", ""))
        held, = self.w.partner.paid().values()
        self.assertEqual((held["account"], held["amount_minor"], held["currency"]), ("55509999", 10000, "AED"))

    def test_an_account_looked_up_before_the_newest_is_not_paid(self):
        first = self.w.look(sale_ref="AB12")
        self.site.at += datetime.timedelta(seconds=5)
        self.w.look(sale_ref="AB12", account="55509999")
        self.assertEqual((self.w.ask(self.w.line(lookup=first)), self.w.partner.seq), (("refuse", bills.NOT_NEWEST), 0))

    def test_the_biller_refuses_and_the_line_is_refunded(self):
        line = self.w.line(99, self.w.look("55500001", owed=99, most=99))
        self.assertEqual(self.w.ask(line), ("refuse", "the biller refused it: this account is closed"))
        self.assertEqual((self.w.rec(line)["state"], self.w.cancel(line)), (bills.REFUSED, ("voided", "")))

    def test_a_claim_the_site_put_back_in_silence_pays_nobody(self):
        door, line = self.w.service(), self.w.line()
        real = door.update
        door.update = lambda dt, n, body: real(dt, n, {k: v for k, v in body.items() if k != "state"})       # as for a field its writer may not write
        self.assertIsNone(self.w.say(lambda: self.w.bill(door).issue(line)))
        self.assertEqual(self.w.partner.calls, [])

    def test_no_time_left_asks_no_biller(self):
        door, line = self.w.service(), self.w.line()
        door.until = time.monotonic() + app.WRITE_S + 0.5
        self.assertIsNone(self.w.say(lambda: self.w.bill(door).issue(line)))
        self.assertEqual(self.w.partner.calls, [])
        self.assertEqual(self.w.ask(line), ("issued", ""))

    def test_a_sale_cancelled_before_its_first_ask(self):
        line = self.w.line()
        self.site.kept["POS Invoice"][line["sale"]]["docstatus"] = 2
        self.assertEqual(self.w.ask(line), ("refuse", bills.SALE_CANCELLED))


class CancelTest(Quiet):
    def paid(self, mode="keeps"):
        line = self.w.line()
        self.w.ask(line)
        self.w.partner.mode = mode
        return line

    def mark(self, line, why, mark, **more):
        q = self.w.query(line, why)
        self.boss.update(bills.QUERY, q["name"], {"finished_as": mark, **more})

    def test_a_biller_that_gives_back(self):
        line = self.paid("up")
        self.assertEqual(self.w.cancel(line), ("voided", ""))
        rec = self.w.rec(line)
        self.assertEqual((rec["state"], rec["paid_day"], rec["back_day"]), (bills.CANCELLED, "2026-12-24", "2026-12-24"))

    def test_a_biller_that_keeps_it_waits_for_head_office(self):
        line = self.paid()
        self.assertEqual([self.w.cancel(line), self.w.cancel(line)], [("refuse", bills.KEPT_ASK)] * 2)
        self.assertEqual(len(self.site.kept[bills.QUERY]), 1)
        self.assertEqual((self.w.query(line, bills.REFUND)["amount"], self.w.rec(line)["state"], self.w.ask(line)), (250.37, bills.PAID, ("issued", "")))
        self.mark(line, bills.REFUND, bills.KEEPS)
        self.assertEqual(self.w.cancel(line), ("refuse", bills.KEPT_FOR_GOOD))
        self.mark(line, bills.REFUND, bills.MONEY_BACK)
        self.assertEqual(self.w.cancel(line), ("voided", ""))
        self.assertEqual((self.w.rec(line)["state"], self.w.rec(line)["back_day"], self.w.ask(line)), (bills.CANCELLED, "2026-12-24", ("refuse", bills.WAS_CANCELLED)))

    def test_no_clear_answer_gives_no_money_back(self):
        line = self.paid("down")
        self.assertEqual(self.w.cancel(line), ("refuse", bills.NOT_CLEAR))
        self.assertEqual((self.w.rec(line)["state"], self.w.ask(line)), (bills.CANCEL_ASKED, None))     # and no later try pays or refuses it
        self.w.partner.mode = "up"
        self.w.partner.calls.clear()
        self.assertEqual((self.w.ask(line), self.w.partner.calls), (None, []))
        self.assertEqual(self.w.cancel(line), ("voided", ""))

    def test_a_mark_the_site_put_back_in_silence_asks_no_biller(self):
        door, line = self.w.service(), self.paid("up")
        real = door.update
        door.update = lambda dt, n, body: real(dt, n, {k: v for k, v in body.items() if k != "state"})
        self.w.partner.calls.clear()
        self.assertEqual((self.w.say(lambda: self.w.bill(door).void(line)), self.w.partner.calls), (None, []))


class PassTest(Quiet):
    def waiting(self, mode="down", hours=0, **lookup):
        self.w.partner.mode = mode
        line = self.w.line(lookup=self.w.look(**lookup)) if lookup else self.w.line()
        self.assertIsNone(self.w.ask(line))
        self.site.at += datetime.timedelta(hours=hours, minutes=3)
        return line

    def test_a_bill_is_paid_when_the_biller_is_back_and_the_till_then_reads_it(self):
        line = self.waiting()
        self.w.quarter()
        self.assertEqual(self.w.rec(line)["state"], bills.POSTING)
        self.w.partner.mode, self.site.at = "up", self.site.at + datetime.timedelta(minutes=3)
        self.w.quarter()
        self.assertEqual((self.w.rec(line)["state"], self.w.ask(line), self.w.partner.seq), (bills.PAID, ("issued", ""), 1))

    def test_a_payment_a_till_may_still_ask_for_is_left_to_it(self):
        line = self.waiting()
        self.w.partner.mode, self.site.at = "up", self.site.at - datetime.timedelta(minutes=2)
        self.w.quarter()
        self.assertEqual(self.w.rec(line)["state"], bills.POSTING)

    def test_a_refusal_the_pass_met_is_a_refund_the_store_owes(self):
        line = self.waiting(account="55500001", owed=250.37)
        self.w.partner.mode = "up"
        self.w.quarter()
        rec = self.w.rec(line)
        self.assertEqual((rec["state"], rec["needs_look"], rec["what_differs"]), (bills.REFUSED, 1, bills.OWED_BACK))

    def test_a_cancelled_sales_bill_is_never_paid_by_the_pass(self):
        line = self.waiting()
        self.site.kept["POS Invoice"][line["sale"]]["docstatus"] = 2
        self.w.partner.mode = "up"
        self.w.quarter()
        self.assertEqual((self.w.rec(line)["state"], self.w.rec(line)["needs_look"], self.w.partner.seq), (bills.CANCELLED, 0, 0))

    def cancelled_in_desk(self, when="after"):
        """A bill whose sale is cancelled in Desk, *after* or *before* the biller's answer reached us; the biller keeps the payment."""
        self.w.partner.mode = "up" if when == "after" else "lost"
        line = self.w.line()
        self.w.ask(line)
        self.site.kept["POS Invoice"][line["sale"]]["docstatus"] = 2
        self.w.partner.mode = "keeps"
        self.assertEqual(self.w.cancel(line), ("refuse", bills.KEPT_ASK))
        return line

    def word(self, line, mark):
        self.boss.update(bills.QUERY, self.w.query(line, bills.REFUND)["name"], {"finished_as": mark})

    def at(self, *lines):
        return [self.w.rec(x)["state"] for x in lines]

    def test_a_sale_cancelled_in_desk_closes_on_head_offices_word_with_no_press(self):
        for when in ("after", "before"):
            self.setUp()
            line, stands = self.cancelled_in_desk(when), self.w.line()
            self.w.partner.mode = "up"
            self.w.ask(stands)
            self.w.partner.mode = "keeps"
            self.w.cancel(stands)
            self.assertEqual([bills.OFF_IN_DESK in self.w.query(x, bills.REFUND)["service_said"] for x in (line, stands)], [True, False], when)     # head office reads which
            self.w.quarter()
            self.assertEqual(self.at(line, stands), [bills.PAID] * 2, when)                   # nobody has answered yet
            self.word(line, bills.KEEPS)
            self.w.quarter()
            self.assertEqual(self.at(line), [bills.PAID], when)
            for x in (line, stands):
                self.word(x, bills.MONEY_BACK)
            did = self.w.quarter().did
            self.assertEqual((self.at(line, stands), did["closed_with_its_sale"]), ([bills.CANCELLED, bills.PAID], 1), when)       # the one that stands waits for the till
            rec, day = self.w.rec(line), next(iter(self.site.kept[bills.DAY].values()))
            self.assertEqual((rec["paid_day"], rec["back_day"]), ("2026-12-24", "2026-12-24"), when)
            self.assertEqual((day["amount_paid"], day["amount_back"], day["to_pay"]), (500.74, 250.37, 250.37), when)
            self.assertNotIn("closed_with_its_sale", self.w.quarter().did)
            self.assertEqual((self.w.cancel(line), self.w.cancel(stands)), (("voided", ""), ("voided", "")), when)

    def test_only_the_word_on_the_refund_and_a_recent_one_closes_it(self):
        line = self.cancelled_in_desk()
        name = self.w.rec(line)["name"]
        self.boss.insert(bills.QUERY, {"asked_about": f"{name}-{bills.UNSETTLED}", "payment": name, "why": bills.WHY[bills.UNSETTLED], "biller": "Kingsbury Power", "sale": line["sale"], "amount": 1, "currency": "AED", "last_four": "1234",
                                       "asked_on": "2026-12-24 10:00:00", "service_said": "-", "finished_as": bills.MONEY_BACK})
        self.w.quarter()
        self.assertEqual(self.at(line), [bills.PAID])                                    # that word was about another question
        self.word(line, bills.MONEY_BACK)
        self.site.at += datetime.timedelta(days=app.DAYS_BACK + 1)
        self.w.quarter()
        self.assertEqual(self.at(line), [bills.PAID])                                    # one read a pass, however many years of answers there are
        self.word(line, bills.MONEY_BACK)
        self.w.quarter()
        self.assertEqual(self.at(line), [bills.CANCELLED])

    def test_a_site_that_does_not_say_whether_the_sale_was_cancelled_still_gets_its_query(self):
        self.w.partner.mode = "up"
        line, door = self.w.line(), self.w.service()
        self.w.ask(line)
        self.w.partner.mode, real = "keeps", door.rows

        def rows(doctype, *a, **k):
            if doctype == "POS Invoice":
                raise app.TenantError("LIST POS Invoice -> TimeoutError")
            return real(doctype, *a, **k)
        door.rows = rows
        self.assertEqual(self.w.say(lambda: self.w.bill(door).void(line)), ("refuse", bills.KEPT_ASK))
        self.assertIsNotNone(self.w.query(line, bills.REFUND))

    def test_what_the_night_marked_is_cleared_as_the_payment_closes(self):
        line = self.cancelled_in_desk()
        self.site.at += datetime.timedelta(hours=16)
        app.Pass(self.w.service(), "standin", self.site.at).night()
        self.assertEqual(self.w.rec(line)["what_differs"], bills.RETURNED)
        self.word(line, bills.MONEY_BACK)
        self.w.quarter()
        rec = self.w.rec(line)
        self.assertEqual((rec["state"], rec["needs_look"], rec["what_differs"] or "", rec["paid_day"], rec["back_day"]), (bills.CANCELLED, 0, "", "2026-12-24", "2026-12-25"))

    def test_head_offices_word_on_a_cancelled_sale_needs_a_read_a_change_did_not_overtake(self):
        line = self.cancelled_in_desk()
        self.word(line, bills.MONEY_BACK)
        door = self.w.service()
        real = door.rows

        def rows(doctype, *a, **k):
            got = real(doctype, *a, **k)
            if doctype == "POS Invoice" and self.w.rec(line)["state"] == bills.PAID:
                self.boss.update(bills.PAYMENT, self.w.rec(line)["name"], {"needs_look": 1})     # somebody writes between the read and the save
            return got
        door.rows = rows
        self.w.quarter(door)
        self.assertEqual(self.at(line), [bills.PAID])
        self.w.quarter()
        self.assertEqual(self.at(line), [bills.CANCELLED])

    def test_a_silent_biller_does_not_use_up_the_pass(self):
        for _ in range(6):
            self.waiting()
        self.w.partner.calls.clear()
        self.w.quarter()
        self.assertEqual(len(self.w.partner.calls), app.SILENT)

    def test_a_few_that_wait_long_do_not_hold_up_the_rest(self):
        stuck, other = [self.waiting(hours=25 * (n == 0)) for n in range(4)], self.waiting()
        held = {self.w.rec(line)["name"] for line in stuck}

        class Some(scenarios.Side):
            def pay(self, payment, seconds):
                return None if payment["name"] in held else super().pay(payment, seconds)
        self.w.partner.mode = "up"
        for n in range(200):                                                             # in no order: with four stuck and three asked in a row, one pass in some
            p = app.Pass(self.w.service(), "standin", self.site.at, sides=lambda *_: Some(self.w.partner))
            p.finish()
            if not n:
                self.assertTrue(self.w.query(stuck[0], bills.UNSETTLED))                 # a day old: told at the first pass, asked of the biller or not
            if self.w.rec(other)["state"] == bills.PAID:
                break
        self.assertEqual((self.w.rec(other)["state"], [self.w.rec(line)["state"] for line in stuck]), (bills.PAID, [bills.POSTING] * 4))

    def test_a_sale_the_till_never_got_through_for_is_taken_up(self):
        paid, back, early = self.w.line(), self.w.line(100), self.w.line(50)
        none = self.w.line(20, lookup={"name": "gone", "biller": "K", "last_four": "1", "digits": 2, "currency": "AED", "owed": 0})
        self.w.cancel(early)                                                             # its cancel came before its first ask
        self.site.kept["POS Invoice"]["RET-1"] = {**self.site.kept["POS Invoice"][back["sale"]], "name": "RET-1", "is_return": 1, "return_against": back["sale"],
                                                  "items": [{"name": "r1", "item_code": self.w.item, "qty": -1, "amount": -100, "pos_invoice_item": back["line"]}]}
        self.w.quarter()
        self.assertEqual((self.w.rec(paid), self.w.partner.seq), (None, 0))              # the till may still be asking
        self.site.at += datetime.timedelta(minutes=16)
        self.w.quarter()
        self.site.at += datetime.timedelta(minutes=15)
        self.assertEqual(self.w.quarter().did.get("missed"), None)                       # taken up once
        self.assertEqual((self.w.rec(paid)["state"], self.w.rec(back), self.w.rec(early)["state"], self.w.rec(none)["reason"], self.w.partner.seq), (bills.PAID, None, bills.CANCELLED, bills.NO_LOOKUP, 1))
        self.assertEqual(self.w.ask(paid), ("issued", ""))

    def test_a_sale_from_before_its_biller_is_no_bill(self):
        line = self.w.line()
        self.biller()["creation"] = "2026-12-24 10:05:00"
        self.site.at += datetime.timedelta(minutes=16)
        self.w.quarter()
        self.assertIsNone(self.w.rec(line))

    def test_a_sale_of_an_item_not_yet_set_up_is_no_bill(self):
        line = self.w.line(income_account="Sales - DXB")
        self.site.kept["Item"]["POWER-BILL"][bills.TICK] = 0
        self.site.at += datetime.timedelta(minutes=16)
        self.w.quarter()
        self.assertEqual((self.w.rec(line), self.biller().get("booked_wrong") or ""), (None, ""))

    def test_an_item_no_biller_names_is_an_ordinary_item_again(self):
        self.site.kept["Item"]["OLD-BILL"] = {**self.site.kept["Item"]["POWER-BILL"], "name": "OLD-BILL", "item_defaults": [{"company": "Northgate", "income_account": "Held for Kingsbury - DXB"}, {"company": "Southgate", "income_account": "Sales - SG"}]}
        self.w.quarter()
        old, own = self.site.kept["Item"]["OLD-BILL"], self.site.kept["Item"]["POWER-BILL"]
        self.assertEqual((old["custom_change_price"], old[bills.TICK], [d["income_account"] for d in old["item_defaults"]]), (0, 0, [None, "Sales - SG"]))
        self.assertEqual((own["custom_change_price"], own[bills.TICK]), (1, 1))

    def test_a_late_payment_given_back_after_all_stays_given_back(self):
        line = self.w.line()
        self.w.partner.mode = "keeps"
        self.w.ask(line, scenarios.Tap(self.w.service(), 9, "then", lambda: self.boss.update(bills.PAYMENT, self.w.rec(line)["name"], {"state": bills.CANCELLED})))
        self.boss.update(bills.QUERY, self.w.query(line, bills.LATE)["name"], {"finished_as": bills.KEEPS, "biller_reference": "KP-000001"})
        self.w.quarter()
        self.w.partner.mode = "up"
        self.assertEqual(self.w.cancel(line), ("voided", ""))
        self.w.quarter()
        self.assertEqual((self.w.rec(line)["state"], self.w.rec(line)["back_day"]), (bills.CANCELLED, "2026-12-24"))

    def test_a_day_unsettled_asks_head_office_and_its_word_counts_only_while_it_is_unsettled(self):
        line = self.waiting(hours=25)
        self.w.quarter()
        q = self.w.query(line, bills.UNSETTLED)
        self.assertEqual(q["why"], bills.WHY[bills.UNSETTLED])
        self.boss.update(bills.QUERY, q["name"], {"finished_as": bills.MONEY_BACK})
        self.w.partner.mode, self.site.at = "up", self.site.at + datetime.timedelta(minutes=16)
        self.w.quarter()
        self.assertEqual(self.w.rec(line)["state"], bills.PAID)                          # the biller answered first: the word is spent
        self.w.partner.mode = "keeps"
        self.assertEqual(self.w.cancel(line), ("refuse", bills.KEPT_ASK))                # and it answers no other question

    def test_head_offices_word_ends_a_payment_nobody_answers_for(self):
        line = self.waiting(hours=25)
        self.w.quarter()
        self.boss.update(bills.QUERY, self.w.query(line, bills.UNSETTLED)["name"], {"finished_as": bills.MONEY_BACK})
        self.site.at += datetime.timedelta(minutes=16)
        self.w.quarter()
        self.assertEqual((self.w.rec(line)["state"], self.w.rec(line)["needs_look"], self.w.ask(line)), (bills.CANCELLED, 1, ("refuse", bills.WAS_CANCELLED)))
        line = self.waiting(hours=25)
        self.w.quarter()
        self.boss.update(bills.QUERY, self.w.query(line, bills.UNSETTLED)["name"], {"finished_as": bills.KEEPS, "biller_reference": "BY-PHONE-7"})
        self.site.at += datetime.timedelta(minutes=16)
        self.w.quarter()
        self.assertEqual((self.w.rec(line)["state"], self.w.rec(line)["biller_reference"]), (bills.PAID, "BY-PHONE-7"))

    def test_the_biller_is_asked_before_head_offices_word_acts(self):
        line = self.waiting("in hand", hours=25)
        self.w.quarter()
        self.boss.update(bills.QUERY, self.w.query(line, bills.UNSETTLED)["name"], {"finished_as": bills.MONEY_BACK})
        self.site.at += datetime.timedelta(minutes=16)
        self.w.partner.calls.clear()
        self.w.quarter()
        self.assertEqual([c for c, _ in self.w.partner.calls], ["pay", "cancel"])
        self.assertEqual(self.w.rec(line)["state"], bills.CANCELLED)

    def test_a_pass_with_no_time_left_to_ask_the_biller_gives_no_money_back(self):
        """The site still answers in the pass's last seconds, but no biller is asked in them: head office's word waits for the next pass."""
        line = self.waiting("in hand", hours=25)
        self.w.quarter()
        self.boss.update(bills.QUERY, self.w.query(line, bills.UNSETTLED)["name"], {"finished_as": bills.MONEY_BACK})
        for _ in range(2):                                                               # from Posting, then from Cancel asked
            self.site.at += datetime.timedelta(minutes=16)
            self.w.partner.calls.clear()
            door = self.w.service()
            door.until = time.monotonic() + app.WRITE_S + 0.5
            self.w.quarter(door)
            self.assertEqual((self.w.partner.calls, self.w.rec(line)["state"], self.w.rec(line)["needs_look"]), ([], bills.CANCEL_ASKED, 0))
        self.site.at += datetime.timedelta(minutes=16)
        self.w.quarter()
        self.assertEqual(([c for c, _ in self.w.partner.calls], self.w.rec(line)["state"]), (["cancel"], bills.CANCELLED))

    def test_paid_after_it_was_closed_is_asked_about_only_when_the_biller_keeps_it(self):
        line = self.w.line()
        self.w.partner.mode = "keeps"
        steps = scenarios.Tap(self.w.service(), 9, "then", lambda: self.boss.update(bills.PAYMENT, self.w.rec(line)["name"], {"state": bills.CANCELLED}))
        self.assertIsNone(self.w.ask(line, steps))
        self.assertEqual(steps.log[9], "pay")
        q = self.w.query(line, bills.LATE)
        self.assertIn("KP-000001", q["service_said"])
        self.w.quarter()
        self.assertEqual(self.w.rec(line)["state"], bills.CANCELLED)
        self.boss.update(bills.QUERY, q["name"], {"finished_as": bills.KEEPS, "biller_reference": "KP-000001"})
        self.w.quarter()
        self.assertEqual((self.w.rec(line)["state"], self.w.rec(line)["biller_reference"]), (bills.PAID, "KP-000001"))

    def test_an_unused_lookup_goes_after_a_day_and_a_paid_one_stays(self):
        old, line = self.w.look(), self.w.line()
        self.w.ask(line)
        self.site.at += datetime.timedelta(hours=23)
        self.w.quarter()
        self.assertIn(old["name"], self.site.kept[bills.PAYMENT])
        self.site.at += datetime.timedelta(hours=2)
        self.w.quarter()
        self.assertEqual(list(self.site.kept[bills.PAYMENT]), [self.w.rec(line)["name"]])

    def test_the_days_bills_and_nothing_saved_when_nothing_changed(self):
        one, two = self.w.line(), self.w.line(100)
        for line in (one, two):
            self.w.ask(line)
        self.waiting()
        self.w.quarter()
        day = self.site.kept[bills.DAY]["Kingsbury Power 2026-12-24 AED"]
        self.assertEqual((day["bills_paid"], day["amount_paid"], day["to_pay"], day["waiting"]), (2, 350.37, 350.37, 1))
        stamp = day["modified"]
        self.w.quarter()
        self.assertEqual(self.site.kept[bills.DAY]["Kingsbury Power 2026-12-24 AED"]["modified"], stamp)
        self.w.partner.mode, self.site.at = "up", self.site.at + datetime.timedelta(days=1)
        self.w.cancel(two)
        self.w.quarter()
        days = self.site.kept[bills.DAY]
        self.assertEqual((days["Kingsbury Power 2026-12-24 AED"]["to_pay"], days["Kingsbury Power 2026-12-25 AED"]["to_pay"]), (350.37, 150.37))        # 250.37 taken late, 100 given back

    def test_a_trial_bill_is_nothing_to_pay_a_biller(self):
        self.w.ask(self.w.line(lookup=self.w.look(trial=1)))
        self.w.quarter()
        self.assertEqual(self.site.kept[bills.DAY], {})

    def test_a_biller_that_is_no_longer_right_is_stopped_and_one_not_yet_checked_is_left(self):
        self.boss.insert(bills.BILLER, {"biller_name": "Half made", "item": "X", "account": "Y"})
        self.site.kept["Item"]["POWER-BILL"]["disabled"] = 1
        self.w.quarter()
        self.assertEqual((self.biller()["ready"], self.biller()["missing"]), (0, "Choose an item that is not disabled."))
        self.assertIsNone(self.site.kept[bills.BILLER]["Half made"]["missing"])
        self.site.kept["Item"]["POWER-BILL"]["disabled"] = 0
        self.w.quarter()
        self.assertEqual((self.biller()["ready"], self.biller()["missing"]), (1, ""))


class NightTest(Quiet):
    def night(self):
        self.site.at += datetime.timedelta(hours=2)
        p = app.Pass(self.w.service(), "standin", self.site.at)
        p.night()
        return p.did

    def give_back(self, line):
        self.site.kept["POS Invoice"]["RET-" + line["sale"]] = {"name": "RET-" + line["sale"], "docstatus": 1, "is_return": 1, "return_against": line["sale"], "items": [{"pos_invoice_item": line["line"]}]}

    def test_each_kind_of_difference_once_and_put_right_clears_it(self):
        good, refunded, refused, gone = self.w.line(), self.w.line(), self.w.line(net_amount=1), self.w.line()
        for line in (good, refunded, refused, gone):
            self.w.ask(line)
        self.give_back(refunded)
        self.site.kept["POS Invoice"][gone["sale"]]["docstatus"] = 2
        self.assertEqual(self.night(), {"to_look_at": 3})
        self.assertEqual([self.w.rec(x)["what_differs"] or "" for x in (good, refunded, refused, gone)], ["", bills.RETURNED, bills.OWED_BACK, bills.RETURNED])
        self.assertEqual(self.night(), {})
        self.give_back(refused)
        self.w.cancel(refunded)
        self.assertEqual(self.night(), {"put_right": 2})
        self.assertEqual([self.w.rec(x)["needs_look"] for x in (good, refunded, refused, gone)], [0, 0, 0, 1])

    def test_a_mark_made_just_before_the_night_stays(self):
        line = self.w.line(lookup=self.w.look(account="55500001"))
        self.w.ask(line)
        self.boss.update(bills.PAYMENT, self.w.rec(line)["name"], {"needs_look": 1, "what_differs": bills.OWED_BACK})
        fresh = self.w.line(lookup=self.w.look(account="55500001"))
        self.w.ask(fresh)                                                                # refused a moment ago: the cashier may be giving the money back
        self.site.at += datetime.timedelta(minutes=20)
        app.Pass(self.w.service(), "standin", self.site.at).night()
        self.assertEqual((self.w.rec(line)["needs_look"], self.w.rec(fresh)["needs_look"]), (1, 0))

    def test_one_that_still_needs_a_look_is_looked_at_however_old(self):
        line = self.w.line(net_amount=1)
        self.w.ask(line)
        self.night()
        self.site.at += datetime.timedelta(days=30)
        self.give_back(line)
        self.assertEqual(self.night(), {"put_right": 1})


class SetUpTest(Quiet):
    def press(self):
        code, out = self.post(app.SETUP, {"context": {"records": [{"doctype": bills.BILLER, "name": self.w.biller, "fields": {}}]}})
        self.assertEqual((code, out["refresh"]), (200, True))
        self.assertTrue(len(out["message"]["title"]) <= 60 and len(out["message"]["body"]) <= 280)
        return out["message"]

    def test_the_item_a_person_cannot_set_up_is_set_up(self):
        item = self.site.kept["Item"]["POWER-BILL"]
        item.update({"custom_change_price": 0, bills.TICK: 0, "item_defaults": [{"name": "d0", "company": "Other", "income_account": "Sales - O", "default_warehouse": "W"}, {"name": "d1", "company": "Northgate", "selling_cost_center": "Main"}]})
        self.biller().update(ready=0, checked_on=None)
        self.assertEqual(self.press()["title"], "Ready to take bills")
        item = self.site.kept["Item"]["POWER-BILL"]
        self.assertEqual((item["custom_change_price"], item[bills.TICK]), (1, 1))
        self.assertEqual(item["item_defaults"], [{"name": "d0", "company": "Other", "income_account": "Sales - O", "default_warehouse": "W"},
                                                 {"name": "d1", "company": "Northgate", "selling_cost_center": "Main", "income_account": "Held for Kingsbury - DXB"}])
        self.assertEqual((self.biller()["ready"], self.biller()["company"], bool(self.biller()["checked_on"])), (1, "Northgate", True))
        stamp = item["modified"]
        self.press()                                                                     # pressed twice: nothing is saved again
        self.assertEqual(self.site.kept["Item"]["POWER-BILL"]["modified"], stamp)

    def test_an_item_with_no_row_for_the_company_gets_one(self):
        self.site.kept["Item"]["POWER-BILL"]["item_defaults"] = []
        self.press()
        self.assertEqual(self.site.kept["Item"]["POWER-BILL"]["item_defaults"], [{"company": "Northgate", "income_account": "Held for Kingsbury - DXB"}])

    def test_an_item_sold_as_something_else_is_left_as_it_is(self):
        item = self.site.kept["Item"]["POWER-BILL"]
        item.update({"custom_change_price": 0, bills.TICK: 0, "item_defaults": [{"company": "Northgate", "income_account": "Services - DXB"}]})
        self.assertIn("Choose an item made for this biller", self.press()["body"])
        self.assertEqual((item["custom_change_price"], item[bills.TICK], item["item_defaults"][0]["income_account"]), (0, 0, "Services - DXB"))

    def test_a_wrong_account_touches_no_item(self):
        self.site.kept["Account"]["Held for Kingsbury - DXB"]["root_type"] = "Income"
        self.site.kept["Item"]["POWER-BILL"]["custom_change_price"] = 0
        got = self.press()
        self.assertTrue(got["title"] == "Not ready yet" and "Liabilities" in got["body"])
        self.assertEqual(self.site.kept["Item"]["POWER-BILL"]["custom_change_price"], 0)

    def test_tills_that_cannot_take_bills_are_named_and_an_item_with_no_tax_template_is_spoken_of(self):
        self.site.kept["POS Profile"]["Till 1"]["income_account"] = "Sales - DXB"
        self.site.kept["Item"]["POWER-BILL"]["taxes"] = []
        got = self.press()
        self.assertTrue("Till 1" in got["body"] and "0% item tax template" in got["body"] and got["level"] == "warning")

    def test_a_press_takes_a_wrong_booking_as_put_right(self):
        self.w.ask(self.w.line(income_account="Sales - DXB"))
        self.assertEqual(self.biller()["ready"], 0)
        self.press()
        self.assertEqual((self.biller()["ready"], self.biller()["booked_wrong"]), (1, ""))


class PageTest(Quiet):
    def ctx(self, secret="secret-page", lines=None, **more):
        c = {"v": 1, "page": "p", "nonce": "0" * 32, "iat": 0, "exp": int(self.svc.now()) + 900, "lang": "en", "store": self.w.store, "pos_profile": "Till 1",
             "sale": {"sale_ref": "AB12", "currency": "AED", "customer": "Aisha", "operator": "thabo", "lines": lines if lines is not None else [{"item_code": self.w.item, "qty_milli": 1000}, {"item_code": "MILK", "qty_milli": 1000}]}, **more}
        raw = json.dumps(c).encode()
        return app._b64(raw) + "." + app._b64(hmac.new(secret.encode(), raw, hashlib.sha256).digest())

    def api(self, verb, **body):
        code, out = self.svc.handle("POST", f"/bil/api/{verb}", {}, json.dumps({"ctx": self.ctx(), **body}).encode())
        self.assertEqual(code, 200)
        return out

    def test_open_look_up_and_use(self):
        self.assertEqual({k: self.api("open")[k] for k in ("biller", "typed_as", "item")}, {"biller": "Kingsbury Power", "typed_as": "Account number", "item": "Electricity bill"})
        got = self.api("lookup", account=" 5550 1234 ")
        self.assertEqual((got["account"], got["name"], got["owed"], got["takes"]), ("55501234", "T*** Moyo", "250.37 AED", "between 5.00 AED and 250.37 AED"))
        self.assertEqual(self.site.kept[bills.PAYMENT], {})                              # a lookup alone leaves nothing
        self.assertEqual(self.api("use", offer=got["offer"])["done"], True)
        rec, = self.site.kept[bills.PAYMENT].values()
        self.assertEqual((rec["state"], rec["account"], rec["last_four"], rec["owed"], rec["least"], rec["sale_ref"], rec["store"]), (bills.LOOKED, "55501234", "1234", 250.37, 5.0, "AB12", self.w.store))
        self.assertNotIn("Moyo", json.dumps(rec))
        (nonce, result), = self.site.answers
        self.assertEqual((nonce, result["sale_attributes"]), ("0" * 32, [{"sale_attribute": "Bill reference", "attribute_value": f"{rec['name']} · Kingsbury Power ending 1234 · 250.37 AED owed"}]))
        self.assertLessEqual(len(result["message"]["body"]), 280)
        self.assertIn("tap Electricity bill, Open price", result["message"]["body"])          # the name the basket shows, not the item's code

    def test_what_the_cashier_reads_instead(self):
        for body, want in (({"ctx": self.ctx(lines=[])}, "Add the bill's item"), ({"ctx": self.ctx(lines=[{"item_code": self.w.item}] * 2)}, "One bill a sale"), ({"ctx": self.ctx("other")}, app.CLOSE_AGAIN), ({"ctx": "x"}, app.CLOSE_AGAIN),
                           ({"ctx": self.ctx(exp=1)}, "open too long")):
            self.assertIn(want, self.api("open", **body)["why"])
        self.assertIn("Type the account number", self.api("lookup", account=" ")["why"])
        self.assertIn("No account 999", self.api("lookup", account="999")["why"])
        self.w.partner.mode = "down"
        self.assertIn("did not answer", self.api("lookup", account="55501234")["why"])
        self.assertIn("Do not take the money", self.api("lookup", account="55501234")["why"])
        self.biller()["stop_taking"] = 1
        self.assertIn("can't be taken here now", self.api("open")["why"])

    def test_an_offer_that_was_changed_or_is_another_pages_is_not_taken(self):
        offer = self.api("lookup", account="55501234")["offer"]
        body, sig = offer.split(".")
        other = app._b64(json.dumps({**json.loads(app._unb64(body)), "account": "55509999"}).encode())
        for bad in (other + "." + sig, "", None, self.ctx()):
            self.assertEqual(self.api("use", offer=bad)["state"], "told")
        self.assertEqual(self.api("use", offer=offer, ctx=self.ctx(nonce="1" * 32))["state"], "told")
        self.assertEqual((self.site.kept[bills.PAYMENT], self.site.answers), ({}, []))

    def test_a_second_press_whose_first_had_reached_the_till(self):
        got = self.api("lookup", account="55501234")
        self.api("use", offer=got["offer"])
        self.site.says = 409
        self.assertEqual(self.api("use", offer=got["offer"])["done"], True)
        self.assertIn(app.CLOSE_AGAIN, self.api("use", offer=self.api("lookup", account="55509999")["offer"])["why"])     # the till holds the first account
        self.assertEqual([r["account"] for r in self.site.kept[bills.PAYMENT].values()], ["55501234"])

    def test_a_basket_of_five_hundred_lines(self):
        lines = [{"item_code": f"ITEM-{n:05d}-WITH-A-LONG-CODE", "qty_milli": 1000, "uom": "Nos", "rate_minor": 1999, "amount_minor": 1999} for n in range(499)]
        self.assertEqual(self.api("open", ctx=self.ctx(lines=[{"item_code": self.w.item}, *lines]))["biller"], "Kingsbury Power")

    def test_another_companys_store(self):
        sale = {"sale_ref": "AB12", "currency": "AED", "company": "Southgate", "lines": [{"item_code": self.w.item}]}
        self.assertIn("can't be taken here now", self.api("open", ctx=self.ctx(sale=sale))["why"])

    def test_an_answer_the_till_did_not_take(self):
        offer = self.api("lookup", account="55501234")["offer"]
        self.site.says = 400
        self.assertIn("Not added", self.api("use", offer=offer)["why"])
        self.site.says = 409
        self.assertTrue(self.api("use", offer=offer)["done"])

    def test_the_simulator_marks_its_payment_as_a_trial(self):
        next(iter(self.site.kept[bills.CONNECTION].values()))["kind"] = bills.SIMULATOR
        self.api("use", offer=self.api("lookup", account="7012345")["offer"])
        rec, = self.site.kept[bills.PAYMENT].values()
        self.assertEqual((rec["trial"], rec["owed"]), (1, 138.45))

    def test_nothing_of_a_person_is_logged(self):
        self.api("use", offer=self.api("lookup", account="55501234")["offer"])
        self.w.ask(self.w.line())
        self.w.quarter()
        for word in ("55501234", "Moyo", "Aisha", "thabo", "250.37", "KP-"):
            self.assertNotIn(word, self.out.getvalue())

    def test_the_pages_files(self):
        for path in ("/bil/account/", "/bil/account/page.js", "/bil/account/page.css", "/bil/account/ivn-kit.js", "/bil/account/ivn-kit.css"):
            body, heads = app.static("GET", path)
            self.assertTrue(body and "frame-ancestors" in heads["Content-Security-Policy"])
        self.assertIsNone(app.static("GET", "/bil/account/../app.py"))
        self.assertIsNone(app.static("POST", "/bil/account/"))


class CallTest(Quiet):
    def call(self, line, **more):
        return {"context": {"call": "issue", "idempotency_key": line["key"], "invoice": line["sale"], "store": line["store"], "pos_profile": "Till 1", "currency": "AED", "currency_exponent": 2, "customer": "Aisha",
                            "line": {"item_code": line["item"], "face_minor": line["amount_minor"], "amount_minor": line["amount_minor"]}, **more}}

    def test_a_signed_ask_and_cancel(self):
        line = self.w.line()
        code, out = self.post(app.FULFIL, self.call(line))
        self.assertEqual((code, out["verdict"], out["ref"], out["lines"][1:3]), (200, "issued", self.w.rec(line)["name"], ["Account ending 1234", "Reference KP-000001"]))
        self.assertEqual(self.post(app.FULFIL, {"context": {"call": "void", "idempotency_key": line["key"], "invoice": line["sale"], "ref": out["ref"]}}), (200, {"verdict": "voided"}))

    def test_the_kits_own_conformance_test_of_the_extension_point(self):
        """The same key gives one answer, a cancel wins over a later ask, a wrong or old signature is refused: the test every
        *fulfil* service is run against, with a booked bill for each key it uses."""
        sys.path.insert(0, os.path.join(app.KIT, "tools", "contracts", "tests"))
        import test_fulfil_conformance as kit
        if not kit.check.available():
            self.skipTest("the contracts folder is missing from this copy of the kit")
        rows = [f"run:ROW-{n}" for n in range(1, 6)]
        rec = self.site.kept["Item"].pop("POWER-BILL")
        self.site.kept["Item"]["GAME-CARD-50"] = {**rec, "name": "GAME-CARD-50"}
        self.biller()["item"] = self.w.item = "GAME-CARD-50"
        lines = []
        for key in rows:
            name, _ = self.w.book({"item_code": "GAME-CARD-50", "qty": 1, "amount": 50, "net_amount": 50, "income_account": self.w.account, "item_tax_rate": "{}"}, "")
            sale = self.site.kept["POS Invoice"].pop(name)
            lines.append({**sale["items"][0], "name": key.partition(":")[2]})
        looks = {key: self.w.look() for key in rows}
        self.site.kept["POS Invoice"]["ACC-PSINV-0001"] = {**sale, "name": "ACC-PSINV-0001", "items": lines}

        def post(ctx, secret="secret-fulfil", stamp=None):
            self.site.kept["POS Invoice"]["ACC-PSINV-0001"]["details"] = [{"sale_attribute": bills.DETAIL, "attribute_value": bills.detail(looks[ctx["idempotency_key"]])}]
            code, out = self.post(app.FULFIL, {"point": "fulfil/1", "context": ctx}, secret=secret, stamp=stamp)
            return code, out if code == 200 else None
        self.assertEqual(kit.failures(post, key="run"), [])

    def test_no_clear_answer_is_a_503(self):
        self.w.partner.mode = "down"
        self.assertEqual(self.post(app.FULFIL, self.call(self.w.line()))[0], 503)

    def test_only_its_own_secret_and_a_fresh_stamp(self):
        for path in (app.FULFIL, app.CHECK, app.SETUP):
            self.assertEqual(self.post(path, {"context": {}}, secret="no")[0], 401)
            self.assertEqual(self.post(path, {"context": {}}, secret="secret-page")[0], 401)
            self.assertEqual(self.post(path, {"context": {}}, stamp="1000")[0], 401)
        self.assertEqual(self.post(app.FULFIL, {"context": {"call": "issue"}})[0], 400)
        self.assertEqual([a for a in self.site.asked if a[0] == "service"], [])

    def test_a_test_call_passes_with_the_rights_the_manifest_gives(self):
        for path, key in app.KEYS.items():
            self.assertEqual(self.post(path, {"test": 1}, headers={"X-iVendNext-Test": "1"}), (200, {"test": "ok", "point": key}))

    def test_health_and_unknown(self):
        self.assertEqual(self.svc.handle("GET", "/health", {}, b""), (200, {"ok": 1}))
        self.assertEqual(self.svc.handle("GET", "/", {}, b"")[0], 404)

    def test_as_a_function_the_page_and_the_calls(self):
        page = app.lambda_handler({"httpMethod": "GET", "path": "/bil/account/"})
        self.assertTrue(page["statusCode"] == 200 and page["headers"]["Content-Type"].startswith("text/html") and "Bill account" in page["body"])


class ManyTest(Quiet):
    def setUp(self):
        super().setUp()
        self.worlds, rec = {}, {}
        for n in ("a.example", "b.example", "c.example"):
            self.worlds[f"https://{n}"] = scenarios.stand_in()
            rec[n] = {"url": f"https://{n}", "secrets": {f"user:x@{n}": f"key-{n}:s", **{f"app_x:sub:{k}": f"{k}-{n}" for k in app.SECRETS}}}
        rec["c.example"]["secrets"].pop("user:x@c.example")
        self.keys = []

        class Table:
            def __init__(self):
                self.claims = {}

            def get(self, site):
                return rec.get(site)

            def sites(self):
                return sorted(rec)

            def claim(self, name, now, stale):
                return self.claims.setdefault(name, now) == now

            def delete(self, name):
                self.claims.pop(name, None)

        def tenant(url, key):
            self.keys.append((url, key))
            return self.worlds[url].service()
        self.many = app.Service({"IVN_LIBRARY_APP": "app_x", "BIL_PREFIX": "PP BIL"}, store=Table(), tenants=tenant, now=lambda: self.svc.now(), sides=lambda *_: scenarios.Side(self.w.partner))

    def test_a_call_reaches_its_own_retailer_and_only_under_its_own_secret(self):
        line = self.worlds["https://a.example"].line()
        body = CallTest.call(self, line)
        for site, secret in (("b.example", "fulfil-a.example"), ("a.example", "fulfil-b.example"), ("", "fulfil-a.example"), ("a.example", "check-a.example")):
            self.assertEqual(self.post(app.FULFIL, body, secret, svc=self.many, site=site)[0], 401)
        self.assertEqual(self.keys, [])
        self.assertEqual(self.post(app.FULFIL, body, "fulfil-a.example", svc=self.many, site="a.example")[1]["verdict"], "issued")
        self.assertEqual(self.keys, [("https://a.example", "key-a.example:s")])

    def test_a_trial_biller_gets_ready_and_stays_ready_on_the_hosted_service(self):
        w = self.worlds["https://a.example"]
        w.site.kept[bills.CONNECTION][w.biller].update({"kind": bills.SIMULATOR, "address": None, "service_key": None})
        _, out = self.post(app.SETUP, {"context": {"records": [{"doctype": bills.BILLER, "name": w.biller, "fields": {}}]}}, secret="setup-a.example", svc=self.many, site="a.example")
        self.assertEqual(out["message"]["title"], "Ready to take bills")
        self.assertEqual(self.many.run(app.PASS)["a.example"], {"ready": 1})                 # the pass ran, and found it as it was
        self.assertEqual(w.site.kept[bills.BILLER][w.biller]["ready"], 1)

    def test_a_page_finds_its_retailer_by_the_secret_that_signed_it(self):
        ctx = PageTest.ctx(self, "page-b.example")
        code, out = self.many.handle("POST", "/bil/api/open", {}, json.dumps({"ctx": ctx, "at": "a.example"}).encode())
        self.assertEqual((code, out["state"], out["at"], self.keys), (200, "ok", "b.example", [("https://b.example", "key-b.example:s")]))
        out = self.many.handle("POST", "/bil/api/open", {}, json.dumps({"ctx": PageTest.ctx(self, "page-c.example")}).encode())[1]
        self.assertIn("not connected yet", out["why"])

    def test_one_retailers_trouble_stops_no_other(self):
        self.worlds["https://a.example"].service = lambda: (_ for _ in ()).throw(RuntimeError("no"))
        out = self.many.run(app.PASS)
        self.assertEqual((out["a.example"], out["c.example"], out["b.example"]), ({"error": "RuntimeError"}, {"state": "not_set_up"}, {"ready": 1}))
        self.assertEqual(self.many.store.claims, {})

    def test_sites_that_do_not_answer_hold_up_no_other(self):
        """Two sites take the first call and say nothing until the third retailer's pass is over."""
        over, waited, doors, delete, get = threading.Event(), [], [], self.many.store.delete, self.many.store.get
        get("c.example")["secrets"]["user:x@c.example"] = "key-c.example:s"

        def released(name):
            delete(name)
            if name == "pass|c.example":
                over.set()

        class Silent:
            def __init__(self):
                doors.append(self)

            def doc(self, *a):
                waited.append(over.wait(10))
                raise app.TenantError("GET System Settings -> TimeoutError")
        self.many.store.delete = released
        for n in ("a", "b"):
            self.worlds[f"https://{n}.example"].service = Silent
        began = time.monotonic()
        out = self.many.run(app.PASS, 100)
        self.assertEqual((waited, out["c.example"], out["a.example"]), ([True, True], {"ready": 1}, {"error": "GET System Settings -> TimeoutError"}))
        self.assertEqual(self.many.store.claims, {})
        self.assertTrue(all(80 < d.until - began < 90 for d in doors), "a site's turn ends before the pass's own time is up")
        real = app.Tenant("http://127.0.0.1:9", "k", "s")
        real.until = time.monotonic() - 1
        with self.assertRaisesRegex(app.TenantError, "out of time"):
            real.doc(bills.BILLER, "x")

    def test_a_site_that_answers_too_late_pays_its_bill_once(self):
        """The biller paid, then the site took too long over the record: whether that save landed or not, one bill is paid once."""
        w, partner = self.worlds["https://a.example"], self.w.partner
        service, lines = w.service, []
        for landed in (True, False):
            partner.mode = "down"
            lines.append(line := w.line())
            self.assertEqual(self.post(app.FULFIL, CallTest.call(self, line), "fulfil-a.example", svc=self.many, site="a.example")[0], 503)
            partner.mode, self.site.at = "up", self.site.at + datetime.timedelta(minutes=3)
            paid = partner.seq

            def late():
                door = service()
                update = door.update

                def gone(*a, **k):
                    raise app.TenantError("GET -> out of time")

                def slow(*a):
                    if landed:
                        update(*a)
                    door.rows = door.doc = door.update = door.insert = gone
                    raise app.TenantError("PUT -> TimeoutError")
                door.update = slow
                return door
            w.service = late
            self.many.run(app.PASS)
            self.assertEqual((partner.seq, w.rec(line)["state"]), (paid + 1, bills.PAID if landed else bills.POSTING))
            w.service = service
            self.many.run(app.PASS)
            self.assertEqual((partner.seq, w.rec(line)["state"]), (paid + 1, bills.PAID))
        for line in lines:
            self.assertEqual(self.post(app.FULFIL, CallTest.call(self, line), "fulfil-a.example", svc=self.many, site="a.example")[1]["verdict"], "issued")
        self.assertEqual(partner.seq, 2)

    def test_a_trial_bill_from_its_lookup_to_its_refund_on_the_hosted_service(self):
        self.many.sides = billers.of                                                     # the connection's own side, as a retailer meets it
        w = self.worlds["https://a.example"]
        w.site.kept[bills.CONNECTION][w.biller].update({"kind": bills.SIMULATOR, "address": None, "service_key": None})

        def page(verb, **body):
            return self.many.handle("POST", f"/bil/api/{verb}", {}, json.dumps({"ctx": PageTest.ctx(self, "page-a.example"), **body}).encode())[1]

        def till(path, body):
            return self.post(path, body, f"{app.KEYS[path]}-a.example", svc=self.many, site="a.example")[1]
        self.assertIn("No account 7012300", page("lookup", account="7012300")["why"])
        got = page("lookup", account="7012345")
        self.assertEqual((got["owed"], got["name"]), ("138.45 AED", "T*** C45"))          # (12345 mod 40000 + 1500) ÷ 100
        self.assertTrue(page("use", offer=got["offer"])["done"])
        rec, = w.site.kept[bills.PAYMENT].values()
        ctx = {"stage": "sale", "sale_ref": "AB12", "pos_profile": "Till 1", "pos_opening": "DAY-1", "currency": "AED", "currency_exponent": 2, "offered_tenders": ["Cash"], "sale_attributes": [{"name": bills.DETAIL, "value": bills.detail(rec)}],
               "lines": [{"item_code": w.item, "qty_milli": 1000, "amount_minor": 5000, "discount_minor": 0, "promo_qty_milli": 0}], "totals": {"discount_minor": 0, "tax_minor": 0}}
        self.assertEqual(till(app.CHECK, {"context": ctx}), {"verdict": "allow"})
        line = w.line(50, lookup=rec)
        paid = till(app.FULFIL, CallTest.call(self, line))
        self.assertEqual((paid["verdict"], paid, w.rec(line)["biller_reference"]), ("issued", till(app.FULFIL, CallTest.call(self, line)), f"SIM-{rec['name'].upper()}"))
        self.many.run(app.PASS)
        self.assertEqual((w.rec(line)["state"], w.rec(line)["trial"], w.site.kept[bills.DAY]), (bills.PAID, 1, {}))      # a trial is owed to nobody
        self.assertEqual(till(app.FULFIL, {"context": {"call": "void", "idempotency_key": line["key"], "invoice": line["sale"], "ref": paid["ref"]}}), {"verdict": "voided"})
        self.assertEqual(w.rec(line)["state"], bills.CANCELLED)

    def test_the_prefix_is_needed(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "app_x"}, store=object())


class TestCall(ReadingPoint, unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py), with the tests every point that reads the site shares."""
    ROUTES = {path: (key, f"secret-{key}") for path, key in app.KEYS.items()}
    READS = {app.FULFIL: {"PP BIL Biller", "PP BIL Bill Payment", "PP BIL Biller Connection", "PP BIL Bill Payment Query", "POS Invoice", "System Settings"},
             app.CHECK: {"PP BIL Biller", "PP BIL Bill Payment", "POS Profile"},
             app.SETUP: {"PP BIL Biller", "PP BIL Biller Connection", "Account", "Item", "POS Profile", "System Settings"},
             app.PAGE: {"PP BIL Biller", "PP BIL Bill Payment", "PP BIL Biller Connection", "Item"}}

    def make(self, url):
        return app.Service({"IVN_SHOP_URL": url, "IVN_SHOP_KEY": "k:s", **{name: f"secret-{key}" for key, name in app.SECRETS.items()}})

    def forget_key(self):
        self.svc.door = lambda *_: None


if __name__ == "__main__":
    unittest.main()
