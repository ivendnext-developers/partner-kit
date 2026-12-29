"""S38's laptop tests: the real service, a stand-in for the shop's record API, presses signed exactly as the shop signs
them (base64 HMAC-SHA256 of ``<timestamp>.<body>``, sorted-key compact JSON).

    python3 -m unittest discover -s samples/s38_expiry_markdown/tests -p 'test_*.py'

On our test bench the real Desk button was pressed on real lots and the till rang them; these prove the service's own
duties fast, and are what the mutation canary turns RED."""

import base64
import copy
import datetime
import hashlib
import hmac
import json
import os
import sys
import threading
import time
import unittest
import unittest.mock
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import markdown  # noqa: E402
sys.path.append(os.path.join(HERE, "..", "..", "..", "tools", "contracts"))
from reading_point import ReadingPoint  # noqa: E402

SECRET = "s38-test-secret"
NOW = datetime.datetime(2026, 10, 22, 6, 0, tzinfo=datetime.timezone.utc).timestamp()   # the shop's day: 2026-10-22
TODAY = datetime.date(2026, 10, 22)
PL = "Standard Selling"


def day(n: int) -> str:
    return (TODAY + datetime.timedelta(days=n)).isoformat()


def groups():
    """All Item Groups › Food (5 days 25%, 2 days 50%) › Dairy (none of its own: Food's) and Bakery (1 day 30% only);
    Hardware (none)."""
    return [{"name": "All Item Groups", "lft": 1, "rgt": 10},
            {"name": "Food", "lft": 2, "rgt": 7, "pp_exm_days_1": 5, "pp_exm_pct_1": 25, "pp_exm_days_2": 2, "pp_exm_pct_2": 50},
            {"name": "Dairy", "lft": 3, "rgt": 4},
            {"name": "Bakery", "lft": 5, "rgt": 6, "pp_exm_days_1": 1, "pp_exm_pct_1": 30},
            {"name": "Hardware", "lft": 8, "rgt": 9}]


def lots():
    return {"MILK-L1": {"item": "MILK", "expiry_date": day(4), "batch_qty": 12},     # first step: 25%
            "MILK-L2": {"item": "MILK", "expiry_date": day(1), "batch_qty": 3},      # last step: 50%
            "MILK-L3": {"item": "MILK", "expiry_date": day(9), "batch_qty": 20},     # not due
            "MILK-L4": {"item": "MILK", "expiry_date": day(-1), "batch_qty": 2},     # past its date
            "BREAD-L1": {"item": "BREAD", "expiry_date": day(1), "batch_qty": 5},    # Bakery's own step: 30%
            "BREAD-L2": {"item": "BREAD", "expiry_date": day(2), "batch_qty": 5},    # Bakery: not due (Food's 2 days ignored)
            "NAIL-L1": {"item": "NAIL", "expiry_date": day(1), "batch_qty": 5},      # Hardware: no steps
            "EGG-L1": {"item": "EGG", "expiry_date": day(3), "batch_qty": 5}}        # no price on the list


ITEMS = {"MILK": {"item_group": "Dairy", "item_name": "Fresh milk 1 l", "stock_uom": "Nos"},
         "BREAD": {"item_group": "Bakery", "item_name": "White loaf", "stock_uom": "Nos"},
         "NAIL": {"item_group": "Hardware"}, "EGG": {"item_group": "Dairy"}}


def prices():
    return [{"name": "ip-milk", "item_code": "MILK", "uom": "Nos", "price_list": PL, "price_list_rate": 3.99},
            {"name": "ip-milk-crate", "item_code": "MILK", "uom": "Crate", "price_list": PL, "price_list_rate": 45.0},
            {"name": "ip-milk-vip", "item_code": "MILK", "uom": "Nos", "price_list": PL, "price_list_rate": 2.0,
             "customer": "VIP", "valid_from": day(-1)},                                # a customer's own price: not the base
            {"name": "ip-milk-buy", "item_code": "MILK", "uom": "Nos", "price_list": PL, "price_list_rate": 1.0,
             "supplier": "Dairy Co", "valid_from": day(-1)},                           # a supplier's price: not the base
            {"name": "ip-milk-later", "item_code": "MILK", "uom": "Nos", "price_list": PL, "price_list_rate": 9.0,
             "valid_from": day(3)},                                                    # not valid today: not the base
            {"name": "ip-bread", "item_code": "BREAD", "uom": "Nos", "price_list": PL, "price_list_rate": 2.5},
            {"name": "ip-nail", "item_code": "NAIL", "uom": "Nos", "price_list": PL, "price_list_rate": 0.1},
            {"name": "ip-milk-other-list", "item_code": "MILK", "uom": "Nos", "price_list": "Wholesale", "price_list_rate": 3.0}]


