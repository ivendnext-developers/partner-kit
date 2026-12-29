"""S62's service against a stand-in retailer (``fakeshop.py``): a press checked by its signature, *Work out the return*
writing exactly the twelve lines per duty class a store's October gives (openings after a September count, receipts,
till sales, a customer return, transfers both ways, breakage, a supplier return, a repack, a count in the period;
cancelled rows, another store's rows, items with no class and a sale one second after the period left out), the
summary, the unit, and every refusal said in words with nothing written.

    python3 -m unittest discover -s samples/s62_liquor_excise_returns/tests -p 'test_*.py'
"""

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import unittest
import unittest.mock
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import exr  # noqa: E402
from fakeshop import FakeShop  # noqa: E402

OUT = "1 item with no millilitres or strength is not fully counted: see the Summary. "
CONF = {"PP_WORK_SECRET": "w-secret", "PP_FILE_SECRET": "f-secret"}
ITEM = "pp_exr_"
NAME = "EXR-R-00001"


def body(name=NAME, user="stock@shop.example", doctype=None):
    return json.dumps({"point": "desk_action/1", "context": {
        "v": 1, "action": "x", "label": "x", "user": user, "lang": "en", "inputs": {}, "idempotency_key": "k",
        "records": [{"doctype": doctype or exr.RETURN, "name": name, "fields": {"name": name}}]}}).encode()


