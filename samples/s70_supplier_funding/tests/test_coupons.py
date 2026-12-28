"""S70's coupon results (0.7): the real service against a small till that answers the record API's own questions: a child table
joined to its sale, the filters, the sums and the groups. Every figure is worked out by hand in the test.

    python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'

A sale here is what the till wrote on the bench (24 Dec 2026): a coupon row for each line, its amount as text; a changed order
booked again with those rows copied as they were; a hand-over that carries them too; a return with none."""

import copy
import datetime
import itertools
import json
import os
import re
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import coupons  # noqa: E402
import spf  # noqa: E402
from test_service import CONF, Clock, body_for, signed  # noqa: E402

SECRET = "s70-coupon-secret"
TEN, ONCE = "WELCOME 10", "THANKS 10"        # a code anyone may use · one the till gives out, each with its serial number
A, B = "Gateway - R1", "Sandton - R1"
NOW = datetime.datetime(2026, 12, 10, 4, 0, tzinfo=datetime.timezone.utc).timestamp()
SALE, LINE, USED, GIVEN, LEDGER = "POS Invoice", "POS Invoice Item", "Transaction Coupon", "Coupon Detail", "Coupon Ledger"


class Till:
    """The retailer's site: the till's sales with their child tables, and the record API over them."""

    def __init__(self):
        self.sales, self.ledger, self.writes, self.reads, self.longest = {}, [], [], [], 0
        self.results = {"CPN-1": {"name": "CPN-1", "coupon": TEN, "from_date": "2026-11-01", "to_date": "2026-11-30", "modified": "1"}}
        self.records = {"OTHER": {"name": "OTHER"}, TEN: {"name": TEN, "description": "10% off", "is_serial_managed": 0}, ONCE: {"name": ONCE, "description": "Thanks", "is_serial_managed": 1}}
        self.companies, self.warehouses = [{"name": "Demo", "default_currency": "KES"}], {A: "Demo", B: "Demo"}
        self.refuse, self.n = None, itertools.count(1)

    # -- what the till books
    def sale(self, day, lines, coupon=TEN, mode="Sale", store=A, serial="", gives=(), **kw):
        """``lines``: (item, qty, what the coupon took off the line) at 100 each before the coupon; tax left out."""
        name = kw.pop("name", f"SALE-{next(self.n)}")
        rows = [self.booked({"name": f"{name}-L{i}", "idx": i, "item_code": item, "qty": q, "pos_invoice_item": None}, c)
                for i, (item, q, c) in enumerate(lines, 1)]
        self.sales[name] = {
            "name": name, "posting_date": day, "docstatus": 1, "is_return": 0, "transaction_mode": mode, "return_against": None,
            app.PREVIOUS: None, "base_net_total": sum(100 * q - c for _i, q, c in lines), LINE: rows,
            USED: [{"name": f"{name}-C{r['idx']}", "item_row_reference": r["idx"], "item_code": r["item_code"], "coupon_name": coupon,
                    "discount_amount": str(float(r["cut"])), "store": store, "serial_number": serial} for r in rows if r["cut"]],
            GIVEN: [{"name": f"{name}-G{i}", "coupon": c, "serial_number": s} for i, (c, s) in enumerate(gives)], **kw}
        for c, s in gives:
            self.ledger.append({"name": s, "serial_number": s, "coupon_code": c, "coupon_issue_transaction": name, "creation": f"{day} 10:00:00",
                                "coupon_redemption_transaction": None})
        if serial:
            for r in self.ledger:
                if r["serial_number"] == serial and not r["coupon_redemption_transaction"]:
                    r["coupon_redemption_transaction"] = name
        return name

    @staticmethod
    def booked(line, cut, each=100.0):
        """A line as a sale books it: its list price, its price once the coupon is off, and what it comes to."""
        return {**line, "cut": cut, "price_list_rate": each, "rate": each - cut / line["qty"], "amount": each * line["qty"] - cut}

    def back(self, sale, day, qtys, mode="Sale Return"):
        """The goods returned: {line idx: qty}. A coupon the sale gave out and nobody used is taken back."""
        of, name = self.sales[sale], f"RET-{next(self.n)}"
        lines = [dict(r, name=f"{name}-L{r['idx']}", qty=-qtys[r["idx"]], pos_invoice_item=r["name"]) for r in of[LINE] if r["idx"] in qtys]
        value = -sum((100 - r["cut"] / r["qty"]) * qtys[r["idx"]] for r in of[LINE] if r["idx"] in qtys)
        self.sales[name] = {**{k: None for k in of}, "name": name, "posting_date": day, "docstatus": 1, "is_return": 1, "transaction_mode": mode,
                            "return_against": sale, "base_net_total": value, LINE: lines, USED: [], GIVEN: []}
        for r in self.ledger:
            if r["coupon_issue_transaction"] == sale and not r["coupon_redemption_transaction"]:
                r["coupon_redemption_transaction"] = name
        return name

    def change(self, order, day, qtys):
        """The order changed: a new order with the lines kept ({item: qty}), each at its old price, and the coupon rows as they were."""
        of, name = self.sales[order], f"SALE-{next(self.n)}"
        lines = [self.booked(dict(r, name=f"{name}-L{i}", idx=i, qty=qtys[r["item_code"]], pos_invoice_item=r["name"]), r["cut"] / r["qty"] * qtys[r["item_code"]])
                 for i, r in enumerate((r for r in of[LINE] if qtys.get(r["item_code"])), 1)]
        self.sales[name] = {**copy.deepcopy(of), "name": name, "posting_date": day, app.PREVIOUS: order, LINE: lines, GIVEN: [],
                            "base_net_total": sum(100 * r["qty"] - r["cut"] for r in lines)}
        return name

    def change_27(self, order, day, lines):
        """The order changed on release 27.1.0 (``lines``: (item, qty, what the coupon takes off it now, its list price); an item the order had
        is that line's copy): the coupon rows written again on the lines it is on now, none where it names no goods of the order any more,
        and the order it replaces no longer says its store on them. As the till of train T102 wrote it on the bench (28 Dec 2026)."""
        of, name = self.sales[order], f"SALE-{next(self.n)}"
        had = {r["item_code"]: r["name"] for r in of[LINE]}
        rows = [self.booked({"name": f"{name}-L{i}", "idx": i, "item_code": item, "qty": q, "pos_invoice_item": had.get(item)}, c, each)
                for i, (item, q, c, each) in enumerate(lines, 1)]
        kept = next((r for r in of[USED]), {})
        self.sales[name] = {**copy.deepcopy(of), "name": name, "posting_date": day, app.PREVIOUS: order, LINE: rows, GIVEN: [], "base_net_total": sum(r["amount"] for r in rows),
                            USED: [{**kept, "name": f"{name}-C{r['idx']}", "item_row_reference": r["idx"], "item_code": r["item_code"], "discount_amount": str(float(r["cut"]))}
                                   for r in rows if r["cut"]]}
        for r in of[USED]:
            r["store"] = None
        return name

    def hand_over(self, order, day):
        name = f"SALE-{next(self.n)}"
        self.sales[name] = {**copy.deepcopy(self.sales[order]), "name": name, "posting_date": day, "transaction_mode": "Delivery", app.PREVIOUS: None, GIVEN: []}

    # -- the record API
    def _seen(self, query):
        if self.refuse:
            raise app.TenantError("refused", self.refuse)
        self.longest = max(self.longest, len(urllib.parse.urlencode({k: json.dumps(v) for k, v in query.items()})))

    def doc(self, doctype, name, timeout=None):
        self._seen({})
        if doctype == "System Settings":
            return {"time_zone": "Africa/Nairobi"}
        found = {coupons.RESULT: self.results, "Coupon": self.records}[doctype].get(name)
        if not found:
            raise app.TenantError("not found", 404)
        return {k: v for k, v in copy.deepcopy(found).items() if v is not None}

    def rows(self, doctype, fields, filters, timeout=None, group_by="", most=0):
        self._seen({"fields": fields, "filters": filters, "group_by": group_by})
        self.reads.append((doctype, fields, filters))
        docs = {SALE: list(self.sales.values()), LEDGER: self.ledger, "Company": self.companies,
                "Warehouse": [{"name": w, "company": c} for w, c in self.warehouses.items()]}[doctype]
        text = json.dumps([fields, group_by])
        tables = [t for t in (LINE, USED, GIVEN) if f"`tab{t}`" in text or any(f[0] == t for f in filters)]

        def value(row, name):
            m = re.fullmatch(r"`tab(.+)`\.(\w+)", name)
            if m and m.group(2) == "parent":
                return row[doctype]["name"]
            return row[m.group(1) if m else doctype][m.group(2) if m else name]

        def holds(row, f):
            *t, field, op, want = f
            v = row[t[0] if t else doctype][field]
            return {"=": lambda: v == want, ">=": lambda: str(v) >= want, "<=": lambda: str(v) <= want, ">": lambda: str(v) > want, "in": lambda: v in want,
                    "not in": lambda: v not in want, "is": lambda: bool(v) == (want == "set")}[op]()
        joined = [{doctype: d, **dict(zip(tables, kids))} for d in docs for kids in itertools.product(*[d[t] for t in tables])]
        joined = [r for r in joined if all(holds(r, f) for f in filters)]
        named = [(f.rsplit(" as ", 1) if " as " in f else (f, f)) for f in fields]
        groups = {}
        for r in joined:
            groups.setdefault(tuple(value(r, g) for g in group_by.split(", ")) if group_by else ("all",) if "count(" in text else id(r), []).append(r)
        if "count(" in text and not groups:
            groups = {(): []}
        out = []
        for rs in groups.values():
            one = {}
            for x, k in named:
                m = re.fullmatch(r"(sum|count)\((.+)\)", x)
                one[k] = value(rs[0], x) if not m else len(rs) if m.group(1) == "count" else sum(float(value(r, m.group(2)) or 0) for r in rs)
            out.append(one)
        return copy.deepcopy(out[:most] if most else out)

    def update(self, doctype, name, body, timeout=None):
        self._seen({})
        self.writes.append((doctype, name))
        if body.pop("modified") != self.results[name]["modified"]:
            raise app.TenantError("stale", 417, app.STALE)
        self.results[name].update(copy.deepcopy(body), modified=str(int(self.results[name]["modified"]) + 1))
        return self.results[name]


