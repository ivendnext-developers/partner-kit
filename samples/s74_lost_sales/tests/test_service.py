"""S74's laptop tests: the real service, a stand-in for the retailer's record API that applies the filters the service
sends and answers only the fields it asks, and presses signed exactly as the retailer signs them (base64 HMAC-SHA256 of
``<timestamp>.<body>``).

    python3 -m unittest discover -s samples/s74_lost_sales/tests -p 'test_*.py'

The bench harness (the Partner Programme's ``appf_lsr_bench.py``) presses the real Desk button on real till days and
runs the real pass; these prove the service's own duties fast, and are what the mutation canary turns RED. The signing
helpers and the many-retailer shape are S68's (``samples/s68_daily_flash/tests/test_service.py``): a defect there is a
defect here."""

import base64
import copy
import datetime
import hashlib
import hmac
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import lsr  # noqa: E402
import shops  # noqa: E402

SECRET = "s74-work-secret"
URL, SITE = "https://shop.example", "shop.example"
NOW = datetime.datetime(2026, 12, 16, 7, 0, tzinfo=datetime.timezone.utc).timestamp()   # Wednesday, 10:00 in Nairobi
CONF = {"IVN_SHOP_URL": URL, "IVN_SHOP_KEY": "k:s", "IVN_WORK_SECRET": SECRET}
A, B = "Store A - CL", "Store B - CL"
W1, W2 = "2026-11-29", "2026-12-06"        # two Sundays in the last four whole weeks (15 Nov to 12 Dec)


def tap(item, day, profile="A-1", mode="Sale", is_return=0, docstatus=1):
    return {"pos_profile": profile, "posting_date": day, "item_code": item, "transaction_mode": mode,
            "is_return": is_return, "docstatus": docstatus}


# one row a tap (the Lost Sale table joined), and one row with no item for a sale with no tap
SALE_TAPS = [tap("TV", "2026-11-30"), tap("TV", "2026-11-30"), tap("TV", "2026-12-01", mode="Order"),
             tap("TV", "2026-12-08"), tap("Radio", "2026-12-08", profile="A-2"),       # A-2: a disabled till of A
             tap("TV", "2026-12-02", mode="Quotation"),             # a quote is not a sale
             tap("TV", "2026-12-02", is_return=1),                  # a return copies its sale's taps
             tap("TV", "2026-12-02", mode="Sale Return", is_return=1),
             tap("TV", "2026-12-02", mode="Delivery"),              # a delivery is not a customer asking
             tap("TV", "2026-12-02", docstatus=0), tap("TV", "2026-12-02", docstatus=2),
             tap("TV", "2026-11-14"), tap("TV", "2026-12-14"),     # outside the period
             tap(None, "2026-11-30"),                               # a sale with no tap
             tap("Lamp", "2026-12-09", profile="B-1")]
DAY_TAPS = [tap("TV", "2026-12-01"), tap("Kettle", "2026-12-09"), tap("Kettle", "2026-12-10"),
            tap("Lamp", "2026-12-07", profile="B-1"), tap("Kettle", "2026-12-07", docstatus=2)]
ITEMS = {"TV": ("Television", "Screens"), "Radio": ("Radio", "Audio"), "Kettle": ("Kettle", "Kitchen"),
         "Lamp": ("Lamp", "Lighting"), "Fridge": ("Fridge", "Kitchen")}
BINS = [{"item_code": "TV", "warehouse": A, "actual_qty": 0, "ordered_qty": 4, "indented_qty": 1},
        {"item_code": "Radio", "warehouse": A, "actual_qty": 6, "ordered_qty": 0, "indented_qty": 0},
        {"item_code": "Lamp", "warehouse": B, "actual_qty": 2, "ordered_qty": 0, "indented_qty": 3},
        {"item_code": "Fridge", "warehouse": A, "actual_qty": 9, "ordered_qty": 0, "indented_qty": 0}]
# A: two weeks of TV, Radio and Kettle; B: one Lamp tap on a sale, one on a POS day
WANT = {(A, W1, "TV"): (4, 1, 0.0, 1), (A, W2, "TV"): (1, 0, 0.0, 1), (A, W2, "Radio"): (1, 0, 6.0, 0),
        (A, W2, "Kettle"): (2, 2, 0.0, 1), (B, W2, "Lamp"): (2, 1, 2.0, 0)}


def rung(item, qty, store=A, mode="Sale", line_mode=None, posted="", credit="", delivered=0, part_of=None, docstatus=1, day="2026-12-16", sent_from=None):
    """A till sale's line as the site keeps it: its header, the line, and the set's part where the item is one. ``sent_from``: the other store its goods leave."""
    line = {"item_code": part_of or item, "warehouse": store, "target_warehouse": sent_from, "stock_qty": qty, "name": f"{item}-{mode}-{qty}", "transaction_mode": line_mode or mode,
            "custom_is_fulfillment_delivered": delivered, "custom_is_fulfillment_returned": 0}
    return {"head": {"posting_date": day, "docstatus": docstatus, "transaction_mode": mode, "consolidated_invoice": posted, "custom_consolidated_credit_note": credit}, "POS Invoice Item": line,
            "Packed Item": {"item_code": item, "warehouse": store, "target_warehouse": sent_from, "qty": qty, "parent_detail_docname": line["name"]} if part_of else None}