def signed(raw, secret, ts=None):
    ts = str(int(ts or time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}


def item(name, item_name, cls=None, ml=None, abv=None):
    return {"name": name, "item_name": item_name, ITEM + "class": cls, ITEM + "ml": ml, ITEM + "abv": abv}


def shop():
    """Store A's October. Openings: gin 20, vodka 10, wine 10 (counted down from 12 on 30 September), beer 5, rum 6."""
    s = FakeShop()
    s.classes = [{"name": "Spirits", "return_code": "S1"}, {"name": "Wine", "return_code": "W1"},
                 {"name": "Beer", "return_code": ""}, {"name": "Cider", "return_code": "C1"}]
    s.items = [item("GIN", "Gin 70cl", "Spirits", 700, 40), item("VODKA", "Vodka 1L", "Spirits", 1000, 37.5),
               item("WINE", "Red wine", "Wine", 750, 12.5), item("BEER6", "Lager 6-pack", "Beer", 1980, 5),
               item("RUM", "Rum", "Spirits", None, 40), item("SODA", "Soda")]
    for it, q in (("GIN", 24), ("WINE", 12), ("VODKA", 10), ("BEER6", 5), ("RUM", 6), ("SODA", 50)):
        s.move(it, "2026-09-01 10:00:00", "Purchase Receipt", "PR-1", q)
    s.move("GIN", "2026-09-15 12:00:00", "Sales Invoice", "SINV-0", -4)
    s.move("GIN", "2026-09-20 12:00:00", "Sales Invoice", "SINV-C", -100, cancelled=1)
    s.count("WINE", "2026-09-30 18:00:00", 10, vno="SR-0")
    s.move("BEER6", "2026-09-10 10:00:00", "Purchase Receipt", "PR-B", 100, store="Store B")   # another store's opening
    # October
    s.move("GIN", "2026-10-01 00:00:00", "Purchase Receipt", "PR-2", 12)
    for it, q in (("GIN", -5), ("WINE", -3), ("BEER6", -2), ("RUM", -1), ("SODA", -10)):
        s.move(it, "2026-10-03 21:00:00", "Sales Invoice", "SINV-1", q)          # the till day's combined invoice
    s.move("GIN", "2026-10-04 21:00:00", "Sales Invoice", "SINV-2", 1)              # its credit note: a customer's return
    s.move("VODKA", "2026-10-05 11:00:00", "Delivery Note", "DN-1", -2)
    s.entry("STE-1", "Material Transfer")
    s.move("GIN", "2026-10-06 09:00:00", "Stock Entry", "STE-1", -3)
    s.move("GIN", "2026-10-06 09:00:00", "Stock Entry", "STE-1", 3, store="Store B")
    s.entry("STE-2", "Material Transfer")
    s.move("VODKA", "2026-10-07 09:00:00", "Stock Entry", "STE-2", -4, store="Store B")
    s.move("VODKA", "2026-10-07 09:00:00", "Stock Entry", "STE-2", 4)
    s.entry("STE-3", "Material Issue")
    s.move("WINE", "2026-10-08 09:00:00", "Stock Entry", "STE-3", -1)               # breakage
    s.move("WINE", "2026-10-09 09:00:00", "Purchase Receipt", "PR-3", -2)            # back to the supplier
    s.entry("STE-4", "Material Receipt")
    s.move("BEER6", "2026-10-10 09:00:00", "Stock Entry", "STE-4", 3)
    s.entry("STE-5", "Repack")
    s.move("GIN", "2026-10-11 09:00:00", "Stock Entry", "STE-5", -1)
    s.entry("STE-6", "Material Transfer")                                            # bin to bin in the same store
    s.move("GIN", "2026-10-12 09:00:00", "Stock Entry", "STE-6", -2)
    s.move("GIN", "2026-10-12 09:00:00", "Stock Entry", "STE-6", 2)
    s.move("GIN", "2026-10-15 12:00:00", "Sales Invoice", "SINV-X", -50, cancelled=1)
    s.count("GIN", "2026-10-20 18:00:00", 22, vno="SR-1")                            # 24 on the shelf before: -2
    s.move("WINE", "2026-10-20 10:00:00", "Purchase Receipt", "PR-B2", 6, store="Store B")   # another store's closing
    s.move("GIN", "2026-10-25 21:00:00", "Sales Invoice", "SINV-3", -2)
    s.move("WINE", "2026-10-31 23:59:59", "Sales Invoice", "SINV-4", -1)            # the period's last second
    s.move("GIN", "2026-11-01 00:00:00", "Sales Invoice", "SINV-5", -7)              # the next period's first
    s.ret(NAME)
    return s


D = Decimal
# (class, movement): (units, volume, pure alcohol), in litres, worked out by hand
WANT = {
    ("Beer", "Opening stock"): ("5", "9.900", "0.495"), ("Beer", "Received from suppliers"): ("3", "5.940", "0.297"),
    ("Beer", "Sold"): ("2", "3.960", "0.198"), ("Beer", "Closing stock"): ("6", "11.880", "0.594"),
    ("Spirits", "Opening stock"): ("36", "24.000", "9.350"), ("Spirits", "Received from suppliers"): ("12", "8.400", "3.360"),
    ("Spirits", "Transferred in"): ("4", "4.000", "1.500"), ("Spirits", "Returned by customers"): ("1", "0.700", "0.280"),
    ("Spirits", "Sold"): ("10", "6.900", "2.710"), ("Spirits", "Transferred out"): ("3", "2.100", "0.840"),
    ("Spirits", "Other out"): ("1", "0.700", "0.280"), ("Spirits", "Count difference"): ("-2", "-1.400", "-0.560"),
    ("Spirits", "Closing stock"): ("37", "26.000", "10.100"),
    ("Wine", "Opening stock"): ("10", "7.500", "0.938"), ("Wine", "Sold"): ("4", "3.000", "0.375"),
    ("Wine", "Returned to suppliers"): ("2", "1.500", "0.188"), ("Wine", "Written off"): ("1", "0.750", "0.094"),
    ("Wine", "Closing stock"): ("3", "2.250", "0.281"),
}
SUMMARY = ("3 duty classes, 5 items. Sold 13.860 litres (3.283 litres of pure alcohol); closing stock 40.130 litres. "
           "Stock counts changed -1.400 litres in all. 1 item has no millilitres or no strength, so its volume or pure alcohol is "
           "left out (units counted): Rum.")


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
    def setUp(self):
        self.s = shop()
        self.svc = app.Service(CONF, self.s, now=lambda: __import__("datetime").datetime(2026, 11, 2, 9, 30))

    def tearDown(self):
        exr.use_prefix("PP EXR")

    def press(self, name=NAME, secret=None, user="stock@shop.example"):
        raw = body(name, user)
        return self.svc.handle("POST", "/exr/work", signed(raw, secret or CONF["PP_WORK_SECRET"]), raw)

    def lines(self, name=NAME):
        return {(r["duty_class"], r["movement"]): (r["units"], r["volume"], r["pure_alcohol"])
                for r in self.s.returns[name]["lines"]}

    def test_s1_work_out_writes_twelve_lines_per_class_from_the_stores_ledger(self):
        code, out = self.press()
        self.assertEqual(code, 200, out)
        got = self.lines()
        self.assertEqual(len(self.s.returns[NAME]["lines"]), 36)          # Beer, Spirits, Wine; Cider has no item
        self.assertEqual([r["movement"] for r in self.s.returns[NAME]["lines"][:12]], list(exr.MOVEMENTS))
        self.assertEqual([r["duty_class"] for r in self.s.returns[NAME]["lines"][::12]], ["Beer", "Spirits", "Wine"])
        want = {k: tuple(float(D(x)) for x in v) for k, v in WANT.items()}
        self.assertEqual({k: v for k, v in got.items() if any(v)}, want)
        self.assertEqual({r["return_code"] for r in self.s.returns[NAME]["lines"] if r["duty_class"] == "Spirits"}, {"S1"})
        r = self.s.returns[NAME]
        self.assertEqual((r["summary"], r["worked_out_by"], r["worked_out_at"]),
                         (SUMMARY, "stock@shop.example", "2026-11-02 09:30 UTC"))
        self.assertEqual((out["message"]["body"], out["message"]["level"], out.get("refresh")), (SUMMARY, "success", True))

    def test_s1b_each_class_adds_up_opening_plus_in_less_out_plus_counts_to_closing(self):
        self.press()
        for cls in ("Beer", "Spirits", "Wine"):
            for col in (0, 1, 2):
                f = {m: D(str(self.lines().get((cls, m), (0, 0, 0))[col])) for m in exr.MOVEMENTS}
                total = f[exr.OPENING] + sum(f[m] for m in exr.INS) - sum(f[m] for m in exr.OUTS) + f[exr.COUNT]
                self.assertLessEqual(abs(total - f[exr.CLOSING]), D("0.003"), (cls, col))

    def test_s2_the_reads_are_few_and_never_a_row_a_sale(self):
        self.press()
        self.assertEqual(len(self.s.reads), 12, self.s.reads)       # the return, the closings waiting, the lock, classes, items, 5 grouped, the balances, purposes
        ledger = [r for r in self.s.reads if r[1] == "Stock Ledger Entry"]
        grouped = [r for r in ledger if r[3]]
        self.assertEqual(len(grouped), 5, ledger)                   # two last times, in, out, the entries
        self.assertEqual({r[2] for r in ledger if not r[3]},
                         {("name", "item_code", "posting_datetime", "creation", "qty_after_transaction")})
        self.assertNotIn("customer", json.dumps(self.s.reads))
        self.assertEqual(next(r for r in self.s.reads if r[1] == "Item")[2], ("name", "item_name", ITEM + "class", ITEM + "ml", ITEM + "abv"))

    def test_s3_us_gallons(self):
        self.s.returns[NAME]["unit"] = "US gallons"
        self.press()
        got = self.lines()
        self.assertEqual(got[("Spirits", "Closing stock")],
                         (37.0, float((D(26) / exr.GALLON).quantize(exr.PLACES)), float((D("10.1") / exr.GALLON).quantize(exr.PLACES))))
        self.assertIn("US gallons", self.s.returns[NAME]["summary"])

    def test_s4_a_store_with_no_ledger_is_refused_and_one_with_no_liquor_says_so(self):
        self.s.returns[NAME]["store"] = "Store C"          # a group of warehouses, or a user permission: no rows at all
        code, out = self.press()
        self.assertEqual((code, out["message"]["body"], out["message"]["level"], self.s.writes),
                         (200, app.EMPTY_STORE, "warning", []))
        self.s.move("SODA", "2026-10-02 10:00:00", "Purchase Receipt", "PR-C", 5, store="Store C")
        code, out = self.press()                             # a store whose stock has no duty class
        self.assertEqual((code, self.s.returns[NAME]["lines"], out["message"]["level"]), (200, [], "info"))
        self.assertTrue(out["message"]["body"].startswith("Nothing to return: no item with a duty class"))

    def test_s4b_reads_stay_short_for_a_store_of_many_items(self):
        for i in range(400):                               # 400 liquor items, each moved at its own second
            code = f"WINE-{i:03d}"
            self.s.items.append(item(code, f"Wine {i}", "Wine", 750, 12.5))
            self.s.move(code, f"2026-09-{1 + i % 28:02d} 10:{i // 60:02d}:{i % 60:02d}.{i:06d}", "Purchase Receipt", "PR-W", 6)
            self.s.move(code, f"2026-10-{1 + i % 28:02d} 11:{i // 60:02d}:{i % 60:02d}.{i:06d}", "Sales Invoice", "SINV-W", -1)
        sizes = []
        orig = self.s.rows

        def rows(doctype, fields, filters, group_by=None, timeout=None):
            q = {"fields": fields, "filters": filters, "limit_page_length": 0}
            if group_by:
                q["group_by"] = group_by
            sizes.append(len(app.urllib.parse.urlencode({k: app.json.dumps(v) if not isinstance(v, (str, int)) else v
                                                         for k, v in q.items()})))
            return orig(doctype, fields, filters, group_by, timeout)
        self.s.rows = rows
        code, out = self.press()
        self.assertEqual(code, 200, out)
        self.assertLess(max(sizes), 3000, sizes)               # every query string well inside a 4 KB request line
        got = self.lines()
        self.assertEqual(got[("Wine", "Sold")][0], 404.0)      # the run's 4 wine sales and the 400 new ones
        self.assertEqual(got[("Wine", "Closing stock")][0], 3.0 + 400 * 5)

    def test_s5_only_a_draft_with_a_store_a_period_and_a_unit_is_worked_out(self):
        cases = [({"workflow_state": exr.FILED}, app.NOT_DRAFT), ({"store": ""}, app.NO_STORE),
                 ({"company": None}, app.NO_STORE), ({"unit": "Gallons"}, app.BAD_UNIT),
                 ({"to_date": "2026-09-30"}, "To is before From. Drop this return (Actions) and make a new one for the period."),
                 ({"from_date": None}, "Fill From and To, then save the return."),
                 ({"from_date": "2025-01-01", "to_date": "2026-01-02"}, "A return covers at most 366 days. Make one return a period.")]
        for change, words in cases:
            s = shop()
            s.returns[NAME].update(change)
            code, out = app.Service(CONF, s).handle("POST", "/exr/work", signed(body(), CONF["PP_WORK_SECRET"]), body())
            self.assertEqual((code, out["message"]["body"], out["message"]["level"], s.writes), (200, words, "warning", []),
                             change)

    def test_s5b_no_figures_while_the_lock_is_off(self):
        for rules in ([], [dict(self.s.rules[0], enabled=0)], [dict(self.s.rules[0], mode="flag")]):
            s = shop()
            s.rules = rules
            code, out = app.Service(CONF, s).handle("POST", "/exr/work", signed(body(), CONF["PP_WORK_SECRET"]), body())
            self.assertEqual((code, out["message"]["body"], s.writes),
                             (200, app.LOCK_OFF.format(exr.LOCK_RULE), []), rules)
            self.assertNotIn("Stock Ledger Entry", [r[1] for r in s.reads])

    def test_s5c_a_cancelled_row_before_the_period_stays_out_and_a_row_at_its_first_second_is_in_it(self):
        self.s.move("VODKA", "2026-09-30 23:59:59", "Sales Invoice", "SINV-Y", -9, cancelled=1)   # cancelled, at the end
        self.s.move("BEER6", "2026-10-01 00:00:00", "Purchase Receipt", "PR-EDGE", 2)              # at the start: in it
        self.press()
        got = self.lines()
        self.assertEqual(got[("Spirits", "Opening stock")][0], 36.0)
        self.assertEqual((got[("Beer", "Opening stock")][0], got[("Beer", "Received from suppliers")][0]), (5.0, 5.0))

    def test_s6_a_return_saved_meanwhile_is_never_written_over(self):
        orig = self.s.rows

        def rows(*a, **k):                         # someone saves the return while the press reads the ledger
            if a[0] == "Stock Entry":
                self.s.returns[NAME]["modified"] = "m-someone"
            return orig(*a, **k)
        self.s.rows = rows
        code, out = self.press()
        self.assertEqual((code, out["message"]["body"], self.s.writes), (200, app.CHANGED, []))

    def test_s7_a_press_out_of_time_writes_nothing(self):
        ticks = iter([0.0] + [0.1] * 5 + [8.0] * 20)
        svc = app.Service(CONF, self.s, clock=lambda: next(ticks))
        raw = body()
        code, out = svc.handle("POST", "/exr/work", signed(raw, CONF["PP_WORK_SECRET"]), raw)
        self.assertEqual((code, self.s.writes), (502, []))
        self.assertIn("ran out of time", out["error"])

    def test_s7b_reads_done_but_the_time_gone_writes_nothing(self):
        svc = app.Service(CONF, self.s, clock=lambda: 8.0 if len(self.s.reads) >= 12 else 0.1)
        raw = body()
        code, out = svc.handle("POST", "/exr/work", signed(raw, CONF["PP_WORK_SECRET"]), raw)
        self.assertEqual((code, len(self.s.reads), self.s.writes), (502, 12, []))

    def test_s8_the_apps_user_refused_by_the_site_is_said_in_words(self):
        for refuse in ((403, "PermissionError"), (417, "PermissionError")):
            self.s.fail_on = ("Stock Ledger Entry",) + refuse
            code, out = self.press()
            self.assertEqual((code, out["message"]["body"], self.s.writes), (200, app.REFUSED, []), refuse)

    def test_s8a_a_list_without_a_field_that_was_asked_for_is_a_right_lost(self):
        """What a site answers an app whose role has lost *Read* on Item: 200, the names, and no error."""
        door, names = app.Tenant("https://x.example", "k", "s"), [{"name": "A", "item_name": "A"}]
        with unittest.mock.patch.object(app.Tenant, "_data", return_value=names):
            self.assertEqual(door.rows("Item", ["name", "item_name"], []), names)
            with self.assertRaises(app.TenantError) as e:
                door.rows("Item", ["name", "pp_exr_class"], [])
        self.assertEqual(e.exception.code, 403)

    def test_s8b_another_417_is_not_called_a_rights_problem_and_a_long_timestamp_is_refused(self):
        self.s.fail_on = ("Item", 417, "DataError")
        code, out = self.press()
        self.assertEqual((code, self.s.writes), (502, []))
        raw = body()
        h = signed(raw, CONF["PP_WORK_SECRET"])
        h["X-iVendNext-Timestamp"] = "9" * 5000
        self.assertEqual(self.svc.handle("POST", "/exr/work", h, raw)[0], 401)

    def test_s9_a_missing_return_and_a_bad_body(self):
        code, out = self.press(name="EXR-R-99999")
        self.assertEqual((code, out["message"]["body"]), (200, app.GONE))
        for raw in (b"not json", json.dumps({"point": "desk_action/1", "context": {"v": 1, "records": []}}).encode(),
                    body(doctype="PP EXR Duty Class")):
            self.assertEqual(self.svc.handle("POST", "/exr/work", signed(raw, CONF["PP_WORK_SECRET"]), raw)[0], 400, raw)

    def test_s10_a_bad_signature_another_secret_and_an_old_stamp_are_refused(self):
        self.assertEqual(self.press(secret="nope")[0], 401)
        raw = body()
        self.assertEqual(self.svc.handle("POST", "/exr/work", signed(raw, CONF["PP_WORK_SECRET"], ts=time.time() - 900),
                                         raw)[0], 401)
        self.assertEqual((self.s.reads, self.s.writes), ([], []))

    def test_s11_health_and_unknown_paths(self):
        self.assertEqual(self.svc.handle("GET", "/health", {}, b""), (200, {"ok": 1}))
        self.assertEqual(self.svc.handle("POST", "/exr/other", {}, b"{}")[0], 404)

    def test_s12_an_items_litres_and_strength_are_read_at_the_press(self):
        self.press()
        next(i for i in self.s.items if i["name"] == "RUM")[ITEM + "ml"] = 700
        self.s.returns[NAME]["lines"] = []
        self.press()
        self.assertEqual(self.lines()[("Spirits", "Sold")], (10.0, 7.6, 2.99))
        self.assertNotIn("left out", self.s.returns[NAME]["summary"])


class Presses(unittest.TestCase):
    """The helpers of the two classes below."""

    def setUp(self):
        self.s = shop()
        self.at = [__import__("datetime").datetime(2026, 11, 2, 9, 30)]
        self.svc = app.Service(CONF, self.s, now=lambda: self.at[0])

    def press(self, sub="file", user="boss@shop.example", name=NAME):
        raw = body(name, user)
        code, out = self.svc.handle("POST", f"/exr/{sub}", signed(raw, CONF[f"PP_{sub.upper()}_SECRET"]), raw)
        self.assertEqual(code, 200, out)
        return out["message"]["body"], out["message"]["level"]

    def ret(self):
        return self.s.returns[NAME]

    def figures(self):
        return {(r["duty_class"], r["movement"]): (r["units"], r["volume"], r["pure_alcohol"]) for r in self.ret()["lines"]
                if any((r["units"], r["volume"], r["pure_alcohol"]))}

    def worked(self):
        self.press("work", "stock@shop.example")
        self.at[0] = self.at[0].replace(day=10)


class FileTest(Presses):
    """*Check and file*: what is filed is what the stock ledger says at that moment."""

    def test_f0_without_the_items_figures_nothing_is_worked_out_or_filed(self):
        self.worked()
        was, saved = self.figures(), len(self.s.writes)
        self.s.rows = by_name(app, self.s.rows)
        for sub in ("work", "file", "file"):
            self.assertEqual(self.press(sub)[0], app.REFUSED)
        self.assertEqual((self.figures(), len(self.s.writes)), (was, saved))

    def test_f1_nothing_changed_is_filed_at_one_press_and_the_mark_does_not_stay(self):
        self.worked()
        was = self.figures()
        self.assertEqual(self.press(), (
            f"Checked: {NAME} still matches the stock records. It is now Filed and locked. {OUT}Print it for your authority, then fill "
            "Filed on and Filing reference.", "warning"))
        r = self.ret()
        self.assertEqual((r["workflow_state"], r["checked_move"], self.figures()), (exr.FILED, None, was))
        self.assertEqual((r["worked_out_by"], r["worked_out_at"]), ("boss@shop.example", "2026-11-10 09:30 UTC"))
        self.assertEqual(len(self.s.writes), 3)            # the work-out, the mark, the step

    def test_f2_a_return_never_worked_out_is_worked_out_and_stays_a_draft(self):
        words, level = self.press()
        self.assertEqual(words, "Not filed yet: this return had not been worked out. It is now: check the lines and the Summary, then "
                                f"press Check and file again. {OUT}")
        self.assertEqual((level, self.ret()["workflow_state"], len(self.ret()["lines"])), ("warning", exr.DRAFT, 36))
        self.assertTrue(self.press()[0].startswith("Checked: "))
        self.assertEqual(self.ret()["workflow_state"], exr.FILED)

    def test_f3_a_late_receipt_a_count_and_a_late_till_day_each_keep_the_draft_with_both_figures(self):
        late = {
            "receipt": (lambda: self.s.move("WINE", "2026-10-30 10:00:00", "Purchase Receipt", "PR-L", 6),
                        "Wine, Received from suppliers: 4.500 litres, it was 0.000; Wine, Closing stock: 6.750 litres, it was 2.250."),
            "count": (lambda: self.s.count("BEER6", "2026-10-30 18:00:00", 5, vno="SR-L"),
                      "Beer, Count difference: -1.980 litres, it was 0.000; Beer, Closing stock: 9.900 litres, it was 11.880."),
            "till day": (lambda: [self.s.move("GIN", "2026-10-31 21:00:00", "Sales Invoice", "SINV-L", -3),
                                  self.s.move("WINE", "2026-10-31 21:00:00", "Sales Invoice", "SINV-L", -2)],
                         "Spirits, Sold: 9.000 litres, it was 6.900; Wine, Sold: 4.500 litres, it was 3.000; and 3 more lines."),   # both closings, a rounding thousandth
        }
        for what, (book, both) in late.items():
            with self.subTest(what):
                self.setUp()
                self.worked()
                book()
                self.assertEqual(self.press(), ("Not filed yet: the figures changed. Check the lines, then press Check and file again. "
                                                f"{OUT}{both}", "warning"))
                self.assertEqual((self.ret()["workflow_state"], self.ret()["checked_move"]), (exr.DRAFT, None))
                now = self.figures()
                self.assertTrue(self.press()[0].startswith("Checked: "))
                self.assertEqual((self.ret()["workflow_state"], self.figures()), (exr.FILED, now))

    def test_f3b_a_class_that_goes_or_comes_after_the_work_out_is_a_change(self):
        cider = item("PEAR", "Pear cider", "Cider", 500, 5)
        self.s.items.append(cider)
        self.s.move("PEAR", "2026-10-10 10:00:00", "Purchase Receipt", "PR-P", 4)
        self.worked()
        self.s.ledger[-1]["is_cancelled"] = 1               # the class's only receipt cancelled
        self.assertIn("Cider, Received from suppliers: 0.000 litres, it was 2.000", self.press()[0])
        self.assertEqual((self.ret()["workflow_state"], len(self.ret()["lines"])), (exr.DRAFT, 36))
        self.s.ledger[-1]["is_cancelled"] = 0               # and booked again
        self.assertIn("Cider, Received from suppliers: 2.000 litres, it was 0.000", self.press()[0])
        self.assertEqual((self.ret()["workflow_state"], len(self.ret()["lines"])), (exr.DRAFT, 48))

    def test_f3c_the_answer_is_never_cut_and_says_a_second_line_when_it_fits(self):
        self.s.items = [i for i in self.s.items if i["name"] != "RUM"]       # nothing left out to say
        self.worked()
        self.s.move("WINE", "2026-10-30 10:00:00", "Purchase Receipt", "PR-L", 6)
        self.assertEqual(self.press()[0], "Not filed yet: the figures changed. Check the lines, then press Check and file again. "
                                          "Wine, Received from suppliers: 4.500 litres, it was 0.000; Wine, Closing stock: 6.750 litres, it was 2.250.")
        self.setUp()
        long = "Ready to drink and other mixed beverages over seven percent alcohol"
        self.s.classes.append({"name": long, "return_code": ""})
        for i in self.s.items:
            if i["name"] in ("GIN", "WINE"):
                i[ITEM + "class"] = long
        self.s.move("GIN", "2026-10-29 10:00:00", "Purchase Receipt", "PR-M", 70_000)
        self.worked()
        self.s.move("GIN", "2026-10-30 10:00:00", "Purchase Receipt", "PR-L", 90_000)
        words = self.press()[0]
        self.assertLessEqual(len(words), exr.MOST)
        self.assertTrue(words.endswith("112,008.400 litres, it was 49,008.400; and 1 more line."), words)

    def test_f3d_an_item_with_no_strength_is_said_at_every_press_that_may_file(self):
        self.s.items = [i for i in self.s.items if i["name"] != "RUM"]
        self.worked()
        self.s.items.append(item("NEWGIN", "New gin", "Spirits", 700, None))
        self.s.move("NEWGIN", "2026-10-30 10:00:00", "Purchase Receipt", "PR-G", 120)
        self.assertIn(OUT + "Spirits, Received from suppliers: 92.400 litres, it was 8.400", self.press()[0])
        words, level = self.press()
        self.assertIn(f"Filed and locked. {OUT}Print it", words)
        self.assertEqual((level, self.ret()["workflow_state"]), ("warning", exr.FILED))

    def test_f4_a_corrected_strength_and_a_unit_with_no_volume_are_changes_too(self):
        self.worked()
        next(i for i in self.s.items if i["name"] == "WINE")[ITEM + "abv"] = 13
        self.assertIn("Wine, Sold: 0.390 litres of pure alcohol, it was 0.375", self.press()[0])
        self.s.move("RUM", "2026-10-30 10:00:00", "Purchase Receipt", "PR-R", 2)       # no millilitres: units alone
        self.assertIn("Spirits, Received from suppliers: 14.000 units, it was 12.000", self.press()[0])
        self.assertEqual(self.ret()["workflow_state"], exr.DRAFT)

    def test_f5_a_return_with_nothing_in_it_is_filed_at_one_press_once_worked_out(self):
        self.s.items = [i for i in self.s.items if i["name"] == "SODA"]
        self.worked()
        self.assertEqual(self.ret()["lines"], [])
        self.assertEqual(self.press(), (f"Checked: {NAME} still has nothing to return. It is now Filed and locked. Print it for your "
                                        "authority, then fill Filed on and Filing reference.", "success"))

    def test_f6_the_late_row_of_another_period_or_store_does_not_hold_the_filing(self):
        self.worked()
        self.s.move("GIN", "2026-11-01 09:00:00", "Purchase Receipt", "PR-N", 6)
        self.s.move("GIN", "2026-10-30 09:00:00", "Purchase Receipt", "PR-B", 6, store="Store B")
        self.assertTrue(self.press()[0].startswith("Checked: "))

    def test_f7_filed_twice_says_so_and_writes_nothing(self):
        self.worked()
        self.press()
        n = len(self.s.writes)
        self.assertEqual(self.press(), (app.NOT_DRAFT_FILE, "warning"))
        self.assertEqual(len(self.s.writes), n)

    def test_f8_a_double_click_files_once_and_neither_answer_says_it_failed(self):
        self.worked()
        seen = []

        def second(name, body):               # the other press lands whole between this one's read and its first save
            if not seen:
                seen.append(1)
                self.s.before_write = None
                one, self.svc = self.svc, app.Service(CONF, self.s)      # hosted, a press is a copy of its own
                self.press()
                self.svc = one
        self.s.before_write = second
        self.assertEqual(self.press(), (app.TWICE, "info"))
        self.assertEqual(self.ret()["workflow_state"], exr.FILED)

    def between(self, change):
        """``change`` lands between this press's mark and its step."""
        def hook(name, body):
            if body.get("workflow_state"):
                self.s.before_write = None
                change()
        self.s.before_write = hook
        return self.press()

    def test_f8b_a_press_that_lands_between_the_mark_and_the_step(self):
        self.worked()

        def other():
            one, self.svc = self.svc, app.Service(CONF, self.s)
            self.press()
            self.svc = one
        self.assertEqual(self.between(other), (app.TWICE, "info"))
        self.assertEqual(self.ret()["workflow_state"], exr.FILED)

    def test_f8c_the_other_presss_mark_is_never_cleared(self):
        self.worked()
        self.assertEqual(self.between(lambda: self.ret().update(modified="m-other", checked_move="File", modified_by=self.s.USER)),
                         (app.TWICE, "info"))
        self.assertEqual(self.ret()["checked_move"], "File")

    def test_f8d_a_person_who_saves_between_the_mark_and_the_step(self):
        self.worked()
        self.assertEqual(self.between(lambda: self.ret().update(modified="m-someone", modified_by="stock@shop.example")),
                         (app.CHANGED, "warning"))
        self.assertEqual(self.ret()["workflow_state"], exr.DRAFT)

    def test_f8e_both_saves_end_before_the_site_stops_waiting(self):
        self.worked()
        took = []
        orig, base = self.s.update, len(self.s.reads)

        def update(doctype, name, body, timeout=None):
            took.append(timeout)
            return orig(doctype, name, body)
        self.s.update = update
        svc = app.Service(CONF, self.s, clock=lambda: 6.5 + len(took) if len(self.s.reads) - base >= 12 else 0.0)
        raw = body(user="boss@shop.example")
        self.assertEqual(svc.handle("POST", "/exr/file", signed(raw, CONF["PP_FILE_SECRET"]), raw)[0], 200)
        self.assertEqual(took, [2.5, 1.5])

    def test_f9_a_person_who_saved_meanwhile_is_never_written_over(self):
        self.worked()

        def someone(name, body):
            self.s.returns[name].update(modified="m-someone", modified_by="stock@shop.example")
        self.s.before_write = someone
        self.assertEqual(self.press(), (app.CHANGED, "warning"))
        self.assertEqual(self.ret()["workflow_state"], exr.DRAFT)

    def test_f10_a_press_cut_off_after_its_mark_files_nothing_and_the_next_one_files(self):
        self.worked()

        def cut(name, body):
            if body.get("workflow_state"):
                raise app.TenantError("PUT -> timed out")
            if body == {"checked_move": None}:
                raise app.TenantError("PUT -> timed out")
        self.s.before_write = cut
        raw = body(user="boss@shop.example")
        code, _ = self.svc.handle("POST", "/exr/file", signed(raw, CONF["PP_FILE_SECRET"]), raw)
        self.assertEqual((code, self.ret()["workflow_state"], self.ret()["checked_move"]), (502, exr.DRAFT, "File"))
        self.s.before_write = None
        self.assertTrue(self.press()[0].startswith("Checked: "))
        self.assertEqual((self.ret()["workflow_state"], self.ret()["checked_move"]), (exr.FILED, None))

    def test_f11_a_mark_left_behind_is_cleared_when_it_can_be_and_by_work_out_always(self):
        self.worked()

        def cut(name, body):
            if body.get("workflow_state"):
                raise app.TenantError("PUT -> timed out")
        self.s.before_write = cut
        raw = body(user="boss@shop.example")
        self.svc.handle("POST", "/exr/file", signed(raw, CONF["PP_FILE_SECRET"]), raw)
        self.assertIsNone(self.ret()["checked_move"])
        self.s.before_write = None
        self.ret()["checked_move"] = "File"
        self.press("work")
        self.assertIsNone(self.ret()["checked_move"])

    def test_f12_a_workflow_the_retailer_changed_leaves_the_right_figures_and_says_whose_step_is_next(self):
        self.worked()
        self.s.flow = []
        self.assertEqual(self.press(), (app.OWN_STEPS, "warning"))
        self.assertEqual((self.ret()["workflow_state"], self.ret()["checked_move"]), (exr.DRAFT, None))

    def test_f13_the_same_refusals_as_work_out_and_nothing_is_filed(self):
        self.worked()
        n = len(self.s.writes)
        self.s.rules = []
        self.assertEqual(self.press(), (app.LOCK_OFF.format(exr.LOCK_RULE), "warning"))
        self.s.rules = [{"name": "R1", "rule_name": exr.LOCK_RULE, "enabled": 1, "mode": "refuse"}]
        self.ret()["store"] = "Store C"
        self.assertEqual(self.press(), (app.EMPTY_STORE, "warning"))
        self.assertEqual((len(self.s.writes), self.ret()["workflow_state"]), (n, exr.DRAFT))

    def test_f14_out_of_time_after_the_reads_files_nothing(self):
        self.worked()
        n, base = len(self.s.writes), len(self.s.reads)
        svc = app.Service(CONF, self.s, clock=lambda: 8.0 if len(self.s.reads) - base >= 12 else 0.1)
        raw = body()
        code, _ = svc.handle("POST", "/exr/file", signed(raw, CONF["PP_FILE_SECRET"]), raw)
        self.assertEqual((code, len(self.s.writes), self.ret()["workflow_state"]), (502, n, exr.DRAFT))

    def test_f15_work_outs_own_secret_does_not_file(self):
        raw = body()
        self.assertEqual(self.svc.handle("POST", "/exr/file", signed(raw, CONF["PP_WORK_SECRET"]), raw)[0], 401)
        svc = app.Service({"PP_WORK_SECRET": "w-secret"}, self.s)      # a one-retailer copy whose settings lack the new secret
        self.assertEqual(svc.handle("POST", "/exr/file", signed(raw, ""), raw)[0], 401)


class ClosingTest(Presses):
    """A till closing dated in the period that has not posted: its sales may be in no ledger yet."""
    FAILED = ("till closing CLO-1 (Austin Till 1, 2026-10-31) is Failed. Its sales may be missing. A Retail Manager opens it in "
              "POS Closing Entry, fixes the cause shown and presses Retry. Then press {} again.")

    def test_c1_failed_holds_the_filing_and_marks_the_figures_not_final_until_it_posts(self):
        self.s.closing("CLO-1", "Failed", terminal="Austin Till 1")
        self.assertEqual(self.press("work"), ("Not final: " + self.FAILED.format("Work out the return"), "warning"))
        self.assertEqual(self.ret()["summary"], "Not final: till closing CLO-1 (Austin Till 1, 2026-10-31) was Failed when this was worked out. "
                                                "Its sales may be missing. " + SUMMARY)
        self.assertEqual(self.figures()[("Spirits", "Sold")], (10.0, 6.9, 2.71))            # the figures so far are written
        n = len(self.s.writes)
        for _ in (1, 2):                        # however often it is pressed
            self.assertEqual(self.press(), ("Not filed: " + self.FAILED.format("Check and file"), "warning"))
        self.assertEqual((len(self.s.writes), self.ret()["workflow_state"]), (n, exr.DRAFT))
        self.s.closings[0]["status"] = "Submitted"                                           # put right: its sales post
        self.s.move("GIN", "2026-10-31 22:00:00", "Sales Invoice", "SINV-F", -3)
        self.assertIn("Spirits, Sold: 9.000 litres, it was 6.900", self.press()[0])
        self.assertTrue(self.press()[0].startswith("Checked: "))
        self.assertEqual((self.ret()["workflow_state"], self.ret()["summary"].startswith("3 duty classes")), (exr.FILED, True))

    def test_c2_queued_and_draft_say_their_own_next_step_and_the_one_that_needs_a_person_is_named(self):
        self.worked()
        self.s.closing("CLO-3", "Draft", day="2026-10-30", docstatus=0)
        self.assertEqual(self.press()[0], "Not filed: till closing CLO-3 (Store A till, 2026-10-30) is Draft. Its sales may be missing. A Retail "
                                          "Manager opens it in POS Closing Entry and submits it. Then press Check and file again.")
        self.s.closing("CLO-2", "Queued")
        self.assertEqual(self.press()[0], "Not filed: till closing CLO-2 (Store A till, 2026-10-31) is Queued (1 more not posted). Its sales may "
                                          "be missing. It posts by itself, usually within minutes. Then press Check and file again.")
        self.s.closing("POS-CLO-2026-00067-1", "Failed", terminal="A till with a very long name indeed")     # a real number's length, amended
        for sub, button in (("work", "Work out the return"), ("file", "Check and file")):
            words = self.press(sub)[0]
            self.assertTrue(": till closing POS-CLO-2026-00067-1 (A till with" in words and "is Failed (2 more not posted)." in words, words)
            self.assertTrue(words.endswith(f"Then press {button} again."), words)
            self.assertLessEqual(len(words), exr.MOST)

    def test_c3_another_stores_another_companys_and_another_periods_closings_are_nobodys_business(self):
        self.worked()
        self.s.closing("CLO-B", "Failed", profile="Store B till")
        self.s.closing("CLO-C", "Failed", company="Other Co")
        self.s.closing("CLO-N", "Failed", day="2026-11-01")
        self.s.closing("CLO-P", "Failed", day="2026-09-30")
        self.s.closing("CLO-S", "Submitted")
        self.s.closing("CLO-X", "Failed", docstatus=2)
        self.assertNotIn("Not final", self.press("work")[0] + self.ret()["summary"])
        self.assertTrue(self.press()[0].startswith("Checked: "))

    def test_c4_the_first_and_the_last_day_of_the_period_are_in_it(self):
        self.worked()
        for day in ("2026-10-01", "2026-10-31"):
            self.s.closings = []
            self.s.closing("CLO-1", "Queued", day=day)
            self.assertTrue(self.press()[0].startswith("Not filed: "), day)

    def test_c5_a_site_not_updated_works_out_as_before_and_an_updated_one_without_the_right_does_not_file(self):
        for refuse in ((403, "PermissionError"), (417, "PermissionError")):
            self.setUp()
            self.s.fail_on = ("POS Closing Entry",) + refuse
            self.assertEqual(self.press("work"), (SUMMARY, "success"))
            self.assertEqual(self.press(), (app.REFUSED, "warning"))
            self.assertEqual(self.ret()["workflow_state"], exr.DRAFT)

    def test_c6_a_closing_read_that_fails_files_nothing(self):
        self.worked()
        self.s.fail_on = ("POS Closing Entry", 500, "")
        for sub in ("work", "file"):
            raw = body()
            self.assertEqual(self.svc.handle("POST", f"/exr/{sub}", signed(raw, CONF[f"PP_{sub.upper()}_SECRET"]), raw)[0], 502)
        self.assertEqual(self.ret()["workflow_state"], exr.DRAFT)


class PeriodTest(Presses):
    """*Check and file* waits while the return's last day (31 October) is today or later at the site."""
    WAITS = ("Not filed: the period runs to the end of 2026-10-31, and a sale made until then belongs on this return. Close "
             "every till of the store before midnight that day, then press Check and file on 2026-11-01 or later.", "warning")
    asked = property(lambda self: sum(1 for r in self.s.reads if r[:2] == ("rows", exr.RETURN)))

    def moment(self, utc, today):
        self.at[0], self.s.today = __import__("datetime").datetime.fromisoformat(utc), today
        self.s.reads.clear()

    def test_p1_filed_on_the_day_after_by_the_sites_own_clock_never_before(self):
        for utc, today, files, asks in (
                ("2026-10-15 12:00", "2026-10-15", False, 0),          # the middle of the period
                ("2026-10-30 23:00", "2026-10-30", False, 0),          # the day before its last
                ("2026-10-31 09:59", "2026-10-31", False, 0),          # its last day at every clock
                ("2026-10-31 10:30", "2026-10-31", False, 1),          # London, at noon of the last day
                ("2026-10-31 20:30", "2026-10-31", False, 1),          # Dubai has turned, New York has not: the site is New York's
                ("2026-11-01 03:59", "2026-10-31", False, 1),          # a minute before midnight in New York
                ("2026-11-01 11:59", "2026-10-31", False, 1),          # the last minute at the last clock on earth
                ("2026-10-31 20:30", "2026-11-01", True, 1),           # the same moment, and the site is Dubai's
                ("2026-11-01 04:00", "2026-11-01", True, 1),           # midnight in New York
                ("2026-11-01 12:00", "2026-11-01", True, 0),           # over at every clock
                ("2026-12-29 12:00", "2026-12-29", True, 0)):          # filed later: no read more than before
            with self.subTest(utc=utc, site=today):
                self.setUp()
                self.press("work")
                n = len(self.s.writes)
                self.moment(utc, today)
                said = self.press()
                self.assertEqual((said == self.WAITS, said[0].startswith("Checked: ")), (not files, files), said)
                self.assertEqual((self.ret()["workflow_state"], self.asked), (exr.FILED if files else exr.DRAFT, asks))
                if not files:
                    self.assertEqual(len(self.s.writes), n)            # nothing written

    def test_p2_a_sale_after_an_early_press_is_on_the_return_that_is_filed(self):
        self.moment("2026-10-31 16:00", "2026-10-31")
        self.press("work")
        was = self.figures()[("Spirits", "Sold")]
        self.assertEqual(self.press(), self.WAITS)
        self.s.move("GIN", "2026-10-31 19:00:00", "Sales Invoice", "SINV-EVE", -5)
        self.moment("2026-11-01 09:00", "2026-11-01")
        self.assertTrue(self.press()[0].startswith("Not filed yet: the figures changed."))
        self.assertTrue(self.press()[0].startswith("Checked: "))
        self.assertEqual(self.figures()[("Spirits", "Sold")][0], was[0] + 5)

    def test_p3_the_period_is_worked_out_while_it_runs(self):
        self.moment("2026-10-31 16:00", "2026-10-31")
        self.assertEqual(self.press("work"), (SUMMARY, "success"))

    def test_p4_a_return_filed_early_before_this_version_is_not_touched(self):
        self.worked()
        self.press()
        n = len(self.s.writes)
        self.moment("2026-10-31 16:00", "2026-10-31")
        self.assertEqual(self.press()[0], app.NOT_DRAFT_FILE)
        self.assertEqual((len(self.s.writes), self.ret()["workflow_state"]), (n, exr.FILED))

    def test_p5_a_period_that_makes_no_sense_is_named_first(self):
        self.moment("2026-10-15 12:00", "2026-10-15")
        self.ret()["from_date"] = "2026-11-05"
        self.assertTrue(self.press()[0].startswith("To is before From."))

    def test_p6_no_answer_about_the_day_files_nothing(self):
        self.press("work")
        self.moment("2026-10-31 20:30", "2026-11-01")
        self.s.fail_on = (exr.RETURN, 500, "")
        real, self.s.doc = self.s.doc, lambda *a, **k: dict(self.s.returns[NAME])
        raw = body()
        self.assertEqual(self.svc.handle("POST", "/exr/file", signed(raw, CONF["PP_FILE_SECRET"]), raw)[0], 502)
        self.s.doc = real
        self.assertEqual(self.ret()["workflow_state"], exr.DRAFT)


class TestCall(unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py) at each signed point route: checked
    exactly as a real call to that route, then answered 200 {"test": "ok", "point": <key>} without the point's handler;
    a route the service does not have is 404."""
    BAD = b"not a call"          # a body the point's handler refuses: a real call with it is never answered 200

    def setUp(self):
        self.svc = app.Service(CONF, object())
        # route -> (the point's key as the site knows it, its secret)
        self.routes = {p: (k, CONF[f"PP_{k.upper()}_SECRET"]) for p, k in app.ROUTES.items()}
        self.assertEqual(set(self.routes), set(app.ROUTES))     # every signed point route of the service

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