class FakeTenant:
    """The shop's record API: settings, lots, items, the group tree, price lists and Item Price rows (created, updated
    with the shop's ``modified`` check, deleted)."""

    def __init__(self, settings=None, refuse=None, edit_before_update=0, duplicate_on_create=0, number_format="#,###.##",
                 price_list=None, clock=None, lists=None):
        # None: the shop's usual settings; False: no record Default at all
        self.settings = {"price_list": PL, "hours_from_utc": 3} if settings is None else None if settings is False else settings
        self.lots, self.items, self.groups = lots(), copy.deepcopy(ITEMS), groups()
        self.prices = {p["name"]: dict({"modified": "2026-10-20 10:00:00.000001", "batch_no": None, "customer": None,
                                        "supplier": None, "valid_from": None, "valid_upto": None, "note": None,
                                        "packing_unit": 0}, **p) for p in prices()}
        self.price_list = price_list if price_list is not None else {"selling": 1, "enabled": 1, "currency": "AED"}
        self.lists = lists or {}            # the shop's other price lists: {name: {selling, enabled, currency}}
        self.number_format, self.refuse, self.clock = number_format, refuse, clock
        self.edit_before_update, self.duplicate_on_create = edit_before_update, duplicate_on_create
        self.writes, self.n, self.doctypes = [], 0, set()
        self.asked, self.sent = [], []      # each list read as asked, and the price rows that left the site

    def _refused(self):
        if self.refuse:
            raise app.TenantError("GET -> HTTP %d" % self.refuse, self.refuse)
        if self.clock:
            self.clock.tick()

    def doc(self, doctype, name):
        self._refused()
        if doctype == "PP EXM Settings" or doctype.endswith(" Settings"):
            if self.settings is None or name != "Default":
                raise app.TenantError("GET -> HTTP 404", 404)
            return dict(self.settings, name="Default")
        if doctype == "Price List":
            if not self.price_list or name != PL:
                raise app.TenantError("GET -> HTTP 404", 404)
            return dict(self.price_list, name=name)
        if doctype == "Currency":
            return {"name": name, "number_format": self.number_format, "fraction_units": 100}
        raise app.TenantError("GET -> HTTP 404", 404)

    def rows(self, doctype, fields, filters):
        self._refused()
        self.asked.append((doctype, fields, filters))
        if doctype == "Batch":
            return [dict(self.lots[n], name=n) for n in filters[0][2] if n in self.lots]
        if doctype == "Item":
            return [dict(self.items[n], name=n) for n in filters[0][2] if n in self.items]
        if doctype == "Item Group":
            return copy.deepcopy(self.groups)
        if doctype == "Price List":
            out = [dict(v, name=k) for k, v in dict(self.lists, **{PL: self.price_list or {}}).items()]
            for f, op, v in filters:
                out = [r for r in out if (r.get(f) == v) == (op == "=")]
            return out
        if doctype == "Item Price":
            out = list(self.prices.values())
            for f, op, v in filters:
                if op == "=":
                    out = [r for r in out if r.get(f) == v]
                elif op == "in":
                    out = [r for r in out if r.get(f) in v]
                elif op == "like":       # the shop's LIKE ignores case
                    out = [r for r in out if isinstance(r.get(f), str) and r[f].lower().startswith(v.rstrip("%").lower())]
                elif op == "<":
                    out = [r for r in out if r.get(f) and r[f] < v]
                elif op == "is":
                    out = [r for r in out if (r.get(f) in (None, "")) == (v == "not set")]
                else:
                    raise app.TenantError("GET -> HTTP 417", 417)      # a filter this stand-in does not know is never passed over
            self.sent += out
            return [{f: copy.deepcopy(r.get(f)) for f in fields} for r in out]       # the fields asked for, no others
        raise app.TenantError("GET -> HTTP 403", 403)

    def create(self, doctype, body):
        self._refused()
        if self.duplicate_on_create:            # a second press created the same lot's row a moment before
            self.duplicate_on_create -= 1
            raise app.TenantError("POST -> HTTP 409", 409, "DuplicateEntryError")
        self.n += 1
        name = f"new-{self.n}"
        self.prices[name] = dict(body, name=name, modified=f"2026-10-22 06:00:{self.n:02d}.000001")
        self.writes.append(("create", name, copy.deepcopy(body)))
        self.doctypes.add(doctype)
        return copy.deepcopy(self.prices[name])

    def update(self, doctype, name, body):
        self._refused()
        if self.edit_before_update:
            self.edit_before_update -= 1
            self.prices[name]["modified"] = "2026-10-22 06:59:59.000001"
        if body.get("modified") != self.prices[name]["modified"]:
            raise app.TenantError("PUT -> HTTP 417", 417, "TimestampMismatchError")
        self.prices[name].update({k: v for k, v in body.items() if k != "modified"})
        self.writes.append(("update", name, copy.deepcopy(body)))
        self.doctypes.add(doctype)
        return copy.deepcopy(self.prices[name])

    def delete(self, doctype, name):
        self._refused()
        if name not in self.prices:
            raise app.TenantError("DELETE -> HTTP 404", 404)
        del self.prices[name]
        self.writes.append(("delete", name, None))
        self.doctypes.add(doctype)

    def lot_rows(self, lot):
        return sorted((r for r in self.prices.values() if r.get("batch_no") == lot), key=lambda r: r["uom"])


def by_name(*types):
    """A stand-in shop whose lists of these record types answer as a site's do once the app's role has lost *Read* on them: 200, each row by its name and
    a few words, through the service's own door."""
    shop = FakeTenant()
    real = shop.rows

    def rows(doctype, fields, filters, limit=0):
        got = real(doctype, fields, filters)
        if doctype not in types:
            return got
        with unittest.mock.patch.object(app.Tenant, "_data", return_value=[{f: r[f] for f in ("name", "item_name", "item_group", "parent_item_group") if f in r} for r in got]):
            return app.Tenant("https://x.example", "k", "s").rows(doctype, fields, filters)
    shop.rows, shop.whole = rows, lambda: setattr(shop, "rows", real)
    return shop


class SlowSite(app.Tenant):
    """The service's own door, its timing kept, over FakeTenant's records: each call takes the seconds ``took`` gives in
    turn (0.05 after), and a call slower than the time the door gives it times out, as the wire would."""

    def __init__(self, took, timeout=3):
        super().__init__("https://shop.example", "k", "s", timeout=timeout, clock=lambda: self.t)
        self.t, self.took, self.records, self.given = 100.0, iter(took), FakeTenant(), []

    def _slow(self, name, *a):
        limit = self._timeout()
        self.given.append(limit)
        d = next(self.took, 0.05)
        if d > limit:
            self.t += limit
            raise app.TenantError(f"{name} -> TimeoutError")
        self.t += d
        return getattr(self.records, name)(*a)

    def doc(self, *a):
        return self._slow("doc", *a)

    def rows(self, *a):
        return self._slow("rows", *a)

    def create(self, *a):
        return self._slow("create", *a)

    def update(self, *a):
        return self._slow("update", *a)

    def delete(self, *a):
        return self._slow("delete", *a)


class Clock:
    """A clock the tenant moves ``step`` seconds per call: a press stops writing after the budget."""

    def __init__(self, step=1.0):
        self.t, self.step = 0.0, step

    def tick(self):
        self.t += self.step

    def __call__(self):
        return self.t


def body(names=("MILK-L1",), records=None, **extra):
    recs = records if records is not None else [{"doctype": "Batch", "name": n, "fields": {"name": n}} for n in names]
    ctx = {"v": 1, "action": "x", "label": "Mark down", "user": "stock@shop.example", "lang": "en", "records": recs,
           "inputs": {}, "idempotency_key": "key-0001-abcdef", **extra}
    return json.dumps({"point": "desk_action/1", "context": ctx}, sort_keys=True, separators=(",", ":")).encode()


