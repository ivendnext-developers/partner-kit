"""S76's service, the slots: the till's page answers only a context the site signed; a window is held at once and the last
place goes to one till; the pass ties each slot to its sale, frees and lists; it never asks for a customer's name, phone or
address, and never receives one; a site still on the version before has no slots and works as it did.

    python3 -m unittest discover -s samples/s76_deliveries/tests -p 'test_*.py'
"""

import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402
import dlv  # noqa: E402
import slots  # noqa: E402

SECRET, NOW = "slot-secret-for-tests", 1797847200.0          # 2026-12-21 10:00 UTC, a Monday
CHILD = {"POS Invoice Item": "items", "Fulfillment Plan Details": "plans", "POS Invoice Sale Attribute": "details"}
PERSONAL = ("customer", "phone", "address", "town", "postcode", "rate", "amount", "total")


def context(ref="ref-1", store="Main", now=NOW, secret=SECRET, dates=(), life=900, **more):
    sale = {"sale_ref": ref, "store": store, "customer": "Asha Rao", "lines": [{"item_code": "SOFA", "qty": 1, **({"delivery_date": d} if d else {})} for d in dates or [None]]}
    raw = json.dumps({"v": 1, "nonce": "n" * 32, "iat": int(now), "exp": int(now) + life, "store": store, "pos_profile": "Till 1", "sale": sale, **more}).encode()
    b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()   # noqa: E731
    return b(raw) + "." + b(hmac.new(secret.encode(), raw, hashlib.sha256).digest())


