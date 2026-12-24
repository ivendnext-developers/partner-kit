"""S50's Account buyers (``buyers.judge``, ``buyers.people_of``, ``buyers.tidy``): who is on the list, by name or number; the last day,
the largest sale, two rows alike; what is left out; and every sentence is plain text of 1 to 140 characters.

    python3 -m unittest discover -s samples/s50_required_sale_details/tests -p 'test_*.py'
"""

import datetime
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import buyers  # noqa: E402
from test_rules import context, line  # noqa: E402

DAY = datetime.date(2026, 12, 24)
ROWS = [{"customer": "CUST-1", "buyer": b, "number": n, "until": u, "largest_sale": m} for b, n, u, m in (
    ("Joana Perez", "1042", None, 0), ("  Ana   María López ", "0042", "", None), ("Old Hand", "501", "2026-12-23", 0), ("Last Day", "502", "2026-12-24", 0),
    ("Small Sale", "503", None, 12.49), ("Exact Sale", "504", None, 12.5), ("Twin Lee", "601", None, 0), ("TWIN LEE", "602", None, 0),
    ("محمد الأحمد", None, None, 0), ("Jose\u0301", "", None, 0))]
PEOPLE = buyers.people_of(ROWS, "CUST-1")


def judge(buyer=None, methods=("On Account",), people=PEOPLE, detail="Buyer", **kw):
    ctx = {**context(attrs={"Buyer": buyer} if buyer is not None else None), **kw}
    return buyers.judge(ctx, detail, people, buyers.on_account(ctx, methods), lambda: DAY)


def words(**kw):
    out = judge(**kw)
    assert out["verdict"] == "allow" and out["exclude_tenders"] == ["On Account"], out
    return out["reason"]