def signed(raw, secret=SECRET, ts=None):
    ts = str(int(ts if ts is not None else time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig, "Content-Type": "application/json"}


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.use(FakeTenant())

    def use(self, tenant, clock=None):
        self.tenant = tenant
        self.svc = app.Service({"PP_POINT_SECRET": SECRET}, tenant, clock=clock or (lambda: 0.0), now=NOW)

    def press(self, *names, raw=None, secret=SECRET):
        raw = raw if raw is not None else body(names or ("MILK-L1",))
        return self.svc.handle("POST", "/press/markdown", signed(raw, secret), raw)

    def test_s1_a_lot_in_its_first_step_gets_its_own_price_until_its_expiry_date(self):
        code, out = self.press("MILK-L1")
        self.assertEqual((code, out["message"]["level"], out["refresh"]), (200, "success", True))
        self.assertIn("Marked down 1 lot.", out["message"]["body"])
        rows = self.tenant.lot_rows("MILK-L1")
        self.assertEqual([(r["uom"], r["price_list_rate"]) for r in rows], [("Crate", 33.75), ("Nos", 2.99)])
        for r in rows:       # 3.99 less 25% is 2.9925: rounded DOWN, never more than the step promises
            self.assertEqual((r["price_list"], r["batch_no"], r["valid_from"], r["valid_upto"], r["note"], r["item_code"]),
                             (PL, "MILK-L1", TODAY.isoformat(), day(4), "PP EXM: 25% off until it expires", "MILK"))

    def test_s1c_the_answer_names_the_price_the_lot_now_rings_at(self):  # PH-AF2B A1: "I could not find the markdown price"
        code, out = self.press("MILK-L1", "BREAD-L1", "MILK-L3")
        self.assertEqual(out["message"]["body"], "Marked down 2 lots. 1 lot not yet due. MILK-L1 (Fresh milk 1 l): AED 3.99 → 2.99 until "
                                                 "26 Oct 2026. BREAD-L1 (White loaf): AED 2.50 → 1.75 until 23 Oct 2026. MILK-L3 (Fresh milk 1 l): due on 26 Oct 2026 "
                                                 "(25% off at 5 days left).")

    def test_s1d_prices_that_do_not_fit_are_counted_never_cut(self):
        shown = [(f"VIT-001-MKD-2026120{i}b", "Vitamin C 1000 mg, 30 tablets", 637.5, "2026-12-22", None) for i in range(9)]
        body = markdown.answer({"marked": 9}, 9, 9, 0, shown, "KES", 2)["message"]["body"]
        self.assertLessEqual(len(body), 280)
        self.assertTrue(body.endswith(" more: press Mark down on one lot to read its price."), body)
        self.assertIn("VIT-001-MKD-20261200b (Vitamin C 1000 mg, 30 tablets): KES 637.50 until 22 Dec 2026.", body)
        n = body.count("KES 637.50")
        self.assertGreaterEqual(n, 1)
        self.assertIn(f"And {9 - n} more:", body)

    def test_s1e_a_lot_priced_only_by_another_unit_names_the_unit(self):
        self.tenant.items["MILK"]["stock_uom"] = "Litre"         # priced by Nos and Crate only
        code, out = self.press("MILK-L1")
        self.assertEqual(out["message"]["body"], "Marked down 1 lot. MILK-L1 (Fresh milk 1 l): AED 45.00 → 33.75 per Crate until 26 Oct 2026. A lot's Stock Levels, on its form, show every store that has it.")

    def test_s3b_a_lot_marked_down_on_an_earlier_day_says_since_that_day(self):
        """The cold re-walk of 14 Dec: Esther could not tell whether her press did it. A lot whose markdown was written
        days ago reads *before this press* and the day its price began."""
        self.press("MILK-L1")
        for r in self.tenant.lot_rows("MILK-L1"):
            r["valid_from"] = day(-2)
        code, out = self.press("MILK-L1")
        self.assertEqual(out["message"]["body"], "1 lot already marked down before this press. MILK-L1 (Fresh milk 1 l): "
                                                 "AED 3.99 → 2.99 since 20 Oct 2026, until 26 Oct 2026.")

    def test_s2_a_lot_in_its_last_step_takes_the_last_percent(self):
        self.press("MILK-L2")
        self.assertEqual([r["price_list_rate"] for r in self.tenant.lot_rows("MILK-L2")], [22.5, 1.99])

    def test_s3_a_second_press_writes_nothing(self):
        self.press("MILK-L1", "MILK-L2")
        n = len(self.tenant.writes)
        code, out = self.press("MILK-L1", "MILK-L2")
        self.assertEqual((len(self.tenant.writes), out["message"]["body"]), (n, "2 lots already marked down before this press. MILK-L1 (Fresh milk 1 l): AED 3.99 → 2.99 "
                                                                 "since 22 Oct 2026, until 26 Oct 2026. MILK-L2 (Fresh milk 1 l): AED 3.99 → 1.99 since 22 Oct 2026, until 23 Oct 2026."))

    def test_s4_a_lot_that_reaches_its_last_step_is_changed_with_the_row_as_read(self):
        self.press("MILK-L1")
        self.tenant.lots["MILK-L1"]["expiry_date"] = day(2)
        self.tenant.writes.clear()
        self.press("MILK-L1")
        self.assertEqual([w[0] for w in self.tenant.writes], ["update", "update"])
        self.assertTrue(all(w[2]["modified"] for w in self.tenant.writes))
        self.assertEqual([r["note"] for r in self.tenant.lot_rows("MILK-L1")], ["PP EXM: 50% off until it expires"] * 2)

    def test_s5b_a_disabled_lot_or_one_with_no_stock_says_there_is_nothing_to_mark_down(self):
        self.tenant.lots["MILK-L1"]["batch_qty"] = 0
        code, out = self.press("MILK-L1")
        self.assertEqual(out["message"]["body"], "1 lot disabled or with no stock: nothing to mark down.")

    def test_s5_a_lot_not_yet_due_or_with_no_steps_is_never_written(self):
        code, out = self.press("MILK-L3", "NAIL-L1", "BREAD-L2")
        self.assertEqual((self.tenant.writes, out["message"]["body"], out["message"]["level"]), ([], '2 lots not yet due. 1 lot whose item group has no markdown, or a first one with no days: ask whoever sets your prices. MILK-L3 (Fresh milk 1 l): due on 26 Oct 2026 (25% off at 5 days left). And 2 more: press Mark down on one lot to read its price.', "warning"))

    def test_s6_the_nearest_group_with_steps_wins(self):
        self.press("BREAD-L1")     # Bakery's own 1 day 30%, not Food's 50%
        self.assertEqual([r["price_list_rate"] for r in self.tenant.lot_rows("BREAD-L1")], [1.75])

    def test_s6b_a_first_step_with_no_days_is_no_step_and_a_last_step_may_start_on_the_date_itself(self):
        d1, d2, p1, p2 = *markdown.DAYS, *markdown.PCT
        for blank in (0, None):                          # the site keeps a Days left blank as 0
            self.assertEqual(markdown.steps_of({d1: blank, p1: 25, d2: 2, p2: 50}), [(2, 50.0)])
            self.assertEqual(markdown.steps_of({d1: blank, p1: 25}), [])
        self.assertEqual(markdown.pct_for(markdown.steps_of({d1: 0, p1: 25, d2: 2, p2: 50}), 0), 50.0)      # never dearer again on its last day
        self.assertEqual(markdown.steps_of({d1: 3, p1: 25, d2: 0, p2: 50}), [(3, 25.0), (0, 50.0)])
        own = markdown.groups_of([{"name": "Food", "lft": 1, "rgt": 4, d1: 5, p1: 25, d2: 2, p2: 50}, {"name": "Bakery", "lft": 2, "rgt": 3, d1: 0, p1: 10}])
        self.assertEqual(markdown.steps_for("Bakery", own), [])                          # never the group above's, which can be deeper
        above = markdown.groups_of([{"name": "Food", "lft": 1, "rgt": 4, p1: 25}, {"name": "Bakery", "lft": 2, "rgt": 3}])
        self.assertEqual(markdown.steps_for("Bakery", above), [])                        # nor what is half set above it

    def test_s7_a_lot_past_its_date_out_of_stock_or_out_of_every_step_has_the_apps_price_taken_off(self):
        for lot in ("MILK-L1", "MILK-L2"):
            self.press(lot)
        self.tenant.lots["MILK-L1"]["batch_qty"] = 0
        self.tenant.groups[1].update(pp_exm_days_2=None, pp_exm_pct_2=None)   # the last step taken off Food
        self.tenant.writes.clear()
        code, out = self.press("MILK-L1", "MILK-L2")
        self.assertEqual(self.tenant.lot_rows("MILK-L1"), [])
        self.assertEqual([r["note"] for r in self.tenant.lot_rows("MILK-L2")], ["PP EXM: 25% off until it expires"] * 2)
        self.assertIn("Took the markdown off 1 lot.", out["message"]["body"])

    def theirs(self, name, **v):
        """A price made for one party, beside MILK's general 3.99."""
        self.tenant.prices[name] = dict({"name": name, "item_code": "MILK", "uom": "Nos", "price_list": PL, "price_list_rate": 1.23,
                                         "batch_no": None, "customer": None, "supplier": None, "note": None, "modified": "x"}, **v)

    def test_p1_a_price_made_for_one_customer_or_supplier_never_leaves_the_site(self):
        self.theirs("ip-lot-vip", batch_no="MILK-L1", customer="VIP")
        self.theirs("ip-lot-dairy", batch_no="MILK-L1", supplier="Dairy Co")
        self.theirs("ip-old-vip", batch_no="MILK-L4", customer="VIP", valid_upto=day(-1), note="PP EXM: 25% off until it expires")
        self.press("MILK-L1", "MILK-L2", "BREAD-L1")
        reads = [(fields, filters) for doctype, fields, filters in self.tenant.asked if doctype == "Item Price"]
        self.assertEqual(len(reads), 2)          # the prices, and the app's own whose date has passed
        for fields, filters in reads:
            self.assertEqual([f for f in filters if f in markdown.GENERAL], markdown.GENERAL)
            self.assertFalse({"customer", "supplier"} & set(fields))
        self.assertEqual([r["name"] for r in self.tenant.sent if r.get("customer") or r.get("supplier")], [])
        self.assertIn("ip-old-vip", self.tenant.prices)

    def test_p2_a_lot_that_one_customer_or_supplier_has_a_price_for_is_marked_down_for_the_others(self):
        """Before 1.1.13 the party's own lot price read as the shop's own: the lot stayed at full price for everyone."""
        for party in ({"customer": "VIP"}, {"supplier": "Dairy Co"}, {"customer": "VIP", "note": "PP EXM: 25% off until it expires"}):
            with self.subTest(party=party):
                self.use(FakeTenant())
                self.theirs("ip-theirs", batch_no="MILK-L1", valid_from=day(-1), **party)
                kept = dict(self.tenant.prices["ip-theirs"])
                self.assertIn("Marked down 1 lot. MILK-L1 (Fresh milk 1 l): AED 3.99 → 2.99", self.press("MILK-L1")[1]["message"]["body"])
                self.assertEqual(self.tenant.prices["ip-theirs"], kept)       # theirs is never touched
                self.assertEqual([r["price_list_rate"] for r in self.tenant.lot_rows("MILK-L1") if r["name"] != "ip-theirs"], [33.75, 2.99])

    def test_p3_the_same_on_another_selling_list(self):
        self.use(FakeTenant(lists={"Members": {"selling": 1, "enabled": 1, "currency": "AED"}}))
        self.theirs("ip-member", price_list="Members", price_list_rate=3.6)
        self.theirs("ip-member-vip", price_list="Members", batch_no="MILK-L1", customer="VIP")
        self.press("MILK-L1")
        self.assertEqual([r["price_list_rate"] for r in self.tenant.lot_rows("MILK-L1") if r["price_list"] == "Members" and not r.get("customer")], [2.7])

    def test_p4_a_full_press_keeps_every_address_a_site_takes(self):
        """100 lots of 100 items with long codes, at a chain with a price list a store: no address over 4,094 bytes."""
        lists = {f"Larkmoor Market Store {i:03d} Price List": {"selling": 1, "enabled": 1, "currency": "AED"} for i in range(60)}
        self.use(FakeTenant(lists=lists))
        names = [f"YOG-STRAWBERRY-500ML-ORG-{i:03d}-LOT-20261222" for i in range(100)]
        for n in names:
            self.tenant.lots[n] = {"item": n[:28], "expiry_date": day(4), "batch_qty": 1}
            self.tenant.items[n[:28]] = {"item_group": "Dairy", "item_name": n[:28], "stock_uom": "Nos"}
            self.tenant.prices[n] = dict(prices()[0], name=n, item_code=n[:28], modified="x")
        last = sorted(lists)[-1]                # priced on the last list too: every cut is read, not the first alone
        self.tenant.prices["far"] = dict(prices()[0], name="far", item_code=names[-1][:28], price_list=last, price_list_rate=4.0, modified="x")
        self.assertIn("Marked down 100 lots.", self.press(*names)[1]["message"]["body"])
        self.assertEqual([r["price_list_rate"] for r in self.tenant.lot_rows(names[-1]) if r["price_list"] == last], [3.0])
        self.assertEqual(sum(len(f[0][2]) for d, _, f in self.tenant.asked if d == "Batch"), 100)
        for d, fields, filters in self.tenant.asked:
            size = len("GET  HTTP/1.1") + len(app.Tenant.address("", d, {"fields": fields, "filters": filters, "limit_page_length": 0}))
            self.assertLess(size, 4094, d)

    def test_p5_a_chain_with_a_priced_list_a_store_is_told_to_press_again_never_left_with_an_error(self):
        """One lot, 30 lists that price it, a second a call: each press writes what fits and says so, and the presses finish it."""
        clock = Clock()
        shop = FakeTenant(clock=clock, lists={f"Store {i:02d}": {"selling": 1, "enabled": 1, "currency": "AED"} for i in range(30)})
        for i in range(30):
            shop.prices[f"p{i}"] = dict(prices()[0], name=f"p{i}", price_list=f"Store {i:02d}", price_list_rate=4.0, modified="x")
        self.use(shop, clock)
        first = self.press("MILK-L1")[1]["message"]
        self.assertEqual((first["level"], first["body"]), ("warning", "Some prices are written, not all. Press Mark down again to finish."))
        n, presses = len(shop.writes), 1
        self.assertTrue(1 <= n < 10)
        while "Some prices are written, not all." in self.press("MILK-L1")[1]["message"]["body"] and presses < 60:
            self.assertGreater(len(shop.writes), n)
            n, presses = len(shop.writes), presses + 1
        self.assertEqual(sorted({r["price_list_rate"] for r in shop.lot_rows("MILK-L1") if r["price_list"] != PL}), [3.0])
        self.assertEqual(len({r["price_list"] for r in shop.lot_rows("MILK-L1")}), 31)
        self.assertEqual({w[0] for w in shop.writes}, {"create"})

    def test_s1b_another_lots_markdown_is_never_the_base(self):
        self.press("MILK-L2")              # L2's own rows now exist, dated today: still not the item's price for L1
        self.press("MILK-L1")
        self.assertEqual([r["price_list_rate"] for r in self.tenant.lot_rows("MILK-L1")], [33.75, 2.99])

    def test_s7c_a_disabled_lot_has_the_apps_price_taken_off(self):
        self.press("MILK-L1")
        self.tenant.lots["MILK-L1"]["disabled"] = 1
        self.press("MILK-L1")
        self.assertEqual(self.tenant.lot_rows("MILK-L1"), [])

    def test_s7b_a_lot_past_its_date_is_never_marked_down(self):
        code, out = self.press("MILK-L4")
        self.assertEqual((self.tenant.writes, out["message"]["body"]), ([], "1 lot past its expiry date: take it off the shelf."))

    def test_s8_a_price_the_shop_typed_for_a_lot_is_never_changed(self):
        self.tenant.prices["ip-own"] = {"name": "ip-own", "item_code": "MILK", "uom": "Nos", "price_list": PL,
                                        "price_list_rate": 3.5, "batch_no": "MILK-L1", "note": "manager's own",
                                        "modified": "x"}
        self.tenant.prices["ip-own-2"] = {"name": "ip-own-2", "item_code": "MILK", "uom": "Nos", "price_list": PL,
                                          "price_list_rate": 3.5, "batch_no": "MILK-L2", "note": "PP EXM pricing by hand",
                                          "modified": "x"}      # the prefix without its colon is not the app's
        code, out = self.press("MILK-L1", "MILK-L2")
        self.assertEqual((self.tenant.writes, out["message"]["body"]), ([], "2 lots with a price of the shop's own, left as it is."))

    def test_s9_an_item_with_no_price_on_the_list_is_named(self):
        code, out = self.press("EGG-L1")
        self.assertEqual((out["message"]["level"], self.tenant.writes), ("warning", []))
        self.assertIn("no price on the list", out["message"]["body"])

    def test_s10_an_edit_saved_between_the_read_and_the_write_is_never_written_over(self):
        self.press("MILK-L1")
        self.tenant.lots["MILK-L1"]["expiry_date"] = day(1)
        self.tenant.edit_before_update = 1
        self.tenant.writes.clear()
        code, out = self.press("MILK-L1")
        self.assertEqual(self.tenant.writes, [])
        self.assertIn("changed meanwhile: press again", out["message"]["body"])

    def test_s10b_a_second_press_creating_the_same_row_first_is_no_failure(self):
        self.tenant.duplicate_on_create = 1
        code, out = self.press("MILK-L1")
        self.assertEqual(code, 200)
        self.assertIn("changed meanwhile", out["message"]["body"])

    def test_s11_the_apps_expired_prices_are_swept_and_the_shops_own_never(self):
        self.tenant.prices["shop-old"] = {"name": "shop-old", "item_code": "MILK", "uom": "Nos", "price_list": PL,
                                          "batch_no": "OLD-S", "valid_upto": day(-3), "price_list_rate": 1.0,
                                          "note": "pp exm: typed by the manager", "modified": "x"}   # the LIKE finds it
        self.tenant.prices["live-own"] = {"name": "live-own", "item_code": "MILK", "uom": "Nos", "price_list": PL,
                                          "batch_no": "LIVE-1", "valid_upto": day(3), "price_list_rate": 2.99,
                                          "note": "PP EXM: 25% off until it expires", "modified": "x"}   # live: never swept
        for i in range(25):
            self.tenant.prices[f"old-{i}"] = {"name": f"old-{i}", "item_code": "MILK", "uom": "Nos", "price_list": PL,
                                              "batch_no": f"OLD-{i}", "valid_upto": day(-3), "price_list_rate": 1.0,
                                              "note": "PP EXM: 25% off until it expires", "modified": "x"}
        code, out = self.press("MILK-L3")
        self.assertEqual(len([w for w in self.tenant.writes if w[0] == "delete"]), app.SWEEP)
        self.assertNotIn("shop-old", [w[1] for w in self.tenant.writes])
        self.assertNotIn("live-own", [w[1] for w in self.tenant.writes])
        self.assertIn(f"Removed {app.SWEEP} expired markdowns.", out["message"]["body"])

    def test_s12_a_press_stops_in_time_and_says_how_many_are_left(self):
        clock = Clock(0.4)
        self.use(FakeTenant(clock=clock), clock=clock)
        names = [f"MILK-X{i}" for i in range(30)]
        for n in names:
            self.tenant.lots[n] = {"item": "MILK", "expiry_date": day(4), "batch_qty": 1}
        code, out = self.press(*names)
        made = [w[2]["batch_no"] for w in self.tenant.writes if w[0] == "create"]
        done = sum(made.count(n) == 2 for n in set(made))       # both units written: a lot stopped between them is left for the next press
        self.assertTrue(0 < done < 30)
        self.assertEqual(out["message"]["level"], "warning")
        self.assertIn(f"Did {done} of 30 lots. Press Mark down again for the rest.", out["message"]["body"])

    def test_s13_the_currencys_own_digits_are_the_grain(self):
        self.use(FakeTenant(number_format="#,###.###"))     # KWD: three digits
        self.press("MILK-L1")
        self.assertEqual([r["price_list_rate"] for r in self.tenant.lot_rows("MILK-L1")], [33.75, 2.992])
        self.use(FakeTenant(number_format="#,###"))         # JPY: 100 sen to the yen, and no digits shown
        self.press("MILK-L1")
        self.assertEqual([r["price_list_rate"] for r in self.tenant.lot_rows("MILK-L1")], [33.0, 2.0])

    def test_s13b_a_currency_the_app_cannot_read_writes_nothing(self):
        self.tenant.doc = (lambda orig: lambda dt, name: (_ for _ in ()).throw(app.TenantError("GET -> HTTP 404", 404))
                           if dt == "Currency" else orig(dt, name))(self.tenant.doc)
        code, out = self.press("MILK-L1")
        self.assertEqual((out["message"]["level"], self.tenant.writes), ("warning", []))

    def test_s4b_a_newer_item_price_moves_the_lots_row_to_today(self):
        """An earlier release's lookup reads the newest valid_from first and the lot only after it: there a lot row older than
        the item's own row would never be read. A new item price from yesterday: the press moves the lot's row to today, re-priced."""
        self.tenant.prices["ip-old-lot"] = {"name": "ip-old-lot", "item_code": "MILK", "uom": "Nos", "price_list": PL,
                                            "batch_no": "MILK-L1", "price_list_rate": 2.99, "valid_from": day(-5),
                                            "valid_upto": day(4), "note": "PP EXM: 25% off until it expires", "modified": "x"}
        self.tenant.prices["ip-milk"].update(valid_from=day(-1))     # the same price, re-entered from yesterday
        self.press("MILK-L1")
        row = self.tenant.prices["ip-old-lot"]
        self.assertEqual((row["valid_from"], row["price_list_rate"]), (TODAY.isoformat(), 2.99))

    def test_s14_no_settings_or_a_list_the_tills_do_not_sell_from_is_said_in_words(self):
        self.use(FakeTenant(settings={}))
        self.assertEqual(self.press()[1]["message"]["body"], app.NO_SETTINGS)
        self.use(FakeTenant(settings=False))    # no record Default at all
        self.assertEqual(self.press()[1]["message"]["body"], app.NO_SETTINGS)
        self.use(FakeTenant(price_list={"selling": 0, "enabled": 1}))
        self.assertEqual(self.press()[1]["message"]["body"], app.bad_list(PL))
        self.assertEqual(self.tenant.writes, [])

    def test_s16_without_the_groups_steps_no_price_is_taken_off(self):
        """The steps are set and the prices made: with *Read* on Item Group, or on Item, lost the press says so and leaves every price as it is."""
        for kind in ("Item Group", "Item"):
            shop = by_name(kind)
            shop.whole()
            self.use(shop)
            self.press("MILK-L1", "MILK-L2")
            was, wrote, lost = copy.deepcopy(shop.prices), len(shop.writes), by_name(kind)
            shop.rows, lost.prices = lost.rows, shop.prices
            code, out = self.press("MILK-L1", "MILK-L2")
            self.assertEqual((code, out["message"]["body"]), (200, app.REFUSED), kind)
            self.assertEqual((shop.prices, len(shop.writes), len(lost.writes)), (was, wrote, 0), kind)

    def test_s15_the_apps_user_refused_by_the_shop_is_said_in_words(self):
        self.use(FakeTenant(refuse=403))
        self.assertEqual(self.press()[1]["message"]["body"], app.REFUSED)
        self.use(FakeTenant(refuse=500))
        self.assertEqual(self.press()[0], 502)

    def test_s15b_a_slow_site_is_answered_while_the_shop_still_waits(self):  # F-LW-24: a read over 3 s was a 502
        site = SlowSite([0.2, 3.5])             # the settings, then the price list, slow at a busy moment
        self.use(site)
        code, out = self.press()
        self.assertEqual(code, 200, out)
        self.assertIn("message", out)
        self.assertAlmostEqual(site.given[0], app.PRESS_S)      # each call may take what is left of the press
        self.assertAlmostEqual(site.given[1], app.PRESS_S - 0.2)
        self.assertIsNone(site.until)                            # outside a press, the door's own timeout again
        self.assertEqual(site._timeout(), 3)

    def test_s15c_a_site_slower_than_the_whole_press_is_still_a_502(self):
        self.use(SlowSite([0.2, app.PRESS_S]))
        self.assertEqual(self.press()[0], 502)

    def test_s16_the_shops_day_decides_the_days_left(self):
        # 22:00 UTC on 2026-10-21 is already 2026-10-22 at UTC+3: MILK-L1 has 4 days left (25%), not 5
        self.svc.now = datetime.datetime(2026, 10, 21, 22, 0, tzinfo=datetime.timezone.utc).timestamp()
        self.tenant.lots["MILK-L1"]["expiry_date"] = day(5)
        self.press("MILK-L1")
        self.assertEqual(self.tenant.lot_rows("MILK-L1")[0]["valid_from"], TODAY.isoformat())

    def test_a_press_must_name_one_to_100_lots(self):
        for recs in ([], [{"doctype": "Sales Order", "name": "SO-1"}],
                     [{"doctype": "Batch", "name": f"L{i}"} for i in range(101)]):
            raw = body(records=recs)
            self.assertEqual(self.press(raw=raw)[0], 400)

    def test_a_press_signed_with_another_secret_or_late_is_refused(self):
        self.assertEqual(self.press(secret="other")[0], 401)
        raw = body()
        self.assertEqual(self.svc.handle("POST", "/press/markdown", signed(raw, ts=time.time() - 600), raw)[0], 401)
        self.assertEqual(self.tenant.writes, [])

    def test_every_answer_fits_the_answers_limit(self):
        long = {k: 10 ** 6 for k, *_ in markdown.WORDS}
        self.assertLessEqual(len(markdown.answer(long, 1, 100, 99)["message"]["body"]), 280)


MEMBER, STAFF, CLUB, EURO, AUSTIN = "Member Prices", "Staff Prices", "Club Prices", "Euro Prices", "Austin Prices"


def other_lists():
    """The shop's other price lists: a member list (milk 3.49, a crate 39.99), a staff list (2.50), a store's own list
    (4.29), a club list with no milk price, a list in another currency, a buying list and a list switched off."""
    on = {"selling": 1, "enabled": 1, "currency": "AED"}
    return {MEMBER: on, STAFF: on, AUSTIN: on, CLUB: on, EURO: dict(on, currency="EUR"),
            "Buying": dict(on, selling=0), "Old Members": dict(on, enabled=0)}


def rings(tenant, price_list, lot, uom="Nos"):
    """What the till charges for one ``lot`` of MILK to a customer on ``price_list``, read the way the shop reads it
    (``get_item_price``: the list's rows for the item with no lot or this lot, valid today, for no particular customer,
    newest ``valid_from`` first and the lot before the lot-less row), and the till's fallback to the store's list when
    the customer's list has no price (``apply_price_list_fallback``)."""
    def first(pl):
        rows = [r for r in tenant.prices.values() if r["item_code"] == "MILK" and r["price_list"] == pl
                and r.get("uom") == uom and (r.get("batch_no") or "") in ("", lot) and not r.get("customer")
                and not r.get("supplier") and (r.get("valid_from") or "2000-01-01") <= TODAY.isoformat()
                <= (r.get("valid_upto") or "2500-12-31")]
        rows.sort(key=lambda r: (r.get("valid_from") or "", r.get("batch_no") or ""), reverse=True)
        return rows[0]["price_list_rate"] if rows else 0
    return first(price_list) or first(PL)


class OtherLists(unittest.TestCase):
    """A member, priced from the member list, paid 3.49 for a lot of milk marked down to 2.99 on the store's list, while
    a walk-in paid 2.99. Each other selling list in the currency that prices the item now gets the lot's own price too:
    the same step's percent off that list's own price."""

    use, press = ServiceTest.use, ServiceTest.press

    def setUp(self):
        self.use(FakeTenant(lists=other_lists()))
        for name, pl, uom, rate in (("ip-milk-member", MEMBER, "Nos", 3.49), ("ip-milk-member-crate", MEMBER, "Crate", 39.99),
                                    ("ip-milk-staff", STAFF, "Nos", 2.50), ("ip-milk-austin", AUSTIN, "Nos", 4.29),
                                    ("ip-milk-euro", EURO, "Nos", 4.20), ("ip-milk-buying", "Buying", "Nos", 4.50),
                                    ("ip-milk-old", "Old Members", "Nos", 3.29)):
            self.tenant.prices[name] = dict(self.tenant.prices["ip-milk"], name=name, price_list=pl, uom=uom,
                                            price_list_rate=rate)

    def lists_of(self, lot):
        return {(r["price_list"], r["uom"]): r["price_list_rate"] for r in self.tenant.lot_rows(lot)}

    def test_m1_a_member_pays_the_steps_percent_off_the_member_price_never_more_than_a_walk_in(self):
        self.assertEqual((rings(self.tenant, PL, "MILK-L1"), rings(self.tenant, MEMBER, "MILK-L1")), (3.99, 3.49))
        code, out = self.press("MILK-L1")
        self.assertEqual(out["message"]["body"], "Marked down 1 lot. MILK-L1 (Fresh milk 1 l): AED 3.99 → 2.99 until 26 Oct 2026. A lot's Stock Levels, on its form, show every store that has it.")
        self.assertEqual((rings(self.tenant, PL, "MILK-L1"), rings(self.tenant, MEMBER, "MILK-L1")), (2.99, 2.61))
        self.assertEqual(rings(self.tenant, MEMBER, "MILK-L1", uom="Crate"), 29.99)   # 39.99 less 25%, rounded down
        self.assertEqual(rings(self.tenant, MEMBER, "MILK-L3"), 3.49)       # another lot of the same milk: the member price
        member = [r for r in self.tenant.lot_rows("MILK-L1") if r["price_list"] == MEMBER][0]
        self.assertEqual((member["batch_no"], member["valid_from"], member["valid_upto"], member["note"]),
                         ("MILK-L1", TODAY.isoformat(), day(4), "PP EXM: 25% off until it expires"))

    def test_m2_no_price_for_the_item_another_currency_buying_only_or_switched_off_gets_nothing(self):
        self.press("MILK-L1")
        written = {r["price_list"] for r in self.tenant.lot_rows("MILK-L1")}
        self.assertEqual(written, {PL, MEMBER, STAFF, AUSTIN})   # not club (no milk price), euro, buying or switched off
        self.assertEqual(rings(self.tenant, CLUB, "MILK-L1"), 2.99)   # the till takes the store's list, lot and all

    def test_m3_every_list_takes_the_steps_percent_off_its_own_price(self):
        self.press("MILK-L1")
        self.assertEqual({pl: rings(self.tenant, pl, "MILK-L1") for pl in (PL, MEMBER, STAFF, AUSTIN)},
                         {PL: 2.99, MEMBER: 2.61, STAFF: 1.87, AUSTIN: 3.21})   # 25% off 3.99, 3.49, 2.50, 4.29

    def test_m4_the_last_step_reaches_every_list_and_a_second_press_writes_nothing(self):
        self.press("MILK-L1")
        self.tenant.lots["MILK-L1"]["expiry_date"] = day(2)                 # 50%
        self.press("MILK-L1")
        self.assertEqual({pl: rings(self.tenant, pl, "MILK-L1") for pl in (PL, MEMBER, STAFF, AUSTIN, CLUB)},
                         {PL: 1.99, MEMBER: 1.74, STAFF: 1.25, AUSTIN: 2.14, CLUB: 1.99})
        self.tenant.writes.clear()
        code, out = self.press("MILK-L1")
        self.assertEqual((self.tenant.writes, out["message"]["body"]), ([], "1 lot already marked down before this press. MILK-L1 (Fresh milk 1 l): AED 3.99 → 1.99 since 22 Oct 2026, until 24 Oct 2026."))

    def test_m5_a_list_whose_price_changed_is_marked_down_from_its_new_price_at_the_next_press(self):
        self.press("MILK-L1")
        self.tenant.prices["ip-milk-member"]["price_list_rate"] = 2.89
        self.press("MILK-L1")
        self.assertEqual((rings(self.tenant, MEMBER, "MILK-L1"), rings(self.tenant, PL, "MILK-L1")), (2.16, 2.99))

    def test_m6_a_lot_out_of_stock_has_the_markdown_taken_off_every_list(self):
        self.press("MILK-L1")
        self.tenant.lots["MILK-L1"]["batch_qty"] = 0
        code, out = self.press("MILK-L1")
        self.assertEqual((self.tenant.lot_rows("MILK-L1"), out["message"]["body"]), ([], "Took the markdown off 1 lot."))
        self.assertEqual(rings(self.tenant, MEMBER, "MILK-L1"), 3.49)

    def test_m7_a_lot_price_the_shop_typed_on_the_member_list_is_left_as_it_is(self):
        self.tenant.prices["ip-own-member"] = dict(self.tenant.prices["ip-milk-member"], name="ip-own-member",
                                                   batch_no="MILK-L1", price_list_rate=3.25, note="manager's own")
        self.press("MILK-L1")
        self.assertEqual({k: v for k, v in self.lists_of("MILK-L1").items() if k[0] in (PL, MEMBER)},
                         {(PL, "Nos"): 2.99, (PL, "Crate"): 33.75, (MEMBER, "Nos"): 3.25})
        self.assertNotIn("ip-own-member", [w[1] for w in self.tenant.writes])

    def test_m8_a_press_writes_only_the_lots_item_price_rows(self):
        """A return pays back the price its sale booked (the shop's return copies the sale's own line), so a markdown
        taken off after the sale changes nothing about it: the press writes the lot's Item Price rows and nothing else."""
        self.press("MILK-L1")
        self.tenant.lots["MILK-L1"]["batch_qty"] = 0
        self.press("MILK-L1")
        self.assertEqual(self.tenant.doctypes, {"Item Price"})
        self.assertTrue(all(w[0] == "delete" or w[2].get("batch_no") in (None, "MILK-L1") for w in self.tenant.writes))

    def test_m9_a_lot_marked_down_before_this_version_gets_the_other_lists_at_the_next_press(self):
        for uom, rate in (("Nos", 2.99), ("Crate", 33.75)):        # the old version wrote the settings' list alone
            self.tenant.prices[f"old-{uom}"] = dict(self.tenant.prices["ip-milk"], name=f"old-{uom}", uom=uom,
                                                    price_list_rate=rate, batch_no="MILK-L1", valid_from=TODAY.isoformat(),
                                                    valid_upto=day(4), note="PP EXM: 25% off until it expires")
        code, out = self.press("MILK-L1")
        self.assertEqual(out["message"]["body"], "Marked down 1 lot. MILK-L1 (Fresh milk 1 l): AED 3.99 → 2.99 until 26 Oct 2026. A lot's Stock Levels, on its form, show every store that has it.")
        self.assertEqual({(w[0], w[2]["price_list"]) for w in self.tenant.writes},
                         {("create", MEMBER), ("create", STAFF), ("create", AUSTIN)})
        self.assertEqual(rings(self.tenant, MEMBER, "MILK-L1"), 2.61)


def by_the_barcode(tenant, item, price_list=PL, uom="Nos"):
    """Every price one line of ``item`` may ring at when its barcode is scanned and iVendNext picks the lot: it takes ONE of
    the lot's rows, the newest ``valid_from``, never asks its Packing Unit, and leaves two that start on one day to the
    database's order (``_get_batch_based_item_price``). One price in the answer is a price the retailer can count on."""
    rows = [r for r in tenant.prices.values() if r["item_code"] == item and r["price_list"] == price_list
            and r.get("uom") == uom and r.get("batch_no") and not r.get("customer") and not r.get("supplier")]
    top = max((r.get("valid_from") or "" for r in rows), default="")
    return {r["price_list_rate"] for r in rows if (r.get("valid_from") or "") == top}


class PackPrices(unittest.TestCase):
    """1.1.14. An item with a price each and one by the six gave its lot two prices that start on one day, and one piece
    rang at either: 6.00 where 7.50 is right. The lot now gets the price for one unit alone."""

    use, press = ServiceTest.use, ServiceTest.press
    EACH, SIX = {"price_list_rate": 10.0}, {"price_list_rate": 8.0, "packing_unit": 6}

    def priced(self, *rows, lists=None, last=()):
        self.use(FakeTenant(lists=lists))
        self.tenant.prices.pop("ip-bread")
        self.tenant.items["BREAD"]["item_group"], self.tenant.lots["BREAD-L1"]["expiry_date"] = "Food", day(4)      # 25% off
        for i, r in enumerate(rows):
            self.tenant.prices[f"p{i}"] = dict(self.tenant.prices["ip-nail"], name=f"p{i}", item_code="BREAD", **r)
        return self.press("BREAD-L1")[1]["message"]["body"]

    def lot(self, pl=PL):
        return [(r["price_list_rate"], r["packing_unit"]) for r in self.tenant.lot_rows("BREAD-L1") if r["price_list"] == pl]

    def test_p1_each_and_by_the_six_gives_the_lot_the_price_each_alone(self):
        for rows in ((self.EACH, self.SIX), (self.SIX, self.EACH),                                  # either order
                     (dict(self.EACH, valid_from=day(-90)), dict(self.SIX, valid_from=day(-30))),   # the six's the newer
                     (dict(self.EACH, valid_from=day(-9)), dict(self.SIX, valid_from=day(-9)))):    # both from one day
            with self.subTest(rows=rows):
                said = self.priced(*rows)
                self.assertEqual(self.lot(), [(7.5, 0)])
                self.assertEqual(by_the_barcode(self.tenant, "BREAD"), {7.5})
                self.assertIn("AED 10.00 → 7.50 until", said)

    def test_p2_a_price_by_the_pack_alone_is_marked_down_as_it_is(self):
        said = self.priced(self.SIX)
        self.assertEqual(self.lot(), [(6.0, 6)])
        self.assertIn("AED 8.00 → 6.00 per Nos until", said)

    def test_p3_two_packs_and_no_price_each_give_the_smallest_packs_alone(self):
        twelve = {"price_list_rate": 7.0, "packing_unit": 12, "valid_from": day(-1)}
        for rows in ((self.SIX, twelve), (twelve, self.SIX)):
            self.priced(*rows)
            self.assertEqual((self.lot(), by_the_barcode(self.tenant, "BREAD")), ([(6.0, 6)], {6.0}))

    def test_p4_a_price_with_a_packing_unit_of_one_is_a_price_each(self):
        self.priced(dict(self.EACH, valid_from=day(-90)), {"price_list_rate": 9.0, "packing_unit": 1, "valid_from": day(-30)})
        self.assertEqual(self.lot(), [(6.75, 1)])       # one unit takes 9.00: the newer of the two it fits

    def test_p5_the_price_each_that_ended_or_has_not_started_leaves_the_packs(self):
        for each in (dict(self.EACH, valid_upto=day(-1)), dict(self.EACH, valid_from=day(2))):
            self.priced(each, self.SIX)
            self.assertEqual(self.lot(), [(6.0, 6)])

    def test_p6_another_unit_keeps_its_own_price(self):
        self.priced(self.EACH, self.SIX, {"price_list_rate": 45.0, "uom": "Crate"}, {"price_list_rate": 40.0, "uom": "Crate", "packing_unit": 5})
        self.assertEqual(sorted((r["uom"], r["price_list_rate"], r["packing_unit"]) for r in self.tenant.lot_rows("BREAD-L1")),
                         [("Crate", 33.75, 0), ("Nos", 7.5, 0)])

    def test_p7_every_other_list_the_same(self):
        self.priced(self.EACH, self.SIX, dict(self.EACH, price_list=MEMBER, price_list_rate=9.0),
                  dict(self.SIX, price_list=MEMBER, price_list_rate=7.0), lists=other_lists())
        self.assertEqual((self.lot(), self.lot(MEMBER)), ([(7.5, 0)], [(6.75, 0)]))

    def test_p10_a_list_with_a_price_by_the_pack_alone_takes_the_stores_price_each(self):
        self.priced(self.EACH, dict(self.SIX, price_list=MEMBER), lists=other_lists())     # a member's one piece rings at 10.00
        self.assertEqual((self.lot(), self.lot(MEMBER)), ([(7.5, 0)], [(7.5, 0)]))
        self.assertEqual(by_the_barcode(self.tenant, "BREAD", MEMBER), {7.5})
        self.priced(self.SIX, dict(self.EACH, price_list=MEMBER, price_list_rate=9.0), lists=other_lists())
        self.assertEqual((self.lot(), self.lot(MEMBER)), ([(6.0, 6)], [(6.75, 0)]))      # the other way round: each its own

    def test_p8_a_lot_marked_down_before_this_version_loses_its_second_price_at_the_next_press(self):
        self.priced(self.EACH, self.SIX)
        self.tenant.prices["old-six"] = dict(self.tenant.lot_rows("BREAD-L1")[0], name="old-six", price_list_rate=6.0,
                                             packing_unit=6)       # what 1.1.13 left beside the price each
        self.assertEqual(by_the_barcode(self.tenant, "BREAD"), {7.5, 6.0})
        self.tenant.writes.clear()
        said = self.press("BREAD-L1")[1]["message"]["body"]
        self.assertEqual(([w[:2] for w in self.tenant.writes], self.lot()), ([("delete", "old-six")], [(7.5, 0)]))
        self.assertEqual(said, "1 lot already marked down before this press. BREAD-L1 (White loaf): AED 10.00 → 7.50 since 22 Oct 2026, "
                               "until 26 Oct 2026.")
        self.tenant.writes.clear()
        self.press("BREAD-L1")
        self.assertEqual(self.tenant.writes, [])

    def test_p9_a_price_the_retailer_typed_for_the_lot_is_left_as_it_is(self):
        self.priced(self.EACH, self.SIX, {"price_list_rate": 5.0, "batch_no": "BREAD-L1", "note": "manager"})
        self.assertEqual(self.lot(), [(5.0, 0)])


class OverHttp(unittest.TestCase):
    """The same service behind its own web server: the press, the health check, and no test route without the token."""

    def setUp(self):
        self.tenant = FakeTenant()
        self.svc = app.Service({"PP_POINT_SECRET": SECRET}, self.tenant, now=NOW)
        self.srv = app.ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(self.svc, log=open(os.devnull, "w")))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_port}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_a_press_over_http(self):
        raw = body()
        req = urllib.request.Request(self.base + "/press/markdown", data=raw, headers=signed(raw), method="POST")
        with urllib.request.urlopen(req) as r:
            self.assertEqual(json.loads(r.read())["message"]["title"], "Mark down")
        with urllib.request.urlopen(self.base + "/health") as r:
            self.assertEqual(json.loads(r.read()), {"ok": 1})


class TestCall(ReadingPoint, unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py), with the tests every point that reads the site shares."""
    ROUTES = {"/press/markdown": (app.SUB, SECRET)}
    READS = {"/press/markdown": {"PP EXM Settings", "Price List", "Currency", "Batch", "Item", "Item Group", "Item Price"}}

    def make(self, url):
        return app.Service({"PP_POINT_SECRET": SECRET}, app.tenant_of(url, "k:s"))

    def test_what_comes_by_name_alone_is_a_right_lost(self):
        for kind in ("Currency", "Item", "Item Group"):
            self.site.data = {kind: [{"name": "A"}]}
            self.not_connected("/press/markdown", SECRET, kind)


if __name__ == "__main__":
    unittest.main()
