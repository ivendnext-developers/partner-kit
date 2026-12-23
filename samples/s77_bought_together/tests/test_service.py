"""S77's service against a stand-in retailer: the first count reads 13 weeks, a later one only what is new, a basket
is never counted twice, the count's hour on the site's clock, the suggestions, an accepted companion added to the
item (or not, and why), what is old deleted, and a failed count.

    python3 -m unittest discover -s samples/s77_bought_together/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402
import btg  # noqa: E402

ZONE = "Asia/Kolkata"
NOW = datetime.datetime(2026, 12, 16, 1, 5, tzinfo=datetime.timezone(datetime.timedelta(hours=5, minutes=30)))


with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as _f:
    STEPS = {(t["state"], t["next_state"]): t for t in json.load(_f)["workflows"][0]["transitions"]}


class Doc(dict):
    """A record as a step's condition reads it: ``doc.field``, None for a field it lacks."""
    __getattr__ = dict.get


def step_allowed(rec: dict, state: str, listed: bool = False) -> bool:
    """The site's own check of a state move (its names in the sample's prefix): a step from the state the record was
    in to the new one, its condition read on the record as it was before the save. The listed 0.1.0 has no
    conditions."""
    t = STEPS.get((rec["workflow_state"].replace(btg.PREFIX, "PP BTG"), state.replace(btg.PREFIX, "PP BTG")))
    if t is None:
        return False
    return listed or not t.get("condition") or bool(eval(t["condition"], {"__builtins__": {}}, {"doc": Doc(rec)}))


def _match(row: dict, f: list) -> bool:
    field, op, value = f[-3:]
    v = row.get(field)
    if op == "=":
        return v == value
    if op == "!=":
        return v != value
    if op == "in":
        return v in value
    if op == "is":
        return bool(v) == (value == "set")
    if op == ">=":
        return str(v) >= str(value)
    if op == "<":
        return str(v) < str(value)
    raise AssertionError(op)


