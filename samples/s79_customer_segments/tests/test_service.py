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
        sales = [c for c in self.shop.calls if c[0] == "rows" and c[1] == "POS Invoice" and c[3]]
        self.assertEqual(len(sales), 4)
        for c in sales:
            self.assertIn(["customer", "not in", ["Cash D", "Walk-in", "Walk-in B"]], c[2])
            self.assertIn(["docstatus", "=", 1], c[2])
        since = sorted(f[2] for c in sales for f in c[2] if f[0] == "posting_date")
        self.assertEqual(since, ["2025-12-16", "2025-12-16", "2026-09-17", "2026-09-17"])
        before = len(self.shop.writes)
        self.shop.calls.clear()
        self.run_pass()
        self.assertFalse([w for w in self.shop.writes[before:] if w[1] == seg.ACTIVITY])
        self.assertFalse([c for c in self.shop.calls if c[0] == "rows" and c[1] == "POS Invoice"])

    def test_a_stores_own_walk_in_customer_is_left_out_and_one_already_on_a_list_leaves_it_paused_too(self):
        s = self.shop
        s.customer("Cash D")
        s.sale("D-1", "Cash D", "2026-12-09", 70.0, till="Till D")
        s.sale("D-2", "C3", "2026-12-09", 40.0, till="Till D")          # a named customer at the same store
        s.no_warehouse_right = True                                       # not updated yet: as before
        active, paused = s.segment("Everyone"), s.segment("Kept")
        self.run_pass()
        self.assertEqual(s.members(active), ["C1", "C2", "C3", "Cash D"])
        s.records[paused]["workflow_state"] = seg.PAUSED
        s.no_warehouse_right = False
        self.next_night()
        self.assertEqual(sorted(s.activity()), ["C1", "C2", "C3"])
        self.assertEqual((s.members(active), s.members(paused)), (["C1", "C2", "C3"], ["C1", "C2", "C3"]))
        self.assertEqual((s.records[paused]["size_now"], s.records[active]["size_now"]), (3, 3))       # what each list says it holds
        self.assertEqual(s.activity()["C3"]["visits_90"], 1)
        asked = [c for c in s.calls if c[1] == "Warehouse"]
        self.assertEqual([c[2] for c in asked], [[["custom_cash_customer", "is", "set"]]] * 2)

    def test_an_activity_that_could_not_be_deleted_is_asked_for_again_at_the_next_pass(self):
        s = self.shop
        active = s.segment("Everyone")
        self.run_pass()
        s.customers["C2"]["disabled"] = 1                                   # the till's erase
        row = s.activity()["C2"]["name"]
        s.refuse.add(row)
        self.assertEqual(self.next_night()["night"], "1 still to write")
        s.refuse.clear()
        self.assertEqual(self.run_pass()["night"], "done")
        self.assertEqual((sorted(s.activity()), s.members(active)), (["C1", "C3"], ["C1", "C3"]))

    def test_a_warehouse_read_that_fails_stops_the_night_and_never_reads_as_no_walk_in(self):
        rows = self.shop.rows

        def slow(doctype, *a, **k):
            if doctype == "Warehouse":
                raise app.TenantError("GET Warehouse -> TimeoutError")
            return rows(doctype, *a, **k)
        self.shop.rows = slow
        self.assertIn("error", self.run_pass())
        self.assertEqual((self.shop.activity(), self.shop.settings["worked_out_on"]), ({}, None))

    def test_an_order_cancelled_whole_is_no_visit_and_gives_back_the_last_visit_before_it(self):
        s = self.shop
        often = s.segment("Often", by_visits=1, visits_period="365 days", visits_min=4)
        s.sale("O1", "C2", "2026-12-14", 90.0, till="Till B", mode="Order")
        s.customer("C4"), s.customer("C5")
        s.sale("O4", "C4", "2026-12-14", 60.0, mode="Order")                  # C4 never bought anything else
        s.sale("S5", "C5", "2025-11-01", 20.0)                                # C5's last sale is over a year old
        s.sale("O5", "C5", "2026-12-14", 60.0, mode="Order")
        s.sale("O3", "C3", "2026-12-14", 100.0, mode="Order")
        self.run_pass()
        act = s.activity()
        self.assertEqual([(act[c]["visits_90"], act[c]["last_visit"]) for c in ("C2", "C4", "C5", "C3")],
                         [(4, "2026-12-14"), (1, "2026-12-14"), (1, "2026-12-14"), (1, "2026-12-14")])
        self.assertEqual(s.members(often), ["C1", "C2"])
        s.cancel("X1", "O1", "2026-12-15", 90.0)
        s.cancel("X4", "O4", "2026-12-15", 60.0)
        s.cancel("X5", "O5", "2026-12-15", 60.0)
        s.cancel("X3", "O3", "2026-12-15", 40.0)                              # in part: 60.00 of it was handed over
        self.next_night()
        act = s.activity()
        self.assertEqual({k: act["C2"][k] for k in ("visits_90", "visits_365", "spend_90", "last_visit", "home_store")},
                         {"visits_90": 3, "visits_365": 3, "spend_90": 80.0, "last_visit": "2026-12-01", "home_store": "Store A"})
        self.assertNotIn("C4", act)                                           # the order was all there was
        self.assertEqual((act["C5"]["visits_365"], act["C5"]["spend_365"], act["C5"]["last_visit"]), (0, 0, "2025-11-01"))
        self.assertEqual((act["C3"]["visits_90"], act["C3"]["spend_90"], act["C3"]["last_visit"]), (1, 60.0, "2026-12-14"))
        self.assertEqual(s.members(often), ["C1"])
        before = len(s.writes)
        self.next_night()
        self.assertEqual([w for w in s.writes[before:] if w[1] == seg.ACTIVITY], [])

    def test_an_order_changed_and_then_cancelled_is_no_visit_either(self):
        s = self.shop
        s.sale("O1", "C2", "2026-12-14", 90.0, mode="Order")
        s.sale("O2", "C2", "2026-12-15", 120.0, mode="Order", changes="O1")
        s.cancel("X2", "O2", "2026-12-15", 120.0)
        self.run_pass()
        act = s.activity()["C2"]
        self.assertEqual((act["visits_90"], act["spend_90"], act["last_visit"]), (3, 80.0, "2026-12-01"))

    def test_an_order_with_a_line_cancelled_and_then_changed_counts_at_its_last_value(self):
        s = self.shop
        s.sale("O1", "C2", "2026-12-14", 100.0, mode="Order")
        s.cancel("X1", "O1", "2026-12-14", 40.0)                              # one line, in Desk
        s.sale("O2", "C2", "2026-12-15", 60.0, mode="Order", changes="O1")
        self.run_pass()
        act = s.activity()["C2"]
        self.assertEqual((act["visits_90"], act["spend_90"], act["last_visit"]), (4, 140.0, "2026-12-15"))

    def test_an_order_from_before_the_period_and_cancelled_in_it_takes_nothing_off_the_period(self):
        s = self.shop
        s.sale("O1", "C2", "2026-09-10", 90.0, mode="Order")                  # 97 days ago; cancelled 50 days ago
        s.cancel("X1", "O1", "2026-10-27", 90.0)
        self.run_pass()
        act = s.activity()["C2"]
        self.assertEqual((act["visits_90"], act["spend_90"], act["visits_365"], act["spend_365"]), (3, 80.0, 3, 80.0))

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

    def next_night(self):
        self.shop.settings["worked_out_on"] = "2026-12-15"
        return self.run_pass()

    def consent_list(self, name="Offers", state=None):
        """An Active segment on a consent condition with C1, C2 and C3 its members, then moved to ``state``."""
        s = self.shop.segment(name, consent_purpose="Offers and news", consent_channel="SMS")
        for c in ("C1", "C2", "C3"):
            self.shop.consent(c, "SMS")
        self.run_pass()
        self.assertEqual(self.shop.members(s), ["C1", "C2", "C3"])
        self.shop.records[s]["workflow_state"] = state or seg.PAUSED
        return s

    def test_a_paused_list_drops_a_customer_who_withdrew_consent_at_the_nights_pass_and_keeps_every_other(self):
        s, plain = self.consent_list(), self.shop.segment("No condition")
        self.run_pass()
        self.shop.records[plain]["workflow_state"] = seg.PAUSED
        self.shop.records[s].update(by_visits=1, visits_min=99)      # no other change of the rule moves a paused list
        self.shop.consent("C2", "SMS", "Withdrawn", modified="2026-12-02 00:00:00")
        self.shop.consent("C1", "Email", "Withdrawn", modified="2026-12-02 00:00:00")      # another channel's
        self.run_pass()                                              # the same day: a paused list is not read
        self.assertEqual(self.shop.members(s), ["C1", "C2", "C3"])
        self.next_night()
        self.assertEqual(self.shop.members(s), ["C1", "C3"])
        self.assertEqual((self.shop.records[s]["size_now"], self.shop.records[s]["note"]), (2, ""))
        self.assertEqual(self.shop.members(plain), ["C1", "C2", "C3"])
        before = len([w for w in self.shop.writes if w[1] in (seg.MEMBER, seg.SEGMENT)])
        self.next_night()                                            # nothing withdrawn since: nothing written
        self.assertEqual(len([w for w in self.shop.writes if w[1] in (seg.MEMBER, seg.SEGMENT)]), before)

    def test_a_paused_list_whose_consent_cannot_be_read_is_left_and_says_so_until_it_can(self):
        s = self.consent_list()
        self.shop.consent("C2", "SMS", "Withdrawn", modified="2026-12-02 00:00:00")
        self.shop.consent_missing = True
        self.assertEqual(self.next_night()["night"], "done")
        self.assertEqual(self.shop.members(s), ["C1", "C2", "C3"])
        self.assertIn("Consent could not be read (403)", self.shop.records[s]["note"])
        self.shop.consent_missing = False
        self.next_night()
        self.assertEqual((self.shop.members(s), self.shop.records[s]["note"]), (["C1", "C3"], ""))

    def test_a_slow_answer_from_consent_is_asked_again_at_the_next_pass_not_the_next_night(self):
        s = self.consent_list()
        self.shop.consent("C2", "SMS", "Withdrawn", modified="2026-12-02 00:00:00")
        self.shop.consent_slow = True
        self.assertEqual(self.next_night()["night"], "1 still to write")
        self.assertEqual((self.shop.members(s), self.shop.records[s]["note"]), (["C1", "C2", "C3"], ""))
        self.shop.consent_slow = False
        self.run_pass()                                              # an hour later, the same day
        self.assertEqual((self.shop.members(s), self.shop.settings["worked_out_on"]), (["C1", "C3"], "2026-12-16"))

    def test_a_member_the_site_will_not_delete_is_said_on_the_segment(self):
        s = self.consent_list()
        self.shop.consent("C2", "SMS", "Withdrawn", modified="2026-12-02 00:00:00")
        stuck = next(n for n, r in self.shop.records.items() if r["_dt"] == seg.MEMBER and r["customer"] == "C2")
        self.shop.refuse.add(stuck)
        self.next_night()
        self.assertIn("could not be taken off", self.shop.records[s]["note"])
        self.shop.refuse.clear()
        self.next_night()
        self.assertEqual((self.shop.members(s), self.shop.records[s]["note"]), (["C1", "C3"], ""))

    def test_a_paused_list_follows_the_channel_it_names_and_two_lists_of_one_purpose_ask_consent_once(self):
        s, t = self.consent_list(), self.consent_list("Offers again")
        self.shop.consent("C1", "Email")
        for x in (s, t):
            self.shop.records[x]["consent_channel"] = "Email"        # reused for another channel while it is paused
        self.shop.calls.clear()
        self.next_night()
        self.assertEqual((self.shop.members(s), self.shop.members(t)), (["C1"], ["C1"]))
        self.assertEqual(len([c for c in self.shop.calls if c[0] == "rows" and c[1].endswith(" Consent")]), 1)

    def test_a_paused_list_of_a_purpose_that_needs_no_consent_keeps_everyone(self):
        s = self.shop.segment("Service", consent_purpose="Service messages", consent_channel="SMS")
        self.run_pass()
        self.shop.records[s]["workflow_state"] = seg.PAUSED
        self.next_night()
        self.assertEqual(self.shop.members(s), ["C1", "C2", "C3"])

    def test_an_erased_customer_and_a_withdrawn_one_leave_a_paused_list_in_one_night(self):
        s = self.consent_list()
        self.shop.customers["C1"]["disabled"] = 1
        self.shop.consent("C1", "SMS", "Withdrawn", modified="2026-12-02 00:00:00")
        self.shop.consent("C2", "SMS", "Withdrawn", modified="2026-12-02 00:00:00")
        out = self.next_night()
        self.assertEqual((self.shop.members(s), out["failed"], self.shop.records[s]["size_now"]), (["C3"], 0, 1))

    def test_a_member_withdrawn_and_changed_the_same_day_is_deleted_and_not_saved(self):
        s = self.consent_list()
        self.shop.consent("C2", "SMS", "Withdrawn", modified="2026-12-02 00:00:00")
        self.shop.customers["C2"]["modified"] = "2026-12-16 09:00:00"
        out = self.next_night()
        self.assertEqual((self.shop.members(s), out["failed"], out["members_changed"]), (["C1", "C3"], 0, 0))

    def test_a_night_out_of_time_leaves_the_withdrawn_for_the_next_pass(self):
        s = self.consent_list()
        self.shop.consent("C2", "SMS", "Withdrawn", modified="2026-12-02 00:00:00")
        self.shop.settings["worked_out_on"] = "2026-12-15"
        ticks = iter(range(0, 10_000, 200))
        service(self.shop, NOW, clock=lambda: next(ticks)).pass_all(150)      # no time for one write
        self.assertEqual((self.shop.members(s), self.shop.settings["worked_out_on"]), (["C1", "C2", "C3"], "2026-12-15"))
        self.run_pass()
        self.assertEqual((self.shop.members(s), self.shop.settings["worked_out_on"]), (["C1", "C3"], "2026-12-16"))

    def test_a_step_the_retailer_added_makes_no_member_before_active_and_keeps_the_list_after_it(self):
        before = self.shop.segment("Waiting for a yes", state="Head office checked")
        s = self.consent_list(state="Sent to the agency")
        self.shop.consent("C2", "SMS", "Withdrawn", modified="2026-12-02 00:00:00")
        self.next_night()
        self.assertEqual(self.shop.members(before), [])
        self.assertEqual(self.shop.members(s), ["C1", "C3"])         # kept as a paused list is
        self.shop.records[before]["workflow_state"] = seg.ACTIVE
        self.run_pass()
        self.assertEqual(self.shop.members(before), ["C1", "C2", "C3"])
        self.shop.records[s]["workflow_state"] = seg.DRAFT
        self.run_pass()
        self.assertEqual(self.shop.members(s), [])

    def test_a_consent_purpose_needs_its_channel_and_one_needing_no_consent_takes_everyone(self):
        s = self.shop.segment("Any channel", consent_purpose="Offers and news")
        t = self.shop.segment("Service", consent_purpose="Service messages", consent_channel="SMS")
        self.shop.consent("C1", "SMS")
        self.run_pass()
        self.assertEqual(self.shop.members(s), [])
        self.assertIn("Name the channel", self.shop.records[s]["note"])
        self.assertEqual(self.shop.members(t), ["C1", "C2", "C3"])
        self.assertFalse([c for c in self.shop.calls if c[0] == "rows" and c[1].endswith(" Consent")])

    def test_an_order_changed_twice_is_one_visit_at_its_last_value_and_one_made_from_a_quotation_counts(self):
        s = self.shop
        for c in ("C6", "C7"):
            s.customer(c)
        s.sale("O1", "C6", "2026-08-01", 100.0, mode="Order")                                   # before the 90 days
        s.sale("O2", "C6", "2026-12-10", 130.0, till="Till B", mode="Order", changes="O1")
        s.sale("O3", "C6", "2026-12-11", 120.0, till="Till B", mode="Order", changes="O2")
        s.sale("O4", "C6", "2026-12-01", 40.0, mode="Order")                                    # an order nobody changed
        s.sale("D4", "C6", "2026-12-02", 40.0, mode="Delivery", changes="O4")                   # its hand-over names it too
        s.sale("QT-1", "C7", "2026-12-09", 75.0, mode="Quote")
        s.sale("O5", "C7", "2026-12-12", 75.0, mode="Order", changes="QT-1")
        self.run_pass()
        got = {c: {k: s.activity()[c][k] for k in ("visits_90", "visits_365", "spend_90", "spend_365", "last_visit", "home_store")}
               for c in ("C6", "C7")}
        self.assertEqual(got["C6"], {"visits_90": 2, "visits_365": 2, "spend_90": 160.0, "spend_365": 160.0,
                                     "last_visit": "2026-12-11", "home_store": "Store B"})
        self.assertEqual((got["C7"]["visits_365"], got["C7"]["spend_365"]), (1, 75.0))

    def test_a_changed_order_leaves_its_first_store_when_the_change_was_booked_at_another(self):
        s = self.shop
        s.customer("C6")
        s.sale("O1", "C6", "2026-12-10", 100.0, till="Till B", mode="Order")
        s.sale("O2", "C6", "2026-12-10", 100.0, till="Till A", mode="Order", changes="O1")
        self.run_pass()
        self.assertEqual((s.activity()["C6"]["home_store"], s.activity()["C6"]["visits_365"]), ("Store A", 1))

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

    def test_no_request_line_is_over_what_a_site_takes(self):
        """A chain of 300 stores, each till with a walk-in customer of its own, 200 changed orders and a segment that
        names 150 stores: every read stays under 4,094 bytes and the answers are the same."""
        s, sent = self.shop, []
        s.profiles += [{"name": f"Till {i:03}", "customer": f"Walk-in customer {i:03}", "warehouse": f"Store number {i:03} — R1"}
                       for i in range(300)]
        for i in range(0, 300, 30):
            s.customer(f"Walk-in customer {i:03}")
            s.sale(f"W-{i}", f"Walk-in customer {i:03}", "2026-12-10", 9.0, till=f"Till {i:03}")
        s.customer("C6")
        for i in range(200):
            s.sale(f"ACC-PSINV-2026-{i:05}", "C6", "2026-12-10", 1.0, till="Till 007", mode="Order")
            s.sale(f"ACC-PSINV-2026-{i + 500:05}", "C6", "2026-12-11", 2.0, till="Till 007", mode="Order",
                   changes=f"ACC-PSINV-2026-{i:05}")
        door, read = app.Tenant("https://shop.example", "k", "s"), s.rows

        def rows(doctype, fields, filters, order_by="", limit=0, group_by="", start=0, named=False):
            real, got = door._data, []
            door._data = lambda m, path, body=None, query=None, kind=dict: got.append(door._url(path, query)) or []
            door.rows(doctype, fields, filters, order_by, limit, group_by, start)
            door._data = real
            sent.extend(got)
            return read(doctype, fields, filters, order_by, limit, group_by, start)
        s.rows = rows
        s.customer("C6", "مجموعة العملاء 007")
        name = s.segment("Far stores", stores=[f"Store number {i:03} — R1" for i in range(150)],
                         groups=[f"مجموعة العملاء {i:03}" for i in range(80)])
        old, app.READERS = app.READERS, 1          # one at a time: the measuring door is shared
        try:
            self.run_pass()
        finally:
            app.READERS = old
        self.assertEqual({k: s.activity()["C6"][k] for k in ("visits_365", "spend_365")}, {"visits_365": 200, "spend_365": 400.0})
        self.assertFalse([c for c in s.activity() if c.startswith("Walk-in")])
        self.assertEqual(s.members(name), ["C6"])
        self.assertTrue(self.press(press_body(name))[1]["message"]["body"].startswith("1 customer fits"))
        self.assertLess(max(len(u) - len("https://shop.example") for u in sent) + len("GET  HTTP/1.1"), 4094)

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
