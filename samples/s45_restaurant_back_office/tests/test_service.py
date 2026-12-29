"""S45's laptop tests: the real service, a stand-in for the shop's record API (``fakeshop.py``), presses signed exactly
as the shop signs them (base64 HMAC-SHA256 of ``<timestamp>.<body>``, sorted-key compact JSON).

    python3 -m unittest discover -s samples/s45_restaurant_back_office/tests -p 'test_*.py'

On our test bench the real Desk buttons were pressed on a café's real till sales; these prove the service's own duties
fast, and are what the mutation canary turns RED."""

import base64
import datetime
import hashlib
import hmac
import json
import os
import sys
import time
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import backoffice as bo  # noqa: E402
import fakeshop as fs  # noqa: E402

SECRETS = {"issue": "s45-issue", "foodcost": "s45-foodcost", "allergens": "s45-allergens", "menucheck": "s45-menucheck"}
NOW = datetime.datetime(2026, 10, 22, 14, 0, tzinfo=datetime.timezone.utc).timestamp()


def body(doctype, names):
    return {"point": "desk_action/1", "context": {"v": 1, "action": "a1", "label": "x", "user": "mgr@x", "lang": "en",
                                                   "idempotency_key": "k1", "inputs": {},
                                                   "records": [{"doctype": doctype, "name": n, "fields": {"name": n}}
                                                               for n in names]}}


