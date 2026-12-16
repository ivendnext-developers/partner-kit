"""S79's service against a stand-in retailer: the night's work, an Active segment's members, Paused and Draft, consent,
erasure, the pass's time, and the Count press.

    python3 -m unittest discover -s samples/s79_customer_segments/tests -p 'test_*.py'
"""

import base64
import datetime
import hashlib
import hmac
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from standin import SECRET, Shop, app, seg, service  # noqa: E402

NOW = datetime.datetime(2026, 12, 16, 13, 0, tzinfo=datetime.timezone.utc).timestamp()


def press_body(name):
    return json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": "crm@example.com",
                                                             "records": [{"doctype": seg.SEGMENT, "name": name}]}}).encode()


def signed(raw, secret=SECRET, ts=None):
    ts = str(int(ts or time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}


class ServiceTest(unittest.TestCase):
    def setUp(self):
        seg.use_prefix("PP SEG")
        self.shop = Shop()
        s = self.shop
        for c in ("C1", "C2", "C3", "Walk-in"):
            s.customer(c)
        # C1: a regular who stopped coming 100 days ago; C2: comes every month; C3: one visit long ago, at Store B
        for i, day in enumerate(("2026-01-10", "2026-03-01", "2026-05-01", "2026-06-15", "2026-07-20", "2026-08-01",
                                 "2026-09-07")):
            s.sale(f"S1-{i}", "C1", day, 50.0)
        for i, day in enumerate(("2026-10-01", "2026-11-01", "2026-12-01")):
            s.sale(f"S2-{i}", "C2", day, 30.0)
        s.sale("S3-0", "C3", "2026-02-02", 200.0, till="Till B")
        s.sale("R1", "C2", "2026-12-02", 10.0, ret=True)
        s.sale("W1", "Walk-in", "2026-12-10", 99.0)
        s.sale("Q1", "C2", "2026-12-11", 500.0, mode="Quote")
        s.sale("D1", "C2", "2026-12-12", 500.0, docstatus=0)
        s.sale("OLD", "C3", "2025-12-01", 1000.0)      # more than a year ago
        self.svc = service(s, NOW)

    def run_pass(self, seconds=900):
        return self.svc.pass_all(seconds)[self.svc.site]

    def test_the_night_works_out_each_named_customer_and_never_the_walk_in(self):
        out = self.run_pass()
        act = self.shop.activity()
        self.assertEqual(sorted(act), ["C1", "C2", "C3"])
        self.assertEqual({k: act["C1"][k] for k in ("visits_90", "visits_365", "spend_365", "last_visit", "home_store")},
                         {"visits_90": 0, "visits_365": 7, "spend_365": 350.0, "last_visit": "2026-09-07",
                          "home_store": "Store A"})
        self.assertEqual({k: act["C2"][k] for k in ("visits_90", "visits_365", "spend_90", "spend_365")},
                         {"visits_90": 3, "visits_365": 3, "spend_90": 80.0, "spend_365": 80.0})   # the quote and the draft left out
        self.assertEqual((act["C3"]["home_store"], act["C3"]["visits_365"]), ("Store B", 1))
        self.assertEqual((out["night"], self.shop.settings["worked_out_on"], self.shop.settings["customers"]),
                         ("done", "2026-12-16", 3))

    def test_the_night_reads_its_windows_and_a_second_pass_the_same_day_writes_no_activity(self):
        self.run_pass()
        sales = [c for c in self.shop.calls if c[0] == "rows" and c[1] == "POS Invoice"]
        self.assertEqual(len(sales), 4)
        for c in sales:
            self.assertIn(["customer", "not in", ["Walk-in", "Walk-in B"]], c[2])
            self.assertIn(["docstatus", "=", 1], c[2])
        since = sorted(f[2] for c in sales for f in c[2] if f[0] == "posting_date")
        self.assertEqual(since, ["2025-12-16", "2025-12-16", "2026-09-17", "2026-09-17"])
        before = len(self.shop.writes)
        self.shop.calls.clear()
        self.run_pass()
        self.assertFalse([w for w in self.shop.writes[before:] if w[1] == seg.ACTIVITY])
        self.assertFalse([c for c in self.shop.calls if c[0] == "rows" and c[1] == "POS Invoice"])

    def test_an_active_segment_gets_its_members_within_the_pass_and_a_change_of_its_figures_moves_them(self):
        s = self.shop.segment("Lapsing regulars", by_visits=1, visits_period="365 days", visits_min=6,
                              by_last_visit=1, last_visit_min_days=60, last_visit_max_days=180)
        self.run_pass()
        self.assertEqual(self.shop.members(s), ["C1"])
        self.assertEqual(self.shop.records[s]["size_now"], 1)
        self.shop.records[s].update(visits_min=1, last_visit_min_days=0, last_visit_max_days=0)
        self.run_pass()
        self.assertEqual(self.shop.members(s), ["C1", "C2", "C3"])
        self.shop.records[s].update(home_stores=[{"store": "Store B"}])
        self.run_pass()
        self.assertEqual(self.shop.members(s), ["C3"])

    def test_a_paused_segment_keeps_its_list_and_one_back_in_draft_is_emptied(self):
        s = self.shop.segment("Everyone")
        self.run_pass()
        self.assertEqual(self.shop.members(s), ["C1", "C2", "C3"])
        self.shop.records[s].update(workflow_state=seg.PAUSED, by_visits=1, visits_min=5)
        self.run_pass()
        self.assertEqual(self.shop.members(s), ["C1", "C2", "C3"])
        self.shop.records[s]["workflow_state"] = seg.DRAFT
        self.run_pass()
        self.assertEqual((self.shop.members(s), self.shop.records[s]["size_now"]), ([], 0))

    def test_a_consent_condition_keeps_only_who_gave_it_and_an_unreadable_consent_leaves_the_members(self):
        s = self.shop.segment("Offers", consent_purpose="Offers and news", consent_channel="SMS")
        self.shop.consent("C1", "SMS")
        self.shop.consent("C2", "SMS", "Withdrawn", modified="2026-12-02 00:00:00")
        self.shop.consent("C2", "SMS", "Given", modified="2026-11-01 00:00:00")
        self.shop.consent("C3", "Email")
        self.run_pass()
        self.assertEqual(self.shop.members(s), ["C1"])
        self.shop.consent("C3", "SMS", modified="2026-12-15 00:00:00")
        self.shop.consent_missing = True
        self.run_pass()
        self.assertEqual(self.shop.members(s), ["C1"])
        self.assertIn("Consent could not be read (403)", self.shop.records[s]["note"])
        self.shop.consent_missing = False
        self.run_pass()
        self.assertEqual((self.shop.members(s), self.shop.records[s]["note"]), (["C1", "C3"], ""))

    def test_a_consent_purpose_needs_its_channel_and_one_needing_no_consent_takes_everyone(self):
        s = self.shop.segment("Any channel", consent_purpose="Offers and news")
        t = self.shop.segment("Service", consent_purpose="Service messages", consent_channel="SMS")
        self.shop.consent("C1", "SMS")
        self.run_pass()
        self.assertEqual(self.shop.members(s), [])
        self.assertIn("Name the channel", self.shop.records[s]["note"])
        self.assertEqual(self.shop.members(t), ["C1", "C2", "C3"])
        self.assertFalse([c for c in self.shop.calls if c[0] == "rows" and c[1].endswith(" Consent")])

    def test_a_fulfilment_sale_is_a_visit_as_the_engine_counts_it(self):
        self.shop.customer("C6")
        self.shop.sale("F1", "C6", "2026-12-14", 40.0, mode="FulFillment")
        self.run_pass()
        self.assertEqual((self.shop.activity()["C6"]["visits_90"], self.shop.activity()["C6"]["spend_90"]), (1, 40.0))

    def test_the_night_and_the_stamp_follow_the_sites_own_clock(self):
        self.shop.zone = "Pacific/Auckland"            # 13:00 UTC on 16 Dec is 02:00 on 17 Dec there
        s = self.shop.segment("All")
        self.run_pass()
        self.assertEqual(self.shop.settings["worked_out_on"], "2026-12-17")
        self.assertEqual(self.shop.records[s]["refreshed_at"], "2026-12-17 02:00:00")

    def test_one_member_out_and_one_in_stamps_the_segment_though_its_size_is_the_same(self):
        self.shop.customers["C1"]["customer_group"], self.shop.customers["C3"]["customer_group"] = "Gold", "Silver"
        s = self.shop.segment("Group", groups=["Gold"])
        self.run_pass()
        self.shop.records[s].update(refreshed_at="earlier", customer_groups=[{"customer_group": "Silver"}])
        self.run_pass()
        self.assertEqual((self.shop.members(s), self.shop.records[s]["size_now"]), (["C3"], 1))
        self.assertNotEqual(self.shop.records[s]["refreshed_at"], "earlier")

    def test_a_purpose_consent_does_not_have_is_said_and_the_members_left(self):
        s = self.shop.segment("Typo", consent_purpose="Ofers", consent_channel="SMS")
        self.run_pass()
        self.assertEqual(self.shop.members(s), [])
        self.assertIn("no purpose 'Ofers'", self.shop.records[s]["note"])

    def test_an_erased_customer_leaves_the_activity_and_every_list_paused_too(self):
        a, p = self.shop.segment("All"), self.shop.segment("Kept")
        self.run_pass()
        self.shop.records[p]["workflow_state"] = seg.PAUSED
        self.shop.customers["C2"]["disabled"] = 1
        self.shop.settings["worked_out_on"] = "2026-12-15"      # the next night
        self.run_pass()
        self.assertNotIn("C2", self.shop.activity())
        self.assertEqual((self.shop.members(a), self.shop.members(p)), (["C1", "C3"], ["C1", "C3"]))

    def test_a_customer_changed_since_their_member_was_saved_is_saved_again_that_night(self):
        s = self.shop.segment("All")
        self.run_pass()
        member = next(n for n, r in self.shop.records.items() if r["_dt"] == seg.MEMBER and r["customer"] == "C1")
        self.shop.customers["C1"]["modified"] = "2026-12-16 09:00:00"
        self.shop.settings["worked_out_on"] = "2026-12-15"
        self.run_pass()
        self.assertIn(("update", seg.MEMBER, member, {"customer": "C1"}), self.shop.writes)
        self.assertEqual(self.shop.members(s), ["C1", "C2", "C3"])

    def test_a_pass_out_of_time_says_what_is_left_and_the_next_carries_on(self):
        ticks = iter(range(0, 10_000, 50))
        svc = service(self.shop, NOW, clock=lambda: next(ticks))
        svc.pass_all(150)                                # until = 90: one write, then out of time
        self.assertIsNone(self.shop.settings["worked_out_on"])
        self.assertGreater(self.shop.settings["still_to_write"], 0)
        self.run_pass()
        self.assertEqual((self.shop.settings["worked_out_on"], self.shop.settings["still_to_write"]), ("2026-12-16", 0))
        self.assertEqual(sorted(self.shop.activity()), ["C1", "C2", "C3"])

    def test_a_refused_write_is_counted_and_the_pass_goes_on(self):
        s = self.shop.segment("All")
        self.run_pass()
        self.shop.records[s]["workflow_state"] = seg.DRAFT
        self.run_pass()
        self.shop.records[s]["workflow_state"] = seg.ACTIVE
        self.shop.refuse.update({s, "C2"})              # C2's member refused, and the segment's own save
        out = self.run_pass()
        self.assertEqual(self.shop.members(s), ["C1", "C3"])
        self.assertEqual(out["failed"], 1)
        self.assertNotIn("segments_marked", out)

    def test_long_reads_are_paged(self):
        old = app.PAGE
        app.PAGE = 2
        try:
            s = self.shop.segment("All")
            self.run_pass()
        finally:
            app.PAGE = old
        self.assertEqual(self.shop.members(s), ["C1", "C2", "C3"])
        self.assertEqual(len(self.shop.activity()), 3)
        self.assertTrue([c for c in self.shop.calls if c[0] == "rows" and c[4] == 2])

    # ---- Count -----------------------------------------------------------------------------------------------------

    def press(self, raw, headers=None):
        code, body, _ = self.svc.handle("POST", "/seg/count", headers or signed(raw), raw)
        return code, json.loads(body)

    def test_count_answers_how_many_fit_now(self):
        s = self.shop.segment("Lapsing regulars", state=seg.DRAFT, by_visits=1, visits_period="365 days", visits_min=6)
        self.run_pass()
        code, body = self.press(press_body(s))
        self.assertEqual((code, body["message"]["body"], body["message"]["level"]),
                         (200, "1 customer fits Lapsing regulars now. Figures as of 2026-12-16.", "success"))

    def test_count_refuses_a_press_not_signed_by_the_retailer_and_answers_the_test_call(self):
        s = self.shop.segment("All", state=seg.DRAFT)
        self.assertEqual(self.press(press_body(s), signed(press_body(s), "other"))[0], 401)
        code, body = self.press(press_body(s), dict(signed(press_body(s)), **{"X-iVendNext-Test": "1"}))
        self.assertEqual(code, 200)
        self.assertFalse([c for c in self.shop.calls if c[1] == seg.ACTIVITY])
        bad = json.dumps({"point": "desk_action/1", "context": {"v": 1, "records": [{"doctype": "Customer", "name": "C1"}]}}).encode()
        self.assertEqual(self.press(bad)[0], 400)

    def test_count_says_so_when_the_segment_is_not_saved_or_the_site_refuses(self):
        code, body = self.press(press_body("Nothing"))
        self.assertEqual((code, body["message"]["level"]), (200, "warning"))
        self.assertIn("was not found", body["message"]["body"])
        s = self.shop.segment("All", state=seg.DRAFT)
        self.shop.rows = lambda *a, **k: (_ for _ in ()).throw(app.TenantError("x", 403))
        self.assertIn("may not read", self.press(press_body(s))[1]["message"]["body"])

    def test_count_says_when_the_app_is_not_connected_or_the_site_is_slow(self):
        s = self.shop.segment("All", state=seg.DRAFT)
        svc = service(self.shop, NOW)
        svc.door = lambda *a, **k: None                  # no key handed over yet: no door for the press
        code, body, _ = svc.handle("POST", "/seg/count", signed(press_body(s)), press_body(s))
        self.assertIn("not set up yet", json.loads(body)["message"]["body"])
        self.shop.rows = lambda *a, **k: (_ for _ in ()).throw(app.TenantError("x"))
        self.assertIn("slow to answer", self.press(press_body(s))[1]["message"]["body"])

    def test_a_site_with_no_activity_yet_is_told_to_press_again(self):
        s = self.shop.segment("All", state=seg.DRAFT)
        self.assertIn("press again in an hour", self.press(press_body(s))[1]["message"]["body"])

    def test_the_library_copy_reads_its_own_names(self):
        try:
            app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s", "IVN_COUNT_SECRET": "x",
                         "SEG_PREFIX": "IVENDNEXT SEG"}, tenant=self.shop)
            self.assertEqual((seg.ACTIVITY, seg.SEGMENT, seg.MEMBER, seg.SETTINGS, seg.ACTIVE, seg.MANAGER),
                             ("IVENDNEXT SEG Activity", "IVENDNEXT SEG Segment", "IVENDNEXT SEG Member",
                              "IVENDNEXT SEG Settings", "IVENDNEXT SEG Active", "IVENDNEXT SEG Manager"))
            with self.assertRaises(SystemExit):
                app.Service({"IVN_LIBRARY_APP": "ivendnext_seg", "IVN_SHOPS_FILE": os.devnull})
        finally:
            seg.use_prefix("PP SEG")

    def test_health_and_nothing_else(self):
        self.assertEqual(self.svc.handle("GET", "/health", {}, b"")[0], 200)
        self.assertEqual(self.svc.handle("GET", "/", {}, b"")[0], 404)
        self.assertEqual(self.svc.handle("POST", "/seg/other", {}, b"")[0], 404)


if __name__ == "__main__":
    unittest.main()
