"""S45: a till order that the back office delivers in Desk, or staff on a Handheld, takes its ingredients once, as one handed
over at the till does. A delivery note is read as release 26.12.0 writes it. A burger is one bun and one patty and sells for 80."""

import datetime
import os
import sys
import unittest

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import test_service  # noqa: E402 (first: it puts the sample and its service on the path)
import backoffice as bo  # noqa: E402
import fakeshop as fs  # noqa: E402
from test_orders import TODAY, handed, line, order, sale  # noqa: E402


def placed(name, qty, so="SO1", replaces=None, item="BURGER", **kw):
    o = order(name, qty, replaces, custom_sale_order_reference_number=so, creation=f"{TODAY} 11:00:00 {name}", **kw)
    o["items"][0].update(item_code=item, so_detail=f"{so}-1")
    return o


def note(name, qty, so="SO1", at="15:00:00", day=TODAY, item="BURGER", detail=None, state=1, more=(), **kw):
    """A delivery note of ``qty`` of the order's line; ``more``: further rows, each its own ``so``."""
    rows = [dict({"name": f"{name}-{i}", "against_sales_order": s, "so_detail": d or f"{s}-1", "item_code": it, "stock_qty": q, "net_amount": 80 * q,
                  "warehouse": fs.STORE}) for i, (s, it, q, d) in enumerate([(so, item, qty, detail), *more])]
    return dict({"name": name, "company": fs.CO, "docstatus": state, "creation": f"{day} {at}", "posting_date": day, "posting_time": at,
                 "owner": "head@x", "is_return": 0, "return_against": None, "items": rows}, **kw)


def till(name, against, qty, so="SO1", at="13:00:00", **kw):
    """A till's hand-over and the note it makes a moment later."""
    h = handed(name, against, qty, at=at, custom_sale_order_reference_number=so, creation=f"{TODAY} {at}", **kw)
    h["items"][0]["so_detail"] = f"{so}-1"
    return h, note(f"N-{name}", qty, so, at=at[:-2] + "01")