class Site:
    """A stand-in retailer that filters as the record API does: one child table a read, an unknown record type 404, a request
    line it would refuse. ``asked`` keeps every field named; ``heard`` everything it answered."""

    def __init__(self, slots_on=True):
        self.db = {"Fulfillment Plan": {}, "POS Invoice": {}, "Retail Layaway Plan": {}, dlv.PROOF: {}}
        if slots_on:
            self.db.update({slots.WINDOW: {}, slots.CHANGED: {}, slots.SLOT: {}})
        self.asked, self.heard, self.answers, self.reads = set(), [], [], 0
        self.status, self.refuse, self.before_count, self.n, self.clock = 200, set(), None, 0, "2026-12-21 10:00:00"

    def put(self, dt, name, **fields):
        self.db[dt][name] = {"name": name, "modified": self.clock, **fields}
        return name

    def plan(self, name="Van", mode="Home Delivery", tick=0):
        self.put("Fulfillment Plan", name, delivery_mode=mode, **{slots.NO_SLOT_TICK: tick})

    def window(self, name="DW-1", store="Main", every=0, n=2, words="09:00 to 13:00", **more):
        self.put(slots.WINDOW, name, **{"modified": "2026-11-01 09:00:00", **more}, window=words, store=store, every_store=every, starts_at="9:00:00", days_before=1, book_until="15:00:00", **{d: n for d in slots.WEEK})

    def sale(self, name, number="", plan="Van", day="2026-12-24", mode="Sale", **more):
        line = {"name": name + "-1", "idx": 1, "item_code": "SOFA", "qty": 1, "custom_fulfillment_option": plan, "target_warehouse": None}
        self.put("POS Invoice", name, **{**dict(docstatus=1, is_return=0, transaction_mode=mode, posting_date="2026-12-21", set_warehouse="Main", custom_pos_recall_reference=None,
                 return_against=None, customer_name="Asha Rao", custom_phone_no="+254700", items=[line],
                 plans=[{"row_no": 1, "delivery_date": day, "fulfillment_plan": plan}] if plan else [],
                 details=[{"sale_attribute": slots.DETAIL, "attribute_value": "Thu 24 Dec, 09:00 to 13:00 · " + number}] if number else []), **more})

    # ── the record API ──
    @staticmethod
    def _fits(row, f):
        name, op, want = f
        have = row.get(name)
        if op == "is":
            return bool(have) == (want == "set")
        if op in ("in", "not in"):
            return (have in want) == (op == "in")
        if op in ("=", "!="):
            return (have in (None, "") and want in (None, "", 0) or have == want) == (op == "=")
        return have is not None and (str(have) >= str(want) if op == ">=" else str(have) <= str(want) if op == "<=" else str(have) < str(want))

    def rows(self, dt, fields, filters, limit=500, order_by="", group_by="", or_filters=()):
        self.reads += 1
        if dt not in self.db:
            raise app.TenantError(f"GET {dt}", 404, "DoesNotExistError")
        line = json.dumps([fields, filters])
        assert len(line) < 3000, "the request line is too long for a customer's site"
        self.asked |= {(dt, x) for x in fields}
        children = {m for x in fields for m in re.findall(r"`tab([^`]+)`", x)} | {f[0] for f in filters if len(f) == 4}
        assert len(children) <= 1, "two child tables in one read"
        out = []
        for doc in list(self.db[dt].values()):
            if not all(self._fits(doc, f) for f in filters if len(f) == 3) or (or_filters and not any(self._fits(doc, f) for f in or_filters)):
                continue
            kids = [k for k in doc.get(CHILD[next(iter(children))], [])] if children else [None]
            for kid in kids:
                if kid is not None and not all(self._fits(kid, f[1:]) for f in filters if len(f) == 4):
                    continue
                row = {}
                for x in fields:
                    m = re.match(r"`tab[^`]+`\.(\w+)(?: as (\w+))?$", x)
                    row[(m[2] or m[1]) if m else x] = (kid.get(m[1]) if m else doc.get(x))
                out.append(row)
        if group_by:
            keys, seen = [k.strip() for k in group_by.split(",")], {}
            for r in out:
                k = tuple(r[x] for x in keys)
                seen.setdefault(k, dict(zip(keys, k), n=0))["n"] += 1
            out = list(seen.values())
        self.heard += out
        return out[:limit] if limit else out

    def either(self, dt, fields, filters, or_filters):
        return self.rows(dt, fields, filters, limit=0, or_filters=or_filters)

    def doc(self, dt, name):
        assert dt == "System Settings", "a record read whole"
        return {"time_zone": "UTC"}

    def insert(self, dt, body):
        if self.before_count and dt == slots.SLOT:          # another till, in the same moment, one number ahead
            first, self.before_count = self.before_count, None
            first()
        self.n += 1
        name = self.put(dt, f"DS-{self.n:05d}", **{"not_needed": 0, "why": "", **body})
        self.fetch(self.db[dt][name])
        self.heard.append(dict(self.db[dt][name]))
        return dict(self.db[dt][name])

    def save(self, dt, changes):
        failed = [n for n in changes if n in self.refuse]
        for n, f in changes.items():
            if n in failed:
                continue
            self.db[dt][n].update(f, modified=self.clock)
            self.fetch(self.db[dt][n])
        return failed

    def fetch(self, rec):
        """What the site itself writes on a slot from its sale, at each save."""
        if rec.get("till_sale") and not rec.get("customer_name"):
            s = self.db["POS Invoice"][rec["till_sale"]]
            rec.update(customer_name=s["customer_name"], phone=s["custom_phone_no"])

    def answer(self, nonce, result, secret, now):
        self.answers.append((nonce, result, secret))
        return self.status


class Base(unittest.TestCase):
    def setUp(self):
        dlv.use_prefix("PP DLV")
        self.now = NOW
        self.site = Site()
        self.svc = self.service(self.site)
        self.site.plan()

    def service(self, site):
        svc = app.Service({"IVN_SHOP_URL": "https://chain.example.com", "IVN_SHOP_KEY": "k:s", "IVN_TODAY_SECRET": "t", "IVN_SLOT_SECRET": SECRET}, tenant=site, now=lambda: self.now)
        self.site_of = "chain.example.com"
        return svc

    def call(self, verb, ctx=None, code=200, **body):
        got, raw, _ = self.svc.handle("POST", f"/dlv/api/{verb}", {}, json.dumps(dict(body, ctx=ctx or context())).encode())
        self.assertEqual(got, code, raw)
        return json.loads(raw)

    def book(self, day="2026-12-24", window="DW-1", **k):
        return self.call("slot-book", context(**k), day=day, window=window, tz="UTC")

    def run_pass(self, svc=None, site=None):
        return (svc or self.svc).pass_site(site or self.site, self.site_of)

    def slot(self, name):
        return self.site.db[slots.SLOT][name]