def _keep(row, filters):
    """Whether ``row`` passes the service's filters, as the record API applies them."""
    for f in filters:
        field, op, value = (f[1], f[2], f[3]) if len(f) == 4 else f
        v = row.get(field)
        if op == "=" and v != value:
            return False
        if op == ">=" and not (v or "") >= value:
            return False
        if op == "in" and v not in value:
            return False
        if op == "between" and not (value[0] <= (v or "") <= value[1]):
            return False
        if op == "is" and (value == "set") != bool(v) or op == "!=" and v == value:
            return False
    return True


class FakeTenant:
    """The retailer's record API: the run, its lines, the stores, tills, taps, items and stock, and every call."""

    def __init__(self):
        self.runs = {"LSR-1": {"name": "LSR-1", "status": lsr.DRAFT, "stores": []}}
        self.lines, self.calls, self.writes, self.refuse, self.slow, self.n = {}, [], [], None, {}, 0
        self.first_day, self.day_table, self.refuse_on, self.sale_taps = "Sunday", True, {}, list(SALE_TAPS)
        self.no_table = (500, "AttributeError")
        self.rung, self.bins = [], [dict(b) for b in BINS]
        self.warehouses = [{"name": A, "is_group": 0, "disabled": 0}, {"name": B, "custom_is_retail_store": 1},
                           {"name": "Depot - CL"}, {"name": "Closed - CL", "disabled": 1, "custom_is_retail_store": 1}]
        self.profiles = [{"name": "A-1", "warehouse": A, "disabled": 0}, {"name": "A-2", "warehouse": A, "disabled": 1},
                         {"name": "B-1", "warehouse": B, "disabled": 0}]

    def _check(self, kind):
        self.calls.append(kind)
        if self.refuse:
            raise app.TenantError("refused", self.refuse)
        if kind[0] == "rows" and kind[1] in self.refuse_on:      # one record type refused to the app's user
            raise app.TenantError(f"GET {kind[1]} -> HTTP {self.refuse_on[kind[1]]}", self.refuse_on[kind[1]])
        if kind[1] in self.slow:
            self.slow[kind[1]]()

    def doc(self, doctype, name, timeout=None):
        self._check(("doc", doctype, name))
        if doctype == "System Settings":
            return {"first_day_of_the_week": self.first_day, "time_zone": "Africa/Nairobi"}
        if doctype == lsr.RUN and name in self.runs:
            return copy.deepcopy(self.runs[name])
        raise app.TenantError("not found", 404)

    def rows(self, doctype, fields, filters, timeout=None, group_by="", or_filters=None):
        self._check(("rows", doctype, json.dumps(filters), group_by))
        if any("(*)" in f for f in fields):     # the record API: 'Field not permitted in query: *' (bench, 16 Dec)
            raise app.TenantError(f"GET {doctype} -> HTTP 417", 417, "DataError")
        if doctype == "System Settings":
            raise AssertionError("read as a record")
        if doctype == "POS Profile":
            return [{k: p.get(k) for k in fields} for p in self.profiles]
        if doctype == "Warehouse":
            if fields != ["*"]:
                raise app.TenantError("a field the stores lack", 417)
            return [dict(w) for w in self.warehouses if _keep(dict(w, is_group=w.get("is_group", 0)), filters)]
        if doctype in ("POS Invoice", "POS Opening Entry"):
            if doctype == "POS Opening Entry" and not self.day_table:   # as the v16 site answers (bench, 16 Dec)
                raise app.TenantError("no such table", *self.no_table)
            if doctype == "POS Invoice" and "`.warehouse as warehouse" in fields[1]:      # what the tills hold (held_by_tills)
                child = fields[0].split("`")[1][3:]
                got = [r for r in self.rung if r[child] and all(_keep(r[f[0]] if len(f) == 4 else r["head"], [f]) for f in filters)
                       and (not or_filters or any(_keep(r[f[0]], [f]) for f in or_filters))]
                return [{f.split(" as ")[1]: r[f.split("`tab")[1].split("`")[0]][f.split("`.")[1].split(")")[0].split(" as ")[0]] for f in fields} for r in got]
            if fields != app.TAP_FIELDS or group_by != app.TAP_GROUP:
                raise AssertionError(f"an unexpected read of {doctype}: {fields} {group_by}")
            taps = self.sale_taps if doctype == "POS Invoice" else DAY_TAPS
            got = {}
            for t in taps:
                row = dict(t, pos_profile=t["pos_profile"])
                if doctype == "POS Opening Entry":        # a POS day has no mode and is never a return
                    row = {k: v for k, v in row.items() if k not in ("transaction_mode", "is_return")}
                    if any(f[0] in ("transaction_mode", "is_return") for f in filters if len(f) == 3):
                        raise app.TenantError("no such field", 417)
                if _keep(row, filters):
                    key = (row["posting_date"], row["item_code"])
                    got[key] = got.get(key, 0) + 1
            return [{"posting_date": d, "item_code": i, "taps": n} for (d, i), n in sorted(got.items(), key=str)]
        if doctype == "Item":
            names = next(f[2] for f in filters if f[0] == "name")
            return [{k: {"name": n, "item_name": ITEMS[n][0], "item_group": ITEMS[n][1]}[k] for k in fields}
                    for n in names if n in ITEMS]
        if doctype == "Bin":
            return [{k: b.get(k) for k in fields} for b in self.bins if _keep(b, filters)]
        if doctype == lsr.LINE:
            mine = [dict(v, name=k) for k, v in self.lines.items() if _keep(v, filters)]
            if fields == app.TOTAL_FIELDS:
                return [{"line_count": len(mine), "tap_count": sum(x["times_asked"] for x in mine) or None,
                         "day_count": sum(x["no_sale_open"] for x in mine) or None}]
            return [{k: x.get(k) for k in fields} for x in mine]
        if doctype == lsr.RUN:
            return [{k: r.get(k) for k in fields} for r in self.runs.values() if _keep(r, filters)]
        raise AssertionError(f"the stand-in does not know {doctype}")

    def insert(self, doctype, body, timeout=None):
        self._check(("insert", doctype))
        assert doctype == lsr.LINE, doctype
        self.n += 1
        self.lines[f"L{self.n}"] = copy.deepcopy(body)
        return {"name": f"L{self.n}"}

    def update(self, doctype, name, body, timeout=None):
        self._check(("update", doctype, name))
        self.writes.append((name, copy.deepcopy(body)))
        self.runs[name].update(copy.deepcopy(body))
        return self.runs[name]

    def delete(self, doctype, name, timeout=None):
        self._check(("delete", doctype, name))
        assert doctype == lsr.LINE, doctype
        del self.lines[name]

    def by_line(self, run="LSR-1"):
        return {(x["store"], x["week"], x["item"]): (x["times_asked"], x["no_sale_open"], x["on_hand"], x["none_here"])
                for x in self.lines.values() if x["run"] == run}