class Delivered(unittest.TestCase):
    svc, press, issue = (getattr(test_service.ServiceTest, k) for k in ("svc", "press", "issue"))

    def shop(self, sales, notes, **kw):
        return fs.FakeTenant(sales=list(sales), notes=list(notes), **kw)

    def pressed(self, shop):
        return self.issue(shop)[1]["message"]["body"]

    def took(self, shop):
        """(buns off stock, sales net of tax), over every issue."""
        return 20 - shop.stock["BUN"], round(sum(i["food_sales"] for i in shop.issues.values()), 2)

    def test_d1_an_order_the_back_office_delivers_is_taken_once_on_the_notes_day(self):
        shop = self.shop([placed("O1", 2, day="2026-10-21")], [note("DN1", 2)])
        self.assertEqual(self.pressed(shop), "Issued the ingredients of 1 store-day. 1 sale taken up.")
        self.assertEqual(self.pressed(shop), "Nothing new to issue.")
        self.assertEqual(self.took(shop), (2, 160))
        (iss,) = shop.issues.values()
        self.assertEqual((iss["posting_date"], iss["sales"], iss["store"]), (TODAY, "DN1 SO1", fs.STORE))
        (ln,) = iss["lines"]
        self.assertEqual((ln["sale"], ln["row"], ln["server"], [c["sale"] for c in iss["checks"]]), ("O1", "DN1-0", "head@x", ["O1"]))   # the till's order, to open

    def test_d2_the_tills_own_hand_over_is_never_taken_a_second_time(self):
        h, n = till("DLV1", "O1", 2)
        shop = self.shop([placed("O1", 2), h], [n])
        self.pressed(shop)
        self.pressed(shop)
        self.assertEqual(self.took(shop), (2, 160))
        self.assertEqual(shop.calls.count("LIST Delivery Note"), 2)     # an order the till handed over whole is not looked into
        h["custom_sale_order_reference_number"] = None                  # a hand-over that does not say its Sales Order: its order does
        shop = self.shop([placed("O1", 2), h], [n])
        self.pressed(shop)
        self.assertEqual((self.took(shop), shop.calls.count("LIST Delivery Note")), ((2, 160), 1))

    def test_d3_part_at_the_till_and_part_by_the_back_office_each_once(self):
        h, n = till("DLV1", "O1", 1)
        for notes in ([n, note("DN1", 2)], [note("DN1", 2, at="12:00:00"), n]):
            shop = self.shop([placed("O1", 3), h], notes)
            self.pressed(shop)
            self.assertEqual(self.took(shop), (3, 240))

    def test_d4_a_hand_over_before_deliveries_counted_hides_no_later_note(self):
        h, n = till("DLV1", "O1", 1)
        shop = self.shop([placed("O1", 2), h], [n, note("DN1", 1)], settings_=fs.settings(deliveries_from=f"{TODAY} 14:00:00"))
        self.pressed(shop)
        self.assertEqual(self.took(shop), (2, 160))

    def test_d5_a_changed_order_counts_what_was_delivered(self):
        shop = self.shop([placed("O1", 2), placed("O2", 3, replaces="O1")], [note("DN1", 3)])
        self.pressed(shop)
        self.assertEqual(self.took(shop), (3, 240))
        self.assertEqual([ln["sale"] for i in shop.issues.values() for ln in i["lines"]], ["O2"])

    def test_d6_a_note_canceled_and_delivered_again_is_taken_once(self):
        dn = note("DN1", 2)
        shop = self.shop([placed("O1", 2)], [dn])
        self.pressed(shop)
        dn["docstatus"] = 2
        shop.notes.append(note("DN2", 1, at="16:00:00"))
        self.pressed(shop)
        shop.notes.append(note("DN3", 1, at="17:00:00"))
        self.pressed(shop)
        self.assertEqual((self.took(shop), self.pressed(shop)), ((2, 160), "Nothing new to issue."))
        shop.notes.append(note("DN4", 2, at="18:00:00"))        # more than the canceled note held: this food is new
        self.pressed(shop)
        self.assertEqual(self.took(shop), (4, 320))

    def test_d7_a_canceled_note_whose_issue_waits_for_stock_is_not_taken_again_but_one_left_out_is(self):
        for status, buns in (("Short", 2), ("Left out", 2)):
            dn = note("DN1", 2)
            shop = self.shop([placed("O1", 2)], [dn], stock={"BUN": 20, "PATTY": 0})
            self.pressed(shop)
            (iss,) = shop.issues.values()
            self.assertEqual(iss["status"], "Short")
            iss["status"], dn["docstatus"] = status, 2
            shop.notes.append(note("DN2", 2, at="16:00:00"))
            shop.stock["PATTY"] = 20
            self.pressed(shop)
            self.assertEqual(20 - shop.stock["BUN"], buns, status)

    def test_d8_goods_brought_back_to_the_back_office_give_back_the_sale_not_the_food(self):
        shop = self.shop([placed("O1", 2)], [note("DN1", 2), note("RET1", -1, at="16:00:00", is_return=1, return_against="DN1")])
        self.pressed(shop)
        self.assertEqual(self.took(shop), (2, 80))

    def test_d9_two_orders_on_one_note(self):
        shop = self.shop([placed("O1", 1), placed("O2", 1, so="SO2")], [note("DN1", 1, more=[("SO2", "BURGER", 1, None)])])
        self.pressed(shop)
        self.assertEqual((self.took(shop), sorted(shop.issues.popitem()[1]["sales"].split("\n"))), ((2, 160), ["DN1 SO1", "DN1 SO2"]))

    def test_d10_a_hold_on_the_order_leaves_its_ingredient_out(self):
        o = placed("O1", 2)
        o["items"].append(line("O1-2", 2, "Order", "NO-PATTY", net_amount=0, so_detail="SO1-2", **{bo.UNDER: "O1-1"}))
        for linked in (True, False):            # an order placed before its lines named the Sales Order's
            if not linked:
                for ln in o["items"]:
                    ln.pop("so_detail")
            shop = self.shop([o], [note("DN1", 2, more=[("SO1", "NO-PATTY", 2, "SO1-2")])],
                             settings_=fs.settings(holds=[{"hold": "NO-PATTY", "ingredient": "PATTY"}]))
            shop.items["NO-PATTY"] = {"is_stock_item": 0}
            self.pressed(shop)
            self.assertEqual((shop.stock["BUN"], shop.stock["PATTY"]), (18, 20))

    def test_d11_a_paid_sale_delivered_from_its_invoice(self):
        s = sale("S1", [line("S1-1", 1), line("S1-2", 2, "FulFillment", "COFFEE")], consolidated_invoice="SI1", creation=f"{TODAY} 12:00:00")
        dn = note("DN1", 2, item="COFFEE")
        dn["items"][0].update(against_sales_order=None, so_detail=None, against_sales_invoice="SI1", si_detail="SI1-2")
        own = note("N-S1", 1, at="12:00:01")            # the till's own note of the burger taken now
        own["items"][0].update(against_sales_order=None, so_detail=None, against_sales_invoice="SI1", si_detail="SI1-1")
        shop = self.shop([s], [own, dn])
        self.pressed(shop)
        self.assertEqual((shop.stock["BUN"], round(1 - shop.stock["BEANS"], 6)), (19, 0.036))     # the burger taken now, once; two coffees
        h = handed("DLV1", "S1", 2, "S1-2", "FulFillment", consolidated_invoice="SI1", creation=f"{TODAY} 13:00:00", at="13:00:00")
        h["items"][0]["item_code"] = "COFFEE"
        own = dict(dn, name="N-DLV1", creation=f"{TODAY} 13:00:01", posting_time="13:00:01")
        shop = self.shop([s, h], [own])
        self.pressed(shop)
        self.assertEqual(round(1 - shop.stock["BEANS"], 6), 0.036)      # the till handed it over: its own note adds nothing

    def test_d11b_a_sale_paid_long_before_its_delivery_and_another_customers_beside_it(self):
        """Found by its customer, whatever its age: a site keeps no index on a sale's invoice, and 92 days of a chain's sales are
        as slow to read as all of them."""
        sales, notes = [], []
        for n, day, who in (("S91", "2026-07-23", "CUST A"), ("S93", "2026-07-21", "CUST B")):
            sales.append(sale(n, [line(f"{n}-1", 2, "FulFillment")], consolidated_invoice=f"SI-{n}", customer=who, day=day, creation=f"{day} 12:00:00"))
            notes.append(note(f"DN-{n}", 2, customer=who))
            notes[-1]["items"][0].update(against_sales_order=None, so_detail=None, against_sales_invoice=f"SI-{n}", si_detail=f"SI-{n}-1")
        notes.append(note("DN-DESK", 5, customer="CUST C"))     # an invoice made in Desk: not the till's
        notes[-1]["items"][0].update(against_sales_order=None, so_detail=None, against_sales_invoice="SI-DESK", si_detail="SI-DESK-1")
        shop = self.shop(sales, notes)
        self.assertEqual(self.pressed(shop), "Issued the ingredients of 1 store-day. 2 sales taken up.")
        self.assertEqual((self.took(shop), self.pressed(shop)), ((4, 320), "Nothing new to issue."))

    def test_d11c_many_paid_sales_of_customers_with_long_names_fit_the_address(self):
        sales, notes = [], []
        for i in range(60):
            who = f"Bäckerei Müller und Söhne Großhandel Niederösterreich {i:03d}"
            sales.append(sale(f"S{i}", [line(f"S{i}-1", 1, "FulFillment")], consolidated_invoice=f"ACC-SINV-2026-{i:05d}", customer=who, creation=f"{TODAY} 12:00:00"))
            notes.append(note(f"DN{i}", 1, customer=who))
            notes[-1]["items"][0].update(against_sales_order=None, so_detail=None, against_sales_invoice=f"ACC-SINV-2026-{i:05d}", si_detail=f"SI{i}-1")
        shop = self.shop(sales, notes, stock={"BUN": 100, "PATTY": 100})      # the fake refuses a request line over 4,094 bytes
        self.pressed(shop)
        self.assertEqual(100 - shop.stock["BUN"], 60)

    def test_d12_an_invoice_of_the_order_beside_it_is_still_the_orders_note(self):
        dn = note("DN1", 2)
        dn["items"][0].update(against_sales_invoice="SI1", si_detail="SI1-1")
        shop = self.shop([placed("O1", 2)], [dn])
        self.pressed(shop)
        self.assertEqual(self.took(shop), (2, 160))

    def test_d13_an_order_taken_in_desk_is_not_the_tills(self):
        shop = self.shop([], [note("DN1", 2, so="SO-DESK")])
        self.assertEqual((self.pressed(shop), shop.issues), ("Nothing new to issue.", {}))

    def test_d14_a_site_not_updated_books_as_before(self):
        h, _n = till("DLV1", "O1", 2)
        old = fs.settings()
        del old["deliveries_from"]                  # the field and the right came with one update
        shop = fs.FakeTenant(sales=[placed("O1", 2), h, placed("O2", 5, so="SO2")], notes=None, settings_=old)
        self.pressed(shop)
        self.assertEqual(self.took(shop), (2, 160))
        self.assertNotIn("deliveries_from", shop.settings[fs.CO])       # nothing written there

    def test_d14b_a_right_taken_away_leaves_no_dish_unissued(self):
        for moment in ("2026-10-20 00:00:00", None):                    # a site that has pressed since its update, and one that has not
            shop = fs.FakeTenant(sales=[placed("O1", 2)], notes=None, settings_=fs.settings(deliveries_from=moment))
            self.assertEqual((self.pressed(shop), shop.issues), (test_service.app.REFUSED, {}))
            shop.notes = [note("DN1", 2)]
            if moment:                                                  # given back: the next press takes them
                self.pressed(shop)
                self.assertEqual(self.took(shop), (2, 160))

    def test_d15_the_first_press_after_the_update_counts_from_that_moment(self):
        shop = self.shop([placed("O1", 2)], [note("DN1", 2, at="09:00:00")], settings_=fs.settings(deliveries_from=None))
        self.assertEqual(self.pressed(shop), "From now on, orders delivered without the till are counted too. Earlier delivery "
                         "notes are not: take those ingredients off by hand if you have not yet.")
        self.assertEqual(shop.settings[fs.CO]["deliveries_from"][:16], f"{TODAY} 10:00")     # the site's own clock
        self.assertEqual(self.took(shop), (0, 0))       # its ingredients were taken off by hand, as 1.3.0's guide said
        shop.sales.append(placed("O2", 1, so="SO2"))
        shop.notes.append(note("DN2", 1, so="SO2"))
        self.pressed(shop)
        self.assertEqual(self.took(shop), (1, 80))

    def test_d16_an_order_an_old_version_took_at_its_placing_is_not_taken_again(self):
        shop = self.shop([placed("O1", 2, day="2026-10-20"), placed("O2", 3, replaces="O1")], [note("DN1", 3)])
        shop.issues["OLD"] = {"name": "OLD", "company": fs.CO, "store": fs.STORE, "issue_from": fs.STORE, "posting_date": "2026-10-20", "posting_time": "10:00:00",
                              "status": "Issued", "sales": "O1", "checks": [], "parts": [], "stock_entry": "X", "covers": 1, "food_sales": 160,
                              "lines": [{"sale": "O1", "item_code": "BURGER", "qty": 2, "amount": 160, "row": "O1-1", "has_recipe": 1, "under": ""}]}
        self.pressed(shop)
        self.assertEqual(self.took(shop), (1, 240))
        self.assertIn("DN1 SO1: taken off stock when it was ordered", [i["note"] for i in shop.issues.values() if i["name"] != "OLD"][0])

    def test_d17_a_store_with_none_is_short_and_the_next_press_takes_it_once(self):
        shop = self.shop([placed("O1", 2)], [note("DN1", 2)], stock={"BUN": 20, "PATTY": 0})
        self.assertIn("short of stock", self.pressed(shop))
        shop.stock["PATTY"] = 20
        self.pressed(shop)
        self.pressed(shop)
        self.assertEqual(self.took(shop), (2, 160))

    def test_d19_a_note_issued_before_the_look_back_is_not_taken_again(self):
        old = note("DN1", 2, day="2026-10-10")
        for more in (note("DN2", 1), note("RET1", -1, is_return=1, return_against="DN1")):
            shop = self.shop([placed("O1", 3, day="2026-09-30")], [old, more], settings_=fs.settings(start_from="2026-09-01 00:00:00", deliveries_from="2026-09-01 00:00:00"))
            shop.issues["OLD"] = {"name": "OLD", "company": fs.CO, "store": fs.STORE, "issue_from": fs.STORE, "posting_date": "2026-10-10", "posting_time": "15:00:00",
                                  "status": "Issued", "sales": "DN1 SO1", "checks": [], "parts": [], "stock_entry": "X", "covers": 1, "food_sales": 160,
                                  "lines": [{"sale": "O1", "item_code": "BURGER", "qty": 2, "amount": 160, "row": "DN1-0", "has_recipe": 1, "under": ""}]}
            self.pressed(shop)
            self.assertEqual(self.took(shop), (1, 240) if more["name"] == "DN2" else (0, 80))     # an order placed weeks before counts

    def test_d20_a_full_return_before_the_first_press_hides_no_delivery(self):
        shop = self.shop([placed("O1", 2)], [note("DN1", 2), note("RET1", -2, at="16:00:00", is_return=1, return_against="DN1")])
        self.pressed(shop)
        self.assertEqual(self.took(shop), (2, 0))
        h, n = till("DLV1", "O1", 1)
        shop = self.shop([placed("O1", 2), h], [n, note("RET1", -1, at="14:00:00", is_return=1, return_against=n["name"]), note("DN1", 1)])
        self.pressed(shop)
        self.assertEqual(20 - shop.stock["BUN"], 2)

    def test_d21_a_note_canceled_after_its_issue_and_handed_over_at_the_till(self):
        dn = note("DN1", 2)
        shop = self.shop([placed("O1", 3)], [dn])
        self.pressed(shop)
        dn["docstatus"] = 2
        for i, name in enumerate(("DLV1", "DLV2", "DLV3")):      # in three visits, a press after each: the third is new food
            h, n = till(name, "O1", 1, at=f"1{6 + i}:00:00")
            n["items"][0]["name"] = f"N-{name}-0"
            shop.sales.append(h)
            shop.notes.append(n)
            self.pressed(shop)
        self.assertEqual((self.took(shop), self.pressed(shop)), ((3, 240), "Nothing new to issue."))

    def test_d22_the_store_on_the_note_not_the_tills(self):
        dn = note("DN1", 2)
        dn["items"][0]["warehouse"] = "Bakery - CC"
        shop = self.shop([placed("O1", 2)], [dn])
        self.pressed(shop)
        self.assertEqual([(i["store"], i["issue_from"]) for i in shop.issues.values()], [("Bakery - CC", "Bakery - CC")])

    def test_d18_hundreds_of_orders_with_long_names_stay_under_the_sites_limit(self):
        sales, notes = [], []
        for i in range(300):
            so = f"COMMANDE-ÉTÉ-PARIS-2026-{i:05d}"
            sales.append(placed(f"TICKET-PARIS-RIVOLI-2026-{i:05d}", 1, so=so))
            notes.append(note(f"BL-PARIS-2026-{i:05d}", 1, so=so))
        shop = self.shop(sales, notes, stock={"BUN": 400, "PATTY": 400})
        self.pressed(shop)              # the stand-in refuses a request line over 4,094 bytes
        self.assertEqual(400 - shop.stock["BUN"], 300)


