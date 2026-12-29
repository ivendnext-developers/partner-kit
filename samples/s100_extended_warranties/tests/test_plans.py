"""S100: which unit a plan covers, until when, and what a return, an exchange, a cancel and a person's answer do to it."""

import datetime
import unittest

import standin
from standin import CASE, LAPTOP, PHONE, PLAN, PLAN3, RED, TV, Standin, app, exw


class SaleTest(unittest.TestCase):
    def setUp(self):
        self.s = Standin().begin()

    def test_each_plan_covers_the_unit_it_was_sold_with(self):
        n = self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0), (LAPTOP, 1, ["A2"]), (PLAN3, 1, None, 2), (CASE, 1))
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "plan", "starts", "covered_until", "sale", "customer", "store", "item"),
                         [("Covered", "A1", PLAN, "2027-02-10", "2029-02-10", n, "CUST-1", "Keene", LAPTOP), ("Covered", "A2", PLAN3, "2028-02-11", "2031-02-11", n, "CUST-1", "Keene", LAPTOP)])

    def test_two_laptops_and_one_plan(self):
        self.s.sale((LAPTOP, 1, ["A1"]), (LAPTOP, 1, ["A2"]), (PLAN, 1, None, 1))
        self.s.later()
        self.assertEqual(self.s.said(), [("Covered", "A2")])

    def test_two_plans_on_one_unit_both_stand(self):
        self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0), (PLAN3, 1, None, 0))
        self.s.later()
        self.assertEqual(self.s.said(), [("Covered", "A1"), ("Covered", "A1")])

    def test_a_unit_never_guessed(self):
        self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1))                                  # rung by itself
        self.s.sale((LAPTOP, 1, None), (PLAN, 1, None, 0))                           # collected later: no number yet
        self.s.sale((LAPTOP, 1, ["B1"]), (LAPTOP, 1, ["B2"]), (PLAN, 2, None, 0))    # serial numbers and lots: a line a unit, and the plan names the first
        self.s.sale((LAPTOP, 2, ["C1", "C2"]), (PLAN, 2, None, 0))                   # two on one line, which a till never rings
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "note"), [("Unit not known", "", exw.ALONE), ("Unit not known", "", exw.NO_SERIAL)] + [("Unit not known", "", exw.UNEVEN)] * 4)

    def test_a_unit_with_no_serial_numbers_is_covered_by_its_sale(self):
        n = self.s.sale((TV, 2), (PLAN, 2, None, 0))
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "item"), [("Covered", "", TV)] * 2)
        self.s.back(n, (0, 1, None))
        self.s.later()
        self.assertEqual(self.s.recs("status"), [("Covered",), ("Unit returned",)])
        self.s.back(n, (1, 1, None))
        self.s.later()
        self.assertEqual(self.s.recs("status"), [("Covered",), ("Plan returned",)])

    def test_a_product_with_no_serial_number_is_named_by_its_sale(self):
        n = self.s.sale((TV, 1), (PLAN, 1, None, 0))
        self.s.back(n, 0)
        self.s.sale((PLAN, 1), (LAPTOP, 1, ["A1"]))
        other = self.s.sale((TV, 1), (LAPTOP, 1, ["A2"]), name="S-TV")
        two = self.s.sale((TV, 1), (CASE, 1), name="S-TWO")
        self.s.later()
        self.assertEqual(self.s.recs("status"), [("Unit returned",), ("Unit not known",)])
        for rec, typed, want in ((0, two, "Unit returned"), (0, "s-tv", "Covered"), (1, n, "Unit not known"), (1, other, "Covered")):       # two products; its own sale, whose television came back
            self.s.type_in(self.s.recs()[rec], typed)
            self.s.later()
            self.assertEqual(self.s.recs("status")[rec], (want,), typed)
        self.assertEqual(self.s.recs("item", "serial_no", "unit_sale"), [(TV, "", other), (TV, "", other)])

    def test_an_order_gives_its_plan_at_the_hand_over(self):
        for mode in exw.NOT_YET:
            self.s.sale((LAPTOP, 1, None), (PLAN, 1, None, 0), mode=mode)
        self.s.later()
        self.assertEqual(self.s.said(), [])
        self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0), mode="Delivery")
        self.s.later()
        self.assertEqual(self.s.said(), [("Covered", "A1")])

    def test_a_plan_refunded_with_no_receipt_is_no_new_plan(self):
        self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0))
        self.s.refund((PLAN, 1))
        self.s.later()
        self.assertEqual(self.s.said(), [("Covered", "A1")])

    def test_nothing_from_before_the_install_even_when_it_is_saved_again(self):
        s = Standin()
        old = s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0))
        s.begin()
        s.touch(old)
        s.later()
        self.assertEqual(s.said(), [])

    def test_the_makers_warranty(self):
        s = self.s
        s.sale((PHONE, 1, ["P1"]), (PLAN3, 1, None, 0))          # no days on the item, no date on the number: from the sale day
        s.sale((PHONE, 1, ["P2"]), (PLAN3, 1, None, 0))
        s.posted("P2", expiry="2027-08-10")
        s.sale((PHONE, 1, ["P3"]), (PLAN3, 1, None, 0))
        s.posted("P3", expiry="2026-01-01")                      # over before the sale: never earlier than the day it was sold
        s.later()
        self.assertEqual(s.recs("starts", "covered_until"), [("2027-02-10", "2030-02-10"), ("2027-08-11", "2030-08-11"), ("2027-02-10", "2030-02-10")])

    def test_words_in_the_makers_days_hold_up_that_plan_alone(self):
        s = self.s
        for text in ("12 months", "365 days", "1 year", "20271231", "1,095", "inf", "nan"):
            s.t[app.ITEM][TV]["warranty_period"] = text
            s.sale((TV, 1), (PLAN3, 1, None, 0))
        s.sale((TV, 1), (PLAN, 1, None, 0))                      # from the sale day: the maker's days are not asked for
        s.sale((LAPTOP, 1, ["A1"]), (PLAN3, 1, None, 0))
        s.t[app.ITEM][TV]["warranty_period"] = "12 months"
        s.later()
        self.assertEqual(s.recs("status", "item", "serial_no", "starts", "covered_until", "last_day"),
                         [("Last day not known", TV, "", "", "", "")] * 7 + [("Covered", TV, "", "2027-02-10", "2029-02-10", "2029-02-10"), ("Covered", LAPTOP, "A1", "2028-02-11", "2031-02-11", "2031-02-11")])
        self.assertEqual(s.recs("note")[0][0], 'This plan starts when the maker\'s warranty ends, and Tv has "12 months" in Warranty Period (in days), which is not a number of days. Someone with the role Item Manager '
                                               "opens the product's item (TV), types digits only there, such as 365, and saves. The app then fills in the dates by itself, within 5 minutes.")
        self.assertEqual({k: v for k, v in s.later().items() if v}, {})
        s.later(days=5000)
        self.assertEqual(s.recs("status"), [("Last day not known",)] * 7 + [("Expired",)] * 2)      # one that waits never expires
        s.sale((LAPTOP, 1, ["A2"]), (PLAN, 1, None, 0))          # much later, so nothing reads the seven sales again but the item
        s.later()
        s.t[app.ITEM][TV]["warranty_period"] = "365"
        self.assertEqual(s.later()["changed"], 7)
        self.assertEqual(s.recs("starts", "last_day", "note", "waits_for")[0], ("2028-02-11", "2031-02-11", "", ""))

    def test_the_makers_days_as_a_person_types_them(self):
        for text, days in ((None, 0), ("", 0), ("0", 0), (" 365 ", 365), ("365.0", 365), (730, 730), ("36500", 36500)):
            self.assertEqual(exw.period({"warranty_period": text}), days, text)
        for text in ("twelve", "12 months", "36501", "99999999999", "-", "1e400"):
            self.assertIsNone(exw.period({"warranty_period": text}), text)

    def test_a_number_with_a_date_of_its_own_needs_no_days(self):
        s = self.s
        s.t[app.ITEM][PHONE]["warranty_period"] = "one year"
        for n in ("P1", "P2"):
            s.sale((PHONE, 1, [n]), (PLAN3, 1, None, 0))
        s.posted("P2", expiry="2027-08-10")
        s.later()
        self.assertEqual(s.recs("status", "serial_no", "starts"), [("Last day not known", "P1", ""), ("Covered", "P2", "2027-08-11")])

    def test_what_happens_to_a_plan_while_it_waits_for_the_days(self):
        s = self.s
        s.t[app.ITEM][TV]["warranty_period"] = "12 months"
        a, b, c = (s.sale((TV, 1), (PLAN3, 1, None, 0)) for _ in range(3))
        d = s.sale((TV, 1), (PLAN3, 1, None, 0))
        s.later()
        s.back(a, 0, 1)
        s.back(b, 0)
        s.cancel(c)
        s.back(d, 0, key="x1")
        s.sale((TV, 1), key="x1")
        s.later()
        shown = ("status", "starts", "covered_until", "last_day")
        self.assertEqual(s.recs(*shown), [("Plan returned", "", "2027-02-10", ""), ("Unit returned", "", "", ""), ("Sale canceled", "", "", ""), ("Last day not known", "", "", "")])
        self.assertTrue(s.recs("note")[3][0].startswith("The customer exchanged the unit for another one on 10 Feb 2027"))
        s.t[app.ITEM][TV]["warranty_period"] = ""                # no maker's warranty after all: from the sale day
        s.later()
        self.assertEqual(s.recs(*shown)[3], ("Covered", "2027-02-10", "2030-02-10", "2030-02-10"))

    def test_a_person_names_the_unit_and_its_days_are_words(self):
        s = self.s
        s.t[app.ITEM][TV]["warranty_period"] = "12 months"
        tv = s.sale((TV, 1), name="S-TV")
        s.sale((PLAN3, 1))
        s.sale((LAPTOP, 1, ["A1"]))
        s.later()
        s.type_in(s.recs()[0], tv)
        s.later()
        self.assertEqual(s.recs("status", "item", "last_day"), [("Last day not known", TV, "")])
        self.assertEqual({k: v for k, v in s.later().items() if v}, {})
        s.now += datetime.timedelta(hours=1)
        s.sale((LAPTOP, 1, ["A9"]), (PLAN, 1, None, 0))
        s.later()
        s.type_in(s.recs()[0], "A1")                             # the wrong one: corrected while it waits
        s.later()
        self.assertEqual(s.recs("status", "serial_no", "starts")[0], ("Covered", "A1", "2028-02-11"))

    def test_a_plan_is_dated_from_the_unit_it_was_sold_with_however_long_it_waits(self):
        """The unit comes back, is exchanged or is replaced by hand while its days are words: the dates are the first unit's, never today's, never the new one's."""
        s = self.s
        s.t[app.ITEM][TV]["warranty_period"] = "12 months"
        typed, back, moved = s.sale((TV, 1), name="S-T1"), s.sale((TV, 1), name="S-T2"), s.sale((TV, 1), (PLAN3, 1, None, 0), name="S-T3")
        for _ in range(2):
            s.sale((PLAN3, 1))
        s.later()
        by_sale = lambda: {r["sale"]: r for r in s.recs()}  # noqa: E731
        alone = [n for n in by_sale() if n not in (moved,)]
        s.type_in(by_sale()[alone[0]], typed)
        s.type_in(by_sale()[alone[1]], back)
        s.later()
        s.back(back, 0)                                          # the unit a person named comes back, its plan does not
        s.back(typed, 0, key="x1")                               # the other is exchanged
        s.back(moved, 0)                                         # the unit of the sale itself comes back
        s.later()
        self.assertEqual([(by_sale()[n]["status"], by_sale()[n]["last_day"]) for n in (*alone, moved)], [("Unit returned", ""), ("Unit returned", ""), ("Unit returned", "")])
        s.later(days=100)
        s.sale((TV, 1), key="x1")
        s.sale((TV, 1), name="S-NEW")
        s.type_in(by_sale()[moved], "S-NEW")
        s.later()
        s.t[app.ITEM][TV]["warranty_period"] = "365"
        s.later()
        for n in (alone[0], moved):
            self.assertEqual([by_sale()[n][k] for k in ("status", "starts", "last_day")], ["Covered", "2028-02-11", "2031-02-11"], n)

    def test_a_site_on_the_version_before(self):
        """The service is new before the sites are: the plan waits there too, under the status that site has; the update fills the new box."""
        s = self.s
        s.before = True
        s.t[app.ITEM][TV]["warranty_period"] = "12 months"
        n = [s.sale((TV, 1), (PLAN3, 1, None, 0)), s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0))]
        s.later()
        self.assertEqual(s.recs("status", "last_day"), [("Unit not known", ""), ("Covered", "2029-02-10")])
        self.assertIn('Tv has "12 months"', s.recs("note")[0][0])
        s.now += datetime.timedelta(hours=1)
        n.append(s.sale((LAPTOP, 1, ["A0"]), (PLAN, 1, None, 0)))
        s.later()
        self.assertEqual({k: v for k, v in s.later().items() if v}, {})
        s.update_site()
        self.assertEqual({k: v for k, v in s.later().items() if v}, {"numbered": 3, "changed": 1})
        self.assertEqual(s.recs("status")[0], ("Last day not known",))        # the word that site had not
        self.assertEqual({k: v for k, v in s.later().items() if v}, {})
        s.t[app.ITEM][TV]["warranty_period"] = "365"
        s.later()
        self.assertEqual(s.recs("status", "last_day")[:2], [("Covered", "2031-02-11"), ("Covered", "2029-02-10")])
        n.append(s.sale((LAPTOP, 1, ["A2"]), (PLAN, 1, None, 0)))
        self.assertEqual({k: v for k, v in s.later().items() if v}, {"kept": 1})
        self.assertEqual(s.recs(app.NUMBER), [(x,) for x in n])

    def test_the_last_day_of_a_short_month(self):
        self.assertEqual(exw.add_months(datetime.date(2027, 8, 31), 6), datetime.date(2028, 2, 29))

    def test_a_plans_months_changed_later_leave_what_was_sold(self):
        n = self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0))
        self.s.later()
        for months in (12, 0):
            self.s.t[app.ITEM][PLAN][exw.MONTHS] = months
            self.s.touch(n)
            self.s.later()
            self.assertEqual(self.s.recs("months", "covered_until"), [(24, "2029-02-10")])
        r = self.s.back(n, 0, 1)
        self.s.later()
        self.assertEqual(self.s.recs("status", "changed_by"), [("Plan returned", r)])

    def test_the_makers_days_changed_later_leave_what_was_sold(self):
        n = self.s.sale((LAPTOP, 1, ["A1"]), (PLAN3, 1, None, 0))
        self.s.later()
        self.s.t[app.ITEM][LAPTOP]["warranty_period"] = "730"
        self.s.touch(n)
        self.s.later()
        self.assertEqual(self.s.recs("starts", "covered_until"), [("2028-02-11", "2031-02-11")])

    def test_the_last_day_goes_by(self):
        self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0))
        self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1))
        self.s.later()
        self.s.now += datetime.timedelta(days=700)                                     # long after either sale was last read
        self.s.sale((LAPTOP, 1, ["B1"]), (PLAN, 1, None, 0))
        self.s.later(today=datetime.date(2029, 2, 10))
        self.assertEqual(self.s.recs("status"), [("Covered",), ("Unit not known",), ("Covered",)])
        self.s.later(today=datetime.date(2029, 2, 11))
        self.assertEqual(self.s.recs("status", "note"), [("Expired", ""), ("Expired", ""), ("Covered", "")])

    def test_a_plan_that_waits_for_the_makers_date_has_none_and_does_not_expire(self):
        """12 months from the end of a two-year warranty, sold by itself: its cover has not begun when a year is over."""
        self.s.t[app.ITEM][PLAN3][exw.MONTHS] = 12
        self.s.t[app.ITEM][LAPTOP]["warranty_period"] = "730"
        n = self.s.sale((LAPTOP, 1, ["A1"]), (PLAN3, 1))
        self.s.later()
        self.assertEqual(self.s.recs("status", "starts", "covered_until"), [("Unit not known", "", "")])
        self.s.later(today=datetime.date(2028, 6, 1))
        self.s.touch(n)
        self.s.later(today=datetime.date(2028, 6, 1))
        self.assertEqual(self.s.recs("status"), [("Unit not known",)])
        self.s.type_in(self.s.recs()[0], "A1")
        self.s.later(today=datetime.date(2028, 6, 1))
        self.assertEqual(self.s.recs("status", "starts", "covered_until"), [("Covered", "2029-02-10", "2030-02-10")])