def signed(raw, secret=SECRET, ts=None, site=None):
    ts = str(int(ts if ts is not None else time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    h = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}
    if site:
        h[shops.SITE_HEADER] = site
    return h


def body_for(name="LSR-1", doctype=None, records=None):
    recs = records if records is not None else [{"doctype": doctype or lsr.RUN, "name": name, "fields": {"name": name}}]
    return json.dumps({"point": "desk_action/1", "context": {"v": 1, "action": "a", "label": "Work out lost sales",
                                                             "user": "buyer@x", "lang": "en", "idempotency_key": "k",
                                                             "inputs": {}, "records": recs}}).encode()


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    conf = CONF

    def setUp(self):
        self.shop, self.clock = FakeTenant(), Clock()
        self.when = NOW
        self.svc = app.Service(self.conf, tenant=self.shop, now=lambda: self.when, clock=self.clock)

    def press(self, raw=None, headers=None):
        raw = raw if raw is not None else body_for()
        code, body, _ = self.svc.handle("POST", "/lsr/work", headers or signed(raw), raw)
        return code, json.loads(body)

    def run_(self):
        return self.shop.runs["LSR-1"]


class StockTest(Base):
    """*On hand now*: ten TVs in A's stock record, asked for five times over two weeks."""

    def on_hand(self, *sales, **bin_):
        self.shop.bins[0].update({"actual_qty": 10, **bin_})
        self.shop.rung = list(sales)
        self.press()
        return {(x["on_hand"], x["none_here"]) for x in self.shop.lines.values() if x["item"] == "TV"}

    def test_what_the_tills_sold_and_the_stock_record_still_holds_is_not_on_hand(self):
        # by hand: 10, less 7 sold today, plus 1 brought back, less 2 paid for and collected later, less 2 in a set: 0
        self.assertEqual(self.on_hand(rung("TV", 7), rung("TV", -1, mode="Sale Return"), rung("TV", 2, mode="FulFillment", posted="SI-1"),
                                      rung("TV", 2, part_of="Cinema set")), {(0, 1)})

    def test_units_held_for_orders_are_not_on_hand(self):
        self.assertEqual(self.on_hand(reserved_stock=10), {(0, 1)})

    def test_what_the_stock_record_already_shows_is_taken_off_once(self):
        """Posted, booked back, handed over, an order (its units are reserved or free), another store's, a draft: none counts."""
        self.assertEqual(self.on_hand(
            rung("TV", 3, posted="SI-1"), rung("TV", -3, mode="Sale Return", credit="SI-2"), rung("TV", 3, mode="Delivery"),
            rung("TV", 3, mode="FulFillment", posted="SI-1", delivered=1), rung("TV", 3, mode="Order"), rung("TV", 3, store=B),
            rung("TV", 3, docstatus=0)), {(10, 0)})

    def test_goods_sent_from_another_store_are_on_hand_here_and_not_there(self):
        """Ten TVs in A's stock record: B sold two that A sends, one of them in a set; A sold three that B sends."""
        self.assertEqual(self.on_hand(rung("TV", 1, store=B, mode="FulFillment", posted="SI-1", sent_from=A), rung("TV", 1, store=B, mode="FulFillment", posted="SI-1", part_of="Cinema set", sent_from=A),
                                      rung("TV", 3, mode="FulFillment", posted="SI-2", sent_from=B)), {(8, 0)})

    def test_a_sale_not_booked_is_looked_for_in_the_last_two_weeks_alone(self):
        """In every sale ever rung, a best-seller's read outlasts the pass (a million sales, bench, 30 Dec). Goods paid for and not collected count however old."""
        self.assertEqual(self.on_hand(rung("TV", 4, day="2026-12-02"), rung("TV", 5, day="2026-12-01"),
                                      rung("TV", 2, mode="FulFillment", posted="SI-1", day="2026-06-01")), {(4, 0)})

    def test_the_site_is_asked_for_the_stores_goods_whoever_sold_them(self):
        """Through the real door: the store stands in the read's *or* list, or every store's lines would come."""
        door, asked = app.Tenant("https://shop.example", "k", "s"), []
        door._open = lambda method, url, what, body, timeout: asked.append(app.urllib.parse.parse_qs(app.urllib.parse.urlsplit(url).query)) or {"data": []}
        for read in app.held_by_tills(door.rows, ["TV"], [A]):
            read()
        self.assertEqual([[f[1:] for f in json.loads(q["or_filters"][0])] for q in asked], [[["warehouse", "in", [A]], ["target_warehouse", "in", [A]]]] * 4)

    def test_a_set_reads_none_never_less_than_none(self):
        """A set has no stock record of its own; the till sold two of the kettle set today, one kettle in each."""
        self.shop.rung = [rung("Kettle", 2)]                                  # Kettle: asked for, and no row in the stock record
        self.press()
        self.assertEqual({(x["on_hand"], x["none_here"]) for x in self.shop.lines.values() if x["item"] == "Kettle"}, {(0, 1)})

    def test_the_tills_reads_are_s35s_word_for_word(self):
        sample = os.path.dirname(HERE)
        other = os.path.join(sample, "..", "s35_call_centre_orders", "service", "app.py")
        if not os.path.exists(other):
            self.skipTest("a copy of this sample alone")
        with open(other, encoding="utf-8") as f, open(os.path.join(sample, "service", "app.py"), encoding="utf-8") as g:
            theirs, ours = f.read(), g.read()
        self.assertIn(theirs[theirs.index("def held_by_tills("):].split("\n\n\n", 1)[0] + "\n\n\n", ours)

    def test_every_address_stays_under_the_sites_limit(self):
        """A store with 400 different items asked for: short codes make the longest addresses, since each costs its quotes and comma, and a name that is not in Latin letters costs 8 bytes a letter, twice."""
        door, longest = app.Tenant("https://a-retailer-with-a-long-name.ivendnext.com", "k", "s"), []

        def seen(method, url, what, body, timeout):
            u = app.urllib.parse.urlsplit(url)
            longest.append(len(f"{method} {u.path}?{u.query} HTTP/1.1"))
            taps = [{"posting_date": "2026-12-13", "item_code": c, "taps": 1} for c in codes] if "as taps" in app.urllib.parse.unquote_plus(u.query) and u.path.endswith("Invoice") else []
            return {"data": {} if body else taps}
        door._open = seen
        day = datetime.date(2026, 12, 13)
        for store in ("Westgate Mall Store in a long street - ABC", "متجر الواجهة البحرية الكبير في المدينة - ABC"):
            for digits in (3, 4, 5, 6, 7, 13):
                codes = [str(10 ** (digits - 1) + i) for i in range(400)]
                n, _ = self.svc.work_store(door, "LSR-1", store, ["Till 1"], day, day, 6, app.Clock(None, 5))
                self.assertEqual(n, 400)
        self.assertLess(max(longest), 4094)


class ServiceTest(Base):
    def test_s1_a_blank_run_works_out_every_store_over_the_last_four_whole_weeks(self):
        code, ans = self.press()
        self.assertEqual((code, ans["message"]["level"]), (200, "success"))
        self.assertEqual(self.shop.by_line(), WANT)
        run = self.run_()
        self.assertEqual((run["from_date"], run["to_date"]), ("2026-11-15", "2026-12-12"))
        self.assertEqual(run["stores"], [{"store": A}, {"store": B}])      # the first press names the stores it worked
        self.assertEqual((run["status"], run["stores_worked"], run["worked_out_at"]), (lsr.DONE, 2, "2026-12-16 10:00:00"))
        self.assertEqual(ans["message"]["body"], "Done: 2 stores, 5 lines, asked 10 times (4 with no sale open), "
                                                 "2026-11-15 to 2026-12-12. Open Lost sales by store and week.")
        self.assertEqual(run["what_happened"], ans["message"]["body"])

    def test_s1b_each_line_carries_its_item_and_the_stores_stock_today(self):
        self.press()
        (tv,) = [x for x in self.shop.lines.values() if (x["store"], x["week"], x["item"]) == (A, W1, "TV")]
        self.assertEqual(tv, {"run": "LSR-1", "store": A, "week": W1, "item": "TV", "item_name": "Television",
                              "item_group": "Screens", "times_asked": 4, "no_sale_open": 1, "on_hand": 0.0,
                              "on_order": 4.0, "requested": 1.0, "none_here": 1})

    def test_s2_one_grouped_read_per_record_type_and_store_for_sales_in_sale_or_order_mode_not_returns(self):
        self.press()
        reads = [(c[1], json.loads(c[2]), c[3]) for c in self.shop.calls if c[0] == "rows" and c[1] in ("POS Invoice", "POS Opening Entry") and "tabPOS" not in c[3] and c[3]]
        self.assertEqual(len(reads), 4)                       # two stores, one read of each record type
        period = ["posting_date", "between", ["2026-11-15", "2026-12-12"]]
        sales_a = [f for d, f, g in reads if d == "POS Invoice" and ["pos_profile", "in", ["A-1", "A-2"]] in f]
        self.assertEqual(sales_a, [[["docstatus", "=", 1], ["pos_profile", "in", ["A-1", "A-2"]], period,
                                    ["Lost Sale", "item_code", "is", "set"], ["is_return", "=", 0],
                                    ["transaction_mode", "in", ["Sale", "Order"]]]])
        days_a = [f for d, f, g in reads if d == "POS Opening Entry" and ["pos_profile", "in", ["A-1", "A-2"]] in f]
        self.assertEqual(days_a, [[["docstatus", "=", 1], ["pos_profile", "in", ["A-1", "A-2"]], period,
                                   ["Lost Sale", "item_code", "is", "set"]]])
        self.assertTrue(all(g == "posting_date, item_code" for _, _, g in reads))

    def test_s2b_item_and_stock_are_read_only_for_the_items_asked_in_the_store(self):
        self.press()
        items = [json.loads(c[2]) for c in self.shop.calls if c[:2] == ("rows", "Item")]
        bins = [json.loads(c[2]) for c in self.shop.calls if c[:2] == ("rows", "Bin")]
        self.assertIn([["name", "in", ["Kettle", "Radio", "TV"]]], items)
        self.assertIn([["warehouse", "=", A], ["item_code", "in", ["Kettle", "Radio", "TV"]]], bins)
        self.assertIn([["warehouse", "=", B], ["item_code", "in", ["Lamp"]]], bins)
        self.assertNotIn("Fridge", json.dumps(items + bins))

    def test_s3_the_week_starts_on_the_sites_first_day(self):
        self.shop.first_day = "Monday"
        self.press()
        run = self.run_()
        self.assertEqual((run["from_date"], run["to_date"]), ("2026-11-16", "2026-12-13"))
        weeks = {(s, w, i): v[0] for (s, w, i), v in self.shop.by_line().items()}
        self.assertEqual(weeks[(A, "2026-11-30", "TV")], 4)       # Monday 30 Nov to Sunday 6 Dec
        self.assertEqual(weeks[(A, "2026-12-07", "Kettle")], 2)

    def test_s4_a_done_run_is_refused_in_words_and_reads_nothing_else(self):
        self.shop.runs["LSR-1"]["status"] = lsr.DONE
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], app.DONE_ALREADY.format("LSR-1"))
        self.assertEqual([c[:2] for c in self.shop.calls], [("doc", lsr.RUN)])
        self.assertEqual((self.shop.writes, self.shop.lines), ([], {}))

    def test_s5_a_store_worked_out_again_loses_its_earlier_lines_first_so_nothing_counts_twice(self):
        self.press()
        before = self.shop.by_line()
        self.shop.runs["LSR-1"].update(status=lsr.WORKING, stores_worked=0)       # a press that died mid-run
        self.press()
        self.assertEqual(self.shop.by_line(), before)
        self.assertEqual(len(self.shop.lines), len(WANT))
        other = {"run": "LSR-9", "store": B, "week": "2026-11-08", "item": "Lamp", "times_asked": 9, "no_sale_open": 0}
        self.shop.lines["X"] = other                       # a line of a week outside the run's is never touched
        self.shop.runs["LSR-1"].update(status=lsr.WORKING, stores_worked=1)
        self.press()
        self.assertEqual(self.shop.lines["X"], other)

    def test_s5b_runs_over_the_same_weeks_leave_each_store_week_and_item_once_the_latest_count(self):
        self.press()                                       # LSR-1: both stores
        self.shop.sale_taps.append(tap("TV", "2026-12-08"))   # one more ask at A since
        self.shop.runs["LSR-2"] = {"name": "LSR-2", "status": lsr.DRAFT, "stores": [{"store": A}],
                                   "from_date": "2026-11-22", "to_date": "2026-12-12"}
        self.press(body_for("LSR-2"))
        keys = [(x["store"], x["week"], x["item"]) for x in self.shop.lines.values()]
        self.assertEqual(len(keys), len(set(keys)))      # one line a store, week and item, whatever run made it
        runs = {(x["store"], x["week"], x["item"]): (x["run"], x["times_asked"]) for x in self.shop.lines.values()}
        self.assertEqual(runs[(A, W2, "TV")], ("LSR-2", 2))       # the latest run's count
        self.assertEqual(runs[(A, W1, "TV")], ("LSR-2", 4))
        self.assertEqual(runs[(B, W2, "Lamp")], ("LSR-1", 2))     # a store the later run did not name keeps its line

    def test_s6_named_stores_are_worked_out_as_named_and_kept(self):
        self.shop.runs["LSR-1"]["stores"] = [{"store": B}]
        self.press()
        self.assertEqual({k[0] for k in self.shop.by_line()}, {B})
        self.assertEqual(self.run_()["stores"], [{"store": B}])
        self.assertFalse(any(c[:2] == ("rows", "Warehouse") for c in self.shop.calls))   # no store list was needed

    def test_s7_a_press_that_runs_out_of_time_says_how_many_are_left_and_the_pass_finishes(self):
        def slow():                  # the second store's first read finds the press's time gone
            if self.shop.calls[-1][0] == "rows" and B in self.shop.calls[-1][2]:
                self.clock.t += app.BUDGET_S
        self.shop.slow[lsr.LINE] = slow
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], lsr.left_words(1, 2))
        self.assertEqual((self.run_()["status"], self.run_()["stores_worked"]), (lsr.WORKING, 1))
        self.shop.slow = {}
        self.when += 60                # the press's hold is over by the next pass
        out = self.svc.pass_all()
        self.assertEqual(list(out.values())[0], {"worked": 0, "done": 1, "held": 0, "failed": 0})
        self.assertEqual(self.shop.by_line(), WANT)
        self.assertEqual((self.run_()["status"], self.run_()["working_until"]), (lsr.DONE, None))

    def test_s7b_a_press_whose_time_goes_before_any_store_says_so(self):
        def slow():                  # the press's time all but gone once the run is read
            self.clock.t += app.BUDGET_S - 1
        self.shop.slow["POS Profile"] = slow
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], app.LATE)
        self.assertEqual((self.shop.lines, self.run_()["status"]), ({}, lsr.WORKING))   # the pass carries on

    def test_s7c_a_store_is_not_started_without_the_time_to_work_it_out(self):
        def slow():                  # after the first store, a second and a half left
            if sum(1 for c in self.shop.calls if c[:2] == ("update", lsr.RUN)) == 2:
                self.clock.t = app.BUDGET_S - 1.5
        self.shop.slow[lsr.RUN] = slow
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], lsr.left_words(1, 2))
        self.assertFalse(any(c[:2] == ("rows", "POS Invoice") and "B-1" in c[2] for c in self.shop.calls))

    def test_s7d_a_press_whose_time_goes_before_it_can_start_says_so(self):
        def slow():
            self.clock.t += app.BUDGET_S
        self.shop.slow["POS Profile"] = slow
        code, ans = self.press()
        self.assertEqual((code, ans["message"]["body"]), (200, app.SLOW))
        self.assertEqual((self.shop.writes, self.shop.lines), ([], {}))

    def test_s8_a_site_whose_pos_days_have_no_lost_sales_table_counts_the_sales_and_says_so(self):
        self.shop.day_table = False
        code, ans = self.press()
        self.assertEqual(ans["message"]["level"], "success")
        self.assertTrue(ans["message"]["body"].endswith(app.NO_DAY_TAPS), ans)
        self.assertEqual(self.shop.by_line()[(A, W1, "TV")], (3, 0, 0.0, 1))
        self.assertNotIn((A, W2, "Kettle"), self.shop.by_line())
        self.assertTrue(self.run_()["what_happened"].endswith(app.NO_DAY_TAPS))

    def test_s8b_the_same_on_a_site_that_answers_417_and_another_500_is_not_taken_for_it(self):
        self.shop.day_table, self.shop.no_table = False, (417, "DataError")
        self.assertTrue(self.press()[1]["message"]["body"].endswith(app.NO_DAY_TAPS))
        self.setUp()
        self.shop.day_table, self.shop.no_table = False, (500, "OperationalError")
        self.assertNotIn(app.NO_DAY_TAPS, json.dumps(self.press()[1]))      # a real failure is never hidden

    def test_s9_the_apps_user_refused_or_a_run_not_found_is_said_in_words(self):
        self.shop.refuse = 403
        self.assertEqual(self.press()[1]["message"]["body"], app.REFUSED)
        self.shop.refuse = None
        self.assertEqual(self.press(body_for("LSR-9"))[1]["message"]["body"], "LSR-9 was not found.")

    def test_s10_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read(self):
        raw = body_for()
        for h in (signed(raw, "other"), signed(raw, ts=time.time() - 3600)):
            code, _ = self.press(raw, h)
            self.assertEqual(code, 401)
        self.assertEqual(self.shop.calls, [])

    def test_s11_a_press_on_anything_but_one_run_is_refused_before_any_read(self):
        for raw in (body_for(doctype="Item"), body_for(records=[]),
                    body_for(records=[{"doctype": lsr.RUN, "name": "a"}, {"doctype": lsr.RUN, "name": "b"}])):
            code, _ = self.press(raw)
            self.assertEqual(code, 400)
        self.assertEqual(self.shop.calls, [])

    def test_s12_the_pass_carries_on_only_working_runs_and_holds_them_while_it_works(self):
        self.shop.runs["LSR-2"] = {"name": "LSR-2", "status": lsr.DONE, "stores": [{"store": A}]}
        self.assertEqual(list(self.svc.pass_all().values())[0], {"worked": 0, "done": 0, "held": 0, "failed": 0})   # a draft waits
        self.assertEqual(self.shop.lines, {})
        self.shop.runs["LSR-1"].update(status=lsr.WORKING, stores=[{"store": A}], stores_worked=0,
                                       from_date="2026-11-15", to_date="2026-12-12")
        self.svc.pass_all()
        held = [b for n, b in self.shop.writes if "working_until" in b]
        self.assertGreater(held[0]["working_until"], "2026-12-16 10:00:00")      # held while it works
        self.assertIsNone(held[-1]["working_until"])                             # and let go
        self.assertEqual({k[0] for k in self.shop.by_line()}, {A})

    def test_s12b_a_press_while_the_pass_holds_the_run_writes_nothing(self):
        self.shop.runs["LSR-1"].update(status=lsr.WORKING, stores=[{"store": A}, {"store": B}], stores_worked=1,
                                       from_date="2026-11-15", to_date="2026-12-12", working_until="2026-12-16 10:05:00")
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], app.BUSY.format("LSR-1", 1, 2))
        self.assertEqual((self.shop.writes, self.shop.lines), ([], {}))
        self.shop.runs["LSR-1"]["working_until"] = "2026-12-16 09:59:00"            # a pass that died: held no longer
        self.press()
        self.assertEqual(self.run_()["status"], lsr.DONE)

    def test_s12c_the_press_holds_the_run_and_a_pass_meanwhile_writes_nothing(self):
        def slow():                  # the press stops after its first store, its hold still on
            if self.shop.calls[-1][0] == "rows" and B in self.shop.calls[-1][2]:
                self.clock.t += app.BUDGET_S
        self.shop.slow[lsr.LINE] = slow
        self.press()
        held = [b for n, b in self.shop.writes if "working_until" in b]
        self.assertEqual(held[0]["working_until"], "2026-12-16 10:00:10")      # now and the press's time and 3 seconds
        self.shop.slow, writes = {}, len(self.shop.writes)
        self.assertEqual(list(self.svc.pass_all().values())[0], {"worked": 0, "done": 0, "held": 1, "failed": 0})
        self.assertEqual(len(self.shop.writes), writes)
        self.when += 11                # the hold is over: the next pass carries on
        self.assertEqual(list(self.svc.pass_all().values())[0]["done"], 1)

    def test_s12d_a_repress_of_a_working_run_holds_it_too(self):
        self.shop.runs["LSR-1"].update(status=lsr.WORKING, stores=[{"store": A}, {"store": B}], stores_worked=1,
                                       from_date="2026-11-15", to_date="2026-12-12")
        self.press()
        self.assertEqual(self.shop.writes[0], ("LSR-1", {"working_until": "2026-12-16 10:00:10"}))

    def test_s12e_a_pass_refused_a_read_says_why_on_the_run(self):
        self.shop.runs["LSR-1"].update(status=lsr.WORKING, stores=[{"store": A}], stores_worked=0,
                                       from_date="2026-11-15", to_date="2026-12-12")
        self.shop.refuse_on = {"Bin": 403}
        self.assertEqual(list(self.svc.pass_all().values())[0]["failed"], 1)
        self.assertEqual((self.run_()["what_happened"], self.run_()["working_until"]), (app.REFUSED, None))
        self.shop.refuse_on = {"Bin": 417}
        self.svc.pass_all()
        self.assertEqual(self.run_()["what_happened"], app.PASS_FAILED.format("GET Bin -> HTTP 417"))
        self.assertEqual(self.run_()["status"], lsr.WORKING)

    def test_s13_dates_it_cannot_use_say_what_to_fix_and_write_nothing(self):
        self.shop.runs["LSR-1"].update(from_date="2026-12-10", to_date="2026-12-01")
        code, ans = self.press()
        self.assertIn("From is after To", ans["message"]["body"])
        self.assertEqual((self.shop.writes, ans["message"]["level"]), ([], "warning"))

    def test_s14_no_store_says_what_to_do(self):
        self.shop.warehouses, self.shop.profiles = [{"name": "Depot - CL"}], []
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], app.NO_STORES.format("LSR-1"))
        self.assertEqual(self.shop.writes, [])

    def test_s15_the_reads_go_side_by_side(self):
        meet, broken = threading.Barrier(2), []

        def both():                  # each read waits for the other to start: in turn, neither would
            try:
                meet.wait(timeout=1)
            except threading.BrokenBarrierError:
                broken.append(1)
        self.shop.slow["POS Profile"] = both
        self.shop.slow["Warehouse"] = both
        self.press()
        self.assertEqual(broken, [])
        self.assertEqual(self.run_()["status"], lsr.DONE)