class PageTest(Base):
    def test_only_a_context_the_site_signed_and_in_time(self):
        self.site.window()
        self.assertEqual(self.call("slot-days", context(secret="nope"))["state"], "unknown")
        self.assertEqual(self.call("slot-days", context(now=NOW - 2000))["state"], "late")
        self.assertEqual(self.call("slot-days", context())["state"], "ok")

    def test_every_window_full_or_no_answer_says_what_to_do(self):
        self.site.window(n=1)
        for i in range(slots.AHEAD_DAYS + 1):
            self.site.put(slots.SLOT, f"DS-{900 + i:05d}", day=(datetime.date(2026, 12, 21) + datetime.timedelta(days=i)).isoformat(), window="DW-1", store="Main", status="Booked", not_needed=0)
        self.assertEqual(self.call("slot-days", tz="UTC")["why"], app.NO_PLACE)
        self.site.either = lambda *a: (_ for _ in ()).throw(app.TenantError("GET -> TimeoutError"))
        for verb, words in (("slot-days", "Close this page and press Delivery slot again."), ("slot-book", "Tap the window again.")):
            self.assertTrue(self.call(verb, code=503, day="2026-12-24", window="DW-1")["why"].endswith(words))

    def test_a_service_with_no_secret_for_the_page_refuses_every_context(self):
        svc = app.Service({"IVN_SHOP_URL": "https://chain.example.com", "IVN_SHOP_KEY": "k:s", "IVN_TODAY_SECRET": "t"}, tenant=self.site, now=lambda: NOW)
        self.assertEqual(json.loads(svc.handle("POST", "/dlv/api/slot-days", {}, json.dumps({"ctx": context(secret="")}).encode())[1])["state"], "unknown")

    def test_a_store_with_no_window_is_told_whom_to_ask(self):
        self.assertEqual(self.call("slot-days"), {**self.call("slot-days"), "state": "none", "why": app.NO_WINDOWS})

    def test_the_first_day_with_a_place_a_week_at_a_time(self):
        self.site.window(n=1)
        self.site.put(slots.SLOT, "DS-00900", day="2026-12-22", window="DW-1", store="Main", status="Booked", not_needed=0)
        a = self.call("slot-days", tz="UTC")
        self.assertEqual((a["days"][0]["day"], len(a["days"]), a["later"], a["say"]), ("2026-12-23", 7, "2026-12-30", ""))
        self.assertEqual(self.call("slot-days", tz="UTC", **{"from": a["later"]})["days"][0]["day"], "2026-12-30")

    def test_the_page_opens_on_the_day_the_cashier_planned(self):
        self.site.window(n=1)
        a = self.call("slot-days", context(dates=["2026-12-29", "2026-12-28"]), tz="UTC")
        self.assertEqual((a["days"][0]["day"], a["say"], a["earlier"]), ("2026-12-28", "", "2026-12-21"))
        self.site.put(slots.SLOT, "DS-00900", day="2026-12-28", window="DW-1", store="Main", status="Booked", not_needed=0)
        a = self.call("slot-days", context(dates=["2026-12-28"]), tz="UTC")
        self.assertEqual((a["days"][0]["day"], a["say"]), ("2026-12-29", "Mon 28 Dec cannot be booked."))

    def test_until_when_goes_by_the_tills_own_clock(self):
        self.site.window()
        self.now = NOW + 4.5 * 3600                          # 14:30 at the site, 16:30 at a till two hours ahead
        self.assertEqual(self.call("slot-days", context(now=self.now), tz="UTC")["days"][0]["day"], "2026-12-22")
        self.assertEqual(self.call("slot-days", context(now=self.now), tz="Africa/Cairo")["days"][0]["day"], "2026-12-23")