class Tables(unittest.TestCase):
    svc, press, issue = (getattr(test_service.ServiceTest, k) for k in ("svc", "press", "issue"))

    def paid(self, name, check, at, day=TODAY, tip=0):
        return sale(name, [line(f"{name}-1", 1)], day=day, at=at, custom_mpos_check=check, custom_mpos_tip_amount=tip)

    def checks(self, **rows):
        return {k: dict({"place": "T1", "covers": 2, "server": "sam@x", "status": "closed", "opened_at": v} if isinstance(v, str) else v)
                for k, v in rows.items()}

    def test_t1_from_opening_the_check_to_its_last_payment(self):
        shop = fs.FakeTenant(sales=[self.paid("S1", "C1", "13:00:00"), self.paid("S2", "C2", "13:10:00"), self.paid("S3", "C2", "13:25:30"),
                                    self.paid("S4", "C3", "0:30:00", day="2026-10-22"), self.paid("S5", "C4", "9:00:00"),
                                    self.paid("S6", "C5", "14:00:00"), self.paid("S7", "TAB", "14:00:00"), sale("S8", [line("S8-1", 1)])])
        shop.open_checks = self.checks(C1="2026-10-22 12:15:00", C2="2026-10-22 12:25:00.5", C3="2026-10-21 23:15:00", C4="2026-10-21 20:00:00",
                                       C5={"place": "T2", "status": "open", "opened_at": "2026-10-22 13:00:00"},
                                       TAB={"label": "Ana", "status": "closed", "opened_at": "2026-10-22 13:00:00"})
        shop.places = {"T1": "Table 1", "T2": "Table 2"}
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual({c["sale"]: c["minutes"] for c in iss["checks"]},
                         {"S1": 45, "S2": 60, "S3": 0, "S4": 75, "S5": 0, "S6": 0, "S7": 0, "S8": 0})      # a split bill: its last payment, once
        self.assertEqual((iss["table_minutes"], iss["tables_timed"], iss["table_average"]), (180, 3, "60 min"))

    def test_t2_a_day_of_two_presses_has_one_average_on_both_rows(self):
        shop = fs.FakeTenant(sales=[self.paid("S1", "C1", "13:00:00")])
        shop.open_checks = self.checks(C1="2026-10-22 12:20:00", C2="2026-10-22 18:00:00")
        shop.places = {"T1": "Table 1"}
        self.issue(shop)
        shop.sales.append(self.paid("S2", "C2", "19:20:00"))
        self.issue(shop)
        self.assertEqual([(i["table_minutes"], i["table_average"]) for i in shop.issues.values()], [(40, "60 min"), (80, "60 min")])

    def test_t5_an_average_a_busy_press_had_no_time_for_is_put_right_by_the_next(self):
        shop = fs.FakeTenant(sales=[self.paid("S1", "C1", "13:00:00")])
        shop.open_checks, shop.places = self.checks(C1="2026-10-22 12:20:00"), {"T1": "Table 1"}
        self.issue(shop)
        (iss,) = shop.issues.values()
        iss["table_average"] = "99 min"
        shop.sales.append(sale("S2", [line("S2-1", 1)], at="18:00:00"))         # counter sales only: their row shows the day's too
        self.issue(shop)
        self.assertEqual([i["table_average"] for i in shop.issues.values()], ["40 min", "40 min"])

    def test_t3_an_error_in_the_minutes_stops_no_issue(self):
        shop = fs.FakeTenant(sales=[self.paid("S1", "C1", "13:00:00")])
        shop.open_checks, shop.places = self.checks(C1="2026-10-22 12:20:00"), {"T1": "Table 1"}
        rows = shop.rows

        def refused(doctype, fields, *a, **k):
            if "table_average" in fields:           # a site not updated yet: its issues have no such field
                raise test_service.app.TenantError("LIST -> HTTP 417", 417, "DataError")
            return rows(doctype, fields, *a, **k)
        shop.rows = refused
        self.assertEqual(self.issue(shop)[1]["message"]["body"], "Issued the ingredients of 1 store-day. 1 sale taken up.")

    def test_t4_the_average_in_words(self):
        self.assertEqual([bo.average_said(*x) for x in ((0, 0), (52, 1), (155, 3), (None, None))], ["", "52 min", "52 min", ""])
        self.assertEqual(datetime.date.fromisoformat(TODAY).year, 2026)