class OneStoreAPress(Base):
    """A test bench's setting: one store a press."""

    conf = dict(CONF, LSR_PRESS_STORES="1")

    def test_s16_one_store_a_press_the_rest_by_the_pass_and_no_store_counted_twice(self):
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], "1 of 2 stores worked out; 1 left. The rest are worked out within 15 "
                                                 "minutes, or press again.")
        self.assertEqual({k[0] for k in self.shop.by_line()}, {A})
        self.assertEqual((self.run_()["status"], self.run_()["stores_worked"]), (lsr.WORKING, 1))
        self.assertEqual(list(self.svc.pass_all().values())[0], {"worked": 0, "done": 1, "held": 0, "failed": 0})  # the pass is not cut
        self.assertEqual(self.shop.by_line(), WANT)
        self.assertEqual(self.run_()["status"], lsr.DONE)
        self.assertEqual(self.press()[1]["message"]["body"], app.DONE_ALREADY.format("LSR-1"))
        self.shop.runs["LSR-2"] = {"name": "LSR-2", "status": lsr.WORKING, "stores": [{"store": A}, {"store": B}],
                                   "stores_worked": 0, "from_date": "2026-11-15", "to_date": "2026-12-12"}
        self.svc.pass_all()
        self.assertEqual((self.shop.runs["LSR-2"]["status"], self.shop.by_line("LSR-2")), (lsr.DONE, WANT))   # one pass, both


