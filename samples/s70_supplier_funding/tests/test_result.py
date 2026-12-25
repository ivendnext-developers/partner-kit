"""S70 0.9, after the offer: the pure sums (``result.py``), then the press through the real service against a stand-in site.

    python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'
"""

import copy
import datetime
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import offer  # noqa: E402
import result  # noqa: E402
import spf  # noqa: E402
from test_service import CONF, MILK, NOW, URL, Clock, FakeTenant, body_for, line, master, promo_row, signed  # noqa: E402

A, B, C = "Gateway - R1", "Sandton - R1", "Rosebank - R1"
D = datetime.date
DAYS = (D(2025, 12, 2), D(2025, 12, 8))


def sold(store, units, sales, item="X"):
    return {"item": item, "store": store, "units": units, "sales": sales}


def uses(**kw):
    return {"stores": {}, "promo_sales": 0, "customers": 0, "nameless": 0, **kw}


class ByStore(unittest.TestCase):
    def rows(self, during, before=(), year=None, others=(), lines=(), who=None, costs=None, stores=(A, B)):
        got = result.result_of(list(during), list(before), year or {}, DAYS, list(others), list(lines), who or uses(), costs or {("X", ""): 50.0}, list(stores), "KES")
        return got, {r["store"]: r for r in got["result_stores"]}

    def test_each_store_by_hand(self):
        got, at = self.rows([sold(A, 10, 800), sold(A, 2, 60, "Y"), sold(B, 4, 320)], [sold(A, 8, 0), sold(B, 5, 0)], {("X", A): 16.0, ("Y", A): 0.0, ("X", B): 2.0},
                            lines=[{"store": A, "item": "X", "units": 9, "discount": 180}, {"store": B, "item": "X", "units": 4, "discount": 80}],
                            who=uses(stores={A: (5, 3), B: (2, 2)}, promo_sales=7, customers=3), costs={("X", A): 60.0, ("X", ""): 50.0, ("Y", ""): 10.0})
        self.assertEqual({k: at[A][k] for k in ("units", "units_before", "units_last_year", "sales", "discount", "promo_units", "margin", "promo_sales", "customers", "lift_words", "lift_year_words")},
                         {"units": 12, "units_before": 8, "units_last_year": 16, "sales": 860, "discount": 180, "promo_units": 9, "margin": 860 - 600 - 20, "promo_sales": 5, "customers": 3,
                          "lift_words": "+50%", "lift_year_words": "-25%"})
        self.assertEqual((at[B]["margin"], at[B]["lift_words"], at[B]["lift_year_words"], at[B]["customers"]), (120, "-20%", "+100%", 2))
        self.assertEqual((got["units_last_year"], got["lift_year_words"], got["promo_sales"], got["customers"]), (18, "-11.1%", 7, 3))     # 16 against 18

    def test_the_stores_come_to_the_totals(self):
        during = [sold(A, 10, 800), sold(B, 4, 320)]
        claim = {"claim_amount": 0, "units": 13, "discount": 260, "basis": spf.OWN}
        res = spf.results_of(during, [], 7, {("X", ""): 50.0}, claim, None)
        got, at = self.rows(during, lines=[{"store": A, "units": 9, "discount": 180}, {"store": B, "units": 4, "discount": 80}])
        for k in ("units", "sales", "discount", "margin", "promo_units"):
            self.assertEqual(sum(r[k] for r in at.values()), res[k], k)

    def test_the_stores_that_did_worst_come_first(self):
        during, year = [sold(A, 10, 0), sold(B, 2, 0), sold(C, 5, 0)], {("X", A): 5.0, ("X", B): 8.0}
        got, _at = self.rows(during, year=year, stores=())
        self.assertEqual([r["store"] for r in got["result_stores"]], [B, A, C])

    def test_a_store_of_the_promotion_that_sold_none_is_there(self):
        _got, at = self.rows([sold(A, 1, 80)], stores=(A, B, C))
        self.assertEqual((sorted(at), at[C]["units"], at[C]["lift_words"], at[C]["note"]), ([A, C, B], 0, "No sales before", ""))

    def test_no_list_of_stores_is_the_stores_that_sold_it(self):
        _got, at = self.rows([sold(A, 1, 80), sold(None, 1, 80)], year={("X", C): 3.0}, stores=())
        self.assertEqual(sorted(at), [A, result.NO_STORE, C])

    def test_a_store_with_a_unit_that_has_no_cost_has_no_margin_and_says_so(self):
        _got, at = self.rows([sold(A, 2, 160), sold(B, 2, 160)], costs={("X", A): 50.0})
        self.assertEqual((at[A]["margin"], at[A]["note"], at[B]["margin"], at[B]["note"]), (60, "", 0, result.NO_COST))

    def test_an_offer_that_ran_then_too_is_not_compared_with_itself(self):
        got = result.result_of([sold(A, 5, 0)], [], {("X", A): 5.0}, DAYS, [], [], uses(), {}, [A], "", DAYS[1])
        self.assertEqual((got["lift_year_words"], got["result_stores"][0]["lift_year_words"], got["year_days"], result.words_of(got)["year"]),
                         (result.ITSELF, result.ITSELF, "2025-12-02 to 2025-12-08, the same weekdays. This promotion already ran on some of them: it began on 2025-12-08.", ""))
        got = result.result_of([sold(A, 5, 0)], [], {("X", A): 5.0}, DAYS, [], [], uses(), {}, [A], "", D(2025, 12, 9))
        self.assertEqual(got["lift_year_words"], "+0%")

    def test_a_new_store_and_one_with_no_cost_are_in_the_summary(self):
        got, _at = self.rows([sold(A, 2, 160), sold(B, 2, 160)], year={("X", A): 1.0}, costs={("X", A): 50.0})
        self.assertEqual(result.words_of(got), {"year": "+300%", "new": " (1 store sold none then)", "used": " No margin at 1 of 2 stores: a unit sold there has no cost, so Margin reads 0."})

    def test_last_years_days_in_words(self):
        w = result.days_words
        now = [sold(A, 2, 0), sold(B, 1, 0), sold(A, 1, 0, "Y")]
        self.assertEqual(w(DAYS, now, {("X", A): 2.0, ("Y", B): 1.0}, []), "2025-12-02 to 2025-12-08, the same weekdays.")
        self.assertEqual(w(DAYS, now, {("X", A): 2.0}, []), "2025-12-02 to 2025-12-08, the same weekdays. Sold now and not then: 1 store and 1 item.")
        self.assertEqual(w(DAYS, now, {("X", A): 2.0, ("Y", B): 1.0, ("X", C): 4.0}, []), "2025-12-02 to 2025-12-08, the same weekdays. Sold then and not now: 1 store.")
        self.assertEqual(w(DAYS, now, {("X", B): 0.0}, []), "2025-12-02 to 2025-12-08, the same weekdays: nothing sold then.")
        self.assertTrue(w((DAYS[0], DAYS[0]), now[:1], {("X", A): 2.0}, [f"P{i}" for i in range(7)]).endswith(
            "2025-12-02, the same weekday. Some of last year's units sold on another promotion: P0, P1, P2, P3, P4 and 2 more."))