class ReturnTest(unittest.TestCase):
    def setUp(self):
        self.s = Standin().begin()
        self.n = self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0), (LAPTOP, 1, ["A2"]), (PLAN, 1, None, 2))
        self.s.later()

    def test_the_unit_with_its_plan(self):
        r = self.s.back(self.n, 0, 1)
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "changed_by"), [("Plan returned", "A1", r), ("Covered", "A2", "")])

    def test_the_plan_alone(self):
        self.s.back(self.n, 3)
        self.s.later()
        self.assertEqual(self.s.said(), [("Covered", "A1"), ("Plan returned", "A2")])

    def test_the_unit_alone_then_its_plan(self):
        r = self.s.back(self.n, 0)
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "note")[0], ("Unit returned", "A1", exw.CAME_BACK.format(day="10 Feb 2027", note=r) + exw.WHICH_NEW))
        r = self.s.back(self.n, 1)
        self.s.later()
        self.assertEqual(self.s.recs("status", "changed_by", "note")[0], ("Plan returned", r, f"The plan came back on 10 Feb 2027 ({r}). It covers nothing now."))

    def test_a_canceled_return_leaves_the_plan_as_it_was(self):
        for places in ((0, 1), (0,), (1,)):
            r = self.s.back(self.n, *places)
            self.s.later()
            self.assertNotEqual(self.s.said()[0][0], "Covered")
            self.s.cancel(r)
            self.s.later()
            self.assertEqual(self.s.recs("status", "serial_no", "changed_by", "note")[0], ("Covered", "A1", "", ""))

    def test_what_the_counter_reads_out_as_the_last_day(self):
        self.s.now += datetime.timedelta(days=9)
        r = self.s.back(self.n, 0, 1)
        self.s.later()
        self.assertEqual(self.s.recs("covered_until", "last_day")[0], ("2027-02-19", "2029-02-10"))       # it covered until the day it came back
        self.s.cancel(r)
        self.s.later()
        self.assertEqual(self.s.recs("covered_until")[0], ("2029-02-10",))
        self.s.cancel(self.n)
        self.s.later()
        self.assertEqual(self.s.recs("covered_until")[0], ("",))

    def test_a_canceled_sale(self):
        self.s.cancel(self.n)
        self.s.later()
        self.assertEqual(self.s.said(), [("Sale canceled", "A1"), ("Sale canceled", "A2")])

    def test_a_sale_canceled_before_it_was_read_leaves_no_record(self):
        self.s.cancel(self.s.sale((LAPTOP, 1, ["A3"]), (PLAN, 1, None, 0)))
        self.s.later()
        self.assertEqual(len(self.s.recs()), 2)