class Shop:
    """The retailer's records as the record API answers them, the app's user's rights aside."""

    def __init__(self):
        self.groups = [{"name": "All", "lft": 1, "rgt": 8, "pp_btg_main": 0},
                       {"name": "Barbecues", "lft": 2, "rgt": 3, "pp_btg_main": 1},
                       {"name": "Garden", "lft": 4, "rgt": 5, "pp_btg_main": 0},
                       {"name": "Food", "lft": 6, "rgt": 7, "pp_btg_main": 0}]
        self.items = {c: {"name": c, "item_group": g, "disabled": 0, "is_sales_item": 1, "rows": []}
                      for c, g in (("GRILL", "Barbecues"), ("COAL", "Garden"), ("COVER", "Garden"), ("BAG", "Food"),
                                   ("MILK", "Food"), ("BRUSH", "Garden"))}
        self.items["GRILL"]["modified"] = "2026-12-01 09:00:00.000000"
        self.sales, self.tallies, self.sugg, self.runs = [], {}, {}, {}
        self.n, self.calls, self.deleted, self.refuse_item, self.fail_read = 0, [], [], None, None
        # who saves (the app's own user, as the site names it), the suggestion writes made, a write to fail once, and a
        # site still on the listed 0.1.0 (no checked_move field, no conditions on the steps)
        self.user, self.writes, self.fail_write, self.listed = "pp_btg@integration.example", [], None, False
        self.saves, self.half_saved = 0, False         # a refusal that came after the item was written

    def sell(self, items, made: str, mode="Sale", is_return=0):
        self.n += 1
        self.sales.append({"name": f"POS-{self.n:04d}", "creation": made, "posting_date": made[:10], "items": items,
                           "transaction_mode": mode, "is_return": is_return, "docstatus": 1})

    def order(self, items, made, replaces=None, cancels=None, mode="Order"):
        """A till order ({item: units}), a change of one (``replaces``) or the return that cancels one (``cancels``)."""
        self.n += 1
        name = f"ORD-{self.n:04d}"
        self.sales.append({"name": name, "creation": made, "posting_date": made[:10], "items": list(items), "units": items,
                           "transaction_mode": mode, "is_return": 1 if cancels else 0, "docstatus": 1 if mode == "Order" else 0,
                           "custom_pos_recall_reference": replaces, "return_against": cancels})
        return name

    def _lines(self, filters):
        out = []
        for s in self.sales:
            if not all(_match(s, f) for f in filters if len(f) == 3):
                continue
            for it in s["items"]:
                if all(_match({"item_code": it}, f) for f in filters if len(f) == 4):
                    out.append(dict(s, item_code=it))
        return out

    def rows(self, doctype, fields, filters, order_by="", limit=0, group_by="", parent=""):
        self.calls.append((doctype, fields, [list(f) for f in filters], group_by))
        assert "*" not in fields or doctype == btg.ROW, (doctype, fields)       # no record of the retailer's is read whole
        if doctype == btg.ROW:
            assert (parent, order_by, filters[1:]) == ("Item", "idx asc", [["parenttype", "=", "Item"],
                                                                           ["parentfield", "=", btg.ROWS]]), (parent, filters)
            return [dict(r) for r in self.items[filters[0][2]]["rows"]]
        if self.fail_read == doctype or (self.fail_read == "companion rows" and doctype == "Item"
                                         and any("Cross Selling" in f for f in fields)):
            raise app.TenantError(f"GET {doctype} -> HTTP 500", 500)
        if doctype == "Item Group":
            return [dict(g) for g in self.groups]
        if doctype == "Item" and any("Cross Selling" in f for f in fields):
            names = filters[0][2]
            return [{"name": n, "companion": r["item_code"]} for n in names for r in self.items[n]["rows"]] or \
                [{"name": n, "companion": None} for n in names]
        if doctype == "Item":
            return [{k: it.get(k, 0) for k in fields} for it in self.items.values() if all(_match(it, f) for f in filters)]
        if doctype == "POS Invoice" and group_by:
            assert fields[1].startswith("count(distinct `tabPOS Invoice`.name)"), fields      # baskets, not lines
            got = {}
            for ln in self._lines(filters):
                got.setdefault(ln["item_code"], set()).add(ln["name"])
            return [{"item_code": k, "n": len(v)} for k, v in got.items()]
        if doctype == "POS Invoice" and fields[0].startswith("count("):
            return [{"n": sum(1 for s in self.sales if all(_match(s, f) for f in filters))}]
        if doctype == "POS Invoice" and any(" as sale" in f or "`.qty" in f for f in fields):     # changed or cancelled orders
            assert ["transaction_mode", "=", "Order"] in filters, filters
            got = [s for s in self.sales if all(_match(s, f) for f in filters)]
            names = [f.split(" as ") for f in fields if "tabPOS Invoice Item" not in f]
            rows = [{f[-1]: s.get(f[0]) for f in names} | ({"item_code": i, "qty": q} if i else {}) for s in got
                    for i, q in (s["units"].items() if len(names) < len(fields) else [(None, 0)])]
            return rows
        if doctype == "POS Invoice" and fields == ["name"]:
            return [{"name": ln["name"]} for ln in self._lines(filters)]
        if doctype == "POS Invoice":
            return [{"name": ln["name"], "creation": ln["creation"], "posting_date": ln["posting_date"],
                     "item_code": ln["item_code"]} for ln in self._lines(filters)]
        if doctype == btg.TALLY and any("companion" in f for f in fields):
            out = []
            for t in self.tallies.values():
                if all(_match(t, f) for f in filters):
                    out += [dict(t, companion=ln["companion"], together=ln["together"]) for ln in t["lines"]] or [dict(t)]
            return out
        if doctype == btg.TALLY:
            return [dict(t) for t in self.tallies.values() if all(_match(t, f) for f in filters)]
        if doctype == btg.SUGGESTION:
            return [dict(s) for s in self.sugg.values() if all(_match(s, f) for f in filters)]
        if doctype == btg.RUN:
            got = [dict(r) for r in self.runs.values() if all(_match(r, f) for f in filters)]
            if order_by == "read_to desc":
                got.sort(key=lambda r: r["read_to"], reverse=True)
            return got[:limit or None]
        raise AssertionError(doctype)

    def doc(self, doctype, name):
        if doctype == "System Settings":
            if self.fail_read == doctype:
                raise app.TenantError("GET System Settings -> HTTP 502", 502)
            return {"time_zone": ZONE}
        if doctype == btg.TALLY:
            return dict(self.tallies[name], lines=[dict(x) for x in self.tallies[name]["lines"]])
        raise AssertionError(doctype)

    def insert(self, doctype, body):
        self.n += 1
        name = f"{doctype[-5:].strip()}-{self.n:04d}"
        rec = dict(body, name=name)
        if doctype == btg.TALLY:
            self.tallies[name] = rec
        elif doctype == btg.SUGGESTION:
            self.sugg[name] = dict(rec, workflow_state=btg.SUGGESTED)
        elif doctype == btg.RUN:
            self.runs[name] = rec
        else:
            raise AssertionError(doctype)
        return rec

    def update(self, doctype, name, body):
        if doctype == btg.SUGGESTION:
            return self.save_suggestion(name, body)
        assert doctype == btg.TALLY, doctype            # a PUT is answered with the whole record: never an item's
        self.tallies[name].update(body)
        return {}

    def save(self, doctype, name, body):
        assert doctype == "Item", doctype
        self.saves += 1
        if self.refuse_item and not self.half_saved:
            raise self.refuse_item
        assert body["modified"] == self.items[name]["modified"]
        self.items[name]["rows"] = body[btg.ROWS]
        self.n += 1
        self.items[name]["modified"] = f"2026-12-16 01:06:00.{self.n:06d}"
        if self.refuse_item:
            raise self.refuse_item

    def save_suggestion(self, name, body):
        """A suggestion's save as the site makes it: a stale ``modified`` refused, a state move checked against the
        workflow's steps on the record before the save, a field the record type lacks dropped."""
        self.writes.append((name, dict(body)))
        if self.fail_write and self.fail_write[0](body):
            err, self.fail_write = self.fail_write[1], None
            raise err
        rec, body = self.sugg[name], dict(body)
        sent = body.pop("modified", None)
        if sent and sent != rec.get("modified"):
            raise app.TenantError("PUT -> HTTP 417", 417, "TimestampMismatchError", "Document has been modified after you have opened it")
        if self.listed:
            body.pop("checked_move", None)
        if "workflow_state" in body and body["workflow_state"] != rec["workflow_state"] and \
                not step_allowed(rec, body["workflow_state"], self.listed):
            raise app.TenantError("PUT -> HTTP 417", 417, "WorkflowTransitionError", "Workflow State transition not allowed")
        rec.update(body)
        self.n += 1
        rec["modified"], rec["modified_by"] = f"2026-12-16 01:{self.n % 60:02d}:00.{self.n:06d}", self.user
        return dict(rec)

    def delete(self, doctype, name):
        self.deleted.append(name)
        {btg.TALLY: self.tallies, btg.RUN: self.runs}[doctype].pop(name)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def service(shop, when=NOW):
    return app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=shop,
                       now=lambda: when.timestamp(), clock=Clock())


def weeks_of_grills(shop, start=datetime.date(2026, 9, 22), weeks=12):
    """A grill sold with coal twice a week, with a cover once, with the bag every time; milk and the bag alone daily."""
    for w in range(weeks):
        d = start + datetime.timedelta(weeks=w)
        shop.sell(["GRILL", "COAL", "BAG"], f"{d} 10:00:00.000000")
        shop.sell(["GRILL", "COAL", "COVER", "BAG"], f"{d + datetime.timedelta(days=2)} 11:00:00.000000")
        for k in range(7):
            shop.sell(["MILK", "BAG"], f"{d + datetime.timedelta(days=k)} 12:00:00.000000")