class Judge(unittest.TestCase):
    ALLOW = {"verdict": "allow"}

    def test_a_name_on_the_list_buys(self):
        for name in ("Joana Perez", " joana  PEREZ ", "Ana María López", "ANA MARÍA LÓPEZ", "محمد\u200f الأحمد", "José", "Jose\u0301"):
            self.assertEqual(judge(name), self.ALLOW, name)

    def test_nothing_near_is_taken(self):
        for name in ("Jo Perez", "Joana", "Joana Pérez", "Ana Maria López", "42", "104", "10422"):
            self.assertEqual(words(buyer=name), f"{name} is not on this account's list. Check the name or type their number, or take another payment.")

    def test_a_number_asks_the_cashier_to_compare_the_name(self):
        self.assertEqual(judge("1042"), {"verdict": "ask", "question": "1042 is Joana Perez on this account. Is that the name on their card?",
                                         "buttons": {"yes": "Yes, it is", "no": "No"}})
        self.assertIn("0042 is Ana María López", judge("0042")["question"])

    def test_nothing_typed_says_what_to_fill(self):
        for blank in (None, "", "  ", "\u200f", "\u200b \ufeff"):
            self.assertEqual(words(buyer=blank), "This account lists who may buy on it. Go back, fill Buyer in Sale details, and tap Checkout again.")
        self.assertIn("fill Buyer", words(buyer=None, sale_attributes=[{"name": "Project", "value": "Joana Perez"}]))   # another detail is not the buyer

    def test_the_last_day_is_the_last_day(self):
        self.assertEqual(judge("Last Day"), self.ALLOW)
        self.assertEqual(words(buyer="Old Hand"), "Old Hand could buy on this account until 23 Dec 2026. Take another payment, or ask your office.")
        self.assertIn("until 23 Dec 2026", words(buyer="501"))                    # by number too, and nothing is asked

    def test_the_largest_sale_counts_the_whole_total(self):
        self.assertEqual(judge("Exact Sale"), self.ALLOW)                          # 12.50 of 12.50
        self.assertEqual(words(buyer="Small Sale"), "Small Sale may buy up to AED 12.49 a sale on this account. This sale is AED 12.50. Take another payment.")
        self.assertIn("This sale is AED 25.00", words(buyer="Exact Sale", **{k: context(lines=[line(qty=2)])[k] for k in ("lines", "totals")}))
        self.assertEqual(judge("Exact Sale", currency_exponent=3), self.ALLOW)     # 1.250 in a currency of three decimals

    def test_two_rows_alike_stop_and_a_number_tells_them_apart(self):
        self.assertEqual(words(buyer="twin lee"), "Two rows on this account's list match twin lee. Take another payment, and ask your office to correct the list.")
        self.assertEqual(judge("601")["verdict"], "ask")

    def test_a_list_with_no_rows_lets_nobody_buy(self):
        self.assertIn("is not on this account's list", words(buyer="Joana Perez", people=[]))

    def test_every_on_account_method_this_till_offers_is_left_out_and_no_other(self):
        out = judge("Jo Perez", methods=("House account", "On Account", "Elsewhere account"), offered_tenders=["Cash", "House account", "On Account"])
        self.assertEqual(out["exclude_tenders"], ["House account", "On Account"])

    def test_with_nothing_else_offered_it_refuses_in_the_same_words(self):
        out = judge("Jo Perez", offered_tenders=["On Account"])
        self.assertEqual(out, {"verdict": "refuse", "reason": words(buyer="Jo Perez")})
        many = [f"Account {i}" for i in range(21)]
        self.assertEqual(judge("Jo Perez", methods=many, offered_tenders=["Cash", *many])["verdict"], "refuse")   # never a list cut short

    def test_every_sentence_is_plain_and_at_most_140(self):
        long, big = "N<b>" * 60, {"totals": {"grand_minor": 1234567890}}
        people = [{"buyer": long, "number": "7" * 140, "until": None, "largest": None}]
        said = [words(buyer=None, detail=long, sale_attributes=[]), words(buyer=long + "x", people=people), words(buyer=long, people=people * 2),
                words(buyer=long, people=[{**people[0], "until": datetime.date(2026, 9, 30)}]), words(buyer=long, people=[{**people[0], "largest": buyers.Decimal(10 ** 7)}], **big),
                judge("7" * 140, people=people)["question"]]
        for text in said:
            self.assertTrue(1 <= len(text) <= 140 and "<" not in text and ">" not in text, text)
        self.assertTrue(said[4].endswith("Take another payment."), said[4])       # amounts of tens of millions leave it whole


class People(unittest.TestCase):
    def test_another_customers_row_is_never_used(self):
        self.assertEqual([p["buyer"] for p in buyers.people_of([*ROWS[:1], {**ROWS[1], "customer": "CUST-2"}], "CUST-1")], ["Joana Perez"])

    def test_no_record_an_empty_one_and_a_row_with_no_name(self):
        self.assertIsNone(buyers.people_of([], "CUST-1"))
        self.assertIsNone(buyers.people_of([{"customer": "CUST-2", "buyer": "Joana Perez"}], "CUST-1"))
        self.assertEqual(buyers.people_of([{"customer": "CUST-1", "buyer": None}], "CUST-1"), [])

    def test_what_cannot_be_read_is_never_no_limit(self):
        for bad in (None, "x", [1], [{**ROWS[0], "until": "soon"}], [{**ROWS[0], "largest_sale": "a lot"}], [{**ROWS[0], "largest_sale": "nan"}]):
            with self.assertRaises(ValueError):
                buyers.people_of(bad, "CUST-1")

    def test_the_call_must_carry_the_methods_and_the_amount(self):
        buyers.check_context(context())
        for key, bad in (("offered_tenders", None), ("offered_tenders", [1]), ("totals", None), ("totals", {"grand_minor": 1.5}), ("currency_exponent", "2")):
            with self.assertRaises(ValueError):
                buyers.check_context({**context(), key: bad})


if __name__ == "__main__":
    unittest.main()