class CouponTest(unittest.TestCase):
    def setUp(self):
        self.till, self.clock = Till(), Clock()
        self.svc = app.Service({**CONF, "IVN_COUPON_SECRET": SECRET}, tenant=self.till, now=lambda: NOW, clock=self.clock)

    def tearDown(self):
        spf.use_prefix("PP SPF")
        coupons.use_prefix("PP SPF")

    def press(self, coupon=TEN, start="2026-11-01", end="2026-11-30", secret=SECRET, doctype=None):
        self.till.results["CPN-1"].update(coupon=coupon, from_date=start, to_date=end)
        raw = body_for("CPN-1", doctype or coupons.RESULT)
        code, body, _ = self.svc.handle("POST", "/spf/coupon", signed(raw, secret), raw)
        return code, json.loads(body)

    def result(self, *a, **k):
        code, answer = self.press(*a, **k)
        self.assertEqual(code, 200, answer)
        self.assertIn("Worked out.", answer["message"]["body"])
        return self.till.results["CPN-1"]

    def figures(self, *a, **k):
        r = self.result(*a, **k)
        return r["used"], r["sales"], r["taken_off"]

    def became(self, *a, **k):
        r = self.result(*a, **k)
        return tuple(r[x] for x in ("given", "given_used", "taken_back", "on_canceled", "still_out"))

    # -- the uses, counted on the sales
    def test_a_coupon_on_three_lines_is_one_use_and_the_sale_counts_once(self):
        self.till.sale("2026-11-03", [("A", 1, 10), ("B", 1, 10), ("C", 1, 10), ("D", 1, 0)])
        self.assertEqual(self.figures(), (1, 370.0, 30.0))

    def test_only_this_coupon_in_these_days(self):
        self.till.sale("2026-11-01", [("A", 1, 10)])
        self.till.sale("2026-11-30", [("A", 1, 10)], store=B)
        self.till.sale("2026-10-31", [("A", 1, 10)])
        self.till.sale("2026-12-01", [("A", 1, 10)])
        self.till.sale("2026-11-05", [("A", 1, 10)], coupon="OTHER")
        self.assertEqual(self.figures(), (2, 180.0, 20.0))
        self.assertEqual(self.till.results["CPN-1"]["stores"], [{"store": A, "currency": "KES", "used": 1, "sales": 90.0, "taken_off": 10.0},
                                                               {"store": B, "currency": "KES", "used": 1, "sales": 90.0, "taken_off": 10.0}])

    def test_two_coupons_on_one_sale_each_have_the_whole_sale(self):
        n = self.till.sale("2026-11-03", [("A", 1, 10), ("B", 1, 5)])
        self.till.sales[n][USED][1]["coupon_name"] = "OTHER"
        self.assertEqual(self.figures(), (1, 185.0, 10.0))
        self.till.back(n, "2026-11-04", {2: 1})                         # the line of the other coupon: nothing of this one's cut
        self.assertEqual(self.figures(), (1, 90.0, 10.0))
        self.assertEqual(self.figures("OTHER"), (1, 90.0, 0.0))

    def test_a_canceled_sale_is_left_out(self):
        self.till.sale("2026-11-03", [("A", 1, 10)], docstatus=2)
        self.assertEqual(self.figures(), (0, 0.0, 0.0))

    def test_part_of_a_line_brought_back_weeks_later(self):
        n = self.till.sale("2026-11-03", [("A", 4, 40), ("B", 1, 10)])
        self.till.back(n, "2026-12-08", {1: 1})
        self.assertEqual(self.figures(), (1, 360.0, 40.0))              # 450 less 90; 50 less a quarter of 40

    def test_all_of_it_brought_back_is_still_a_use(self):
        n = self.till.sale("2026-11-03", [("A", 1, 10)])
        self.till.back(n, "2026-11-04", {1: 1})
        self.assertEqual(self.figures(), (1, 0.0, 0.0))

    # -- the orders
    def test_an_order_changed_twice_and_handed_over_counts_once_as_it_is_now(self):
        o = self.till.sale("2026-11-03", [("A", 2, 20)], mode="Order")
        c = self.till.change(self.till.change(o, "2026-11-04", {"A": 3}), "2026-11-05", {"A": 4})
        self.till.hand_over(c, "2026-11-06")
        self.assertEqual(self.till.sales[c][USED][0]["discount_amount"], "20.0")        # as the till leaves it
        self.assertEqual(self.figures(), (1, 360.0, 40.0))

    def test_a_changed_order_with_goods_brought_back(self):
        o = self.till.sale("2026-11-03", [("A", 2, 20)], mode="Order")
        self.till.back(self.till.change(o, "2026-11-04", {"A": 4}), "2026-11-20", {1: 1})
        self.assertEqual(self.figures(), (1, 270.0, 30.0))

    def test_a_line_dropped_from_the_order_takes_its_cut_with_it(self):
        o = self.till.sale("2026-11-03", [("A", 2, 20), ("B", 1, 10)], mode="Order")
        self.till.change(o, "2026-11-04", {"B": 1})                    # B is now line 1, its row still says line 2
        self.assertEqual(self.figures(), (1, 90.0, 10.0))

    def test_a_size_swapped_for_another_the_coupon_names(self):
        o = self.till.sale("2026-11-03", [("S", 1, 10), ("SCARF", 1, 0)], mode="Order")
        c = self.till.change_27(o, "2026-11-04", [("SCARF", 1, 0, 100.0), ("L", 1, 15, 150.0)])
        self.assertEqual(self.figures(), (1, 235.0, 15.0))
        self.assertEqual([x["store"] for x in self.till.results["CPN-1"]["stores"]], [A])
        d = self.till.change_27(c, "2026-11-05", [("SCARF", 1, 0, 100.0), ("M", 2, 20, 100.0)])            # and again
        self.till.hand_over(d, "2026-11-06")
        self.assertEqual(self.figures(), (1, 280.0, 20.0))
        self.till.back(d, "2026-11-20", {2: 1})                                                            # one of the two comes back
        self.assertEqual(self.figures(), (1, 190.0, 10.0))

    def test_a_coupon_for_one_unit_goes_to_the_dearer_line_added(self):
        o = self.till.sale("2026-11-03", [("S", 1, 10)], mode="Order")
        self.till.change_27(o, "2026-11-04", [("S", 1, 0, 100.0), ("L", 1, 15, 150.0)])                  # S is at its full price now
        self.assertEqual(self.figures(), (1, 235.0, 15.0))

    def test_a_coupon_for_one_unit_still_takes_off_one_when_the_units_change(self):
        o = self.till.sale("2026-11-03", [("S", 1, 10)], mode="Order")
        self.till.change_27(o, "2026-11-04", [("S", 3, 10, 100.0)])                                       # its row reads as it did
        self.assertEqual(self.figures(), (1, 290.0, 10.0))

    def test_an_order_whose_goods_the_coupon_no_longer_names_is_no_use_of_it(self):
        self.till.sale("2026-11-02", [("G", 1, 0)], gives=[(ONCE, "S1")])
        for coupon, serial in ((TEN, ""), (ONCE, "S1")):
            o = self.till.sale("2026-11-03", [("S", 1, 10)], mode="Order", coupon=coupon, serial=serial)
            self.till.change_27(o, "2026-12-04", [("SCARF", 1, 0, 100.0)])
        self.assertEqual(self.figures(), (0, 0.0, 0.0))
        self.assertEqual(self.till.results["CPN-1"]["stores"], [])
        self.assertEqual(self.became(ONCE), ("1", "0 (0%)", "0", "1", "0"))                               # its number is spent all the same

    def test_a_voucher_whose_order_was_changed_for_other_goods_after_the_days(self):
        self.till.sale("2026-11-02", [("G", 1, 0)], gives=[(ONCE, "S1")])
        o = self.till.sale("2026-12-03", [("S", 1, 10), ("SCARF", 1, 0)], mode="Order", coupon=ONCE, serial="S1")
        self.till.change(o, "2026-12-04", {"SCARF": 1})                                                   # 26.12.0: the mark is copied
        self.assertEqual(self.became(ONCE), ("1", "0 (0%)", "0", "1", "0"))

    def test_a_row_with_no_amount_and_a_line_added_of_the_same_item(self):
        o = self.till.sale("2026-11-03", [("S", 2, 20), ("M", 1, 10)], mode="Order")
        c = self.till.change_27(o, "2026-11-04", [("S", 1, 10, 100.0), ("M", 1, 0, 100.0), ("S", 1, 15, 150.0)])
        self.till.sales[c][LINE][2]["pos_invoice_item"] = None
        self.till.sales[c][USED].append({**self.till.sales[c][USED][0], "name": "BLANK", "item_row_reference": 2, "item_code": "M", "discount_amount": ""})
        self.assertEqual(self.figures(), (1, 325.0, 25.0))

    def test_on_26_12_an_order_whose_goods_were_all_changed_for_others_is_no_use_either(self):
        o = self.till.sale("2026-11-03", [("S", 1, 10), ("SCARF", 1, 0)], mode="Order")
        c = self.till.change(o, "2026-11-04", {"SCARF": 1})                                              # it keeps the row of a line it has no more
        self.assertEqual(len(self.till.sales[c][USED]), 1)
        self.assertEqual(self.figures(), (0, 0.0, 0.0))
        o = self.till.sale("2026-11-03", [("S", 1, 10)], mode="Order")                                    # changed, then all of it brought back: a use
        self.till.back(self.till.change(o, "2026-11-04", {"S": 2}), "2026-11-20", {1: 2})
        self.assertEqual(self.figures(), (1, 0.0, 0.0))

    def test_two_more_of_a_cheap_article_on_a_bulk_order(self):
        o = self.till.sale("2026-11-03", [("PEN", 40, 4)], mode="Order")                                  # 0.10 off each
        self.till.change(o, "2026-11-04", {"PEN": 42})                                                    # 26.12.0: the line books 4.20, its row still says 4.0
        self.assertEqual(self.figures(), (1, 4195.8, 4.2))

    def test_a_change_that_was_only_held_replaces_no_order(self):
        o = self.till.sale("2026-11-03", [("S", 1, 10)], mode="Order")
        self.till.sales[self.till.change_27(o, "2026-11-04", [("SCARF", 1, 0, 100.0)])]["docstatus"] = 0
        self.assertEqual(self.figures(), (1, 90.0, 10.0))

    def test_an_order_changed_before_the_update_and_again_after_it(self):
        o = self.till.sale("2026-11-03", [("S", 2, 20), ("SCARF", 1, 0)], mode="Order")
        c = self.till.change(o, "2026-11-04", {"S": 3, "SCARF": 1})                                      # 26.12.0: the row still says 20
        d = self.till.change_27(c, "2026-11-05", [("S", 3, 30, 100.0), ("SCARF", 2, 0, 100.0)])
        self.till.sales[d][USED][0]["discount_amount"] = "20.0"                                            # 27.1.0 leaves a line she did not touch
        self.assertEqual(self.figures(), (1, 470.0, 30.0))

    def test_a_line_a_promotion_prices_since_the_change_has_no_cut_of_the_coupon(self):
        o = self.till.sale("2026-11-03", [("S", 1, 10), ("B", 1, 10)], mode="Order")
        c = self.till.change_27(o, "2026-11-04", [("S", 1, 40, 100.0), ("B", 1, 10, 100.0)])
        self.till.sales[c][USED].pop(0)                                                                    # 40 off is the promotion's
        self.assertEqual(self.figures(), (1, 150.0, 10.0))

    def test_an_order_canceled_whole_does_not_count_and_one_canceled_in_part_does(self):
        o = self.till.sale("2026-11-03", [("A", 2, 20), ("B", 1, 10)], mode="Order")
        self.till.back(o, "2026-11-04", {1: 2, 2: 1}, mode="Order")
        p = self.till.sale("2026-11-03", [("A", 2, 20)], mode="Order")
        self.till.back(p, "2026-11-04", {1: 1}, mode="Order")
        self.assertEqual(self.figures(), (1, 90.0, 10.0))

    def test_an_order_counts_in_the_week_it_was_first_placed_whenever_it_was_changed(self):
        o = self.till.sale("2026-11-03", [("A", 2, 20)], mode="Order")
        self.till.change(self.till.change(o, "2026-11-09", {"A": 3}), "2026-11-16", {"A": 4})
        self.assertEqual(self.figures(start="2026-11-01", end="2026-11-07"), (1, 360.0, 40.0))
        for days in (("2026-11-08", "2026-11-14"), ("2026-11-15", "2026-11-21")):
            self.assertEqual(self.figures(start=days[0], end=days[1]), (0, 0.0, 0.0))

    def test_a_replaced_order_is_not_among_the_sales(self):
        row = lambda name, previous: {"name": name, "day": "2026-11-03", "mode": "Order", "previous": previous, "store": A, "serial": "", "sales": 90, "cut": "10.0"}      # noqa: E731
        days = (datetime.date(2026, 11, 1), datetime.date(2026, 11, 30))
        self.assertEqual({n: s["chain"] for n, s in coupons.sales_of([row("O1", ""), row("O2", "O1")], set(), days).items()}, {"O2": ["O2", "O1"]})

    def test_an_order_made_from_a_quotation_is_a_first_order(self):
        q = self.till.sale("2026-10-20", [("A", 2, 20)], mode="Quotation")
        o = self.till.sale("2026-11-03", [("A", 2, 20)], mode="Order")
        self.till.sales[o][app.PREVIOUS] = q
        self.assertEqual(self.figures(), (1, 180.0, 20.0))

    # -- the coupons given out
    def test_what_became_of_the_coupons_the_tills_gave_out(self):
        for i in range(8):
            self.till.sale("2026-11-02", [("G", 1, 0)], gives=[(ONCE, f"S{i}")])
        self.till.sale("2026-11-02", [("G", 1, 0)], gives=[(ONCE, "GONE")], docstatus=2)     # a canceled sale gave none out
        self.till.ledger.pop()
        self.till.sale("2026-10-02", [("G", 1, 0)], gives=[(ONCE, "OLD1")])
        self.till.sale("2026-10-02", [("G", 1, 0)], gives=[(ONCE, "OLD2")])
        self.till.sale("2026-11-20", [("A", 1, 10)], coupon=ONCE, serial="S0")
        self.till.sale("2026-12-05", [("A", 1, 10)], coupon=ONCE, serial="S1")              # after the days: still one of theirs
        self.till.sale("2026-11-21", [("A", 1, 10)], coupon=ONCE, serial="OLD1")            # used in the days, given out before
        x = self.till.sale("2026-11-21", [("A", 1, 10)], coupon=ONCE, serial="S2")
        self.till.sales[x]["docstatus"] = 2
        self.till.back(next(n for n, s in self.till.sales.items() if s[GIVEN] and s[GIVEN][0]["serial_number"] == "S3"), "2026-11-03", {1: 1})
        o = self.till.sale("2026-12-05", [("A", 1, 10)], coupon=ONCE, serial="S4", mode="Order")
        self.till.back(o, "2026-12-06", {1: 1}, mode="Order")
        # 8 given: S0 and S1 used, S3 back, S2 and S4 on a canceled sale and order; S5 to S7 and OLD2 still out
        self.assertEqual(self.became(ONCE), ("8", "2 (25%)", "1", "2", "4"))
        self.assertEqual(self.till.results["CPN-1"]["used"], 2)            # in the days: S0's and OLD1's

    def test_a_coupon_used_on_an_order_that_was_changed_is_used_once(self):
        self.till.sale("2026-11-02", [("G", 1, 0)], gives=[(ONCE, "S1")])
        o = self.till.sale("2026-11-03", [("A", 2, 20)], coupon=ONCE, serial="S1", mode="Order")
        c = self.till.change(o, "2026-12-04", {"A": 3})
        self.assertEqual(self.became(ONCE), ("1", "1 (100%)", "0", "0", "0"))
        self.till.back(c, "2026-12-05", {1: 3}, mode="Order")
        self.assertEqual(self.became(ONCE), ("1", "0 (0%)", "0", "1", "0"))

    def test_a_coupon_the_tills_never_gave_out_says_not_counted(self):
        self.till.sale("2026-11-03", [("A", 1, 10)])
        self.assertEqual(self.became(), (coupons.NOT_COUNTED,) * 5)

    def test_one_given_out_before_and_none_in_these_days(self):
        self.till.sale("2026-10-02", [("G", 1, 0)], gives=[(ONCE, "OLD")])
        self.assertEqual(self.became(ONCE), ("0", "0", "0", "0", "1"))

    def test_a_coupon_with_no_serial_numbers_that_a_promotion_gives_out(self):
        self.till.sale("2026-11-02", [("G", 1, 0)], gives=[(TEN, "S1")])
        self.till.sale("2026-11-03", [("A", 1, 10)])
        self.assertEqual(self.became(), ("1",) + (coupons.NOT_COUNTED,) * 4)
        self.assertIn("no serial numbers", self.till.results["CPN-1"]["summary"])

    # -- the press
    def test_too_many_sales_says_choose_fewer_days_and_writes_nothing(self):
        for _ in range(3):
            self.till.sale("2026-11-03", [("A", 1, 10)])
        kept, coupons.MOST_SALES = coupons.MOST_SALES, 2
        try:
            _code, a = self.press()
        finally:
            coupons.MOST_SALES = kept
        self.assertIn("fewer days", a["message"]["body"])
        self.assertEqual(self.till.writes, [])

    def test_too_many_uses_since_leaves_the_share_out(self):
        for i in range(3):
            self.till.sale("2026-11-02", [("G", 1, 0)], gives=[(ONCE, f"S{i}")])
            self.till.sale("2026-12-03", [("A", 1, 10)], coupon=ONCE, serial=f"S{i}")
        kept, coupons.MOST_LATER = coupons.MOST_LATER, 2
        try:
            got = self.became(ONCE)
        finally:
            coupons.MOST_LATER = kept
        self.assertEqual(got, ("3",) + (coupons.NOT_COUNTED,) * 3 + ("0",))

    def test_too_many_given_out_keeps_the_sales_and_leaves_the_share_out(self):
        for i in range(3):
            self.till.sale("2026-11-02", [("G", 1, 0)], gives=[(ONCE, f"S{i}")])
        self.till.sale("2026-11-03", [("A", 1, 10)], coupon=ONCE, serial="S0")
        kept, coupons.MOST_GIVEN = coupons.MOST_GIVEN, 2
        try:
            got = self.became(ONCE)
        finally:
            coupons.MOST_GIVEN = kept
        self.assertEqual(got, ("Over 2",) + (coupons.NOT_COUNTED,) * 3 + ("2",))
        self.assertEqual(self.till.results["CPN-1"]["used"], 1)

    def test_pressed_again_writes_nothing_until_something_moves(self):
        n = self.till.sale("2026-11-03", [("A", 2, 20)])
        self.result()
        code, a = self.press()
        self.assertEqual((code, len(self.till.writes)), (200, 1))
        self.assertIn("No change", a["message"]["body"])
        self.till.back(n, "2026-12-09", {1: 1})
        self.assertEqual(self.figures(), (1, 90.0, 10.0))

    def test_a_long_list_of_sales_and_stores_stays_under_a_customers_sites_address_limit(self):
        self.till.companies.append({"name": "Demo UG", "default_currency": "UGX"})
        for i in range(400):
            n = self.till.sale("2026-11-03", [("A", 2, 20)], name=f"ACC-PSINV-2026-{i:05d}", mode="Order", store=f"Demo Store Number {i % 200:03d} - DEMO")
            self.till.warehouses[f"Demo Store Number {i % 200:03d} - DEMO"] = "Demo"
            self.till.back(n, "2026-11-04", {1: 1})
        self.assertEqual(self.figures(), (400, 400 * 90.0, 400 * 10.0))
        self.assertLess(self.till.longest, 3900)                        # 4,094 with the method, the path and the host's own part

    def test_two_currencies_are_by_store_and_not_added_up(self):
        self.till.companies.append({"name": "Demo UG", "default_currency": "UGX"})
        self.till.warehouses[B] = "Demo UG"
        self.till.sale("2026-11-03", [("A", 1, 10)])
        self.assertEqual(self.result()["currency"], "KES")
        self.till.sale("2026-11-03", [("A", 1, 10)], store=B)
        r = self.result()
        self.assertEqual((r["used"], r["currency"], r["sales"], r["taken_off"]), (2, "", 0, 0))
        self.assertEqual([(x["currency"], x["sales"], x["taken_off"]) for x in r["stores"]], [("KES", 90.0, 10.0), ("UGX", 90.0, 10.0)])
        self.assertIn("used on 2 sales. Its stores keep more than one currency", r["summary"])

    def test_what_is_missing_is_said(self):
        for kw, words in (({"coupon": None}, "choose the coupon"), ({"end": "2026-10-01"}, "To is before From"), ({"coupon": "GONE"}, "not found")):
            code, a = self.press(**kw)
            self.assertEqual(code, 200)
            self.assertIn(words, a["message"]["body"])
        self.till.refuse = 403
        self.assertIn("Coupon Ledger", self.press()[1]["message"]["body"])
        self.assertEqual(self.till.writes, [])

    def test_a_press_out_of_time_and_a_change_meanwhile_write_nothing(self):
        self.till.sale("2026-11-03", [("A", 1, 10)])
        real = self.till.doc

        def slow(doctype, name, timeout=None):
            if doctype == "Coupon":
                self.clock.t += 7.0
            return real(doctype, name, timeout)
        self.till.doc = slow
        self.assertEqual(self.press()[1]["message"]["body"], app.LATE_COUPON)
        self.assertEqual(self.till.writes, [])

        def meanwhile(doctype, name, timeout=None):
            d = real(doctype, name, timeout)
            if doctype == "Coupon":
                self.till.results["CPN-1"]["modified"] = "9"
            return d
        self.till.doc = meanwhile
        self.assertEqual(self.press()[1]["message"]["body"], app.RESULT_MEANWHILE)
        self.assertNotIn("used", self.till.results["CPN-1"])

    def test_the_press_is_signed_with_its_own_secret_and_is_on_a_coupon_result(self):
        self.assertEqual(self.press(secret="s70-work-secret")[0], 401)
        self.assertEqual(self.press(doctype=spf.FUNDING)[0], 400)
        self.assertEqual(self.till.reads, [])

    def test_the_words(self):
        self.till.sale("2026-11-03", [("A", 1, 10)])
        self.assertEqual(self.result()["summary"], "WELCOME 10, 2026-11-01 to 2026-11-30: used on 1 sale, 90.00 KES before tax, 10.00 KES taken "
                                                   "off. The tills gave none out, so there is no share.")
        self.assertEqual([coupons._part(n, 1000) for n in (0, 0, 4, 250, 999, 1000)],
                         ["0 (0%)", "0 (0%)", "4 (0.4%)", "250 (25%)", "999 (99.9%)", "1,000 (100%)"])


if __name__ == "__main__":
    unittest.main()