class EachSiteItsShare(unittest.TestCase):
    def test_a_large_run_at_one_retailer_leaves_the_next_retailer_its_share_of_the_pass(self):
        d = tempfile.mkdtemp()
        doors, clock = {}, Clock()
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_lsr", "IVN_SHOPS_FILE": os.path.join(d, "s.json"),
                           "LSR_PREFIX": "PP LSR"}, tenants=lambda url, key: doors[url], now=lambda: NOW, clock=clock)
        for site in ("one.example", "two.example"):
            doors[f"https://{site}"] = shop = FakeTenant()
            shop.runs["LSR-1"].update(status=lsr.WORKING, stores=[{"store": A}, {"store": B}], stores_worked=0,
                                      from_date="2026-11-15", to_date="2026-12-12")
            svc.store.put(site, {"url": f"https://{site}", "secrets": {"ivendnext_lsr:sub:work": SECRET, "user:k": "k:s"}})

        def slow():                 # the first retailer's first store takes ten minutes
            clock.t += 600
        doors["https://one.example"].slow[lsr.LINE] = slow
        out = svc.pass_all(900)
        self.assertEqual(out["two.example"]["done"], 1, out)
        self.assertEqual(doors["https://two.example"].by_line(), WANT)


class Aliases(unittest.TestCase):
    def test_no_alias_is_one_of_the_databases_own_words(self):
        """The customers' release passes an alias to the database unquoted (S68's lesson: ``as change`` answered HTTP
        500). Every alias the service names is checked against the words that bit or could."""
        reserved = {"change", "order", "group", "key", "select", "table", "index", "range", "rank", "condition", "desc",
                    "read", "release", "interval", "match", "option", "usage", "lines", "rows", "count", "week"}
        aliases = [f.rsplit(" as ", 1)[1] for f in app.TAP_FIELDS + app.TOTAL_FIELDS if " as " in f]
        self.assertEqual(len(aliases), 5)
        self.assertFalse(set(aliases) & reserved, aliases)