def signed(payload, secret, ts=None):
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ts = str(int(ts or time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}, raw


class Clock:
    def __init__(self, step=0.0):
        self.t, self.step = 0.0, step

    def __call__(self):
        self.t += self.step
        return self.t


def by_name(app, real):
    """A site's list reads once the app's role has lost *Read* on Item: 200, each item by its name and a few words, through the service's own door."""
    def rows(doctype, fields, *a, **k):
        got = real(doctype, fields, *a, **k)
        if doctype != "Item":
            return got
        with unittest.mock.patch.object(app.Tenant, "_data", return_value=[{f: r[f] for f in ("name", "item_name", "item_group") if f in r} for r in got]):
            return app.Tenant("https://x.example", "k", "s").rows(doctype, fields, [])
    return rows


class ServiceTest(unittest.TestCase):
    def svc(self, shop, clock=None, now=NOW):
        conf = {f"PP_SECRET_{k.upper()}": v for k, v in SECRETS.items()}
        return app.Service(conf, tenant=shop, clock=clock or Clock(), now=lambda: now)

    def press(self, svc, path, doctype, names, secret=None):
        sub = app.SUBS[path]
        h, raw = signed(body(doctype, names), secret or SECRETS[sub])
        return svc.handle("POST", path, h, raw)

    def issue(self, shop, **kw):
        return self.press(self.svc(shop, **kw), "/press/issue", "PP RBO Settings", [fs.CO])

    # ── Issue ingredients ──
    def test_i0_a_list_without_a_field_that_was_asked_for_is_a_right_lost(self):
        """What a site answers an app whose role has lost *Read* on Item: 200, the names, and no error."""
        door, names = app.Tenant("https://x.example", "k", "s"), [{"name": "A", "item_name": "A"}]
        with unittest.mock.patch.object(app.Tenant, "_data", return_value=names):
            self.assertEqual(door.rows("Item", ["name", "item_name"], []), names)
            with self.assertRaises(app.TenantError) as e:
                door.rows("Item", ["name", "default_bom"], [])
        self.assertEqual(e.exception.code, 403)

    def test_i0b_without_the_items_recipes_no_sale_is_marked_issued(self):
        shop = fs.FakeTenant(stock={"BUN": 20, "PATTY": 20})
        shop.rows = by_name(app, shop.rows)
        shop.sales = [{"name": "S1", "posting_date": "2026-10-22", "posting_time": "12:00:00", "owner": "ana@x", "set_warehouse": fs.STORE,
                       "pos_profile": "Café", "company": fs.CO, "docstatus": 1, "items": [{"name": "r1", "item_code": "BURGER", "qty": 1, "stock_qty": 1, "net_amount": 80}]}]
        code, out = self.issue(shop)
        self.assertEqual((code, out["message"]["body"], shop.issues, shop.entries), (200, app.REFUSED, {}, {}))

    def test_i19_a_hold_a_swap_and_a_plain_dish_move_the_right_stock(self):
        shop = fs.FakeTenant(settings_=fs.settings(holds=[{"hold": "NO-PATTY", "ingredient": "PATTY"}]),
                             stock={"BUN": 20, "PATTY": 20, "MILK": 5, "BEANS": 1, "OATMILK": 5})
        shop.items.update({"NO-PATTY": {"is_stock_item": 0, "stock_uom": "Nos"},
                           "LATTE": {"is_stock_item": 0, "default_bom": "BOM-LATTE", "stock_uom": "Nos"},
                           "OAT": {"is_stock_item": 0, "default_bom": "BOM-OAT", "stock_uom": "Nos"},
                           "WHOLE": {"is_stock_item": 0, "default_bom": "BOM-WHOLE", "stock_uom": "Nos"},
                           "OATMILK": {"is_stock_item": 1, "stock_uom": "Litre"}})
        shop.boms.update({"BOM-LATTE": {"docstatus": 1, "is_active": 1, "quantity": 1,
                                        "items": [{"item_code": "BEANS", "stock_qty": 0.018}]},       # no milk in the dish
                          "BOM-OAT": {"docstatus": 1, "is_active": 1, "quantity": 1,
                                      "items": [{"item_code": "OATMILK", "stock_qty": 0.3}]},
                          "BOM-WHOLE": {"docstatus": 1, "is_active": 1, "quantity": 1,
                                        "items": [{"item_code": "MILK", "stock_qty": 0.3}]}})
        shop.sales = [{"name": "S1", "posting_date": "2026-10-22", "posting_time": "12:00:00", "owner": "ana@x",
                       "set_warehouse": fs.STORE, "pos_profile": "Café", "company": fs.CO, "docstatus": 1,
                       "items": [{"name": "r1", "item_code": "BURGER", "qty": 1, "stock_qty": 1, "net_amount": 80},
                                 {"name": "r2", "item_code": "NO-PATTY", "qty": 1, "stock_qty": 1, "net_amount": 0,
                                  bo.UNDER: "r1"},                                             # a hold under it
                                 {"name": "r3", "item_code": "BURGER", "qty": 1, "stock_qty": 1, "net_amount": 80},
                                 {"name": "r4", "item_code": "LATTE", "qty": 1, "stock_qty": 1, "net_amount": 4},
                                 {"name": "r5", "item_code": "OAT", "qty": 1, "stock_qty": 1, "net_amount": 0.75,
                                  bo.UNDER: "r4"},                                             # a swap: oat for whole
                                 {"name": "r6", "item_code": "LATTE", "qty": 1, "stock_qty": 1, "net_amount": 4},
                                 {"name": "r7", "item_code": "WHOLE", "qty": 1, "stock_qty": 1, "net_amount": 0,
                                  bo.UNDER: "r6"}]}]                                           # a plain latte
        self.assertEqual(self.issue(shop)[0], 200)
        (se,) = shop.entries.values()
        self.assertEqual({r["item_code"]: round(r["qty"], 6) for r in se["items"]},
                         {"BUN": 2, "PATTY": 1, "BEANS": 0.036, "OATMILK": 0.3, "MILK": 0.3})
        self.assertEqual((shop.stock["PATTY"], round(shop.stock["MILK"], 6), round(shop.stock["OATMILK"], 6)), (19, 4.7, 4.7))
        (iss,) = shop.issues.values()
        self.assertEqual(iss["note"], "")                                   # the hold is not named as a dish with no recipe
        self.assertEqual([(ln["row"], ln["under"]) for ln in iss["lines"]][:2], [("r1", ""), ("r2", "r1")])

    def test_i19b_a_short_issue_tried_again_keeps_the_hold(self):
        shop = fs.FakeTenant(settings_=fs.settings(holds=[{"hold": "NO-PATTY", "ingredient": "PATTY"}]),
                             stock={"BUN": 20, "PATTY": 0, "MILK": 5, "BEANS": 1})
        shop.items["NO-PATTY"] = {"is_stock_item": 0, "stock_uom": "Nos"}
        shop.sales = [{"name": "S1", "posting_date": "2026-10-22", "posting_time": "12:00:00", "owner": "ana@x",
                       "set_warehouse": fs.STORE, "pos_profile": "Café", "company": fs.CO, "docstatus": 1,
                       "items": [{"name": "r1", "item_code": "BURGER", "qty": 1, "stock_qty": 1, "net_amount": 80},
                                 {"name": "r2", "item_code": "NO-PATTY", "qty": 1, "stock_qty": 1, "net_amount": 0,
                                  bo.UNDER: "r1"},
                                 {"name": "r3", "item_code": "BURGER", "qty": 1, "stock_qty": 1, "net_amount": 80}]}]
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual(iss["status"], "Short")
        shop.stock["PATTY"] = 5                                           # the delivery is in
        iss["parts"] = []                                                 # the retry works it out again from its lines
        self.issue(shop)
        (se,) = shop.entries.values()
        self.assertEqual({r["item_code"]: r["qty"] for r in se["items"]}, {"BUN": 2, "PATTY": 1})

    def test_i20_each_sale_carries_its_checks_covers_turn_server_and_tip(self):
        shop = fs.FakeTenant()
        shop.sales[0].update(custom_mpos_check="CHK1", custom_mpos_tip_amount=12.5, custom_mpos_service_mode="Eat in")
        shop.sales[1].update(custom_mpos_tip_amount=1.0, custom_mpos_service_mode="To go")
        shop.places = {"a1b2c3": "Table 3"}                                # the till names a table by a hash
        shop.open_checks = {"CHK1": {"place": "a1b2c3", "label": "", "covers": 4, "server": "sam@x",
                                     "opened_at": "2026-10-22 11:40:00", "service_mode": "Eat in"}}
        self.assertEqual(self.issue(shop)[0], 200)
        (iss,) = shop.issues.values()
        self.assertEqual([(r["sale"], r["place"], r["server"], r["covers"], r["turn"], r["tip"]) for r in iss["checks"]],
                         [("S1", "Table 3", "sam@x", 4, 1, 12.5), ("S2", "", "ben@x", 0, 0, 1.0)])
        self.assertEqual((iss["covers"], iss["turns"], iss["tips"]), (4, 1, 13.5))    # the day's figures the report reads
        self.assertEqual({ln["sale"]: ln["server"] for ln in iss["lines"]}, {"S1": "sam@x", "S2": "ben@x"})

    def test_i20c_issues_written_before_1_2_3_get_their_days_figures_from_their_checks(self):
        shop = fs.FakeTenant(sales=[])
        old = {"company": fs.CO, "status": "Issued", "covers": 0, "turns": 0, "tips": 0, "sales": ""}
        shop.issues = {
            "RBO-ISS-00001": dict(old, name="RBO-ISS-00001", posting_date="2026-10-20",
                                  checks=[{"sale": "A", "covers": 4, "turn": 1, "tip": 12.5},
                                          {"sale": "B", "covers": 0, "turn": 0, "tip": 1.0}]),
            "RBO-ISS-00002": dict(old, name="RBO-ISS-00002", posting_date="2026-10-21",
                                  checks=[{"sale": "C", "covers": 0, "turn": 0, "tip": 2.25}]),   # a check's later sale
            "RBO-ISS-00003": dict(old, name="RBO-ISS-00003", posting_date="2026-10-21", checks=[]),   # counter sales only
            "RBO-ISS-00004": dict(old, name="RBO-ISS-00004", posting_date="2026-10-21", covers=3, turns=1, tips=5.0,
                                  checks=[{"sale": "D", "covers": 3, "turn": 1, "tip": 5.0}])}    # written by 1.2.3
        code, out = self.issue(shop)
        self.assertEqual(code, 200, out)
        got = {n: (i["covers"], i["turns"], i["tips"]) for n, i in shop.issues.items()}
        self.assertEqual(got, {"RBO-ISS-00001": (4, 1, 13.5), "RBO-ISS-00002": (0, 0, 2.25),
                               "RBO-ISS-00003": (0, 0, 0), "RBO-ISS-00004": (3, 1, 5.0)})
        self.assertIn("2 earlier issues now show their covers, turns and tips.", out["message"]["body"])
        shop.calls.clear()
        code, out = self.issue(shop)                                     # filled once: the next press writes none
        self.assertNotIn("PUT PP RBO Issue", shop.calls)
        self.assertEqual(out["message"]["body"], "Nothing new to issue.")

    def test_i20e_the_fill_takes_the_newest_day_first_and_stops_at_the_budget(self):
        def old_issues():
            return {n: {"name": n, "company": fs.CO, "status": "Issued", "sales": "", "posting_date": d,
                        "covers": 0, "turns": 0, "tips": 0, "checks": [{"sale": n, "covers": 2, "turn": 1, "tip": 1.0}]}
                    for n, d in (("RBO-ISS-00001", "2026-10-19"), ("RBO-ISS-00002", "2026-10-21"))}
        shop = fs.FakeTenant(sales=[])
        shop.issues = old_issues()
        most, app.MOST_FILLS = app.MOST_FILLS, 1
        try:
            self.issue(shop)
        finally:
            app.MOST_FILLS = most
        self.assertEqual([i["covers"] for i in shop.issues.values()], [0, 2])          # the newer day first
        shop = fs.FakeTenant(sales=[])
        shop.issues = old_issues()
        self.issue(shop, clock=Clock(step=3.0))                                           # no time left: nothing written
        self.assertNotIn("PUT PP RBO Issue", shop.calls)

    def test_i20d_a_fill_that_cannot_read_the_checks_leaves_the_press_as_it_was(self):
        shop = fs.FakeTenant(refuse=("LIST PP RBO Issue Sale", 403))
        shop.issues = {"RBO-ISS-00009": {"name": "RBO-ISS-00009", "company": fs.CO, "status": "Issued", "sales": "",
                                         "posting_date": "2026-10-20", "covers": 0, "turns": 0, "tips": 0,
                                         "checks": [{"sale": "A", "covers": 4, "turn": 1, "tip": 12.5}]}}
        code, out = self.issue(shop)
        self.assertEqual(code, 200, out)
        self.assertIn("Issued the ingredients of 1 store-day", out["message"]["body"])
        self.assertEqual(shop.issues["RBO-ISS-00009"]["covers"], 0)

    def test_i20b_a_site_that_has_not_given_the_check_reads_still_books_its_issue(self):
        shop = fs.FakeTenant(refuse=("LIST Retail Open Check", 403))   # 1.0.x's rights: no read on the till's checks yet
        shop.sales[0].update(custom_mpos_check="CHK1")
        shop.open_checks = {"CHK1": {"place": "a1b2c3", "label": "", "covers": 4, "server": "sam@x",
                                     "opened_at": "2026-10-22 11:40:00", "service_mode": "Eat in"}}
        self.assertEqual(self.issue(shop)[0], 200)
        (iss,) = shop.issues.values()
        self.assertEqual(iss["status"], "Issued")
        self.assertEqual(len(shop.entries), 1)

    def test_i1_one_issue_per_store_and_day_and_its_material_issue(self):
        shop = fs.FakeTenant()
        code, out = self.issue(shop)
        self.assertEqual(code, 200, out)
        (iss,) = shop.issues.values()
        self.assertEqual((iss["status"], iss["sales"], iss["store"], iss["posting_time"]), ("Issued", "S1\nS2", fs.STORE, "12:30:00"))
        (se,) = shop.entries.values()
        self.assertEqual({r["item_code"]: round(r["qty"], 6) for r in se["items"]},
                         {"BUN": 2, "PATTY": 2, "BEANS": 0.018, "MILK": 0.15})
        self.assertEqual((se["pp_rbo_issue"], iss["stock_entry"], se["posting_date"]), (iss["name"], se["name"], "2026-10-22"))
        self.assertIn("Issued the ingredients of 1 store-day", out["message"]["body"])

    def test_i2_the_issue_is_written_before_the_stock_entry(self):
        shop = fs.FakeTenant()
        self.issue(shop)
        writes = [c for c in shop.calls if c.startswith(("POST", "PUT"))]
        self.assertLess(writes.index("POST PP RBO Issue"), writes.index("POST Stock Entry"))

    def test_i3_a_press_again_books_nothing_twice(self):
        shop = fs.FakeTenant()
        self.issue(shop)
        code, out = self.issue(shop)
        self.assertEqual((len(shop.issues), len(shop.entries)), (1, 1))
        self.assertEqual(out["message"]["body"], "Nothing new to issue.")

    def test_i4_a_sale_posted_late_is_caught_by_the_next_press(self):
        shop = fs.FakeTenant()
        self.issue(shop)
        shop.sales.append({"name": "S9", "posting_date": "2026-10-22", "posting_time": "12:10:00", "owner": "ana@x",
                           "set_warehouse": fs.STORE, "pos_profile": "Café", "company": fs.CO, "docstatus": 1,
                           "items": [{"item_code": "BURGER", "qty": 1, "stock_qty": 1, "net_amount": 80}]})
        self.issue(shop)
        self.assertEqual(sorted(i["sales"] for i in shop.issues.values()), ["S1\nS2", "S9"])
        self.assertEqual(len(shop.entries), 2)

    def test_i5_sales_before_the_start_date_are_never_issued(self):
        shop = fs.FakeTenant(settings_=fs.settings(start_from="2026-10-23 00:00:00"))
        self.issue(shop)
        self.assertEqual((shop.issues, shop.entries), ({}, {}))

    def test_i5b_a_start_in_the_middle_of_a_day_takes_only_the_sales_after_it(self):
        shop = fs.FakeTenant(settings_=fs.settings(start_from="2026-10-22 12:15:00"))
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual(iss["sales"], "S2")

    def test_i6_no_start_date_no_issue(self):
        shop = fs.FakeTenant(settings_=fs.settings(start_from=None))
        code, out = self.issue(shop)
        self.assertEqual(out["message"]["body"], app.NO_START)
        self.assertEqual(shop.issues, {})

    def test_i7_short_names_every_part_and_takes_nothing(self):
        shop = fs.FakeTenant(stock={"BUN": 1, "PATTY": 20, "MILK": 0.1, "BEANS": 1})
        code, out = self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual(iss["status"], "Short")
        self.assertIn("BUN (needs 2, has 1)", iss["problem"])
        self.assertIn("MILK (needs 0.15, has 0.1)", iss["problem"])
        self.assertEqual(shop.entries, {})
        self.assertEqual(out["message"]["level"], "warning")
        self.assertTrue(out["message"]["body"].startswith("1 store-day is short"))     # tried once in a press, counted once

    def test_i8_short_at_the_sales_time_is_booked_at_the_press_once_stock_is_in(self):
        shop = fs.FakeTenant()
        real = shop.create

        def at_the_sales_time_short(doctype, b):
            if doctype == "Stock Entry" and b.get("set_posting_time"):
                raise app.TenantError("417", 417, "NegativeStockError", "BUN needed")
            return real(doctype, b)
        shop.create = at_the_sales_time_short
        self.issue(shop)
        (iss,) = shop.issues.values()
        (se,) = shop.entries.values()
        self.assertEqual(iss["status"], "Issued")
        self.assertNotIn("posting_date", se)               # the shop dates it at the moment it books it
        self.assertIn("booked at the time of the press", se["remarks"])
        self.assertNotIn("LIST Bin", shop.calls)            # never marked Short on the way: booked in the same try

    def test_i9_a_short_issue_is_issued_by_a_later_press_once_the_delivery_is_in(self):
        shop = fs.FakeTenant(stock={"BUN": 1, "PATTY": 20, "MILK": 5, "BEANS": 1})
        self.issue(shop)
        shop.stock["BUN"] = 10
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual((iss["status"], iss["problem"], len(shop.entries)), ("Issued", "", 1))

    def test_i10_a_press_that_stopped_after_its_stock_entry_books_nothing_twice(self):
        shop = fs.FakeTenant(lose_answer=1)
        code, out = self.issue(shop)
        self.assertEqual(code, 502)                         # the shop tells the user to check before trying again
        (iss,) = shop.issues.values()
        self.assertEqual(iss["status"], "Pending")
        self.assertTrue(shop.settings[fs.CO]["run_started"])     # the stamp stays: the shop may still be writing
        self.assertEqual(self.issue(shop)[1]["message"]["body"], app.BUSY)
        self.assertEqual(len(shop.entries), 1)
        self.issue(shop, now=NOW + app.LOCK_S + 1)          # the stamp has lapsed: the entry is found by its link
        self.assertEqual((iss["status"], len(shop.entries)), ("Issued", 1))
        self.assertEqual(iss["stock_entry"], next(iter(shop.entries)))
        self.assertEqual(shop.settings[fs.CO]["run_started"], "")

    def test_i10b_a_lost_answer_on_the_issue_itself_keeps_the_stamp_too(self):
        shop = fs.FakeTenant()
        real = shop.create

        def lost(doctype, b):
            out = real(doctype, b)
            if doctype.endswith(" Issue"):
                raise app.TenantError("POST -> TimeoutError")
            return out
        shop.create = lost
        self.assertEqual(self.issue(shop)[0], 502)
        shop.create = real
        self.assertEqual(self.issue(shop)[1]["message"]["body"], app.BUSY)
        self.issue(shop, now=NOW + app.LOCK_S + 1)
        self.assertEqual(len(shop.issues), 1)               # the sales were claimed once
        self.assertEqual(len(shop.entries), 1)

    def test_i11_another_press_running_touches_nothing(self):
        stamp = datetime.datetime.fromtimestamp(NOW - 20, datetime.timezone.utc).isoformat(timespec="seconds")
        shop = fs.FakeTenant(settings_=fs.settings(run_started=stamp))
        code, out = self.issue(shop)
        self.assertEqual(out["message"]["body"], app.BUSY)
        self.assertEqual((shop.issues, shop.entries), ({}, {}))

    def test_i12_two_presses_stamping_at_once_one_loses(self):
        shop = fs.FakeTenant(stale_lock=1)
        code, out = self.issue(shop)
        self.assertEqual(out["message"]["body"], app.BUSY)
        self.assertEqual(shop.issues, {})

    def test_i13_a_dead_presss_stamp_is_taken_over_and_every_stamp_is_cleared(self):
        stamp = datetime.datetime.fromtimestamp(NOW - 300, datetime.timezone.utc).isoformat(timespec="seconds")
        shop = fs.FakeTenant(settings_=fs.settings(run_started=stamp))
        self.issue(shop)
        self.assertEqual(len(shop.entries), 1)
        self.assertEqual(shop.settings[fs.CO]["run_started"], "")

    def test_i14_the_budget_leaves_the_rest_for_the_next_press(self):
        shop = fs.FakeTenant()
        shop.sales.append({"name": "S3", "posting_date": "2026-10-21", "posting_time": "09:00:00", "owner": "ana@x",
                           "set_warehouse": fs.STORE, "pos_profile": "Café", "company": fs.CO, "docstatus": 1,
                           "items": [{"item_code": "BURGER", "qty": 1, "stock_qty": 1, "net_amount": 80}]})
        code, out = self.issue(shop, clock=Clock(step=3.0))
        self.assertIn("press Issue ingredients again", out["message"]["body"])
        self.assertEqual([i["posting_date"] for i in shop.issues.values()], ["2026-10-21"])     # oldest day first
        self.issue(shop)
        self.assertEqual(({i["status"] for i in shop.issues.values()}, len(shop.issues), len(shop.entries)),
                         ({"Issued"}, 2, 2))

    def test_i14b_a_sale_whose_lines_left_two_stores_is_issued_at_both_though_the_time_runs_out(self):
        shop = fs.FakeTenant(sales=[{"name": "S7", "posting_date": "2026-10-22", "posting_time": "12:00:00", "owner": "ana@x",
                                     "set_warehouse": fs.STORE, "pos_profile": "Café", "company": fs.CO, "docstatus": 1,
                                     "items": [{"item_code": "BURGER", "qty": 1, "stock_qty": 1, "net_amount": 80},
                                               {"item_code": "COFFEE", "qty": 1, "stock_qty": 1, "net_amount": 30,
                                                "warehouse": "Bar - CC"}]}])
        self.issue(shop, clock=Clock(step=3.0))
        self.assertEqual(sorted(i["store"] for i in shop.issues.values()), ["Bar - CC", fs.STORE])
        self.issue(shop)
        self.assertEqual(len(shop.entries), 2)

    def test_i15_the_shops_refusal_is_kept_on_the_issue_in_its_own_words(self):
        shop = fs.FakeTenant(refuse_entry=("UOMMustBeIntegerError", "Quantity (0.5) cannot be a fraction in row 1"))
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual(iss["status"], "Refused")
        self.assertIn("cannot be a fraction", iss["problem"])

    def test_i16_a_day_that_sold_nothing_with_a_recipe_claims_its_sales_and_books_nothing(self):
        shop = fs.FakeTenant(sales=[{"name": "S5", "posting_date": "2026-10-22", "posting_time": "10:00:00", "owner": "x",
                                     "set_warehouse": fs.STORE, "pos_profile": "Café", "company": fs.CO, "docstatus": 1,
                                     "items": [{"item_code": "SALAD", "qty": 1, "stock_qty": 1, "net_amount": 30}]}])
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual((iss["status"], shop.entries), ("Nothing to issue", {}))

    def test_i16b_a_store_day_whose_recipe_goes_round_is_refused_and_issued_once_it_is_fixed(self):
        shop = fs.FakeTenant()
        shop.boms["BOM-BURGER"]["items"].append({"item_code": "BURGER", "stock_qty": 1, "bom_no": "BOM-BURGER"})
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual((iss["status"], iss["sales"], shop.entries), ("Refused", "S1\nS2", {}))
        self.assertIn("goes round in a loop", iss["problem"])
        shop.boms["BOM-BURGER"]["items"].pop()
        self.issue(shop)
        self.assertEqual((iss["status"], len(shop.issues), len(shop.entries)), ("Issued", 1, 1))

    def test_i16b2_sales_with_no_store_are_refused_without_a_call_until_a_kitchen_store_is_chosen(self):
        shop = fs.FakeTenant()
        for x in shop.sales:
            x.pop("set_warehouse", None)
            x["pos_profile"] = "Nowhere"
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual((iss["status"], shop.entries), ("Refused", {}))
        self.assertNotIn("POST Stock Entry", shop.calls)
        self.issue(shop)                                     # tried again with still no store: still no call
        self.assertEqual((iss["status"], "POST Stock Entry" in shop.calls), ("Refused", False))
        shop.settings[fs.CO]["kitchen_store"] = "Kitchen - CC"
        shop.stock.update(BUN=20)
        self.issue(shop)
        (se,) = shop.entries.values()
        self.assertEqual((iss["status"], se["from_warehouse"]), ("Issued", "Kitchen - CC"))

    def test_i16c_a_refused_issue_is_tried_again_with_the_recipe_as_it_is_now(self):
        shop = fs.FakeTenant()
        real = shop.create
        refuse = {"on": True}

        def refused(doctype, b):
            if doctype == "Stock Entry" and refuse["on"] and any(r["item_code"] == "PATTY" for r in b["items"]):
                raise app.TenantError("417", 417, "ValidationError", "PATTY: no valuation rate")
            return real(doctype, b)
        shop.create = refused
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual(iss["status"], "Refused")
        shop.boms["BOM-BURGER"]["items"] = [{"item_code": "BUN", "stock_qty": 1}]     # the recipe fixed: no patty
        self.issue(shop)
        self.assertEqual(iss["status"], "Issued")
        (se,) = shop.entries.values()
        self.assertEqual(sorted(r["item_code"] for r in se["items"]), ["BEANS", "BUN", "MILK"])

    def test_i16c2_short_is_tried_before_refused_and_the_rest_are_counted(self):
        shop = fs.FakeTenant()
        for d in range(1, 8):                                # seven Refused, older
            shop.issues[f"R{d}"] = {"name": f"R{d}", "company": fs.CO, "status": "Refused", "posting_date": f"2026-10-1{d}",
                                    "store": fs.STORE, "sale_count": 1, "lines": [{"item_code": "SALAD", "qty": 1, "has_recipe": 0}],
                                    "problem": "x", "sales": f"X{d}"}
        shop.issues["S"] = {"name": "S", "company": fs.CO, "status": "Short", "posting_date": "2026-10-21", "store": fs.STORE,
                            "sale_count": 1, "lines": [{"item_code": "BURGER", "qty": 1, "has_recipe": 1}], "problem": "x", "sales": "Y"}
        out = self.issue(shop)[1]
        self.assertEqual(shop.issues["S"]["status"], "Issued")
        self.assertIn("3 more issues wait to be tried again", out["message"]["body"])

    def test_i16d_an_issue_left_out_is_never_tried_again(self):
        shop = fs.FakeTenant(stock={"BUN": 0, "PATTY": 20, "MILK": 5, "BEANS": 1})
        self.issue(shop)
        (iss,) = shop.issues.values()
        iss["status"] = "Left out"                          # a manager's choice
        shop.stock["BUN"] = 10
        self.issue(shop)
        self.assertEqual((iss["status"], shop.entries), ("Left out", {}))

    def test_i16e_new_sales_come_before_old_retries(self):
        shop = fs.FakeTenant(stock={"BUN": 0, "PATTY": 0, "MILK": 0, "BEANS": 0})
        for d in range(15, 21):                             # six stuck days
            shop.sales.append({"name": f"OLD{d}", "posting_date": f"2026-10-{d}", "posting_time": "10:00:00", "owner": "x",
                               "set_warehouse": fs.STORE, "pos_profile": "Café", "company": fs.CO, "docstatus": 1,
                               "items": [{"item_code": "BURGER", "qty": 1, "stock_qty": 1, "net_amount": 80}]})
        shop.settings[fs.CO]["start_from"] = "2026-10-15 00:00:00"
        self.issue(shop, now=NOW)
        self.assertEqual(sum(i["status"] == "Short" for i in shop.issues.values()), 7)
        shop.stock.update(BUN=50, PATTY=50, MILK=50, BEANS=50)
        shop.sales.append({"name": "NEW", "posting_date": "2026-10-22", "posting_time": "13:00:00", "owner": "x",
                           "set_warehouse": fs.STORE, "pos_profile": "Café", "company": fs.CO, "docstatus": 1,
                           "items": [{"item_code": "BURGER", "qty": 1, "stock_qty": 1, "net_amount": 80}]})
        self.issue(shop, clock=Clock(step=1.0))           # a second per look at the clock: retries first would starve it
        new = [i for i in shop.issues.values() if i["sales"] == "NEW"]
        self.assertEqual([i["status"] for i in new], ["Issued"])     # the new day first, retries with what is left

    def test_i17_a_cancelled_or_draft_sale_is_never_issued(self):
        shop = fs.FakeTenant()
        shop.sales[0]["docstatus"] = 2
        self.issue(shop)
        (iss,) = shop.issues.values()
        self.assertEqual(iss["sales"], "S2")

    def test_i17b_a_sale_cancelled_and_amended_in_desk_is_not_issued_again(self):
        shop = fs.FakeTenant()
        self.issue(shop)
        first = dict(shop.sales[0])
        shop.sales[0]["docstatus"] = 2
        shop.sales.append(dict(first, name="S1-1", amended_from="S1"))
        shop.sales.append(dict(first, name="S1-2", amended_from="S1-1"))
        shop.sales[-2]["docstatus"] = 2
        shop.sales.append(dict(first, name="S8-1", amended_from="S8"))     # its first was cancelled before any press
        self.issue(shop)
        self.assertEqual(sorted(i["sales"] for i in shop.issues.values()), ["S1\nS2", "S8-1"])

    def test_i18_the_apps_user_refused_is_said_in_words(self):
        shop = fs.FakeTenant(refuse=("LIST POS Invoice", 403))
        code, out = self.issue(shop)
        self.assertEqual((code, out["message"]["body"]), (200, app.REFUSED))

    # ── the press itself ──
    def test_p1_an_unsigned_or_wrongly_signed_press_is_refused(self):
        svc = self.svc(fs.FakeTenant())
        self.assertEqual(self.press(svc, "/press/issue", "PP RBO Settings", [fs.CO], secret="wrong")[0], 401)
        self.assertEqual(self.press(svc, "/press/issue", "PP RBO Settings", [fs.CO], secret=SECRETS["foodcost"])[0], 401)
        self.assertEqual(svc.handle("POST", "/press/issue", {}, b"{}")[0], 401)

    def test_p1b_a_press_stamped_outside_the_window_is_refused(self):
        svc = self.svc(fs.FakeTenant())
        for age, code in ((bo.SKEW_S + 60, 401), (bo.SKEW_S - 60, 200)):
            h, raw = signed(body("PP RBO Settings", [fs.CO]), SECRETS["issue"], ts=time.time() - age)
            self.assertEqual(svc.handle("POST", "/press/issue", h, raw)[0], code)

    def test_p2_a_press_on_the_wrong_record_is_refused_before_anything_is_read(self):
        shop = fs.FakeTenant()
        code, out = self.press(self.svc(shop), "/press/issue", "Item", ["BUN"])
        self.assertEqual(code, 400)
        self.assertEqual(shop.calls, [])

    # ── Work out food cost ──
    def test_f1_food_cost_from_the_shops_own_ledger(self):
        shop = fs.FakeTenant()
        self.issue(shop)
        (se,) = shop.entries
        shop.entries["WASTE-1"] = {"name": "WASTE-1", "purpose": "Material Issue", "posting_date": "2026-10-22",
                                   "company": fs.CO, "docstatus": 1}
        shop.ledger = [{"item_code": "BUN", "actual_qty": -2, "stock_value_difference": -8, "voucher_type": "Stock Entry", "voucher_no": se},
                       {"item_code": "BUN", "actual_qty": -1, "stock_value_difference": -4, "voucher_type": "Stock Entry", "voucher_no": "WASTE-1"}]
        shop.recos = {"SR-1": [{"item_code": "BUN", "qty": 10, "current_qty": 11, "amount_difference": -4}]}
        shop.foodcosts["FC-1"] = {"name": "FC-1", "company": fs.CO, "store": fs.STORE, "from_date": "2026-10-22",
                                  "to_date": "2026-10-22", "modified": "m1"}
        code, out = self.press(self.svc(shop), "/press/foodcost", "PP RBO Food Cost", ["FC-1"])
        fc = shop.foodcosts["FC-1"]
        (bun,) = fc["lines"]
        self.assertEqual((bun["recipe_qty"], bun["other_qty"], bun["count_qty"], bun["actual_qty"]), (2, 1, 1, 4))
        self.assertEqual((fc["food_sales"], fc["theoretical_cost"], fc["actual_cost"]), (187, 8, 16))
        self.assertIn("% actual", out["message"]["body"])

    def test_f1a_a_day_still_short_counts_its_sales(self):
        shop = fs.FakeTenant()
        self.issue(shop)
        shop.issues["SHORT"] = {"name": "SHORT", "company": fs.CO, "status": "Short", "posting_date": "2026-10-22",
                                "issue_from": fs.STORE, "food_sales": 500, "sales": "S9"}
        shop.foodcosts["FC-3"] = {"name": "FC-3", "company": fs.CO, "store": fs.STORE, "from_date": "2026-10-22",
                                  "to_date": "2026-10-22", "modified": "m"}
        self.press(self.svc(shop), "/press/foodcost", "PP RBO Food Cost", ["FC-3"])
        self.assertEqual(shop.foodcosts["FC-3"]["food_sales"], 687)        # its food was eaten: the count finds it

    def test_f1b_a_desk_copy_is_the_shops_own_and_an_entry_from_before_a_reinstall_is_the_apps(self):
        shop = fs.FakeTenant()
        base = {"purpose": "Material Issue", "posting_date": "2026-10-22", "company": fs.CO, "docstatus": 1}
        shop.entries["COPY"] = dict(base, name="COPY", pp_rbo_issue="RBO-ISS-00001", remarks="PP RBO: the ingredients of 3 sales")
        shop.entries["OLD"] = dict(base, name="OLD", remarks="PP RBO: the ingredients of 2 sales at Café on 2026-10-22")
        shop.ledger = [{"item_code": "BUN", "actual_qty": -1, "stock_value_difference": -4, "voucher_type": "Stock Entry", "voucher_no": "COPY"},
                       {"item_code": "BUN", "actual_qty": -2, "stock_value_difference": -8, "voucher_type": "Stock Entry", "voucher_no": "OLD"}]
        shop.foodcosts["FC-4"] = {"name": "FC-4", "company": fs.CO, "store": fs.STORE, "from_date": "2026-10-22",
                                  "to_date": "2026-10-22", "modified": "m"}
        self.press(self.svc(shop), "/press/foodcost", "PP RBO Food Cost", ["FC-4"])
        (bun,) = shop.foodcosts["FC-4"]["lines"]
        self.assertEqual((bun["recipe_qty"], bun["other_qty"]), (2, 1))

    def test_f1c_an_issue_booked_long_after_its_sales_is_still_the_apps(self):
        shop = fs.FakeTenant()
        shop.issues["OLD"] = {"name": "OLD", "company": fs.CO, "status": "Issued", "posting_date": "2026-08-01",
                              "stock_entry": "LATE", "issue_from": fs.STORE, "food_sales": 0, "sales": "Z"}
        shop.entries["LATE"] = {"name": "LATE", "purpose": "Material Issue", "posting_date": "2026-10-22", "company": fs.CO,
                                "docstatus": 1, "pp_rbo_issue": "OLD", "remarks": "PP RBO: the ingredients of 1 sales"}
        shop.ledger = [{"item_code": "BUN", "actual_qty": -2, "stock_value_difference": -8, "voucher_type": "Stock Entry",
                        "voucher_no": "LATE"}]
        shop.foodcosts["FC-5"] = {"name": "FC-5", "company": fs.CO, "store": fs.STORE, "from_date": "2026-10-22",
                                  "to_date": "2026-10-22", "modified": "m"}
        self.press(self.svc(shop), "/press/foodcost", "PP RBO Food Cost", ["FC-5"])
        (bun,) = shop.foodcosts["FC-5"]["lines"]
        self.assertEqual((bun["recipe_qty"], bun["other_qty"]), (2, 0))

    def test_f2_a_period_too_long_or_back_to_front_is_refused_in_words(self):
        shop = fs.FakeTenant()
        shop.foodcosts["FC-2"] = {"name": "FC-2", "company": fs.CO, "store": fs.STORE, "from_date": "2026-01-01",
                                  "to_date": "2026-10-22", "modified": "m"}
        out = self.press(self.svc(shop), "/press/foodcost", "PP RBO Food Cost", ["FC-2"])[1]
        self.assertIn("at most 92 days", out["message"]["body"])
        self.assertNotIn("lines", shop.foodcosts["FC-2"])

    def test_f3_an_edit_while_it_was_worked_out_is_never_written_over(self):
        shop = fs.FakeTenant()
        shop.foodcosts["FC-3"] = {"name": "FC-3", "company": fs.CO, "store": fs.STORE, "from_date": "2026-10-22",
                                  "to_date": "2026-10-22", "modified": "m1"}
        real = shop.rows

        def edit_meanwhile(doctype, *a, **k):
            if doctype == "Stock Ledger Entry":
                shop.foodcosts["FC-3"]["modified"] = "m2"
            return real(doctype, *a, **k)
        shop.rows = edit_meanwhile
        out = self.press(self.svc(shop), "/press/foodcost", "PP RBO Food Cost", ["FC-3"])[1]
        self.assertIn("changed while it was worked out", out["message"]["body"])
        self.assertNotIn("lines", shop.foodcosts["FC-3"])

    # ── Check allergens ──
    def press_check(self, shop, names):
        return self.press(self.svc(shop), "/press/allergens", "Item", names)[1]

    def test_a1_every_finding_is_written_to_a_check_record_the_answer_opens(self):
        shop = fs.FakeTenant()
        out = self.press_check(shop, ["BURGER", "COFFEE", "SALAD"])
        (chk,) = shop.checks.values()
        found = {(r["item_code"], r["finding"]): r["detail"] for r in chk["lines"]}
        self.assertEqual(found[("BURGER", "Misses an allergen of its recipe")], "Sesame (from BUN)")
        self.assertIn("Diary", found[("COFFEE", "Not on your allergen list")])
        self.assertIn(("SALAD", "No recipe to check"), found)
        self.assertEqual(out["open_record"], {"doctype": "PP RBO Allergen Check", "name": chk["name"]})
        self.assertEqual((out["message"]["level"], chk["items_checked"], chk["flagged"]), ("warning", 3, 3))
        self.assertFalse([c for c in shop.calls if c.startswith("PUT") or (c.startswith("POST") and "Check" not in c)])

    def test_a2_a_stocked_sauces_own_recipe_is_read_for_its_allergens(self):
        shop = fs.FakeTenant()
        shop.items.update(MAYO={"is_stock_item": 1, "default_bom": "BOM-MAYO", "stock_uom": "Litre"},
                          EGG={"is_stock_item": 1, "stock_uom": "Nos", "pp_rbo_allergens": "Eggs"})
        shop.boms["BOM-MAYO"] = {"docstatus": 1, "is_active": 1, "quantity": 1, "items": [{"item_code": "EGG", "stock_qty": 2}]}
        shop.boms["BOM-BURGER"]["items"].append({"item_code": "MAYO", "stock_qty": 0.02})
        shop.items["BURGER"]["pp_rbo_allergens"] = "Cereals containing gluten, Sesame"
        self.press_check(shop, ["BURGER"])
        (chk,) = shop.checks.values()
        self.assertEqual([(r["finding"], r["detail"]) for r in chk["lines"]],
                         [("Misses an allergen of its recipe", "Eggs (from EGG)")])

    def test_a3_a_variant_with_none_of_its_templates_allergens_is_named(self):
        shop = fs.FakeTenant()
        shop.items["BURGER-DBL"] = {"is_stock_item": 0, "default_bom": "BOM-BURGER", "variant_of": "BURGER"}
        shop.items["BURGER"]["pp_rbo_allergens"] = "Cereals containing gluten, Sesame"
        self.press_check(shop, ["BURGER-DBL"])
        (chk,) = shop.checks.values()
        self.assertIn(("BURGER-DBL", "Variant with no allergens"), {(r["item_code"], r["finding"]) for r in chk["lines"]})

    def test_a4_a_dish_naming_them_all_writes_nothing_and_says_so(self):
        shop = fs.FakeTenant()
        shop.items["BURGER"]["pp_rbo_allergens"] = "Cereals containing gluten, Sesame"
        out = self.press_check(shop, ["BURGER"])
        self.assertEqual(out["message"]["body"], "Nothing found in 1 item: every allergen of the recipes is named.")
        self.assertNotIn("open_record", out)
        self.assertEqual(shop.checks, {})

    def test_a4b_an_ingredient_that_is_a_variant_carries_its_templates_allergens(self):
        shop = fs.FakeTenant()
        shop.items["MAYO"] = {"is_stock_item": 1, "stock_uom": "Litre", "pp_rbo_allergens": "Eggs"}
        shop.items["MAYO-L"] = {"is_stock_item": 1, "stock_uom": "Litre", "variant_of": "MAYO"}
        shop.boms["BOM-BURGER"]["items"].append({"item_code": "MAYO-L", "stock_qty": 0.02})
        shop.items["BURGER"]["pp_rbo_allergens"] = "Cereals containing gluten, Sesame"
        self.press_check(shop, ["BURGER"])
        (chk,) = shop.checks.values()
        self.assertIn(("BURGER", "Eggs (from MAYO-L)"), {(r["item_code"], r["detail"]) for r in chk["lines"]})

    def test_a5_no_allergen_list_is_said_on_the_check(self):
        shop = fs.FakeTenant(settings_=fs.settings(allergens=""))
        self.press_check(shop, ["COFFEE"])
        (chk,) = shop.checks.values()
        self.assertIn("No allergen list", [r["finding"] for r in chk["lines"]])
        shop.items["COFFEE"]["pp_rbo_allergens"] = "Milk"
        out = self.press_check(shop, ["COFFEE"])
        self.assertTrue(out["message"]["body"].startswith("No allergen list in the settings"))

    def test_a6_every_answer_holds_the_message_limits(self):
        shop = fs.FakeTenant()
        for code in list(shop.items):
            shop.items[code]["pp_rbo_allergens"] = ", ".join(f"Word{i}" for i in range(40))
        out = self.press_check(shop, list(shop.items))
        self.assertLessEqual(len(out["message"]["body"]), 280)


class Library(unittest.TestCase):
    def test_l1_the_librarys_copy_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_rbo", "IVN_SHOPS_FILE": "/nonexistent"})
        bo.use_prefix("PP RBO")


class TestCall(unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py) at each signed point route: checked
    exactly as a real call to that route, then answered 200 {"test": "ok", "point": <key>} without the point's handler;
    a route the service does not have is 404."""
    BAD = b"not a call"          # a body the point's handler refuses: a real call with it is never answered 200

    def setUp(self):
        self.svc = app.Service({f"PP_SECRET_{k.upper()}": v for k, v in SECRETS.items()}, object())
        # route -> (the point's key as the site knows it, its secret)
        self.routes = {p: (k, SECRETS[k]) for p, k in app.SUBS.items()}
        self.assertEqual(set(self.routes), set(app.SUBS))     # every signed point route of the service

    def call(self, path, raw, secret, test=True):
        import base64, hashlib, hmac, time
        ts = str(int(time.time()))
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        h = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}
        if test:
            h["X-iVendNext-Test"] = "1"
        return self.svc.handle("POST", path, h, raw)

    def test_a_signed_test_call_is_answered_ok_without_the_handler(self):
        for path, (key, secret) in self.routes.items():
            with self.subTest(path):
                self.assertNotEqual(self.call(path, self.BAD, secret, test=False)[0], 200)   # the handler ran, and refused
                self.assertEqual(self.call(path, self.BAD, secret), (200, {"test": "ok", "point": key}))   # it did not run

    def test_a_mis_signed_test_call_gets_the_real_refusal(self):
        for path in self.routes:
            with self.subTest(path):
                real = self.call(path, self.BAD, "not-the-secret", test=False)
                self.assertEqual(real[0], 401)
                self.assertEqual(self.call(path, self.BAD, "not-the-secret"), real)

    def test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404(self):
        path, (_, secret) = next(iter(self.routes.items()))
        for wrong in ("/point/nothing", path + "/extra", path.rsplit("/", 1)[0] + "/nothing"):
            with self.subTest(wrong):
                self.assertEqual(self.call(wrong, self.BAD, secret)[0], 404)


if __name__ == "__main__":
    unittest.main()