class CountTest(unittest.TestCase):
    def setUp(self):
        btg.use_prefix("PP BTG")
        self.shop = Shop()
        weeks_of_grills(self.shop)

    def test_the_first_count_reads_13_weeks_and_suggests_what_passes_the_bars(self):
        out = service(self.shop).pass_all(900)["shop.example"]
        c = out["count"]
        self.assertEqual((c["status"], c["baskets"], c["read_from"]), (btg.DONE, 24, "2026-09-16 00:00:00.000000"))
        self.assertEqual(c["read_to"], "2026-12-16 00:55:00.000000")      # ten minutes before the site's 01:05
        self.assertEqual(sum(t["baskets"] for t in self.shop.tallies.values()), 24)
        self.assertEqual(len(self.shop.tallies), 12)                         # one per week the grill sold
        sugg = sorted((s["companion"], s["together"], s["share"]) for s in self.shop.sugg.values())
        self.assertEqual(sugg, [("COAL", 24, 100.0), ("COVER", 12, 50.0)])  # never the bag in every basket
        run = list(self.shop.runs.values())[0]
        self.assertEqual((run["status"], run["suggested"], run["read_to"]), (btg.DONE, 2, c["read_to"]))

    def counts(self, *days):
        """The grill's visits and what was bought with it, after a count on each of these days of December."""
        for d in days:
            c = service(self.shop, NOW + datetime.timedelta(days=d - 16)).pass_all(900)["shop.example"]["count"]
            self.assertEqual(c["status"], btg.DONE)
        with_, n = {}, 0
        for t in self.shop.tallies.values():
            if t["main_item"] == "GRILL":
                n += t["baskets"]
                for ln in t["lines"]:
                    self.assertGreater(ln["together"], 0)
                    with_[ln["companion"]] = with_.get(ln["companion"], 0) + ln["together"]
        return n, with_

    def test_an_order_changed_or_cancelled_after_it_was_counted_is_put_right(self):
        self.shop.sales.clear()
        o = self.shop.order({"GRILL": 1, "COAL": 2, "COVER": 1}, "2026-12-15 10:00:00.000000")
        self.assertEqual(self.counts(16), (1, {"COAL": 1, "COVER": 1}))                    # by hand, each time
        o2 = self.shop.order({"GRILL": 1, "COAL": 4, "BRUSH": 1}, "2026-12-16 10:00:00.000000", replaces=o)
        self.assertEqual(self.counts(17), (1, {"COAL": 1, "BRUSH": 1}))
        o3 = self.shop.order({"GRILL": 2, "COAL": 4}, "2026-12-17 10:00:00.000000", replaces=o2)
        self.assertEqual(self.counts(18), (1, {"COAL": 1}))
        self.shop.order({"COAL": -4}, "2026-12-18 10:00:00.000000", cancels=o3)            # the grill collected, the coal cancelled
        self.assertEqual(self.counts(19), (1, {}))
        self.shop.order({"GRILL": -1}, "2026-12-19 10:00:00.000000", cancels=o3)           # one of the two grills
        self.assertEqual(self.counts(20), (1, {}))
        self.shop.order({"GRILL": -1}, "2026-12-20 10:00:00.000000", cancels=o3)
        self.assertEqual(self.counts(21), (0, {}))
        self.assertEqual(self.counts(22, 23), (0, {}))

    def test_an_order_with_one_line_cancelled_and_the_rest_changed_after(self):
        self.shop.sales.clear()
        self.shop.sell(["GRILL", "COAL"], "2026-12-15 09:00:00.000000")
        o = self.shop.order({"GRILL": 1, "COAL": 1}, "2026-12-15 10:00:00.000000")
        self.assertEqual(self.counts(16), (2, {"COAL": 2}))
        self.shop.order({"COAL": -1}, "2026-12-16 10:00:00.000000", cancels=o)
        self.assertEqual(self.counts(17), (2, {"COAL": 1}))
        self.shop.order({"GRILL": 2}, "2026-12-17 10:00:00.000000", replaces=o)
        self.assertEqual(self.counts(18), (2, {"COAL": 1}))

    def test_an_order_changed_and_cancelled_between_two_counts_leaves_nothing_and_a_quotation_is_no_order(self):
        self.shop.sales.clear()
        o = self.shop.order({"GRILL": 1, "COAL": 2}, "2026-12-15 10:00:00.000000")
        o2 = self.shop.order({"GRILL": 1, "COAL": 3}, "2026-12-15 11:00:00.000000", replaces=o)
        self.shop.order({"GRILL": -1, "COAL": -3}, "2026-12-15 12:00:00.000000", cancels=o2)
        self.assertEqual(self.counts(16), (0, {}))
        self.assertEqual(self.shop.tallies, {})                                            # no empty tally is made
        q = self.shop.order({"GRILL": 1, "COAL": 2}, "2026-12-16 10:00:00.000000", mode="Quotation")
        self.shop.order({"GRILL": 1, "COAL": 2}, "2026-12-16 11:00:00.000000", replaces=q)
        self.assertEqual(self.counts(17), (1, {"COAL": 1}))

    def test_goods_brought_back_after_the_hand_over_leave_the_visit_counted(self):
        self.shop.sales.clear()
        o = self.shop.order({"GRILL": 1, "COAL": 2}, "2026-12-15 10:00:00.000000")
        self.assertEqual(self.counts(16), (1, {"COAL": 1}))
        self.shop.order({"COAL": -2}, "2026-12-16 09:00:00.000000", cancels=o)
        self.shop.sales[-1]["transaction_mode"] = "Sale Return"                     # a return of the goods names the order too
        self.shop.order({"GRILL": 2, "COAL": 2}, "2026-12-16 10:00:00.000000", replaces=o)
        self.assertEqual(self.counts(17), (1, {"COAL": 1}))

    def test_an_order_from_before_the_counts_takes_nothing_off_them(self):
        self.shop.sales.clear()
        o = self.shop.order({"GRILL": 1, "COAL": 2}, "2026-09-15 10:00:00.000000")        # the day before the 13 weeks begin
        self.shop.sell(["GRILL", "COAL"], "2026-09-16 10:00:00.000000")                      # the same week
        self.shop.order({"GRILL": -1, "COAL": -2}, "2026-12-10 10:00:00.000000", cancels=o)
        self.assertEqual(self.counts(16), (1, {"COAL": 1}))

    def test_a_later_count_reads_only_what_is_new_and_counts_each_basket_once(self):
        service(self.shop).pass_all(900)
        self.shop.sell(["GRILL", "COAL"], "2026-12-16 10:00:00.000000")
        self.shop.calls.clear()
        nxt = NOW + datetime.timedelta(days=1)
        c = service(self.shop, nxt).pass_all(900)["shop.example"]["count"]
        self.assertEqual((c["baskets"], c["read_from"]), (1, "2026-12-16 00:55:00.000000"))
        reads = [f for d, _, fs, _ in self.shop.calls if d == "POS Invoice" for f in fs if f[0] == "creation"]
        self.assertIn(["creation", ">=", "2026-12-16 00:55:00.000000"], reads)
        self.assertEqual(sum(t["baskets"] for t in self.shop.tallies.values()), 25)
        coal = [s for s in self.shop.sugg.values() if s["companion"] == "COAL"][0]
        self.assertEqual(coal["together"], 25)                               # a Suggested one kept current

    def test_a_count_stopped_half_way_never_counts_a_basket_twice(self):
        service(self.shop).pass_all(900)
        self.shop.sell(["GRILL", "COAL"], "2026-12-16 10:00:00.000000")
        nxt = NOW + datetime.timedelta(days=1)
        self.shop.fail_read = "companion rows"            # the tallies are written, then the count fails
        c = service(self.shop, nxt).pass_all(900)["shop.example"]["count"]
        self.assertEqual(c["status"], btg.FAILED)
        self.shop.fail_read = None
        c = service(self.shop, nxt + datetime.timedelta(minutes=15)).pass_all(900)["shop.example"]["count"]
        self.assertEqual((c["status"], c["read_from"]), (btg.DONE, "2026-12-16 00:55:00.000000"))
        self.assertEqual(sum(t["baskets"] for t in self.shop.tallies.values()), 25)
        coal = [s for s in self.shop.sugg.values() if s["companion"] == "COAL"]
        self.assertEqual([s["together"] for s in coal], [25])      # the retry's suggestions, though its tallies were written

    def test_a_retry_after_a_failed_first_count_still_suggests(self):
        self.shop.fail_read = "companion rows"
        self.assertEqual(service(self.shop).pass_all(900)["shop.example"]["count"]["status"], btg.FAILED)
        self.assertEqual(self.shop.sugg, {})
        self.shop.fail_read = None
        c = service(self.shop, NOW + datetime.timedelta(minutes=15)).pass_all(900)["shop.example"]["count"]
        self.assertEqual((c["status"], c["tallies"], c["suggested"]), (btg.DONE, 0, 2))

    def test_a_sale_made_after_the_mark_counts_in_the_week_of_its_posting_date(self):
        service(self.shop).pass_all(900)
        self.shop.sell(["GRILL", "BRUSH"], "2026-12-16 10:00:00.000000")
        self.shop.sales[-1]["posting_date"] = "2026-11-17"          # a till's sale sent late, for an earlier day
        service(self.shop, NOW + datetime.timedelta(days=1)).pass_all(900)
        week = [t for t in self.shop.tallies.values() if t["week"] == "2026-11-16"]
        self.assertEqual([t["baskets"] for t in week], [3])
        self.assertIn({"companion": "BRUSH", "together": 1}, week[0]["lines"])

    def test_a_disabled_main_item_is_never_read(self):
        self.shop.items["SMOKER"] = {"name": "SMOKER", "item_group": "Barbecues", "disabled": 1, "is_sales_item": 1, "rows": []}
        self.shop.sell(["SMOKER", "COAL"], "2026-12-10 10:00:00.000000")
        service(self.shop).pass_all(900)
        self.assertNotIn("SMOKER", {t["main_item"] for t in self.shop.tallies.values()})
        hits = [f for d, fl, fs, _ in self.shop.calls if d == "POS Invoice" and fl == ["name"] for f in fs if len(f) == 4]
        self.assertTrue(hits and all(f[3] == ["GRILL"] for f in hits))

    def test_with_no_time_left_a_count_still_reads_one_day(self):
        svc = service(self.shop)
        svc.clock = lambda: 1000.0
        c = svc.count_site(self.shop, NOW.replace(tzinfo=None), "2026-12-01 00:00:00.000000", deadline=0.0)
        self.assertEqual((c["status"], c["read_to"]), (btg.DONE, "2026-12-02 00:00:00.000000"))

    def test_a_failed_clock_read_counts_nothing_this_pass(self):
        self.shop.fail_read = "System Settings"
        out = service(self.shop).pass_all(900)["shop.example"]
        self.assertEqual(out, {"error": "GET System Settings -> HTTP 502"})
        self.assertEqual(self.shop.runs, {})

    def test_the_count_runs_once_at_one_on_the_sites_clock_or_while_behind(self):
        svc = service(self.shop)
        self.assertIn("count", svc.pass_all(900)["shop.example"])
        later = NOW + datetime.timedelta(minutes=15)                         # 01:20, counted at 01:05
        self.assertNotIn("count", service(self.shop, later).pass_all(900)["shop.example"])
        noon = NOW + datetime.timedelta(hours=11)
        self.assertNotIn("count", service(self.shop, noon).pass_all(900)["shop.example"])
        self.assertIn("count", service(self.shop, NOW + datetime.timedelta(days=1)).pass_all(900)["shop.example"])
        three_days = NOW + datetime.timedelta(days=4, hours=11)               # behind: counts at noon too
        self.assertIn("count", service(self.shop, three_days).pass_all(900)["shop.example"])

    def test_the_sales_read_are_baskets_holding_a_main_item(self):
        service(self.shop).pass_all(900)
        hits = [fs for d, f, fs, _ in self.shop.calls if d == "POS Invoice" and f == ["name"]]
        self.assertTrue(hits)
        for fs in hits:
            self.assertIn(["docstatus", "=", 1], fs)
            self.assertIn(["is_return", "=", 0], fs)
            self.assertIn(["transaction_mode", "in", ["Sale", "Order"]], fs)
            self.assertEqual([f for f in fs if f[0] == "POS Invoice Item"], [["POS Invoice Item", "item_code", "in", ["GRILL"]]])

    def test_a_return_and_a_quote_are_not_baskets(self):
        self.shop.sell(["GRILL", "BRUSH"], "2026-12-10 10:00:00.000000", is_return=1)
        self.shop.sell(["GRILL", "BRUSH"], "2026-12-10 10:00:00.000000", mode="Quotation")
        c = service(self.shop).pass_all(900)["shop.example"]["count"]
        self.assertEqual(c["baskets"], 24)

    def test_no_ticked_group_counts_nothing_and_moves_no_watermark(self):
        for g in self.shop.groups:
            g["pp_btg_main"] = 0
        out = service(self.shop).pass_all(900)["shop.example"]
        self.assertEqual(out["count"], {"state": "no_main_items"})
        self.assertEqual(self.shop.runs, {})

    def test_what_is_older_than_13_weeks_is_deleted(self):
        self.shop.tallies["T-old"] = {"name": "T-old", "main_item": "GRILL", "week": "2026-08-31", "baskets": 3,
                                      "counted_to": "2026-09-01 00:00:00.000000", "lines": []}
        self.shop.runs["R-old"] = {"name": "R-old", "started": "2026-09-01 01:05:00.000000", "status": btg.DONE,
                                   "read_to": "2026-09-01 00:55:00.000000"}
        service(self.shop).pass_all(900)
        self.assertEqual(sorted(self.shop.deleted), ["R-old", "T-old"])

    def test_a_failed_read_says_so_and_the_next_pass_reads_the_same_sales(self):
        self.shop.fail_read = "POS Invoice"
        c = service(self.shop).pass_all(900)["shop.example"]["count"]
        self.assertEqual((c["status"], c["note"]), (btg.FAILED, "GET POS Invoice -> HTTP 500"))
        self.assertEqual(list(self.shop.runs.values())[0]["status"], btg.FAILED)
        self.shop.fail_read = None
        c = service(self.shop, NOW + datetime.timedelta(minutes=15)).pass_all(900)["shop.example"]["count"]
        self.assertEqual((c["status"], c["read_from"], c["baskets"]), (btg.DONE, "2026-09-16 00:00:00.000000", 24))

    def test_a_first_count_with_little_time_reads_what_it_can_and_the_next_pass_goes_on(self):
        svc = service(self.shop)
        ticks = iter(range(0, 10_000, 50))
        svc.clock = lambda: float(next(ticks))
        c = svc.pass_all(400)["shop.example"]["count"]
        self.assertEqual(c["status"], btg.DONE)
        self.assertLess(c["read_to"], "2026-12-16 00:55:00.000000")
        c2 = service(self.shop, NOW + datetime.timedelta(minutes=15)).pass_all(900)["shop.example"]["count"]
        self.assertEqual(c2["read_from"], c["read_to"])
        self.assertEqual(c["baskets"] + c2["baskets"], 24)