class BookTest(Base):
    def test_a_tap_holds_the_window_and_answers_the_till_both_ways(self):
        self.site.window()
        self.assertEqual(self.book()["state"], "held")
        s = self.slot("DS-00001")
        self.assertEqual((s["status"], s["held_until"], s["day"], s["store"], s["sale_ref"]), ("Held", "2026-12-21 12:00:00", "2026-12-24", "Main", "ref-1"))
        nonce, result, secret = self.site.answers[0]
        self.assertEqual((nonce, secret, result["sale_attributes"]), ("n" * 32, SECRET, [{"sale_attribute": "Booked delivery", "attribute_value": "Thu 24 Dec, 09:00 to 13:00 · DS-00001"}]))
        self.assertIn("Now set the delivery date to Thu 24 Dec", result["message"]["body"])

    def test_the_last_place_two_tills_at_once(self):
        self.site.window(n=1)
        other = context(ref="ref-2")
        self.site.before_count = lambda: self.assertEqual(self.call("slot-book", other, day="2026-12-24", window="DW-1", tz="UTC")["state"], "held")
        a = self.book()
        self.assertEqual((a["state"], a["why"]), ("refused", app.JUST_FILLED))
        self.assertEqual([(s["sale_ref"], s["status"]) for s in self.site.db[slots.SLOT].values()], [("ref-2", "Held"), ("ref-1", "Freed")])
        self.assertEqual(len(self.site.answers), 1)

    def test_two_stores_fill_one_depots_window(self):
        self.site.window(store=None, every=1, n=1)
        self.assertEqual(self.book(ref="a")["state"], "held")
        far = context(ref="b", store="Second")
        self.assertEqual(self.call("slot-days", far, tz="UTC", **{"from": "2026-12-24"})["days"][0]["windows"][0]["left"], 0)
        self.assertEqual(self.call("slot-book", far, day="2026-12-24", window="DW-1", tz="UTC")["why"], app.JUST_FILLED)

    def test_a_second_press_on_the_same_sale_moves_its_hold(self):
        self.site.window(n=1)
        self.book()
        self.assertEqual(self.book()["state"], "held")       # the same window, full only by its own first hold
        self.assertEqual((self.slot("DS-00001")["status"], self.slot("DS-00002")["status"]), ("Freed", "Held"))

    def test_when_the_till_does_not_take_the_answer_the_slot_is_freed_and_the_first_one_kept(self):
        self.site.window()
        self.book()
        self.site.status = 0
        a = self.book(day="2026-12-25")
        self.assertEqual((a["state"], a["why"]), ("refused", app.NOT_ADDED))
        self.assertEqual((self.slot("DS-00001")["status"], self.slot("DS-00002")["status"]), ("Held", "Freed"))

    def test_an_answer_the_till_already_has_closes_the_page(self):
        self.site.window()
        self.book()
        self.site.status = 409                               # the page had not heard, and the cashier tapped again
        self.assertEqual(self.book()["state"], "held")
        self.assertEqual((self.slot("DS-00001")["status"], self.slot("DS-00002")["status"]), ("Held", "Freed"))

    def test_a_window_past_its_time_closed_or_another_stores_is_refused_before_anything_is_written(self):
        self.site.window()
        self.site.window("DW-2", "Other")
        self.site.put(slots.CHANGED, "DD-1", day="2026-12-25", every_store=1, store=None, places=0)
        for day, w in (("2026-12-21", "DW-1"), ("2026-12-25", "DW-1"), ("2026-12-24", "DW-2"), ("2026-12-24", "DW-9")):
            self.assertEqual(self.book(day=day, window=w)["state"], "refused", (day, w))
        self.assertEqual(self.site.db[slots.SLOT], {})