class Uses(unittest.TestCase):
    def test_a_customer_at_two_stores_is_one_in_the_total(self):
        got = result.used([{"store": A, "sales": 6}, {"store": B, "sales": 2}], [{"store": A, "customers": 3}, {"store": B, "customers": 2}], [{"sales": 5, "customers": 3}])
        self.assertEqual(got, {"stores": {A: [6, 3], B: [2, 2]}, "promo_sales": 8, "customers": 3, "nameless": 3})

    def test_nobody_used_it(self):
        self.assertEqual(result.used([], [], [{"sales": 0, "customers": 0}]), {"stores": {}, "promo_sales": 0, "customers": 0, "nameless": 0})

    def test_the_words(self):
        w = lambda s, c, n: result.used_words({"promo_sales": s, "customers": c, "nameless": n})  # noqa: E731
        self.assertEqual([w(0, 0, 0), w(1, 1, 0), w(1200, 900, 0), w(8, 3, 3), w(2, 0, 2)],
                         ["", " Used on 1 sale by 1 customer.", " Used on 1,200 sales by 900 customers.",
                          " Used on 8 sales: 5 by 3 customers, 3 with no customer.", " Used on 2 sales, none with a customer named."])

    def test_which_sales_are_not_counted(self):
        window = (D(2026, 12, 1), D(2026, 12, 7))
        on = lambda *names: [{"parent": n} for n in names]  # noqa: E731
        ch = lambda name, previous, day: {"name": name, "previous": previous, "day": day}  # noqa: E731
        n = result.not_counted
        # changed within the days: the first order goes, its change is counted
        self.assertEqual(n(on("O1", "O2"), set(), {"O1"}, [ch("O2", "O1", "2026-12-03")], {}, set(), window), ["O1"])
        # changed after the last day: the site cannot see the change among the days' sales, so the first order stands for it
        self.assertEqual(n(on("O1", "O2"), set(), {"O1"}, [ch("O2", "O1", "2026-12-09")], {"O1": "2026-12-03"}, {"O2"}, window), [])
        # twice changed, the last time late: one of its versions stands, once
        self.assertEqual(n(on("O1", "O2", "O3"), set(), {"O1", "O2"}, [ch("O2", "O1", "2026-12-04"), ch("O3", "O2", "2026-12-09")], {"O1": "2026-12-03"}, {"O3"}, window), ["O1"])
        # the late change took the promotion's goods off it: nobody used the promotion
        self.assertEqual(n(on("O1"), set(), {"O1"}, [ch("O2", "O1", "2026-12-09")], {"O1": "2026-12-03"}, {"O2"}, window), ["O1"])
        # canceled, late or not; a sale with none of the promotion's rows is not named at all
        self.assertEqual(n(on("O1", "O2", "O9"), {"O2", "O9", "O7"}, {"O1"}, [ch("O2", "O1", "2026-12-09")], {"O1": "2026-12-03"}, {"O2"}, window), ["O1", "O2", "O9"])