class AcceptTest(unittest.TestCase):
    def setUp(self):
        btg.use_prefix("PP BTG")
        self.shop = Shop()
        self.shop.items["GRILL"]["rows"] = [{"name": "r1", "item_code": "BRUSH", "custom_mpos_option_group": "Extras",
                                             "idx": 1}]
        for n, c in (("BTG-1", "COAL"), ("BTG-2", "COVER")):
            self.shop.sugg[n] = {"name": n, "main_item": "GRILL", "companion": c, "workflow_state": btg.ACCEPTED}
        self.later = NOW + datetime.timedelta(hours=8)        # not the count's hour
        self.shop.runs["R1"] = {"name": "R1", "status": btg.DONE, "read_to": "2026-12-16 00:55:00.000000",
                                "started": "2026-12-16 01:05:00.000000"}

    def test_an_accepted_companion_is_added_after_the_rows_there_and_offered(self):
        out = service(self.shop, self.later).pass_all(900)["shop.example"]
        self.assertEqual(out["added"], {"offered": 2, "not_added": 0, "later": 0})
        self.assertEqual(self.shop.items["GRILL"]["rows"], [
            {"name": "r1", "item_code": "BRUSH", "custom_mpos_option_group": "Extras", "idx": 1},
            {"item_code": "COAL", "qty": 1, "price_type": "System Generated", "auto_add_to_transaction": 0},
            {"item_code": "COVER", "qty": 1, "price_type": "System Generated", "auto_add_to_transaction": 0}])
        self.assertEqual({s["workflow_state"] for s in self.shop.sugg.values()}, {btg.OFFERED})
        self.assertNotIn("count", out)

    def test_a_save_made_meanwhile_leaves_it_accepted_for_the_next_pass(self):
        self.shop.refuse_item = app.TenantError("PUT Item -> HTTP 417", 417, "TimestampMismatchError", "modified after")
        out = service(self.shop, self.later).pass_all(900)["shop.example"]
        self.assertEqual(out["added"], {"offered": 0, "not_added": 0, "later": 2})
        self.assertEqual({s["workflow_state"] for s in self.shop.sugg.values()}, {btg.ACCEPTED})

    def test_no_answer_from_the_item_save_waits_for_the_next_pass(self):
        self.shop.refuse_item = app.TenantError("PUT Item -> HTTP 502", 502)
        out = service(self.shop, self.later).pass_all(900)["shop.example"]
        self.assertEqual(out["added"], {"offered": 0, "not_added": 0, "later": 2})
        self.assertEqual({s["workflow_state"] for s in self.shop.sugg.values()}, {btg.ACCEPTED})

    def test_a_refusal_marks_only_the_companions_the_save_was_adding(self):
        self.shop.items["GRILL"]["rows"].append({"name": "r2", "item_code": "COAL", "idx": 2})
        self.shop.refuse_item = app.TenantError("PUT Item -> HTTP 417", 417, "ValidationError", "Row 3: refused")
        service(self.shop, self.later).pass_all(900)
        self.assertEqual((self.shop.sugg["BTG-1"]["workflow_state"], self.shop.sugg["BTG-2"]["workflow_state"]),
                         (btg.OFFERED, btg.NOT_ADDED))

    def test_a_refusal_that_came_after_the_write_leaves_the_item_as_it_was(self):
        """The save's door keeps what was written before a late refusal: the rows added come off again, and only those."""
        was = [dict(r) for r in self.shop.items["GRILL"]["rows"]]
        self.shop.refuse_item, self.shop.half_saved = app.TenantError("SAVE Item -> refused", 417, "ValidationError", "Too late"), True
        out = service(self.shop, self.later).pass_all(900)["shop.example"]
        self.assertEqual(out["added"], {"offered": 0, "not_added": 2, "later": 0})
        self.assertEqual(self.shop.items["GRILL"]["rows"], was)
        self.assertEqual({s["why_not"] for s in self.shop.sugg.values()}, {"Too late"})

    def test_a_row_someone_typed_after_a_late_refusal_stays(self):
        self.shop.refuse_item, self.shop.half_saved = app.TenantError("SAVE Item -> refused", 417, "ValidationError", "Too late"), True
        save = self.shop.save

        def then_typed(*a):
            try:
                save(*a)
            finally:
                if self.shop.saves == 1:
                    self.shop.items["GRILL"]["rows"] = [*self.shop.items["GRILL"]["rows"], {"name": "r9", "item_code": "MILK"}]
                    self.shop.items["GRILL"]["modified"] = "2026-12-16 01:07:00.000000"
        self.shop.save = then_typed
        service(self.shop, self.later).pass_all(900)
        self.assertEqual([r["item_code"] for r in self.shop.items["GRILL"]["rows"]], ["BRUSH", "MILK"])

    def test_a_step_the_retailer_added_is_never_gone_round(self):
        """*Area manager checked* before *Accepted*, *Filed* after *Offered* or *Rejected* (the recipe): what waits is left alone, and what was
        decided stays decided."""
        self.shop.sugg["BTG-1"]["workflow_state"] = "Area manager checked"
        self.shop.sugg["BTG-2"]["workflow_state"] = "Filed"
        for _ in range(6):
            self.shop.sell(["GRILL", "COAL"], "2026-12-16 00:58:00.000000")
        out = service(self.shop, self.later).pass_all(900, by_hand=True)["shop.example"]
        self.assertEqual((out["added"], out["count"]["baskets"]), ({"offered": 0, "not_added": 0, "later": 0}, 6))
        self.assertEqual([r["item_code"] for r in self.shop.items["GRILL"]["rows"]], ["BRUSH"])
        self.assertEqual(self.shop.writes, [])
        self.assertEqual(sorted(s["companion"] for s in self.shop.sugg.values()), ["COAL", "COVER"])       # none suggested twice
        self.shop.sugg["BTG-1"]["workflow_state"] = btg.ACCEPTED                            # the area manager approves
        service(self.shop, self.later).pass_all(900)
        self.assertEqual([r["item_code"] for r in self.shop.items["GRILL"]["rows"]], ["BRUSH", "COAL"])

    def test_the_items_are_saved_one_at_a_time(self):
        """Two saves that each add a companion row at once can deadlock on the site, and one is refused."""
        import threading
        import time
        save, busy = self.shop.save, threading.Lock()

        def alone(*a):
            self.assertTrue(busy.acquire(blocking=False), "two items saved at once")
            time.sleep(0.02)
            busy.release()
            return save(*a)
        self.shop.save = alone
        for n, m in enumerate(("MILK", "BAG", "BRUSH")):
            self.shop.items[m]["modified"] = "2026-12-01 09:00:00.000000"
            self.shop.sugg[f"M-{n}"] = {"name": f"M-{n}", "main_item": m, "companion": "COAL", "workflow_state": btg.ACCEPTED}
        out = service(self.shop, self.later).pass_all(900)["shop.example"]
        self.assertEqual(out["added"], {"offered": 5, "not_added": 0, "later": 0})

    def test_the_item_is_read_by_name_and_its_companion_rows_whole(self):
        service(self.shop, self.later).pass_all(900)
        items = [c for c in self.shop.calls if c[0] in ("Item", btg.ROW)]
        self.assertEqual([(c[0], c[1]) for c in items], [("Item", btg.OFFER_FIELDS), ("Item", ["name", "modified"]), (btg.ROW, ["*"])])
        self.assertEqual(items[2][2][0], ["parent", "=", "GRILL"])

    def test_no_read_of_an_item_asks_for_more_than_these(self):
        """An item's cost, its suppliers and customers' own codes stay on the site: whoever adds a field here says why."""
        for _ in range(6):
            self.shop.sell(["GRILL", "MILK"], "2026-12-16 00:58:00.000000")
        service(self.shop, self.later).pass_all(900, by_hand=True)
        asked = {f for c in self.shop.calls if c[0] == "Item" for f in c[1]}
        self.assertEqual(asked, {"name", "modified", "disabled", "is_sales_item", "has_variants", "has_serial_no", "has_batch_no", "custom_is_gift_card",
                                 "custom_is_product_bundle", "custom_is_weighted_item", "`tabCross Selling Product Detail`.item_code as companion"})

    def test_a_refused_item_says_why_in_the_sites_own_words(self):
        self.shop.refuse_item = app.TenantError("PUT Item -> HTTP 417", 417, "ValidationError",
                                                "Row 2: Template, Gift card, Batch and Serial Items are not allowed")
        service(self.shop, self.later).pass_all(900)
        self.assertEqual({(s["workflow_state"], s["why_not"]) for s in self.shop.sugg.values()},
                         {(btg.NOT_ADDED, "Row 2: Template, Gift card, Batch and Serial Items are not allowed")})
        self.assertEqual(self.shop.saves, 1)            # nothing was written, so nothing is put back

    def test_a_companion_the_till_will_not_offer_is_not_added_and_says_why(self):
        self.shop.items["COVER"]["disabled"] = 1
        service(self.shop, self.later).pass_all(900)
        cover = self.shop.sugg["BTG-2"]
        self.assertEqual((cover["workflow_state"], cover["why_not"]),
                         (btg.NOT_ADDED, "The till does not offer it as a companion: it is disabled."))
        self.assertEqual([r["item_code"] for r in self.shop.items["GRILL"]["rows"]], ["BRUSH", "COAL"])

    def test_a_main_item_gone_is_not_added(self):
        del self.shop.items["GRILL"]
        service(self.shop, self.later).pass_all(900)
        self.assertEqual({s["workflow_state"] for s in self.shop.sugg.values()}, {btg.NOT_ADDED})

    def test_one_already_on_the_item_is_offered_without_a_save(self):
        self.shop.items["GRILL"]["rows"].append({"name": "r2", "item_code": "COAL", "idx": 2})
        self.shop.items["GRILL"]["rows"].append({"name": "r3", "item_code": "COVER", "idx": 3})
        self.shop.refuse_item = AssertionError("no save")
        service(self.shop, self.later).pass_all(900)
        self.assertEqual({s["workflow_state"] for s in self.shop.sugg.values()}, {btg.OFFERED})

    # ── 0.2.0: the two steps out of Accepted are the service's alone ──

    def test_a_move_is_two_writes_the_mark_then_the_step(self):
        self.shop.sugg["BTG-1"]["modified"] = "2026-12-15 09:00:00.000000"
        service(self.shop, self.later).pass_all(900)
        first, second = [b for n, b in self.shop.writes if n == "BTG-1"]
        self.assertEqual(first, {"checked_move": "Added", "why_not": "", "modified": "2026-12-15 09:00:00.000000"})
        self.assertNotEqual(second["modified"], first["modified"])          # the mark's own save, carried
        self.assertEqual((self.shop.sugg["BTG-1"]["workflow_state"], self.shop.sugg["BTG-1"]["checked_move"]),
                         (btg.OFFERED, None))

    def test_a_refusal_carries_its_reason_in_the_mark(self):
        self.shop.items["COVER"]["disabled"] = 1
        service(self.shop, self.later).pass_all(900)
        first = [b for n, b in self.shop.writes if n == "BTG-2"][0]
        self.assertEqual((first["checked_move"], first["why_not"]),
                         ("Refused", "The till does not offer it as a companion: it is disabled."))
        self.assertEqual(self.shop.sugg["BTG-2"]["workflow_state"], btg.NOT_ADDED)

    def test_no_person_takes_added_or_refused(self):
        """The Administrator holds the app's role: a hand step is refused, with a mark of their own or without."""
        self.shop.sugg["BTG-1"]["modified_by"] = "pp_btg@integration.example"   # last saved by the app, no mark
        self.shop.user = "admin@shop.example"
        for state in (btg.OFFERED, btg.NOT_ADDED):
            self.assertFalse(step_allowed(self.shop.sugg["BTG-1"], state))          # not offered under Actions
            with self.assertRaises(app.TenantError):
                self.shop.save_suggestion("BTG-1", {"workflow_state": state})
        self.shop.save_suggestion("BTG-1", {"checked_move": "Added"})           # a mark typed by a person
        with self.assertRaises(app.TenantError):
            self.shop.save_suggestion("BTG-1", {"workflow_state": btg.OFFERED})
        self.assertFalse(step_allowed(self.shop.sugg["BTG-1"], btg.OFFERED))   # nor offered under Actions
        self.assertEqual(self.shop.sugg["BTG-1"]["workflow_state"], btg.ACCEPTED)

    def test_the_older_app_user_address_meets_the_condition(self):
        self.shop.user = "pp_btg@integration.invalid"
        service(self.shop, self.later).pass_all(900)
        self.assertEqual({s["workflow_state"] for s in self.shop.sugg.values()}, {btg.OFFERED})

    def test_a_step_lost_after_its_mark_is_moved_by_the_next_pass_with_the_row_on_the_item(self):
        self.shop.fail_write = (lambda b: "workflow_state" in b, app.TenantError("PUT -> HTTP 502", 502))
        out = service(self.shop, self.later).pass_all(900)["shop.example"]
        self.assertEqual(out["added"]["later"], 2)
        coal = self.shop.sugg["BTG-1"]
        self.assertEqual((coal["workflow_state"], coal["checked_move"]), (btg.ACCEPTED, "Added"))
        self.assertIn("COAL", [r["item_code"] for r in self.shop.items["GRILL"]["rows"]])   # the mark says what is true
        rows = list(self.shop.items["GRILL"]["rows"])
        service(self.shop, self.later).pass_all(900)
        self.assertEqual({s["workflow_state"] for s in self.shop.sugg.values()}, {btg.OFFERED})
        self.assertEqual(self.shop.items["GRILL"]["rows"], rows)                          # no row twice

    def test_a_site_still_on_the_listed_version_is_moved_in_the_same_pass(self):
        self.shop.listed = True
        self.shop.items["COVER"]["disabled"] = 1
        service(self.shop, self.later).pass_all(900)
        self.assertEqual((self.shop.sugg["BTG-1"]["workflow_state"], self.shop.sugg["BTG-2"]["workflow_state"]),
                         (btg.OFFERED, btg.NOT_ADDED))
        self.assertNotIn("checked_move", self.shop.sugg["BTG-1"])
        self.assertTrue(self.shop.sugg["BTG-2"]["why_not"])

    def test_a_save_made_on_the_suggestion_meanwhile_waits_for_the_next_pass(self):
        self.shop.sugg["BTG-1"]["modified"] = "2026-12-15 09:00:00.000000"
        self.shop.fail_write = (lambda b: "checked_move" in b and b.get("checked_move"),
                                app.TenantError("PUT -> HTTP 417", 417, "TimestampMismatchError", "modified after"))
        out = service(self.shop, self.later).pass_all(900)["shop.example"]
        self.assertEqual(out["added"]["later"], 2)
        self.assertEqual(self.shop.sugg["BTG-1"]["workflow_state"], btg.ACCEPTED)
        service(self.shop, self.later).pass_all(900)                          # the next pass moves both
        self.assertEqual({s["workflow_state"] for s in self.shop.sugg.values()}, {btg.OFFERED})


