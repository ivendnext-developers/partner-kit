"""What the goods of a till's order earn when they leave without the till, against the in-memory shop: each delivery note once, on
its own value and day, whatever is still owed; what comes back is taken back; an order that earned as a whole before 1.5.0 earns
nothing more; a site not updated yet (no *Read* on Delivery Note) keeps the figures it had. The documents carry what a bench and
a 26.12.0 site wrote. tests/canaries.py breaks each rule and expects a failure here."""

import json
import os
import random
import sys
import unittest
import urllib.parse
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service")]
import loyalty  # noqa: E402
import shop as shop_client  # noqa: E402
from fake_shop import shop  # noqa: E402

L, D, DN, PI = loyalty.LEDGER, Decimal, "Delivery Note", "POS Invoice"
DAY, NEXT = "2026-12-21", "2026-12-22"
A, B = ("a", 1, 100), ("b", 1, D("64.35"))                                 # (the order's line, quantity, amount with tax)


def lines(*what, sign=1, of="", so="SO1", name=""):
    """Each at 15% tax inside its amount, as the site splits it."""
    out, tax = [], []
    for ln, q, amount in what:
        net = (D(amount) / D("1.15")).quantize(D("0.01"))
        out.append({"name": f"{name}-{so}-{ln}", "pos_invoice_item": f"{of}-{ln}", "so_detail": f"{so}-{ln}", "against_sales_order": so, "item_code": ln.upper(),
                    "qty": sign * q, "stock_qty": sign * q, "amount": sign * D(amount), "net_amount": sign * net})
        tax.append({"item_row": out[-1]["name"], "amount": sign * (D(amount) - net)})
    return {"items": out, "item_wise_tax_details": tax, "grand_total": sign * sum((D(w[2]) for w in what), D(0))}