class MenuCheck(unittest.TestCase):
    """*Check allergens* on a check record made from the checks' own list."""
    svc, press = (getattr(test_service.ServiceTest, k) for k in ("svc", "press"))

    def check(self, shop, name="RBO-ALC-1", **doc):
        shop.checks[name] = dict({"name": name}, **doc)
        return self.press(self.svc(shop), "/press/menucheck", bo.dt("Allergen Check"), [name])[1], shop.checks[name]

    def test_a1_the_whole_menu_into_the_record_pressed(self):
        shop = fs.FakeTenant()
        out, doc = self.check(shop)
        self.assertEqual((doc["items_checked"], list(shop.checks)), (2, ["RBO-ALC-1"]))        # the two dishes with a recipe; no second record
        self.assertIn("Misses an allergen of its recipe", {r["finding"] for r in doc["lines"]})
        self.assertNotIn("open_record", out)
        self.assertEqual((out["refresh"], out["message"]["body"]), (True, "1 dish misses an allergen of its recipe. The findings are below."))

    def test_a2_one_item_group_and_those_under_it(self):
        shop = fs.FakeTenant()
        shop.items["BURGER"]["item_group"], shop.items["COFFEE"]["item_group"], shop.groups = "Grill", "Drinks", {"Grill": "Food"}
        self.assertEqual(self.check(shop, item_group="Food")[1]["items_checked"], 1)

    def test_a3_a_group_with_no_recipe_and_a_menu_too_long_say_what_to_do(self):
        shop = fs.FakeTenant()
        out, doc = self.check(shop, item_group="Wine")
        self.assertEqual((out["message"]["body"], "items_checked" in doc),
                         ("No dish in Wine has a recipe. Give the dishes their recipes, or choose another item group, then press again.", False))
        shop.items.update({f"D{i}": {"is_stock_item": 0, "default_bom": "BOM-BURGER"} for i in range(299)})
        self.assertIn("Choose a smaller item group, save, then press again", self.check(shop)[0]["message"]["body"])

    def test_a5_a_cake_baked_in_batches_and_kept_in_stock_is_checked_too(self):
        shop = fs.FakeTenant()
        shop.items["CAKE"] = {"is_stock_item": 1, "default_bom": "BOM-BURGER"}
        shop.items["SAUCE"] = {"is_stock_item": 1, "is_sales_item": 0, "default_bom": "BOM-BURGER"}     # never sold: its dish is checked
        self.assertEqual(self.check(shop)[1]["items_checked"], 3)

    def test_a4_nothing_found_is_said_and_kept(self):
        shop = fs.FakeTenant()
        shop.items["BURGER"]["pp_rbo_allergens"], shop.items["COFFEE"]["pp_rbo_allergens"] = "Cereals containing gluten, Sesame", "Milk"
        out, doc = self.check(shop)
        self.assertEqual((out["message"]["body"], doc["items_checked"], doc["flagged"], doc["lines"]), ("Nothing found in 2 items: every allergen of the recipes is named.", 2, 0, []))


if __name__ == "__main__":
    unittest.main()