class SettingsTest(unittest.TestCase):
    def test_the_library_copy_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_btg", "IVN_SHOPS_FILE": "/nonexistent"}, store=object())

    def test_health_and_nothing_else(self):
        svc = service(Shop())
        self.assertEqual(svc.handle("GET", "/health", {}, b"")[0], 200)
        self.assertEqual(svc.handle("GET", "/", {}, b"")[0], 404)
        self.assertEqual(svc.handle("POST", "/ivendnext/connect", {}, b"")[0], 404)     # one retailer: no handshake

    def test_the_sites_message_is_read_without_its_markup(self):
        import io
        import json
        import urllib.error
        body = json.dumps({"exc_type": "ValidationError", "_server_messages": json.dumps(
            [json.dumps({"message": "Row 1: <b>Template</b> items are not allowed"})])}).encode()
        e = urllib.error.HTTPError("u", 417, "x", {}, io.BytesIO(body))
        self.assertEqual(app._answer(e), ("ValidationError", "Row 1: Template items are not allowed"))
        e.close()


class DoorTest(unittest.TestCase):
    """``Tenant``'s own calls: what it asks for, and what a save answers."""

    def setUp(self):
        self.door, self.sent, self.says = app.Tenant("https://shop.example", "k", "s"), [], {}

        def answer(method, url, what, body):
            self.sent.append((method, url, json.loads(body) if body else None))
            return self.says
        self.door._open = answer

    def refused(self, exc, *messages):
        said = {"_server_messages": json.dumps([json.dumps({"message": m}) for m in messages])} if messages else {}
        self.says = {"message": {"failed_docs": [{"doc": {}, "exc": exc}]}, **said}
        with self.assertRaises(app.TenantError) as e:
            self.door.save("Item", "GRILL", {"modified": "m"})
        return e.exception.code, e.exception.kind, e.exception.words

    def test_a_save_asks_for_nothing_back(self):
        self.says = {"message": {"failed_docs": []}}
        self.assertIsNone(self.door.save("Item", "GRILL/1", {btg.ROWS: [{"item_code": "COAL"}], "modified": "m"}))
        method, url, body = self.sent[0]
        self.assertEqual((method, url), ("POST", "https://shop.example/api/method/ivendnext_mpos.api.v1.bulk_update"))
        self.assertEqual(json.loads(body["docs"]), [{btg.ROWS: [{"item_code": "COAL"}], "modified": "m", "doctype": "Item", "docname": "GRILL/1"}])

    def test_a_refusal_answered_200_is_a_refusal_with_its_kind_and_the_last_words(self):
        trace = 'Traceback (most recent call last):\n  File "x.py", line 1, in save\n    raise ValueError\n'
        self.assertEqual(self.refused(trace + "app.exceptions.ValidationError: Row 1: no", "An image was removed", "Row 1: <b>no</b>"),
                         (417, "ValidationError", "Row 1: no"))
        self.assertEqual(self.refused(trace + "app.exceptions.TimestampMismatchError: Error: modified\nPlease refresh", "Please refresh"),
                         (417, "TimestampMismatchError", "Please refresh"))
        self.assertEqual(self.refused(trace + "app.exceptions.QueryDeadlockError: (1213, 'Deadlock')"), (500, "QueryDeadlockError", ""))
        self.assertEqual(self.refused(trace + "app.exceptions.QueryTimeoutError: (1205, 'Lock wait')", "Enable auto re-order")[0], 500)     # a warning

    def test_a_save_with_no_such_answer_is_not_taken_for_saved(self):
        for self.says in ({}, {"message": None}, {"message": {}}, []):
            with self.assertRaises(app.TenantError):
                self.door.save("Item", "GRILL", {})

    def test_no_address_is_longer_than_a_site_takes(self):
        """Every read by names, with names a chain has: long ones, and ones in another script."""
        self.says = {"data": []}
        svc = service(Shop())
        for names in ([f"Charcoal briquettes, restaurant grade, slow burning, {n:03d} x 10 kg" for n in range(120)],
                      [f"\u0623\u062f\u0648\u0627\u062a \u0627\u0644\u0634\u0648\u0627\u0621 {n:03d}" for n in range(120)], ["\u0634" * 140] * 1 + ["\u0634" * 139]):
            asked = []
            for fields, dt, more in ((btg.OFFER_FIELDS, "Item", []),
                                     (["name"], "POS Invoice", app.sale_filters([["creation", ">=", app.STAMP], ["creation", "<", app.STAMP]]))):
                asked.append(set())
                svc.batched(lambda b: asked[-1].update(b) or self.door.rows(dt, fields, more + [["POS Invoice Item", "item_code", "in", b]]), names)
                self.assertEqual(asked[-1], set(names))
        self.assertLess(max(len(u) - len("https://shop.example") for _, u, _ in self.sent) + len("GET  HTTP/1.1"), 4094)

    def test_the_companion_rows_are_asked_for_with_the_items_rights(self):
        self.says = {"data": [{"item_code": "COAL"}]}
        self.assertEqual(self.door.rows(btg.ROW, ["*"], [["parent", "=", "GRILL"]], order_by="idx asc", parent="Item"), [{"item_code": "COAL"}])
        import urllib.parse
        self.assertEqual(dict(urllib.parse.parse_qsl(self.sent[0][1].split("?", 1)[1]))["parent"], "Item")


if __name__ == "__main__":
    unittest.main()