class Shop(FakeTenant):
    """The stand-in, updated to 0.9: last year's days, the walk-in accounts, and the counts the site makes."""

    def __init__(self):
        super().__init__()
        self.fundings["SPF-1"].update(basis=spf.OWN, status=spf.OWN_STATUS, promo_units=0.0, units_last_year=0.0, lift_year_words="Press Work out")
        self.year = [{"item": MILK, "store": A, "units": 20, "sales": 0}]
        self.then = [{"promotion": "P-LAST"}, {"promotion": "P-MILK"}]
        self.walk_ins = [{app.WALK_IN: "Gateway walk-in"}, {app.WALK_IN: "Sandton walk-in"}]
        self.by_store, self.people, self.named = [{"store": A, "sales": 5}, {"store": B, "sales": 2}], [{"store": A, "customers": 3}, {"store": B, "customers": 2}], [{"sales": 6, "customers": 3}]
        self.asked = []

    def rows(self, doctype, fields, filters, timeout=None, group_by="", in_body=False):
        text = json.dumps(fields)
        self.asked.append((doctype, text, copy.deepcopy(filters), group_by, in_body))
        if doctype == "Warehouse" and fields == [app.WALK_IN]:
            return copy.deepcopy(self.walk_ins)
        if in_body:
            return copy.deepcopy(self.named if not group_by else self.people if "customers" in text else self.by_store)
        if " as promotion" in text and len(fields) == 1:
            return copy.deepcopy(self.then)
        if "sum(" in text and "as n\"" not in text and any(f[:2] == ["posting_date", "between"] and f[2][0] < "2026" for f in filters):
            return copy.deepcopy(self.year) if doctype == "POS Invoice" else []
        return super().rows(doctype, fields, filters, timeout, group_by)


