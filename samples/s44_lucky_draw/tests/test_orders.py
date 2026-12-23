"""Which sales give an entry (1.2.0): an order once, on the day it was placed, as it stands now; its hand-over never; each
sale alone. The documents are the till's own, as our test bench's till booked them (the recipe's table): a hand-over is a
second submitted document in mode *Delivery* with real prices, a changed order a new one that names the one it replaces, a
cancel and a return name the order. 200 spent is one entry; the campaign is October 2026.

    python3 -m unittest discover -s samples/s44_lucky_draw/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_service as S  # noqa: E402
from test_service import AFTER, FakeTenant, app, campaign, draw, sale  # noqa: E402

BEFORE, LATE = "2026-09-28", "2026-11-01"        # before the first day; after the last


def doc(name, total, mode="Sale", day="2026-10-05", previous=None, customer="C1", till="POS-A", **k):
    return dict(sale(name, customer, total, day=day, till=till), transaction_mode=mode, **{draw.PREVIOUS: previous}, **k)


def back(name, against, total, mode="Sale Return", day="2026-10-06"):
    return dict(doc(name, -total, mode, day), is_return=1, return_against=against)


def order(name, total, **k):
    return doc(name, total, "Order", **k)


def handed(name, against, total, **k):
    return doc(name, total, "Delivery", previous=against, **k)


# what the till booked: (the entries by hand, the same documents each counted alone, as the versions before 1.2.0 did)
CASES = {
    "one sale": ([doc("S", 650)], 3, 3),
    "two sales of 150: each alone, nothing carried over": ([doc("S", 150), doc("T", 150)], 0, 0),
    "paid now, handed over in one visit": ([doc("S", 650), handed("D", "S", 650)], 3, 6),
    "paid now, handed over in two visits": ([doc("S", 650), handed("D", "S", 400), handed("E", "S", 250)], 3, 6),
    "bought before the first day, collected in the campaign": ([doc("S", 650, day=BEFORE), handed("D", "S", 650)], 0, 3),
    "an order placed before the first day, handed over in the campaign": ([order("S", 650, day=BEFORE), handed("D", "S", 650)], 0, 3),
    "an order placed before the first day, changed in the campaign": ([order("S", 650, day=BEFORE), order("T", 850, previous="S")], 0, 4),
    "an order with a deposit, waiting": ([order("S", 650)], 3, 3),
    "an order handed over": ([order("S", 650), handed("D", "S", 650)], 3, 6),
    "an order placed in the campaign, handed over after it": ([order("S", 650), handed("D", "S", 650, day=LATE)], 3, 3),
    "an order changed up and handed over": ([order("S", 650), order("T", 850, previous="S"), handed("D", "T", 850)], 4, 11),
    "an order changed down": ([order("S", 850), order("T", 650, previous="S")], 3, 7),
    "an order changed twice": ([order("S", 650), order("T", 850, previous="S"), order("U", 450, previous="T")], 2, 9),
    "an order changed after the last day": ([order("S", 650), order("T", 850, previous="S", day=LATE)], 4, 3),
    "an order changed in the campaign and again after it": (
        [order("S", 650), order("T", 850, previous="S"), order("U", 450, previous="T", day=LATE)], 2, 7),
    "an order canceled": ([order("S", 650), back("R", "S", 650, "Order")], 0, 0),
    "an order changed, then canceled": ([order("S", 650), order("T", 850, previous="S"), back("R", "T", 850, "Order")], 0, 3),
    "an order part handed over, the rest canceled": (
        [order("S", 650), handed("D", "S", 400), back("R", "S", 250, "Order")], 2, 4),
    "paid now, handed over later, all brought back": ([doc("S", 650), handed("D", "S", 650), back("R", "S", 650)], 0, 3),
    "an order handed over, part brought back": ([order("S", 650), handed("D", "S", 650), back("R", "S", 250)], 2, 5),
    "a changed order handed over, part brought back": (
        [order("S", 650), order("T", 850, previous="S"), handed("D", "T", 850), back("R", "T", 250)], 3, 10),
    "a line canceled, then the order changed: the change keeps only the lines left": (
        [order("S", 650), back("R", "S", 250, "Order"), order("T", 600, previous="S")], 3, 5),
    "a layaway plan, an instalment on it, picked up": (
        [order("S", 650), doc("I", 0, "AR-SO"), handed("D", "S", 650)], 3, 6),
    "a quote made an order": ([dict(doc("Q", 650, "Quotation"), docstatus=0), order("S", 650, previous="Q")], 3, 3),
    "a quote made an order, then changed": (
        [dict(doc("Q", 650, "Quotation"), docstatus=0), order("S", 650, previous="Q"), order("T", 850, previous="S")], 4, 7),
    "a document of a site that never set its kind": ([doc("S", 650, None)], 3, 3),
}


class Orders(unittest.TestCase):
    service, press = S.ServiceTest.service, S.ServiceTest.press

    def count(self, docs, **k):
        t = FakeTenant(campaign(**k))
        t.pos = docs
        self.press(self.service(t), "count")
        return t

    def test_every_kind_of_sale_gives_the_entries_worked_out_by_hand(self):
        for words, (docs, hand, alone) in CASES.items():
            with self.subTest(words):
                t = self.count(docs)
                self.assertEqual(t.c["entries_counted"], hand)
                before = [d for d in docs if d["docstatus"] == 1 and not d["is_return"]]
                self.assertEqual(sum(e[2] for e in draw.entries_of(before, [d for d in docs if d["is_return"]], {"WALK-IN"},
                                                                   draw.rules_of(campaign()), None)), alone)

    def test_a_changed_order_keeps_its_first_day_time_and_till_and_takes_its_last_version(self):
        docs = [order("S", 650, day="2026-10-03", till="POS-B"), order("T", 850, previous="S", day="2026-10-09", till="POS-A"),
                doc("X", 200, day="2026-10-04", customer="C2", till="POS-B")]
        t = self.count(docs, tills=[{"pos_profile": "POS-B"}])      # changed at a till the campaign does not list
        self.assertEqual(t.c["count_fingerprint"], draw.fingerprint([("T", "C1", 4), ("X", "C2", 1)]))
        t = self.count(docs, tills=[{"pos_profile": "POS-A"}])      # placed at one it does not list: not in the campaign
        self.assertEqual(t.c["entries_counted"], 0)

    def test_the_draw_takes_an_order_once_and_names_its_last_version(self):
        t = FakeTenant(campaign(winners=1, reserves=0))
        t.pos = CASES["an order changed up and handed over"][0]
        self.press(self.service(t, picks=S.Picks(3)), "draw")
        w, = t.writes
        self.assertEqual([(r["customer"], r["entries"], r["entry_no"], r["sale"]) for r in w["results"]], [("C1", 4, 4, "T")])

    def test_a_campaign_an_earlier_version_drew_keeps_every_field(self):
        docs = [order("S", 650), handed("D", "S", 650)]
        rules = draw.rules_of(campaign())
        alone = draw.entries_of(docs, [], set(), rules, None)       # 6 entries, as it was drawn
        self.assertEqual(sum(e[2] for e in alone), 6)
        c = campaign(status="Drawn", drawn_on="2026-11-01 05:00 UTC", drawn_by="boss@shop.example", draw_entries=6,
                     entries_counted=6, sales_counted=2, count_fingerprint=draw.fingerprint(alone, draw.ALONE),
                     draw_fingerprint=draw.fingerprint(alone, draw.ALONE), drawn_numbers="5", results=[{"customer": "C1", "entries": 6}])
        t = FakeTenant(dict(c))
        t.pos = docs
        svc = self.service(t)
        for _ in range(2):
            self.assertEqual(self.press(svc, "count")["message"]["body"], "Drawn on 2026-11-01 05:00 UTC from 6 entries. "
                             "Counted again now: the same sales, the same entries. Nothing was changed.")
            self.assertTrue(self.press(svc, "draw")["message"]["body"].startswith("Already drawn on 2026-11-01 05:00 UTC"))
        self.assertEqual((t.c, t.writes), (c, []))

    def test_a_campaign_1_2_0_drew_with_a_stores_walk_in_customer_in_it_keeps_every_field(self):
        docs = [doc("S", 650), doc("N", 400, customer="STORE-WALK-IN")]
        once = draw.entries_of(docs, [], set(), draw.rules_of(campaign()), None)      # 5 entries, 2 of them nobody's
        c = campaign(status="Drawn", drawn_on="2026-11-01 05:00 UTC", drawn_by="boss@shop.example", draw_entries=5, entries_counted=5, sales_counted=2,
                     count_fingerprint=draw.fingerprint(once, draw.ONCE), draw_fingerprint=draw.fingerprint(once, draw.ONCE), drawn_numbers="5",
                     results=[{"customer": "STORE-WALK-IN", "entries": 2}])
        t = FakeTenant(dict(c))
        t.pos, t.stores = docs, ["STORE-WALK-IN"]
        self.assertIn("the same sales, the same entries", self.press(self.service(t), "count")["message"]["body"])
        self.assertEqual((t.c, t.writes), (c, []))

    def test_an_order_changed_or_canceled_after_the_draw_is_never_called_the_same(self):
        # the count before 1.2.0 cannot see a change booked after the last day: a match with it must not pass here
        for words, later in {"changed up": [order("T", 850, previous="S", day=LATE)], "cut": [order("T", 100, previous="S", day=LATE)],
                             "canceled": [back("R", "S", 650, "Order", day=LATE)],
                             "changed, then canceled": [order("T", 850, previous="S", day=LATE), back("R", "T", 850, "Order", day=LATE)]}.items():
            with self.subTest(words):
                t = FakeTenant(campaign())
                t.pos = [order("S", 650), doc("X", 200, customer="C2")]
                svc = self.service(t)
                self.press(svc, "draw")
                self.assertIn("the same sales, the same entries", self.press(svc, "count")["message"]["body"])
                t.pos += later
                self.assertIn("The sales are not the same now", self.press(svc, "count")["message"]["body"])
                self.assertEqual(len(t.writes), 1)

    def test_a_change_booked_between_the_two_reads_is_counted_once(self):
        t = FakeTenant(campaign())
        t.pos = [order("S", 650), order("T", 850, previous="S")]
        rows = t.rows
        t.rows = lambda dt, fields, filters, timeout=None: [] if [draw.PREVIOUS, "is", "set"] in filters else rows(dt, fields, filters)
        self.press(self.service(t), "count")
        self.assertEqual(t.c["entries_counted"], 4)

    def test_a_campaign_marked_drawn_with_no_proof_is_said_to_be_drawn_and_not_counted(self):
        t = FakeTenant(campaign(status="Drawn"))
        self.assertTrue(self.press(self.service(t), "count")["message"]["body"].startswith("Already drawn on an earlier press"))
        self.assertEqual((t.reads, t.writes), ([], []))

    def test_a_hand_over_says_nothing_at_the_till(self):
        rules = draw.rules_of(campaign())
        self.assertEqual(draw.earn_answer(handed("D", "S", 650), [(campaign(), rules, None)], False), {"verdict": "none"})
        self.assertEqual(draw.earn_answer(doc("S", 650), [(campaign(), rules, None)], False)["verdict"], "earned")

    def test_only_an_order_first_placed_outside_is_looked_up(self):
        t = self.count(CASES["an order changed up and handed over"][0])
        self.assertFalse([r for r in t.reads if any(f[0] == "name" for f in r[2])])     # its first version is in the campaign
        t = self.count(CASES["an order placed before the first day, changed in the campaign"][0])
        self.assertEqual(t.asked(["name", "in", ["S"]])[1], ["name"])


class EveryAddress(unittest.TestCase):
    """A retailer's site refuses a request line over 4,094 bytes: every read's whole address fits, however many tills a
    campaign lists and however many orders changed."""

    def test_every_read_fits_a_sites_request_line(self):
        tills = [{"pos_profile": f"Grüne Filiale & Söhne {i:03d} — Kasse {i % 4}"} for i in range(400)]
        lines, held, asked = [], [], []

        class Door(app.Tenant):
            def _call(self, method, path, body=None, query=None, timeout=None):
                if method == "PUT":
                    return {"data": {}}
                if path.startswith(draw.CAMPAIGN):
                    return {"data": campaign(tills=tills, customer_groups=[{"customer_group": "Members"}])}
                lines.append(f"GET {self.url(path, query)[len(self.base):]} HTTP/1.1\r\n")
                filters = query["filters"]
                if path == "Customer Group":
                    return {"data": S.GROUPS}
                if path in ("POS Profile", "Warehouse") or ["is_return", "=", 1] in filters:
                    return {"data": []}
                if [draw.PREVIOUS, "is", "set"] in filters:         # 500 orders placed before the campaign, changed in it
                    return {"data": held}
                named = [f[2] for f in filters if f[0] == "name"]
                if named:
                    asked.extend(named[0])
                    return {"data": [{"name": n} for n in named[0]]}
                return {"data": [h for h in held if any(f[0] == "pos_profile" and h["pos_profile"] in f[2] for f in filters)]}

        held += [order(f"ACC-PSINV-2026-{i:05d}", 650, previous=f"ACC-PSINV-2026-{9000 + i:05d}", till=tills[i % 400]["pos_profile"])
                 for i in range(500)]
        door = Door("https://a-retailer.example", "k", "s")
        svc = app.Service({"PP_COUNT_SECRET": "a", "PP_DRAW_SECRET": "b"}, door, now=AFTER)
        self.assertTrue(svc.run(door, "count", S.NAME, "u")["message"]["body"].startswith("No entries yet"))
        self.assertEqual(sorted(asked), sorted(h[draw.PREVIOUS] for h in held))
        self.assertGreater(len(lines), 10)
        self.assertLessEqual(max(len(x) for x in lines), 4094)

    def test_a_long_list_is_cut_and_loses_no_name(self):
        names = [f"Till {i}" for i in range(1000)]
        self.assertEqual([n for c in app.chunks(names) for n in c], names)
        self.assertEqual(app.chunks([]), [])


if __name__ == "__main__":
    unittest.main()