class Delivered(unittest.TestCase):
    def setUp(self):
        self.t, self.at = shop(), 0
        self.s = loyalty.Settings.load(self.t)

    def put(self, dt, name, **kw):
        self.at += 1
        return self.t.put(dt, name, **{**dict(customer="C1", docstatus=1, is_return=0, posting_date=DAY, creation=f"{DAY} 10:{self.at:02d}:00", modified=f"{DAY} 10:{self.at:02d}:00"), **kw})

    def order(self, name, *what, so="SO1", paid=50, **kw):
        self.put(PI, name, transaction_mode="Order", status="Open", paid_amount=paid, custom_sale_order_reference_number=so, **{**lines(*what, so=so, name=name), **kw})
        return loyalty.on_sale(self.t, self.s, name, DAY)

    def hand_over(self, name, order, *what, so="SO1", linked=True, note=True, paid=0):
        doc = self.put(PI, name, transaction_mode="Delivery", paid_amount=paid, custom_deliver_against=order, custom_sale_order_reference_number=so,
                       **lines(*what, of=order, so=so, name=name))
        for i in doc["items"]:
            i["so_detail"] = i["so_detail"] if linked else None
        if note:
            self.note(f"N-{name}", *what, so=so)
        return loyalty.on_sale(self.t, self.s, name, DAY)

    def note(self, name, *what, so="SO1", **kw):
        self.put(DN, name, **{**lines(*what, so=so, name=name), **kw})

    def desk_return(self, name, of, *what, so="SO1", **kw):
        self.put(DN, name, is_return=1, return_against=of, **{**lines(*what, sign=-1, so=so, name=name), **kw})

    def till_return(self, name, order, *what, so="SO1", mode="Sale Return"):
        self.put(PI, name, is_return=1, return_against=order, transaction_mode=mode, **lines(*what, sign=-1, of=order, so=so, name=name))
        return loyalty.on_sale(self.t, self.s, name, DAY)

    def daily(self, today=NEXT):
        return loyalty.earn_delivered(self.t, self.s, today)

    def rows(self):
        return list(self.t.db.get(L, {}).values())

    def stands(self, spend, cash):
        self.assertEqual(sum((D(str(r["sale_base"])) for r in self.rows()), D(0)), D(spend), self.rows())
        self.assertEqual(sum((D(str(r["amount"])) for r in self.rows() if r["status"] in ("Pending", "Credited")), D(0)), D(cash), self.rows())
        before = json.dumps(self.t.db.get(L), default=str, sort_keys=True)
        self.assertEqual(self.daily(), [])                                    # and the job again changes nothing
        for n in sorted(self.t.db[PI], key=lambda n: self.t.db[PI][n]["creation"]):
            loyalty.on_sale(self.t, self.s, n, DAY)
        self.assertEqual(json.dumps(self.t.db.get(L), default=str, sort_keys=True), before)

    # what is delivered earns, whatever is owed

    def test_a_deposit_delivered_in_desk_earns_though_the_order_never_closes(self):
        self.order("O1", ("a", 2, 200))
        self.assertEqual(self.daily(), [])
        self.note("N1", ("a", 2, 200), posting_date="2026-12-20")
        self.assertEqual(self.daily(), ["N1"])
        self.stands("200", "4.00")
        row = self.t.db[L]["Delivery Note:N1:earn"]
        self.assertEqual((row["posting_date"], row["credit_on"], row["against_sale"]), ("2026-12-20", "2027-01-04", "N1"))

    def test_a_customer_the_shop_refuses_to_save_earns_and_stops_nobody_else(self):
        for status in ("Open", "Closed"):                                         # by its note, or by the order iVendNext closed
            with self.subTest(status):
                self.setUp()
                real = self.t.update

                def update(dt, name, fields):
                    if dt == "Customer" and name == "C2":
                        raise loyalty.ShopError(417, "Could not find Territory: Old")
                    return real(dt, name, fields)
                self.t.update = update
                for n, cust in ((1, "C2"), (2, "C3")):                             # neither is a member yet
                    self.t.put("Customer", cust, customer_group="Individual")
                    self.order(f"O{n}", ("a", 2, 200), so=f"SO{n}", customer=cust, modified="2026-12-19 10:00:00")
                    self.t.db[PI][f"O{n}"]["status"] = status
                    if status == "Open":
                        self.note(f"N{n}", ("a", 2, 200), so=f"SO{n}", customer=cust)
                self.assertEqual(len(self.daily()), 2)
                self.assertEqual(sorted((r["customer"], r["amount"]) for r in self.rows()), [("C2", 4.0), ("C3", 4.0)])
                self.assertEqual(self.t.db["Customer"]["C3"]["customer_group"], "PP LYL Bronze")
        self.t.update = lambda *a: (_ for _ in ()).throw(loyalty.ShopError(0, "unreachable"))
        self.t.put("Customer", "C4", customer_group="Individual")
        with self.assertRaises(loyalty.ShopError):                                 # a site that does not answer: tried again, not passed over
            loyalty.enrol(self.t, self.s, "C4", DAY)

    def test_an_order_paid_off_and_closed_later_earns_nothing_more(self):
        self.order("O1", ("a", 2, 200))
        self.note("N1", ("a", 2, 200))
        self.daily()
        self.t.db[PI]["O1"].update(status="Closed")
        self.assertEqual(self.daily("2026-12-23"), [])
        self.stands("200", "4.00")

    def test_an_order_delivered_long_ago_and_paid_off_at_the_till_now_still_earns(self):
        self.order("O1", ("a", 2, 200))
        self.note("N1", ("a", 2, 200), modified="2026-11-01 10:00:00", posting_date="2026-11-01")
        self.assertEqual(self.daily(), [])
        self.t.db[PI]["O1"].update(status="Closed")
        self.assertEqual(self.daily("2026-12-23"), ["N1"])
        self.assertEqual(self.t.db[L]["Delivery Note:N1:earn"]["posting_date"], "2026-11-01")

    def test_the_till_hands_over_one_part_and_the_back_office_the_other(self):
        for first in ("till", "desk"):
            with self.subTest(first):
                self.setUp()
                self.order("O1", A, B)
                if first == "till":
                    self.hand_over("D1", "O1", A, paid=50)
                    self.note("N1", B)
                else:
                    self.note("N1", B)
                    self.daily()
                    self.hand_over("D1", "O1", A, paid=50)
                self.daily()
                self.stands("164.35", "3.29")                                 # 2.00 and 1.29

    def test_one_line_split_between_them(self):
        self.order("O1", ("a", 3, 300))
        self.note("N1", ("a", 1, 100))
        self.daily()
        self.hand_over("D1", "O1", ("a", 2, 200), paid=250)
        self.daily()
        self.stands("300", "6.00")

    def test_a_hand_over_whose_lines_name_no_line_of_the_order_counts_once(self):
        self.order("O1", A, B)
        self.hand_over("D1", "O1", A, linked=False, paid=50)
        self.note("N1", B)
        self.daily()
        self.stands("164.35", "3.29")

    def test_the_till_alone_and_a_changed_order(self):
        self.order("O1", ("a", 2, 200))
        self.order("O2", ("a", 3, 300), paid=0, custom_pos_recall_reference="O1")
        self.hand_over("D1", "O2", ("a", 3, 300), paid=250)
        self.assertEqual(self.daily(), [])
        self.stands("300", "6.00")

    def test_a_changed_order_delivered_in_desk(self):
        self.order("O1", ("a", 2, 200))
        self.order("O2", ("a", 3, 300), paid=0, custom_pos_recall_reference="O1")
        self.note("N1", ("a", 3, 300))
        self.daily()
        self.stands("300", "6.00")

    def test_two_orders_on_one_note_and_a_line_that_is_no_tills(self):
        self.order("O1", A)
        self.order("O2", B, so="SO2")
        self.note("N1", A)
        n, other, web = self.t.db[DN]["N1"], lines(B, so="SO2", name="N1"), lines(("w", 1, 500), so="WEB", name="N1")
        for x in (other, web):
            n["items"] += x["items"]
            n["item_wise_tax_details"] += x["item_wise_tax_details"]
            n["grand_total"] += x["grand_total"]
        self.daily()
        self.stands("164.35", "3.29")

    def test_lines_with_different_taxes_each_carry_their_own(self):
        self.order("O1", ("a", 1, 100), ("b", 1, 100))
        self.hand_over("D1", "O1", ("b", 1, 100), note=False, paid=50)
        self.note("N1", ("a", 1, 100), ("b", 1, 100))                         # one note for both: the till's part is taken out
        n = self.t.db[DN]["N1"]
        n["items"][0].update(net_amount=D(100))                               # a: no tax; b: 13.04 of 100
        n["item_wise_tax_details"][0]["amount"] = D(0)
        self.daily()
        self.stands("200", "4.00")

    def test_a_note_in_a_currency_of_its_own(self):
        self.order("O1", A, B)
        self.hand_over("D1", "O1", B, note=False, paid=50)
        self.note("N1", A, B, conversion_rate=4)
        self.t.db[DN]["N1"]["items"][0].update(net_amount=D(100))             # a: no tax; b: 8.39 of 64.35
        self.t.db[DN]["N1"]["item_wise_tax_details"][0]["amount"] = D(0)
        for r in self.t.db[DN]["N1"]["item_wise_tax_details"]:
            r["amount"] *= 4                                                  # the site keeps this table in the company's currency
        self.daily()
        self.stands("164.35", "3.29")

    def test_the_orders_tender_discount_is_left_out_of_the_cash_back_as_at_the_till(self):
        self.order("O1", ("a", 2, 200), paid=180, custom_tender_discount_amount=20)
        self.note("N1", ("a", 1, 100))
        self.daily()
        self.stands("100", "1.80")

    def test_member_cash_on_the_order_earns_nothing_and_counts_in_the_years_spend(self):
        self.s.wallet_mode = "Member cash"
        self.order("O1", ("a", 2, 200), payments=[{"mode_of_payment": "Member cash", "amount": 10}])
        self.note("N1", ("a", 2, 200))
        self.daily()
        self.stands("200", "0")

    def test_a_walk_in_and_an_order_no_till_took(self):
        self.order("O1", A, customer="Walk-in — Demo Retail")
        self.note("N1", A, customer="Walk-in — Demo Retail")
        self.note("N2", A, so="WEB")
        self.assertEqual(self.daily(), [])
        self.assertNotIn(L, self.t.db)

    def test_goods_delivered_before_the_app_was_installed_earn_nothing(self):
        self.t.db["PP LYL Settings"]["Default"]["creation"] = f"{DAY} 08:00:00.123456"
        self.s = loyalty.Settings.load(self.t)
        self.order("O1", A)
        self.order("O2", B, so="SO2")
        self.note("N1", A, posting_date="2026-12-20")
        self.note("N2", B, so="SO2")
        self.assertEqual(self.daily(), ["N2"])

    # what is undone, or brought back

    def test_a_note_canceled_and_the_goods_delivered_again(self):
        self.order("O1", ("a", 2, 200))
        self.note("N1", ("a", 2, 200))
        self.daily()
        self.t.db[DN]["N1"].update(docstatus=2)
        self.daily()
        self.stands("0", "0")
        self.note("N2", ("a", 2, 200))
        self.daily()
        self.stands("200", "4.00")

    def test_a_return_in_desk_before_or_after_the_note_earned_and_after_the_credit(self):
        for when in ("before", "after", "credited"):
            with self.subTest(when):
                self.setUp()
                self.order("O1", ("a", 2, 200))
                self.note("N1", ("a", 2, 200))
                if when != "before":
                    self.daily()
                if when == "credited":
                    loyalty.credit_due(self.t, self.s, "2027-01-20")
                self.desk_return("R1", "N1", ("a", 1, 100))
                self.daily()
                self.stands("100", "2.00")
                self.desk_return("R2", "N1", ("a", 1, 100))
                self.daily()
                self.stands("0", "0")

    def test_a_return_corrected_the_next_day(self):
        """A Desk return booked for the wrong quantity, read that night, then canceled and booked again, or canceled with its note."""
        for wrong, right in ((1, 2), (2, 1), (1, None)):
            with self.subTest(wrong=wrong, right=right):
                self.setUp()
                self.order("O1", ("a", 2, 200))
                self.note("N1", ("a", 2, 200))
                self.desk_return("R1", "N1", ("a", wrong, 100 * wrong))
                self.daily()
                self.t.db[DN]["R1"].update(docstatus=2)
                if right:
                    self.desk_return("R2", "N1", ("a", right, 100 * right))
                    self.daily()
                    self.stands(200 - 100 * right, D(4 - 2 * right))
                else:
                    self.t.db[DN]["N1"].update(docstatus=2)
                    self.daily()
                    self.stands("0", "0")

    def test_a_return_netted_before_the_credit_and_canceled_after_it(self):
        self.order("O1", ("a", 2, 200))
        self.note("N1", ("a", 2, 200))
        self.daily()
        self.desk_return("R1", "N1", ("a", 1, 100))
        self.daily()
        loyalty.credit_due(self.t, self.s, "2027-01-20")
        self.assertEqual(loyalty.balance(self.t, "C1"), (D("2.00"), D(0)))
        self.t.db[DN]["R1"].update(docstatus=2)
        self.daily()
        self.assertEqual(loyalty.balance(self.t, "C1"), (D("4.00"), D(0)))
        self.stands("200", "4.00")

    def test_a_return_at_the_till_takes_the_tills_own_goods_first(self):
        self.order("O1", ("a", 2, 200))
        self.hand_over("D1", "O1", ("a", 1, 100), paid=50)
        self.note("N1", ("a", 1, 100))
        self.daily()
        self.till_return("R1", "O1", ("a", 1, 100))
        self.desk_return("R2", "N1", ("a", 1, 100))
        self.daily()
        self.stands("0", "0")

    def test_the_night_stopped_between_the_note_and_the_tills_return(self):
        self.order("O1", ("a", 2, 200))
        self.hand_over("D1", "O1", ("a", 1, 100), paid=50)
        self.note("N1", ("a", 1, 100))
        self.till_return("R1", "O1", ("a", 2, 200))
        real, self.t.fail_after_insert = loyalty.on_return, L
        with self.assertRaises(SystemExit):                                   # the row is written, then the call ends
            self.daily()
        self.assertIs(loyalty.on_return, real)
        self.daily()
        self.stands("0", "0")

    def test_every_call_of_the_night_can_be_the_last_one(self):
        """The site stops answering at each call in turn: the next night ends where an unbroken one does."""
        def night(stop=None):
            self.setUp()
            self.order("O1", ("a", 2, 200))
            self.hand_over("D1", "O1", ("a", 1, 100), paid=50)
            self.note("N1", ("a", 1, 100))
            self.order("O2", ("a", 2, 200), so="SO2")
            self.note("N2", ("a", 2, 200), so="SO2")
            self.daily()
            self.desk_return("R2", "N2", ("a", 1, 100), so="SO2")
            self.till_return("R1", "O1", ("a", 1, 100))
            self.order("O3", A, B, so="SO3", paid=D("164.35"))
            self.earned_whole("O3", "164.35")
            self.order("O4", A, B, so="SO3", paid=0, custom_pos_recall_reference="O3")
            self.note("N3", A, B, so="SO3")
            self.t.db[DN]["N1"].update(docstatus=2)
            calls = [0]
            names = ("get", "list", "insert", "update")
            real = {n: getattr(self.t, n) for n in names}

            def counted(fn):
                def call(*a, **k):
                    calls[0] += 1
                    if calls[0] == stop:
                        raise shop_client.ShopError(0, "unreachable")
                    return fn(*a, **k)
                return call
            for n in names:
                setattr(self.t, n, counted(real[n]))
            try:
                self.daily()
            except shop_client.ShopError:
                pass
            for n in names:
                setattr(self.t, n, real[n])
            self.daily("2026-12-23")
            return calls[0], sorted((r["source_key"], D(str(r["amount"])), D(str(r["sale_base"])), r["status"]) for r in self.rows())
        n, right = night()
        self.assertGreater(n, 25)
        for stop in range(1, n + 1):
            with self.subTest(stop=stop):
                self.assertEqual(night(stop)[1], right)

    def test_any_sequence_stands_at_the_count_of_what_the_customer_holds(self):
        """Random orders of one line split between the till and the back office, with returns and cancellations of both, nights
        and credits, against a count kept beside them."""
        for seed in range(1500):
            rnd = random.Random(seed)
            self.setUp()
            ordered = {"a": rnd.randint(1, 3), "b": rnd.randint(1, 3)}
            self.order("O1", *[(ln, q, 100 * q) for ln, q in ordered.items()])
            notes, backs, till, taken, said = {}, {}, {"a": 0, "b": 0}, {"a": 0, "b": 0}, []

            def stays(note):
                return notes[note][1] - sum(q for n, q in backs.values() if n == note)
            for step in range(rnd.randint(3, 9)):
                ln, do = rnd.choice("ab"), rnd.choice(["till", "note", "back", "till back", "cancel note", "cancel back", "night", "night", "credit"])
                waits = ordered[ln] - till[ln] - sum(q for of, q in notes.values() if of == ln)
                if do == "till" and waits > 0 and not taken[ln]:
                    q = rnd.randint(1, waits)
                    till[ln] += q
                    self.hand_over(f"D{step}", "O1", (ln, q, 100 * q), paid=50)
                elif do == "note" and waits > 0:
                    notes[f"N{step}"] = ln, rnd.randint(1, waits)
                    self.note(f"N{step}", (ln, notes[f"N{step}"][1], 100 * notes[f"N{step}"][1]))
                elif do == "back" and [n for n in notes if stays(n)]:
                    n = rnd.choice([n for n in notes if stays(n)])
                    backs[f"R{step}"] = n, rnd.randint(1, stays(n))
                    self.desk_return(f"R{step}", n, (notes[n][0], backs[f"R{step}"][1], 100 * backs[f"R{step}"][1]))
                elif do == "till back" and till[ln] > taken[ln]:
                    q = rnd.randint(1, till[ln] - taken[ln])
                    taken[ln] += q
                    self.till_return(f"T{step}", "O1", (ln, q, 100 * q))
                elif do == "cancel note" and [n for n in notes if stays(n) == notes[n][1]]:
                    n = rnd.choice([n for n in notes if stays(n) == notes[n][1]])
                    self.t.db[DN][n]["docstatus"] = 2
                    del notes[n]
                elif do == "cancel back" and backs:
                    n = rnd.choice(list(backs))
                    self.t.db[DN][n]["docstatus"] = 2
                    del backs[n]
                elif do == "night":
                    self.daily()
                elif do == "credit":
                    loyalty.credit_due(self.t, self.s, "2027-02-01")
                said.append(do)
            self.daily()
            held = sum(till.values()) - sum(taken.values()) + sum(stays(n) for n in notes)
            spend = sum((D(str(r["sale_base"])) for r in self.rows()), D(0))
            cash = sum((D(str(r["amount"])) for r in self.rows() if r["status"] in ("Pending", "Credited")), D(0))
            self.assertEqual((spend, cash), (D(100 * held), D(2 * held)), (seed, said, self.rows()))

    def test_a_return_booked_by_mistake_and_canceled_gives_nothing_back(self):
        for credited in (False, True):
            with self.subTest(credited=credited):
                self.setUp()
                self.order("O1", ("a", 2, 200))
                self.note("N1", ("a", 2, 200))
                self.daily()
                if credited:
                    loyalty.credit_due(self.t, self.s, "2027-01-20")
                self.desk_return("R1", "N1", ("a", 1, 100))
                self.daily()
                self.stands("100", "2.00")
                self.t.db[DN]["R1"].update(docstatus=2)
                self.daily()
                self.stands("200", "4.00")

    def test_goods_the_till_handed_over_and_the_back_office_took_back_leave_the_notes_of_others_alone(self):
        self.order("O1", A, B)
        self.hand_over("D1", "O1", A, paid=50)
        self.note("N1", B)
        self.desk_return("R1", "N-D1", A)
        self.daily()
        self.stands("164.35", "3.29")                                         # as before 1.5.0: the till's part reads the till

    def test_goods_of_both_brought_back_to_the_till(self):
        for read in ("before", "after"):                                      # the return's event, before the note earned or after
            with self.subTest(read):
                self.setUp()
                self.order("O1", ("a", 2, 200))
                self.hand_over("D1", "O1", ("a", 1, 100), paid=50)
                self.note("N1", ("a", 1, 100))
                if read == "after":
                    self.daily()
                self.till_return("R1", "O1", ("a", 1, 100))
                self.daily()
                self.stands("100", "2.00")
                self.till_return("R2", "O1", ("a", 1, 100))
                self.daily()
                self.stands("0", "0")

    def test_goods_sold_by_the_box_are_counted_in_the_stock_unit(self):
        """A box of six: the till's lines say 1 in ``qty`` and 6 in ``stock_qty``, the delivery note's 6."""
        def boxes(name):
            for i in self.t.db[PI][name]["items"]:
                i["qty"] = i["stock_qty"] / 6
        self.order("O1", ("a", 18, 180))
        self.hand_over("D1", "O1", ("a", 12, 120), paid=70)
        self.note("N1", ("a", 6, 60))
        for name in ("O1", "D1"):
            boxes(name)
        self.daily()
        for n, (name, six, spend, cash) in enumerate((("R1", 1, "120", "2.40"), ("R2", 2, "0", "0"))):
            self.put(PI, name, is_return=1, return_against="O1", transaction_mode="Sale Return", **lines(("a", 6 * six, 60 * six), sign=-1, of="O1", name=name))
            boxes(name)
            loyalty.on_sale(self.t, self.s, name, DAY)
            self.stands(spend, cash)

    def test_a_return_at_the_till_is_not_shared_with_goods_delivered_after_it(self):
        self.order("O1", ("a", 2, 200))
        self.hand_over("D1", "O1", ("a", 1, 100), paid=50)
        self.till_return("R1", "O1", ("a", 1, 100))
        self.note("N1", ("a", 1, 100))
        self.daily()
        self.stands("100", "2.00")
        self.assertEqual({r["against_sale"] for r in self.rows() if r["entry_type"] == "Return"}, {"D1"})
        self.setUp()
        self.order("O1", ("a", 3, 300))
        self.hand_over("D1", "O1", ("a", 1, 100), paid=50)
        self.note("N1", ("a", 1, 100))
        self.till_return("R1", "O1", ("a", 2, 200))
        self.note("N2", ("a", 1, 100))
        self.daily()
        self.stands("100", "2.00")
        self.assertEqual({r["against_sale"] for r in self.rows() if r["entry_type"] == "Return"}, {"D1", "N1"})

    def test_the_rest_of_the_order_canceled_at_the_till(self):
        self.order("O1", A, B)
        self.note("N1", A)
        self.till_return("X1", "O1", B, mode="Order")
        self.daily()
        self.stands("100", "2.00")

    # a site that was on an earlier version

    def earned_whole(self, order, value, day=DAY):
        """The row 1.4.0's daily job (and, before it, an order with money on it) wrote on the order itself."""
        self.t.insert({"doctype": L, "source_key": f"{PI}:{order}:earn", "customer": "C1", "entry_type": "Earn", "status": "Pending", "amount": D(value) * 2 / 100,
                       "earned_amount": D(value) * 2 / 100, "sale_base": D(value), "against_sale": order, "posting_date": day, "credit_on": "2027-01-05"})

    def test_an_order_that_earned_before_the_update_earns_nothing_more(self):
        self.order("O1", ("a", 2, 200), paid=200)
        self.note("N1", ("a", 2, 200))
        self.earned_whole("O1", 200)
        self.assertEqual(self.daily(), [])
        self.stands("200", "4.00")
        self.t.db[DN]["N1"].update(docstatus=2)                               # delivered again: still once
        self.note("N2", ("a", 2, 200))
        self.daily()
        self.stands("200", "4.00")
        self.desk_return("R1", "N2", ("a", 1, 100))                           # and its later return comes off that row
        self.daily()
        self.stands("100", "2.00")
        self.t.db[DN]["R1"].update(docstatus=2)                               # canceled: the row is whole again
        self.daily()
        self.stands("200", "4.00")

    def test_the_row_that_takes_a_replaced_orders_earning_back_has_the_nights_own_date(self):
        self.order("O1", ("a", 2, 200))
        self.earned_whole("O1", 200)
        self.order("O2", ("a", 3, 300), paid=0, custom_pos_recall_reference="O1")
        self.note("N1", ("a", 3, 300))
        self.order("O3", A, so="SO3")
        self.note("N3", A, so="SO3", posting_date="2025-01-05")
        self.daily()
        self.assertEqual(self.t.db[L]["POS Invoice:O1:cancel"]["posting_date"], NEXT)

    def test_what_a_replaced_order_earned_goes_back_and_what_a_canceled_one_had_delivered_earns(self):
        self.order("O1", ("a", 2, 200))
        self.earned_whole("O1", 200)
        self.order("O2", ("a", 3, 300), paid=0, custom_pos_recall_reference="O1")
        self.note("N1", ("a", 3, 300))
        self.daily()
        self.stands("300", "6.00")
        self.setUp()
        self.order("O1", A, B, paid=D("164.35"))
        self.earned_whole("O1", "164.35")
        self.note("N1", A)
        self.till_return("X1", "O1", B, mode="Order")                         # the order gives its own back, the delivered part earns
        self.stands("100", "2.00")

    def test_the_tills_last_visit_gives_back_what_the_order_held_and_the_note_earns(self):
        self.order("O1", A, B, paid=D("164.35"))
        self.earned_whole("O1", "164.35")
        self.note("N1", A)
        self.assertEqual(self.daily(), [])
        self.hand_over("D1", "O1", B)
        self.stands("164.35", "3.29")

    def test_a_return_read_before_the_update_is_not_taken_twice(self):
        self.order("O1", ("a", 2, 200))
        self.hand_over("D1", "O1", ("a", 1, 100), paid=50)
        self.note("N1", ("a", 1, 100))
        self.t.refused.add(DN)
        self.till_return("R1", "O1", ("a", 1, 100))
        self.assertEqual(self.daily(), [])
        self.t.refused.clear()
        self.daily()
        self.stands("100", "2.00")

    def test_a_site_not_updated_keeps_the_figures_it_had(self):
        self.t.refused.add(DN)
        self.order("O1", ("a", 2, 200), paid=200)
        self.note("N1", ("a", 2, 200))
        self.t.db[PI]["O1"].update(status="Closed")
        self.order("O2", A, B, so="SO2")
        self.hand_over("D2", "O2", A, so="SO2", paid=50)
        self.note("N2", B, so="SO2")
        self.assertEqual(self.daily("2026-12-23"), ["O1"])
        self.till_return("R1", "O2", A, so="SO2")
        self.assertEqual(sum((D(str(r["sale_base"])) for r in self.rows()), D(0)), D(200))
        self.t.refused.clear()                                                # updated: what it missed, and nothing else
        self.assertEqual(self.daily("2026-12-24"), ["N2"])
        self.assertEqual(sum((D(str(r["sale_base"])) for r in self.rows()), D(0)), D("264.35"))

    def test_an_order_delivered_by_an_invoice_that_moves_the_stock_earns_once_it_closes(self):
        self.order("O1", ("a", 2, 200))
        self.assertEqual(self.daily("2026-12-23"), [])
        self.t.db[PI]["O1"].update(status="Closed")
        self.assertEqual(self.daily("2026-12-23"), ["O1"])
        self.stands("200", "4.00")

    def test_the_chains_own_loyalty_system_hears_a_row_it_missed_the_next_night(self):
        heard, down = [], [True]
        self.s.loyalty_api = "https://loyalty.chain.example"

        class Theirs:
            def post_earned(self, customer, ref, value, earned, currency, idem):
                if down[0]:
                    raise ConnectionError("down")
                heard.append((ref, value, earned, idem))
        real, loyalty.outside.of = loyalty.outside.of, lambda s: Theirs()
        self.addCleanup(setattr, loyalty.outside, "of", real)
        self.order("O1", ("a", 2, 200))
        self.note("N1", ("a", 2, 200))
        with self.assertRaises(ConnectionError):
            self.daily()
        down[0] = False
        self.daily()
        self.assertEqual(heard, [("N1", "200.00", "4.00", "Delivery Note:N1:earn")])
        self.desk_return("R1", "N1", ("a", 1, 100))
        self.daily()
        self.t.db[DN]["R1"].update(docstatus=2)
        self.daily()
        self.assertEqual([h[2] for h in heard if h[0] == "R1"], ["-2.00", "2.00"])

    def test_any_other_refusal_stops_the_job_and_writes_nothing(self):
        self.order("O1", ("a", 2, 200))
        self.note("N1", ("a", 2, 200))
        real = self.t.list

        def listed(dt, *a, **k):
            if dt == DN:
                raise shop_client.ShopError(500, "down")
            return real(dt, *a, **k)
        self.t.list = listed
        with self.assertRaises(shop_client.ShopError):
            self.daily()
        self.assertNotIn(L, self.t.db)

    # the reads

    def test_a_busy_week_stays_under_the_sites_request_line_and_reads_each_note_once(self):
        for i in range(180):
            self.order(f"ACC-PSINV-2026-{i:05d}", ("a", 1, 10), so=f"SAL-ORD-2026-{i:05d}")
            self.note(f"MAT-DN-2026-{i:05d}", ("a", 1, 10), so=f"SAL-ORD-2026-{i:05d}")
            self.t.db[PI][f"ACC-PSINV-2026-{i:05d}"].update(status="Closed")
        sizes, real, got, asked = [], self.t.list, [], set()

        def listed(dt, filters=None, fields=("name",), order_by="creation asc", limit=0):
            q = urllib.parse.urlencode({"filters": json.dumps(filters or []), "fields": json.dumps(list(fields)), "order_by": order_by, "limit_page_length": limit})
            sizes.append(len("GET " + shop_client.Shop._q(dt) + "?" + q + " HTTP/1.1"))
            rows = real(dt, filters, fields, order_by, limit)
            if dt == DN:
                asked.update(fields)
                got.extend(r["name"] for r in rows if "grand_total" in fields)
            return rows
        self.t.list, real_get = listed, self.t.get
        self.t.get = lambda dt, name: self.assertNotEqual(dt, DN, "a note read whole brings the customer's address") or real_get(dt, name)
        self.assertEqual(len(self.daily("2026-12-23")), 180)
        self.assertLess(max(sizes), 4094)
        self.assertEqual((len(got), len(set(got))), (180, 180))
        self.assertEqual({f.split(" as ")[0] for f in asked}, {
            "name", "docstatus", "creation", "posting_date", "is_return", "return_against", "customer", "grand_total", "conversion_rate", "items.name", "items.against_sales_order",
            "items.so_detail", "items.item_code", "items.stock_qty", "items.net_amount", "item_wise_tax_details.item_row", "item_wise_tax_details.amount"})
        got.clear()
        self.assertEqual(self.daily("2026-12-24"), [])                        # the next night reads the lists alone
        self.assertEqual(got, [])


if __name__ == "__main__":
    unittest.main()