class ManyRetailers(unittest.TestCase):
    def test_the_library_prefix_is_required(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_lsr", "IVN_SHOPS_FILE": os.path.join(tempfile.mkdtemp(), "s.json")})

    def test_a_press_before_the_key_arrives_is_answered_in_words_and_reads_nothing(self):
        d = tempfile.mkdtemp()
        conf = {"IVN_LIBRARY_APP": "ivendnext_lsr", "IVN_SHOPS_FILE": os.path.join(d, "s.json"), "LSR_PREFIX": "IVENDNEXT LSR"}
        svc = app.Service(conf)
        svc.store.put(SITE, {"url": URL, "secrets": {"ivendnext_lsr:sub:work": SECRET}})
        raw = body_for(doctype="IVENDNEXT LSR Run")
        code, body, _ = svc.handle("POST", "/lsr/work", signed(raw, site=SITE), raw)
        self.assertEqual((code, json.loads(body)["message"]["body"]), (200, app.NOT_SET_UP))
        lsr.use_prefix("PP LSR")


class TestCall(unittest.TestCase):
    def setUp(self):
        self.shop = FakeTenant()
        self.svc = app.Service(CONF, tenant=self.shop)

    def test_a_signed_test_call_is_answered_ok_without_the_handler(self):
        raw = b"{}"
        code, _, _ = self.svc.handle("POST", "/lsr/work", dict(signed(raw), **{"X-iVendNext-Test": "1"}), raw)
        self.assertEqual(code, 200)
        self.assertEqual(self.shop.calls, [])

    def test_health(self):
        code, body, _ = self.svc.handle("GET", "/health", {}, None)
        self.assertEqual((code, json.loads(body)), (200, {"ok": 1, "zones": True}))


class ShopApi(unittest.TestCase):
    def test_a_record_name_is_one_path_segment_a_redirect_is_not_followed_and_a_line_is_deleted_by_name(self):
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(("GET", self.path))
                if "redirect" in self.path:
                    self.send_response(302)
                    self.send_header("Location", "http://elsewhere.invalid/")
                    self.end_headers()
                    return
                self._ok({"data": {"name": "x"}})

            def do_DELETE(self):
                seen.append(("DELETE", self.path))
                self._ok({"message": "ok"})

            def _ok(self, d):
                b = json.dumps(d).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            t = app.Tenant(f"http://127.0.0.1:{srv.server_address[1]}", "k", "s")
            t.doc(lsr.RUN, "LSR-1/2")
            self.assertEqual(seen[-1][1], "/api/resource/PP%20LSR%20Run/LSR-1%2F2")
            with self.assertRaises(app.TenantError) as e:
                t.doc(lsr.RUN, "redirect")
            self.assertEqual(e.exception.code, 302)
            t.delete(lsr.LINE, "a1b2")
            self.assertEqual(seen[-1], ("DELETE", "/api/resource/PP%20LSR%20Line/a1b2"))
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