class ExchangeTest(unittest.TestCase):
    def setUp(self):
        self.s = Standin().begin()
        self.n = self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0))
        self.s.later()
        self.s.now += datetime.timedelta(days=30)

    def swap(self, *lines, key="x1", said="x1"):
        r = self.s.back(self.n, 0, key=said)
        new = self.s.sale(*lines, key=key)
        self.s.later()
        return r, new

    def test_the_plan_goes_to_the_new_unit_with_the_same_last_day(self):
        for said in ("x1", "today:x1"):                          # at the price paid; as of today, from 27.1.0
            self.setUp()
            r, _new = self.swap((RED, 1, ["A9"]), (CASE, 1), said=said)
            self.assertEqual(self.s.recs("status", "serial_no", "moved_from", "changed_by", "covered_until", "item"), [("Covered", "A9", "A1", r, "2029-02-10", RED)])
            self.assertEqual(self.s.recs("note"), [(f"The customer exchanged A1 for A9 on 12 Mar 2027 ({r}), and the plan moved to it.",)])

    def test_no_key_on_the_return(self):                         # 26.12.0, priced as of today
        r = self.s.back(self.n, 0)
        self.s.sale((LAPTOP, 1, ["A9"]), key="x1")
        self.s.later()
        self.assertEqual(self.s.said(), [("Unit returned", "A1")])
        self.s.type_in(self.s.recs()[0], "a9")
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "covered_until", "changed_by"), [("Covered", "A9", "2029-02-10", r)])

    def test_another_product_two_units_or_a_plan_of_its_own_wait_for_a_person(self):
        for lines in (((PHONE, 1, ["P1"]),), ((LAPTOP, 2, ["A8", "A9"]),), ((LAPTOP, 1, ["A8"]), (RED, 1, ["A9"])), ((LAPTOP, 1, ["A9"]), (PLAN3, 1, None, 0))):
            self.setUp()
            self.swap(*lines)
            self.assertEqual(self.s.said()[0], ("Unit returned", "A1"))

    def test_the_new_sale_comes_later(self):
        self.s.back(self.n, 0, key="x1")
        self.s.later()
        self.assertEqual(self.s.said(), [("Unit returned", "A1")])
        for i in range(3):
            self.s.later(hours=1)
            self.s.sale((LAPTOP, 1, [f"B{i}"]), (PLAN, 1, None, 0))      # the store sells on
            self.s.later()
        self.s.sale((LAPTOP, 1, ["A9"]), key="x1")
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "waits_for")[0], ("Covered", "A9", ""))

    def test_an_exchange_a_phone_sent_to_a_till(self):
        """The till books the new sale under a key of its own; the exchange's is in its reference."""
        r = self.s.back(self.n, 0, key="x1")
        self.s.later()
        self.s.later(hours=1)
        new = self.s.sale((LAPTOP, 1, ["A9"]))
        self.s.t[app.SALE][new][exw.REF] = "sent:x1"
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "changed_by"), [("Covered", "A9", r)])

    def test_exchanged_again_and_then_canceled(self):
        _r, new = self.swap((LAPTOP, 1, ["A9"]))
        r2 = self.s.back(new, 0, key="x2")
        third = self.s.sale((LAPTOP, 1, ["A10"]), key="x2")
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "moved_from", "changed_by"), [("Covered", "A10", "A9", r2)])

        def an_hour_on():
            self.s.now += datetime.timedelta(hours=1)
            self.s.sale((LAPTOP, 1, [f"B{self.s.seq}"]), (PLAN, 1, None, 0))
            self.s.later()
        an_hour_on()
        self.s.cancel(third)
        self.s.later()
        self.assertEqual(self.s.said()[0], ("Unit returned", "A9"))
        an_hour_on()
        self.s.cancel(r2)
        self.s.later()
        self.assertEqual(self.s.said()[0], ("Covered", "A9"))

    def test_the_new_unit_comes_back_and_then_the_plan(self):
        _r, new = self.swap((LAPTOP, 1, ["A9"]))
        self.s.back(new, 0)
        self.s.later()
        self.assertEqual(self.s.said(), [("Unit returned", "A9")])
        self.s.back(self.n, 1)
        self.s.later()
        self.assertEqual(self.s.recs("status"), [("Plan returned",)])

    def test_the_plan_with_the_unit_and_a_new_plan_on_the_new_one(self):
        self.s.back(self.n, 0, 1, key="x1")
        self.s.sale((LAPTOP, 1, ["A9"]), (PLAN, 1, None, 0), key="x1")
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "starts"), [("Plan returned", "A1", "2027-02-10"), ("Covered", "A9", "2027-03-12")])