class PassTest(Base):
    def test_a_retailer_with_no_window_costs_one_read_and_a_site_not_updated_yet_is_left_alone(self):
        self.site.reads = 0
        self.assertEqual((self.run_pass()["state"], self.site.reads), ("no_windows", 1))
        old = Site(slots_on=False)
        self.assertEqual(self.run_pass(self.service(old), old), {"state": "no_slots", "status": 404})

    def test_one_day_of_a_store(self):
        self.site.window()
        self.site.sale("OLD", day="2026-12-28", modified="2026-12-10 10:00:00", posting_date="2026-12-10")       # sold before the slots began
        for ref, day in (("a", "2026-12-24"), ("b", "2026-12-24"), ("c", "2026-12-25")):
            self.book(ref=ref, day=day)
        self.site.sale("S1", "DS-00001")
        self.site.sale("S2", "DS-00003", plan="")                                                              # Order & delivery forgotten
        out = self.run_pass()
        self.assertEqual((out["made"], out["failed"]), (1, 0))
        self.assertEqual([(s["status"], s["why"], s.get("till_sale")) for s in self.site.db[slots.SLOT].values()],
                         [("Booked", "", "S1"), ("Held", "", None), ("Booked", "No delivery planned on the sale", "S2"), ("No slot", "No slot", "OLD")])
        self.assertEqual((self.slot("DS-00004")["day"], self.slot("DS-00004")["customer_name"]), ("2026-12-28", "Asha Rao"))
        again = self.run_pass()
        self.assertEqual((again["made"], again["changed"]), (0, 0))                                            # nothing changed: nothing written
        self.now = NOW + 3 * 3600                                                                              # three hours later: the forgotten one stays
        self.run_pass()
        self.assertEqual([s["status"] for s in self.site.db[slots.SLOT].values()], ["Booked", "Freed", "Booked", "No slot"])

    def test_a_sale_parked_for_three_hours_takes_its_place_again_and_the_window_is_listed(self):
        self.site.window(n=1)
        self.book(ref="parked")
        self.now = NOW + 3 * 3600
        self.run_pass()
        self.assertEqual(self.call("slot-book", context(ref="next", now=self.now), day="2026-12-24", window="DW-1", tz="UTC")["state"], "held")
        self.site.sale("S2", "DS-00002", modified="2026-12-21 13:00:00")
        self.site.sale("S1", "DS-00001", modified="2026-12-21 13:00:00")
        self.run_pass()
        self.assertEqual([(s["status"], s["why"]) for s in self.site.db[slots.SLOT].values()], [("Booked", ""), ("Booked", "2 of 1 in this window")])
        self.slot("DS-00002").update(day="2026-12-26")                                                        # the planner moves one: the other is right again
        self.run_pass()
        self.assertEqual([s["why"] for s in self.site.db[slots.SLOT].values()], ["", ""])

    def test_a_delivery_that_became_a_collection_is_found_though_the_sale_keeps_its_date_of_change(self):
        self.site.window()
        self.site.plan("Pickup", "Store Pickup")
        self.book(day="2026-12-22")
        self.site.sale("S1", "DS-00001", day="2026-12-22")
        self.run_pass()
        self.site.db["POS Invoice"]["S1"]["modified"] = self.slot("DS-00001")["modified"] = "2026-12-01 10:00:00"      # untouched by the change of plan
        self.site.db["POS Invoice"]["S1"]["items"][0]["custom_fulfillment_option"] = "Pickup"
        self.site.db["POS Invoice"]["S1"]["plans"][0]["fulfillment_plan"] = "Pickup"
        self.run_pass()
        self.assertEqual(self.slot("DS-00001")["status"], "Freed")

    def test_the_night_reads_every_delivery_still_to_come(self):
        self.site.window()
        self.site.sale("S1")
        self.run_pass()                                      # the first pass of all reads them too
        self.site.sale("S9", day="2026-12-30", modified="2026-12-01 10:00:00", posting_date="2026-12-01")
        self.assertEqual(self.run_pass()["made"], 0)
        self.now = NOW + 17 * 3600                           # 03:00 at the site
        self.assertEqual(self.run_pass()["made"], 1)

    def test_windows_typed_store_by_store_are_each_met_at_once(self):
        self.site.window()
        self.site.sale("S1")
        self.run_pass()
        self.site.sale("S2", day="2026-12-30", set_warehouse="Second", modified="2026-12-01 10:00:00", posting_date="2026-12-01")
        self.assertEqual(self.run_pass()["made"], 0)
        self.site.window("DW-2", "Second", modified="2026-12-21 09:50:00")          # the second store's, typed half an hour after the first's
        self.assertEqual(self.run_pass()["made"], 1)

    def test_an_order_of_last_week_cancelled_today_frees_its_place_today(self):
        self.site.window()
        self.site.sale("O1", mode="Order", day="2026-12-28", modified="2026-12-14 10:00:00", posting_date="2026-12-14")
        self.site.put(slots.SLOT, "DS-00500", day="2026-12-28", window="DW-1", store="Main", status="Booked", not_needed=0, why="", till_sale="O1", first_day="2026-12-28", sale_day="2026-12-28",
                      modified="2026-12-14 10:00:00")
        self.assertEqual(self.run_pass()["changed"], 0)
        self.site.sale("R1", plan="", is_return=1, transaction_mode="Sale Return", return_against="O1")
        self.site.db["POS Invoice"]["R1"]["items"][0]["qty"] = -1
        self.run_pass()
        self.assertEqual(self.slot("DS-00500")["status"], "Freed")

    def test_a_reason_goes_once_the_day_is_past(self):
        self.site.window()
        self.site.sale("S1")
        self.run_pass()
        self.assertEqual(self.slot("DS-00001")["why"], "No slot")
        self.now = NOW + 4 * 86400
        self.run_pass()
        self.assertEqual(self.slot("DS-00001")["why"], "")

    def test_a_layaway_is_left_out(self):
        self.site.window()
        self.site.sale("O1", mode="Order")
        self.site.put("Retail Layaway Plan", "L1", order_invoice="O1")
        self.assertEqual(self.run_pass()["made"], 0)

    def test_a_replaced_order_is_followed_even_when_only_the_old_one_is_met(self):
        self.site.window()
        self.site.put(slots.SLOT, "DS-00500", day="2026-12-22", window="DW-1", store="Main", status="Booked", not_needed=0, why="", till_sale="O1", first_day="2026-12-22")
        self.site.sale("O1", mode="Order", day="2026-12-22", modified="2026-12-01 10:00:00", posting_date="2026-12-01")
        self.site.sale("O2", mode="Order", day="2026-12-22", custom_pos_recall_reference="O1", modified="2026-12-01 11:00:00", posting_date="2026-12-01")
        self.assertEqual(self.run_pass()["made"], 0)
        self.assertEqual(self.slot("DS-00500")["till_sale"], "O2")

    def test_one_slot_the_site_refuses_never_stops_the_others(self):
        self.site.window()
        for ref in ("a", "b"):
            self.book(ref=ref)
        self.site.sale("S1", "DS-00001")
        self.site.sale("S2", "DS-00002")
        self.site.refuse = {"DS-00001"}
        self.assertEqual(self.run_pass()["failed"], 1)
        self.assertEqual(self.slot("DS-00002")["status"], "Booked")

    def test_no_customer_is_asked_for_or_heard(self):
        self.test_one_day_of_a_store()
        self.assertEqual([x for x in self.site.asked for p in PERSONAL if p in x[1] and "discount" not in x[1]], [])
        self.assertNotIn("Asha", json.dumps(self.site.heard, default=str))

    def test_a_slot_that_takes_another_sale_has_the_customers_fields_fetched_again(self):
        self.site.window()
        self.site.sale("O1", mode="Order")
        self.run_pass()
        self.site.sale("O2", mode="Order", custom_pos_recall_reference="O1", customer_name="Ben Otieno")
        self.run_pass()
        self.assertEqual((self.slot("DS-00001")["till_sale"], self.slot("DS-00001")["customer_name"]), ("O2", "Ben Otieno"))

    def test_the_schedule_runs_one_pass(self):
        app._KEPT["svc"] = self.svc
        try:
            self.assertEqual(app.lambda_handler({"ivn_schedule": "pass"}), {"schedule": "pass", "shops": 1})
        finally:
            app._KEPT.clear()


class ServedTest(Base):
    def test_the_tills_page_and_its_files(self):
        for path in ("/dlv/slot/", "/dlv/slot/slot.js", "/dlv/slot/slot.css", "/dlv/slot/ivn-kit.js"):
            self.assertEqual(self.svc.handle("GET", path, {}, b"")[0], 200, path)
        self.assertEqual(self.svc.handle("GET", "/dlv/slot/page.js", {}, b"")[0], 404)


if __name__ == "__main__":
    unittest.main()
