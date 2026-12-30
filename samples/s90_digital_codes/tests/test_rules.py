"""S90's rules, with nothing asked of a site: the till's call, which batch sells, what prints, a damaged load, the night's check.

    python3 -m unittest discover -s samples/s90_digital_codes/tests -p 'test_*.py'
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import digital_codes as dc  # noqa: E402

CALL = {"context": {"v": 1, "point": "fulfil", "call": "issue", "idempotency_key": "POS-1:row1", "invoice": "POS-1", "store": "Mall", "pos_profile": "T1", "company": "C",
                    "lang": "en", "currency": "AED", "currency_exponent": 2, "customer": "CUST-1",
                    "line": {"item_code": "TOPUP", "item_group": "G", "uom": "Nos", "face_minor": 5000, "amount_minor": 4500}}}
BATCH = {"name": "100001", "creation": "2026-12-01", "face_value": 50, "currency": "AED", "code_length": 6, "stop_selling": 0, "looked_until": "2026-12-01"}


def batch(**k):
    return {**BATCH, **k}


class CallTest(unittest.TestCase):
    def test_what_is_read_of_the_call_and_the_customer_is_not(self):
        got = dc.read(CALL)
        self.assertEqual((got["key"], got["sale"], got["line"], got["store"], got["item"], got["face_value"], got["amount"]), ("POS-1:row1", "POS-1", "row1", "Mall", "TOPUP", 50.0, 45.0))
        self.assertNotIn("CUST-1", str(got))

    def test_a_call_that_is_not_whole_is_refused(self):
        for wrong in ({}, {"context": 1}, {"context": {**CALL["context"], "call": "gift"}}, {"context": {**CALL["context"], "idempotency_key": ""}},
                      {"context": {**CALL["context"], "line": {"item_code": "TOPUP"}}}, {"context": {**CALL["context"], "idempotency_key": "x" * 141}}):
            with self.assertRaises(ValueError):
                dc.read(wrong)

    def test_a_cancel_needs_no_line(self):
        self.assertEqual(dc.read({"context": {"call": "void", "idempotency_key": "POS-1:row1", "ref": "", "invoice": "POS-1"}}), {"call": "void", "key": "POS-1:row1", "ref": False, "sale": "POS-1"})

    def test_the_words_the_till_puts_round_ours(self):
        for reason in (dc.NONE_LEFT, dc.NOT_FACE, dc.WAS_CANCELLED):        # "... could not issue <item>: <reason>. Refund this line."
            self.assertFalse("." in reason or "refund" in reason.lower())
        for said in (dc.BLOCK_FIRST, dc.CANNOT_BLOCK, dc.ON_ITS_WAY):
            self.assertLessEqual(len(said), 140)
            self.assertNotIn("Cancel code", said)                           # release 27.1.0 gives the till's button another name


class BatchTest(unittest.TestCase):
    def test_a_code_goes_only_to_a_line_at_its_face_value_in_its_money(self):
        line = dc.read(CALL)
        self.assertTrue(dc.is_face(batch(), line))
        self.assertTrue(dc.is_face(batch(face_value="50.0"), line))
        self.assertFalse(dc.is_face(batch(face_value=55), line))
        self.assertFalse(dc.is_face(batch(currency="USD"), line))
        self.assertTrue(dc.is_face(batch(face_value=1.125, currency="KWD"), {"currency": "KWD", "exponent": 3, "face_minor": 1125}))
        self.assertTrue(dc.is_face(batch(face_value=19.99), {"currency": "AED", "exponent": 2, "face_minor": 1999}))

    def test_the_earliest_use_by_date_sells_first_and_a_batch_with_none_last(self):
        got = dc.in_order([batch(name="none"), batch(name="late", use_by="2027-06-01"), batch(name="old", creation="2026-01-01"), batch(name="soon", use_by="2026-12-24"),
                           batch(name="past", use_by="2026-12-23"), batch(name="stopped", stop_selling=1, use_by="2026-12-24"), batch(name="new", looked_until=None, use_by="2026-12-24")], "2026-12-24")
        self.assertEqual([b["name"] for b in got], ["soon", "late", "old", "none"])

    def test_what_prints(self):
        code = {"name": "abc", "code": "123456", "serial": "S1"}
        got = dc.answer(code, batch(use_by="2027-06-01", how_1="Dial *1#", how_2="a <b>", how_3="x" * 49))
        self.assertEqual(got, {"verdict": "issued", "ref": "abc", "lines": ["123456", "Serial S1", "Use by 2027-06-01", "Dial *1#"]})
        self.assertEqual(dc.answer({"name": "abc", "code": "123456"}, batch())["lines"], ["123456"])

    def test_a_line_the_till_would_not_print_is_left_out(self):
        self.assertEqual([dc.plain(x) for x in (" ok ", "", None, "a\nb", "\u202eabc", "a>b", "Enjoy \U0001F389", "x" * 48, "x" * 49)], ["ok", "", "", "", "", "", "Enjoy \U0001F389", "x" * 48, ""])

    def test_a_code_the_till_would_not_print_is_not_sold(self):
        self.assertTrue(dc.right_length({"code": "123456"}, batch()))
        for bad in ("12345", "1234567", "12\u202e456"):
            self.assertFalse(dc.right_length({"code": bad}, batch()))


class LoadTest(unittest.TestCase):
    def test_a_good_load(self):
        self.assertEqual(dc.look(["123456", "000001"], 6), "")
        self.assertEqual(dc.look([], 6), "")
        self.assertEqual(dc.look(["1204E6789012"], 12), "")                                     # a vendor's own letters
        self.assertEqual(dc.look(["4" * 15 + str(n % 10) for n in range(12)], 16), "")           # one in ten ends in 0
        self.assertEqual(dc.look(["1234567890123450"] * 9, 16), "")                              # too few to tell

    def test_each_damage_says_what_to_do(self):
        self.assertIn("None of the 2 codes looked at has 7 characters", dc.look(["123456", "123457"], 7))
        self.assertIn("correct Code length", dc.look(["123456"], 7))
        self.assertIn("1 of the 3 codes", dc.look(["123456", "12345", "123457"], 6))
        self.assertIn("ends in 0", dc.look(["123456789012345" + "0"] * 10, 16))
        self.assertIn("shortened", dc.look(["1E+11", "123456"], 6))
        self.assertIn("shortened", dc.look(["1,23457E+11"], 11))
        for says in (dc.look(["123456"], 7), dc.look(["12345", "123456"], 6), dc.look(["1E+11"], 5)):
            self.assertTrue("untick Stop selling" in says and "code column as text" in says)


class CountTest(unittest.TestCase):
    def test_six_counts_and_what_may_sell(self):
        rows = [{"batch": "a", "item": "T", "status": s, "codes": n} for s, n in ((dc.AVAILABLE, 5), (dc.ISSUED, 2), (dc.CANCELLED, 1), (dc.SET_ASIDE, 1), (dc.REFUND_ASKED, 4))]
        rows += [{"batch": "stopped", "item": "T", "status": dc.AVAILABLE, "codes": 7}, {"batch": "gone", "item": "T", "status": dc.AVAILABLE, "codes": 1}, {"batch": "past", "item": "T", "status": dc.AVAILABLE, "codes": 3}]
        six, free = dc.counts(rows, {"a": batch(), "stopped": batch(stop_selling=1), "past": batch(use_by="2026-12-23")}, "2026-12-24")["T"]
        self.assertEqual((six, free), ({"left_now": 13, "given": 2, "refund_asked": 4, "cancelled": 1, "set_aside": 1, "expired": 3}, 5))

    def test_where_a_till_rings_another_price(self):
        self.assertEqual(dc.where([("Shop", "Mall", 50, "AED")], 50, "AED"), "")
        got = dc.where([("Shop", "Mall", 50, "AED"), ("Airport", "T1", 55, "AED"), ("Web", "W", 0, "AED"), ("US", "NY", 50, "USD")], 50, "AED")
        self.assertEqual(got.split("\n"), ["The codes' face value is 50.00 AED.", "Airport, T1: 55.00 AED", "US, NY: 50.00 USD", "Web, W: no price"])
        self.assertEqual(dc.where([("Shop", "Mall", 0.126, "KWD")], 0.125, "KWD").split("\n"), ["The codes' face value is 0.125 KWD.", "Shop, Mall: 0.126 KWD"])
        self.assertEqual(dc.where([(f"L{n:02d}", "S", 1, "AED") for n in range(14)], 50, "AED").split("\n")[-1], "and 4 more")


NOW = "2026-12-24 02:05:00"


class NightTest(unittest.TestCase):
    def line(self, n, **k):
        return {"invoice": f"POS-{n}", "line": f"r{n}", "item": "T", "day": "2026-12-22", "docstatus": 1, "is_return": 0, "creation": "2026-12-22 10:00:00", "amount": 50, "net": 50, "share": 0, "returned_line": None, **k}

    def sale(self, n, state=dc.ISSUED, **k):
        return {"line_key": f"POS-{n}:r{n}", "line": f"r{n}", "state": state, "digital_code": f"c{n}", "face_value": 50, "currency": "AED", "item": "T", "creation": "2026-12-22 10:00:01", **k}

    def check(self, lines, sales, codes=None, marks=None, unbooked=(), strays=(), since="2026-01-01 00:00:00"):
        by = {}
        for s in sales:
            by[s["line_key"]] = by[s["line"]] = s
        got = dc.day_check(lines, by, codes or {}, marks or {}, {"T": since}, list(unbooked), list(strays), NOW)
        return got.get(("T", "2026-12-22"))

    def test_a_day_that_agrees_has_no_record(self):
        d = self.check([self.line(1)], [self.sale(1)])
        self.assertEqual((d["sold_lines"], d["codes_given"], d["needs_look"], dc.worth_a_record(d)), (1, 1, 0, False))

    def test_a_line_sold_below_face_and_a_discount_on_the_whole_sale(self):
        d = self.check([self.line(1, amount=45, net=45), self.line(2, amount=50, net=39.13, share=4.35), self.line(3, amount=50, net=45, share=5)], [self.sale(1), self.sale(2), self.sale(3)])
        self.assertEqual((d["below_lines"], d["below_total"], d["currency"], d["needs_look"]), (3, 15.0, "AED", 1))

    def test_a_currency_of_three_places(self):
        d = self.check([self.line(1, amount=0.125, net=0.113, share=0.012)], [self.sale(1, face_value=0.125, currency="KWD")])
        self.assertEqual((d["below_total"], d["currency"]), (0.012, "KWD"))

    def test_a_line_with_no_code_after_a_day_is_named_and_one_of_tonight_is_not(self):
        d = self.check([self.line(1), self.line(2, creation="2026-12-23 23:50:00")], [self.sale(1, dc.CLAIMING)])
        self.assertEqual((d["lines_waiting"], d["what_differs"]), (2, "POS-1:r1: paid more than a day ago, with no code and no refusal."))

    def test_a_refused_line_is_counted_and_is_no_difference(self):
        d = self.check([self.line(1), self.line(2)], [self.sale(1, dc.REFUSED), self.sale(2, dc.CANCELLED, digital_code="")])
        self.assertEqual((d["lines_refused"], d["needs_look"], dc.worth_a_record(d)), (2, 0, True))

    def test_a_returned_line_whose_code_may_still_be_used(self):
        back = self.line(9, is_return=1, returned_line="r1", amount=-50)
        self.assertIn("POS-1:r1: returned", self.check([back], [self.sale(1)])["what_differs"])
        self.assertIn("POS-1:r1: returned", self.check([back], [self.sale(1, dc.CANCEL_ASKED)], marks={"c1": dc.NOT_BLOCKED})["what_differs"])
        self.assertEqual(self.check([back], [self.sale(1, dc.CANCEL_ASKED)], marks={"c1": dc.BLOCKED})["what_differs"], "")
        self.assertEqual(self.check([back], [self.sale(1, dc.CANCELLED)])["what_differs"], "")
        self.assertEqual(self.check([back], [self.sale(1, dc.REFUSED)])["what_differs"], "")

    def test_a_cancelled_sale_whose_code_may_still_be_used(self):
        self.assertIn("the sale was cancelled", self.check([self.line(1, docstatus=2)], [self.sale(1, dc.CANCEL_ASKED)])["what_differs"])
        self.assertIsNone(self.check([self.line(1, docstatus=2)], [self.sale(1, dc.CANCELLED)])["what_differs"] or None)

    def test_a_code_sale_with_no_line_and_a_code_no_code_sale_holds(self):
        d = self.check([], [], unbooked=[self.sale(4)], strays=[{"name": "c5", "item": "T", "line_key": "POS-5:r5", "issued_on": "2026-12-22 11:00:00"}])
        self.assertIn("POS-4:r4: given or asked for, and the sale has no such line.", d["what_differs"])
        self.assertIn("POS-5:r5: digital code c5", d["what_differs"])

    def test_a_sale_before_the_item_was_a_code_item_is_left_out(self):
        self.assertIsNone(self.check([self.line(1)], [], since="2026-12-22 11:00:00"))

    def test_a_cancelled_code_counts_as_given_and_not_as_sold_below(self):
        d = self.check([self.line(1, amount=45, net=45)], [self.sale(1, dc.CANCELLED)], codes={"c1": dc.CANCELLED})
        self.assertEqual((d["codes_given"], d["below_lines"]), (1, 0))

    def test_a_long_list_is_cut_and_says_so(self):
        d = self.check([self.line(n) for n in range(50)], [])
        self.assertEqual(d["what_differs"].split("\n")[-1], "and 10 more")


if __name__ == "__main__":
    unittest.main()