class ChosenTest(unittest.TestCase):
    """A person types the serial number."""

    def setUp(self):
        self.s = Standin().begin()

    def ask(self, number):
        self.s.type_in(self.s.recs()[0], number)
        self.s.later()
        return self.s.recs("status", "serial_no")[0]

    def test_a_unit_on_the_same_sale(self):
        self.s.sale((LAPTOP, 1, ["A1"]), (PLAN3, 1))
        self.s.later()
        self.assertEqual(self.s.recs("starts"), [("",)])
        self.assertEqual(self.ask("A1"), ("Covered", "A1"))
        self.assertEqual(self.s.recs("starts", "covered_until", "item", "unit"), [("2028-02-11", "2031-02-11", LAPTOP, "A1")])      # now the maker's warranty is known

    def test_a_unit_bought_before_the_plan(self):
        self.s.sale((LAPTOP, 1, ["A1"]))
        self.s.posted("A1")
        self.s.now += datetime.timedelta(days=40)
        self.s.sale((PLAN, 1))
        self.s.later()
        self.assertEqual(self.ask("a1 "), ("Covered", "A1"))

    def test_a_unit_sold_today_whose_stock_is_not_booked_yet(self):
        self.s.sale((PLAN, 1))
        self.s.sale((LAPTOP, 1, ["A1"]))
        self.s.later()
        self.assertEqual(self.ask("A1"), ("Covered", "A1"))

    def test_a_unit_the_back_office_sold(self):
        self.s.sale((PLAN, 1))
        self.s.t[app.SERIAL]["Z1"] = {"name": "Z1", "item_code": LAPTOP, "customer": None, "posting_date": None, "warranty_expiry_date": None}
        self.s.posted("Z1", expiry="2027-06-01")
        self.s.later()
        self.assertEqual(self.ask("Z1"), ("Covered", "Z1"))

    def test_a_unit_sold_to_nobody_by_name_is_taken_and_said(self):
        self.s.sale((PLAN, 1))
        self.s.sale((LAPTOP, 1, ["A7"]), customer="WALK-IN")
        self.s.posted("A7", "WALK-IN")
        self.s.later()
        self.assertEqual(self.ask("A7"), ("Covered", "A7"))
        self.assertEqual(self.s.recs("note")[0][0], exw.OTHERS)
        self.assertNotIn("WALK-IN", str(self.s.recs("note")))                          # another store's customer is not named

    def test_a_number_you_have_not_sold_is_said_once(self):
        n = self.s.sale((PLAN, 1))
        gone = self.s.sale((LAPTOP, 1, ["A7"]))
        self.s.back(gone, 0)
        self.s.t[app.SERIAL]["STOCK1"] = {"name": "STOCK1", "item_code": LAPTOP, "customer": None, "warranty_expiry_date": None}
        self.s.later()
        for wrong in ("A7", "STOCK1", "NOSUCH"):
            self.assertEqual(self.ask(wrong), ("Unit not known", ""))
            self.assertEqual(self.s.recs("note")[0][0], exw.NOT_SOLD.format(pick=wrong) + " " + exw.ALONE)
        self.assertEqual(self.s.later()["changed"], 0)
        self.s.touch(n)
        self.assertEqual(self.s.later()["changed"], 0)

    def test_a_number_typed_before_its_sale_arrives(self):
        """The till was offline: the number is refused at first, and taken once the sale is here, with nothing typed again."""
        self.s.sale((PLAN, 1))
        self.s.later()
        self.assertEqual(self.ask("A1"), ("Unit not known", ""))
        for _ in range(3):                                                              # past what a pass reads again anyway
            self.s.now += datetime.timedelta(hours=1)
            self.s.sale((PLAN, 1))
            self.s.later()
        self.s.now += datetime.timedelta(hours=1)
        self.s.sale((LAPTOP, 1, ["A1"]))
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no")[0], ("Covered", "A1"))

    def test_a_wrong_answer_is_corrected(self):
        """Both laptops are this customer's, so the app takes the wrong one too: the box stays, and the next answer stands."""
        self.s.sale((LAPTOP, 1, ["A1"]), (PHONE, 1, ["P1"]), (PLAN3, 1))
        self.s.later()
        self.assertEqual(self.ask("P1"), ("Covered", "P1"))
        self.assertEqual(self.s.recs("starts"), [("2027-02-10",)])                     # no maker's warranty on the phone
        self.s.now += datetime.timedelta(hours=1)
        self.s.sale((LAPTOP, 1, ["B1"]), (PLAN, 1, None, 0), customer="CUST-2")        # the store sells on
        self.assertEqual(self.s.later()["changed"], 0)
        self.assertEqual(self.ask("A1"), ("Covered", "A1"))
        self.assertEqual(self.s.recs("starts", "covered_until")[0], ("2028-02-11", "2031-02-11"))
        self.assertEqual(self.ask("NOSUCH"), ("Unit not known", ""))
        self.assertEqual(self.ask("A1"), ("Covered", "A1"))
        self.assertEqual(self.ask(""), ("Unit not known", ""))

    def test_the_chosen_unit_comes_back(self):
        a = self.s.sale((LAPTOP, 1, ["A1"]), (PLAN, 1))
        self.s.later()
        self.assertEqual(self.ask("A1"), ("Covered", "A1"))
        r = self.s.back(a, 0)
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "changed_by"), [("Unit returned", "A1", r)])
        self.assertTrue(self.s.recs("note")[0][0].startswith("The unit came back on"))
        self.s.sale((LAPTOP, 1, ["A2"]))
        self.assertEqual(self.ask("A2"), ("Covered", "A2"))

    def bought_long_ago(self, plan=PLAN3):
        """A laptop bought, then its plan forty days later by itself, and the manager's answer."""
        a = self.s.sale((LAPTOP, 1, ["A1"]))
        self.s.posted("A1")
        self.s.now += datetime.timedelta(days=40)
        p = self.s.sale((plan, 1))
        self.s.later()
        self.assertEqual(self.ask("A1"), ("Covered", "A1"))
        return a, p

    def test_the_chosen_unit_is_followed_after_the_close_too(self):
        a, _p = self.bought_long_ago()
        r = self.s.back(a, 0)
        self.s.later()
        self.s.posted("A1", None)                                                      # the close: it is back in stock
        self.s.touch(r)
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no"), [("Unit returned", "A1")])
        self.s.later(hours=1)

    def test_a_replacement_keeps_the_plans_dates(self):
        a, _p = self.bought_long_ago()
        was = self.s.recs("starts", "covered_until")
        self.s.now += datetime.timedelta(days=60)
        self.s.back(a, 0)
        self.s.sale((LAPTOP, 1, ["A2"]))
        self.s.later()
        self.assertEqual(self.ask("A2"), ("Covered", "A2"))
        self.assertEqual(self.s.recs("starts", "covered_until"), was)

    def test_the_chosen_unit_exchanged_slowly(self):
        a, _p = self.bought_long_ago()
        self.s.back(a, 0, key="x1")
        self.s.later()
        self.assertEqual(self.s.recs("status", "waits_for"), [("Unit returned", "x1")])
        self.s.sale((LAPTOP, 1, ["B1"]), (PLAN, 1, None, 0), customer="CUST-2")
        self.s.later(hours=1)
        self.s.sale((LAPTOP, 1, ["A2"]), key="x1")
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no", "waits_for")[0], ("Covered", "A2", ""))

    def test_a_plan_that_ended_keeps_the_unit_a_person_named(self):
        _a, p = self.bought_long_ago()
        r = self.s.back(p, 0)
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no"), [("Plan returned", "A1")])
        self.s.cancel(r)
        self.s.later()
        self.assertEqual(self.s.recs("status", "serial_no"), [("Covered", "A1")])


if __name__ == "__main__":
    unittest.main()