class Press(unittest.TestCase):
    def setUp(self):
        spf.use_prefix("PP SPF")
        self.shop = Shop()
        self.svc = app.Service(CONF, tenant=self.shop, now=lambda: NOW, clock=Clock())      # 10 December 2026; the promotion ran 1 to 7

    def press(self):
        raw = body_for()
        code, body, _ = self.svc.handle("POST", "/spf/work", signed(raw), raw)
        return code, json.loads(body)["message"]["body"]

    def test_r1_the_press_writes_the_stores_last_year_and_the_counts(self):
        code, says = self.press()
        f = self.shop.fundings["SPF-1"]
        self.assertEqual((code, f["units"], f["units_last_year"], f["lift_year_words"], f["promo_sales"], f["customers"], f["nameless"]), (200, 16, 20, "-20%", 7, 3, 1))
        self.assertEqual(f["year_days"], "2025-12-02 to 2025-12-08, the same weekdays. Sold now and not then: 1 store. Some of last year's units sold on another promotion: P-LAST.")
        self.assertEqual([(r["store"], r["units"], r["units_last_year"], r["discount"], r["promo_sales"], r["customers"], r["currency"]) for r in f["result_stores"]],
                         [(A, 11, 20, 8, 5, 3, "KES"), (B, 5, 0, 4, 2, 2, "KES")])
        self.assertEqual(f["summary"], "16 units sold (15 on the promotion), 1,440.00 KES before tax, 12.00 KES discount given, +60% units on the 7 days before and -20% on last year (1 store sold none then), "
                                       "margin 530.00 KES. 1 other promotion clashes: P-DAIRY. Used on 7 sales: 6 by 3 customers, 1 with no customer. No supplier funds it: net cost 12.00 KES.")
        self.assertIn("1 other promotion clashes: P-DAIRY. Used on 7 sales", says)          # the answer is cut at 280: the clash and the count come before what repeats the discount
        writes = len(self.shop.writes)
        _code, says = self.press()
        self.assertTrue(says.startswith("No change"), says)
        self.assertEqual(len(self.shop.writes), writes)

    def test_r1b_a_field_or_a_stores_count_alone_that_moved_is_written(self):
        self.press()
        self.shop.then = [{"promotion": "P-MAY"}]           # what the summary does not say
        self.press()
        self.assertTrue(self.shop.fundings["SPF-1"]["year_days"].endswith("P-MAY."))
        self.shop.people = [{"store": A, "customers": 4}, {"store": B, "customers": 2}]
        n = len(self.shop.writes)
        self.press()
        self.assertEqual((len(self.shop.writes), self.shop.fundings["SPF-1"]["result_stores"][0]["customers"]), (n + 1, 4))

    def test_r1c_last_year_is_read_as_this_one_is(self):
        self.press()
        for want, table in ((("2025-12-02", "2025-12-08"), "POS Invoice Item"), (("2026-12-01", "2026-12-07"), "POS Invoice Item")):
            (fields, filters), = [(a[1], a[2]) for a in self.shop.asked if a[0] == "POS Invoice" and " as units" in a[1] and " as sales" in a[1] and ["posting_date", "between", list(want)] in a[2]]
            self.assertIn(f"sum(`tab{table}`.qty) as units", fields)              # the units as sold, never the stock's, or a box would be laid beside singles
            self.assertIn([table, "warehouse", "in", [A, B]], filters)
        (then,) = [a[2] for a in self.shop.asked if " as promotion" in a[1] and '"' + app._c(app.ROW, "promotion_name") + " as promotion" in a[1] and a[3]]
        self.assertIn([app.ROW, "store", "in", [A, B]], then)

    def test_r2_the_site_counts_and_no_customer_is_asked_for(self):
        self.press()
        asked = [a for a in self.shop.asked if a[4]]
        self.assertEqual(len(asked), 3)
        for doctype, fields, filters, _by, _b in self.shop.asked:
            self.assertNotIn("customer", fields.replace("count(distinct `tabPOS Invoice`.customer) as customers", "").replace(app.WALK_IN, ""), doctype)     # a number, never a name
            self.assertTrue(all(f[0] != "customer" or f[1] == "not in" for f in filters))
        for _dt, fields, filters, _by, _b in asked:
            self.assertEqual([f for f in filters if f[0] == "customer"], [["customer", "not in", ["Gateway walk-in", "Sandton walk-in"]]] if "customers" in fields else [])
            for want in (["is_return", "=", 0], ["transaction_mode", "not in", ["Delivery", "Quotation"]], [app.ROW, "promotion_name", "=", "P-MILK"],
                         ["posting_date", "between", ["2026-12-01", "2026-12-07"]], [app.ROW, "store", "in", [A, B]]):
                self.assertIn(want, filters)
            self.assertFalse([f for f in filters if f[:2] == [app.ROW, "item_code"]])          # every sale it was used on

    def test_r3_the_fundings_own_items_narrow_the_counts(self):
        self.shop.fundings["SPF-1"]["items"] = [{"item": MILK}]
        self.press()
        self.assertTrue(all([app.ROW, "item_code", "in", [MILK]] in a[2] for a in self.shop.asked if a[4]))

    def test_r4_a_replaced_and_a_canceled_order_are_not_counted(self):
        self.shop.changes = [{"name": "O2", "previous": "O1", "day": "2026-12-04"}]
        self.shop.cancels = [{"name": "R3", "sale": "O3", "item": MILK, "units": -2}]
        self.shop.sold_lines = [line("O1", 2, day="2026-12-03"), line("O2", 4, day="2026-12-04"), line("O3", 2, day="2026-12-03"), line("R3", -2, day="2026-12-05")]
        self.shop.sold_rows = [promo_row("O1", 2, 20), promo_row("O2", 4, 40), promo_row("O3", 2, 20), promo_row("R3", 2, 20)]
        self.press()
        self.assertTrue(all(["name", "not in", ["O1", "O3", "R3"]] in a[2] for a in self.shop.asked if a[4]))

    def test_r5_a_site_not_yet_updated_is_answered_as_before_and_no_customer_is_counted(self):
        f = self.shop.fundings["SPF-1"]
        for k in ("units_last_year", "lift_year_words"):
            del f[k]
        code, says = self.press()
        self.assertEqual((code, set(result.FIELDS + result.TABLES) & set(f)), (200, set()))
        self.assertIn("+60% units on the 7 days before. No supplier", says)
        self.assertNotIn("Used on", says)
        self.assertFalse([a for a in self.shop.asked if a[4] or a[1] == json.dumps([app.WALK_IN]) or any(x[:2] == ["posting_date", "between"] and x[2][0] < "2026" for x in a[2])])

    def test_r6_before_the_first_day_there_is_nothing_to_compare(self):
        self.shop.masters["P-MILK"] = master(start_date="2026-12-18", end_date="2026-12-24")
        self.press()
        f = self.shop.fundings["SPF-1"]
        self.assertEqual((f["lift_year_words"], f["result_stores"], f["customers"], f["year_days"]), (offer.NOT_STARTED, [], 0, ""))
        self.assertFalse([a for a in self.shop.asked if a[4]])

    def test_r7_while_it_runs_last_year_has_as_many_days(self):
        self.shop.masters["P-MILK"] = master(start_date="2026-12-08", end_date="2026-12-24")        # today is the 10th
        self.press()
        self.assertTrue(self.shop.fundings["SPF-1"]["year_days"].startswith("2025-12-09 to 2025-12-11, the same weekdays. Today is not over, so this year reads low until it is."))

    def test_r8_nothing_sold_last_year(self):
        self.shop.year = []
        _code, says = self.press()
        f = self.shop.fundings["SPF-1"]
        self.assertEqual((f["lift_year_words"], f["units_last_year"]), ("No sales last year", 0))
        self.assertIn("+60% units on the 7 days before, margin", says)

    def test_r9_a_supplier_funded_offer_has_them_beside_its_claim(self):
        self.shop.fundings["SPF-1"].update(basis=spf.PER_UNIT, status=spf.AGREED_TERMS)
        self.press()
        f, (claim,) = self.shop.fundings["SPF-1"], self.shop.claims.values()
        self.assertEqual((claim["claim_amount"], f["customers"], len(f["result_stores"]), f["status"]), (30, 3, 2, spf.ENDED))
        self.assertFalse(set(result.FIELDS + result.TABLES) & set(claim))

    def test_r11_the_totals_and_the_claim_never_wait_on_the_rest(self):
        # last year, or the counts, that the site does not answer in time are left as they were; the claim is made all the same
        self.shop.fundings["SPF-1"].update(basis=spf.PER_UNIT, status=spf.AGREED_TERMS)
        real = self.shop.rows
        then = lambda f, b: any(x[:2] == ["posting_date", "between"] and x[2][0] < "2026" for x in f)  # noqa: E731
        for late, what, year, people in ((lambda f, b: b, "Who used it", "-20%", 0), (then, "Last year", "Press Work out", 3), (lambda f, b: b or then(f, b), "Last year and who used it", "Press Work out", 0)):
            self.shop.claims.clear()

            def rows(doctype, fields, filters, timeout=None, group_by="", in_body=False, late=late):
                if late(filters, in_body):
                    raise app.TenantError("GET POS Invoice -> TimeoutError")
                return real(doctype, fields, filters, timeout, group_by, in_body)
            self.shop.rows = rows
            code, says = self.press()
            f = self.shop.fundings["SPF-1"]
            self.assertEqual((code, len(self.shop.claims), f["units"], f["lift_year_words"], f["customers"]), (200, 1, 16, year, people))
            self.assertEqual(sorted((r["store"], r["units"], r["sales"], r["discount"]) for r in f["result_stores"]), [(A, 11, 990, 8), (B, 5, 450, 4)])      # by store all the same
            self.assertIn(f" {what} did not come in time: press Work out again.", f["summary"])
        self.shop.rows = real
        self.press()
        self.assertEqual((self.shop.fundings["SPF-1"]["lift_year_words"], self.shop.fundings["SPF-1"]["customers"]), ("-20%", 3))

    def test_r12_the_rest_is_given_up_before_the_press_ends(self):
        clock = Clock()
        t = app.Clock(app.BUDGET_S, app.READ_S, clock)
        spare = t.sooner(app.KEEP_S)
        clock.t = app.BUDGET_S - app.KEEP_S - 1
        self.assertEqual((spare.left(), t.left()), (1.0, app.KEEP_S + 1))
        clock.t += 1
        self.assertRaises(app.TenantError, spare.left)
        self.assertEqual(t.left(), app.KEEP_S)
        self.assertEqual(app.Clock(None, 6, clock).sooner(3).left(), 6)

    def test_r13_check_and_send_brings_the_stores_up_to_date_too(self):
        self.shop.fundings["SPF-1"].update(basis=spf.PER_UNIT, status=spf.AGREED_TERMS)
        self.press()
        self.shop.returns = [{"name": "R1", "return_against": "S1", "source_line": "L1", "qty": -2}]
        self.shop.sold_lines, self.shop.sold_rows = [line("S1", 10)], [promo_row("S1", 10, 100)]
        raw = body_for("SPF-CLM-1", spf.CLAIM)
        self.svc.handle("POST", "/spf/send", signed(raw, "s70-send-secret"), raw)
        f = self.shop.fundings["SPF-1"]
        self.assertEqual((f["promo_units"], sum(r["promo_units"] for r in f["result_stores"])), (13, 13))

    def test_r10_a_long_question_goes_in_the_requests_body(self):
        seen = {}

        class Door(app.Tenant):
            def _open(self, method, url, what, body, timeout):
                seen.update(method=method, url=url, body=json.loads(body))
                return {"data": []}
        Door(URL, "k", "s").rows("POS Invoice", ["name"], [["name", "not in", ["N" * 20] * 900]], in_body=True)
        self.assertEqual((seen["method"], seen["url"]), ("GET", f"{URL}/api/resource/POS%20Invoice"))
        self.assertEqual((json.loads(seen["body"]["filters"])[0][1], json.loads(seen["body"]["fields"]), seen["body"]["limit_page_length"]), ("not in", ["name"], 0))     # each list as JSON text


if __name__ == "__main__":
    unittest.main()
