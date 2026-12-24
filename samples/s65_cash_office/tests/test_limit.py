"""S65 0.5, the cash limit alerts: each open till's cash as the till counts it for its own warning, on both releases; one
row, and so one message, each time a till goes over; how a row ends; which tills are followed; what is read. Every figure
is worked out by hand in the test that uses it.

    python3 -m unittest discover -s samples/s65_cash_office/tests -p 'test_*.py'
"""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse
from decimal import Decimal as D

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import cof  # noqa: E402
import shops  # noqa: E402

RELEASE, NEXT = "3.0.0.791", "3.1.0.12"          # the release that counts cash before change, and a later one
T0 = 1_790_000_000                               # 2026-09-21 14:13:20 UTC
DAY = "2026-09-21"
STORE = "Riverside - QS"


class LimitShop:
    """One retailer as the pass reads it: rows in, the site's own sums out."""

    def __init__(self, version=RELEASE):
        self.version = version
        self.profiles = [{"name": "Cashiers", "warning_level": 1000.0, "lock_out_level": 0.0}]
        self.shops = [{"name": "Riverside", "warehouse": STORE, "company": "Quick Shop"}]
        self.defaults = [{"parent": "Riverside", "mode_of_payment": "Cash", "default": 1},
                         {"parent": "Riverside", "mode_of_payment": "Card", "default": 0}]
        self.modes = [{"name": "Cash", "type": "Cash", "custom_affects_tipple_point": 1},
                      {"name": "Cash USD", "type": "Cash", "custom_affects_tipple_point": 0},
                      {"name": "Petty till", "type": "Cash", "custom_affects_tipple_point": 0},
                      {"name": "Card", "type": "Bank", "custom_affects_tipple_point": 0}]
        self.people = [{"parent": STORE, "parenttype": "Warehouse", "user": u} for u in ("head@qs.example", "office@qs.example")]
        self.days, self.floats, self.moves, self.notes, self.closes, self.sales = [], [], [], [], [], []
        self.alerts: dict[str, dict] = {}
        self.inserts, self.writes, self.reads = [], [], []
        self.clock, self.refuse_insert, self.updated, self.lock = T0, set(), True, threading.Lock()

    def site_now(self):
        import datetime
        return (datetime.datetime(2026, 9, 21, 9, 0) + datetime.timedelta(seconds=self.clock - T0)).isoformat(" ")

    # ── what the store does ──
    def open(self, name="DAY-1", float_=500.0, drawer=1, day=DAY, **kw):
        self.days.append(dict({"name": name, "pos_profile": "Riverside", "posting_date": day, "docstatus": 1, "status": "Open",
                               "user": "asha@qs.example", "custom_current_cashier": "ben@qs.example",
                               "custom_active_pos_terminal": f"Till {name[-1]}", "custom_mpos_drawered_open": drawer,
                               cof.FIELD + "cashier_profile": "Cashiers", cof.FIELD + "team_profile": None}, **kw))
        self.floats.append({"parent": name, "mode_of_payment": "Cash", "opening_amount": float_})
        return name

    def sale(self, day, pays, change=0.0, date=DAY, docstatus=1):
        self.sales.append({"custom_pos_opening_entry": day, "posting_date": date, "docstatus": docstatus,
                           "base_change_amount": change, "pays": pays})

    def move(self, day, kind, amount, by="ben@qs.example"):
        idx = 1 + sum(1 for m in self.moves if m["parent"] == day)
        self.moves.append({"parent": day, "parenttype": "POS Opening Entry", "idx": idx, "transaction_type": kind,
                           "amount": amount, "created_by": by, "creation": "2026-09-21 08:00:00.123456"})
        for m in self.moves:                       # as the site does: a row's creation is the day's, its modified the day's last save
            if m["parent"] == day:
                m["modified"] = self.site_now() + ".123456"

    def close(self, day, docstatus=1, opening_too=True):
        self.closes.append({"pos_opening_entry": day, "docstatus": docstatus})
        if docstatus and opening_too:
            next(d for d in self.days if d["name"] == day)["status"] = "Closed"

    # ── the record API ──
    def versions(self, timeout=None):
        self.reads.append(("versions",))
        return {"ivendnext_mpos": {"title": "iVendNext POS app", "version": self.version}}

    def rows(self, doctype, fields, filters, parent=None, order_by=None, limit=0, timeout=None, group_by=None):
        self.reads.append((doctype, tuple(fields), json.dumps(filters)))
        if not self.updated and doctype in ("POS Shift Profile", cof.ALERT):
            raise app.TenantError("no right", 403 if doctype == "POS Shift Profile" else 404)
        if doctype == "POS Invoice":
            return self._sums(fields, filters, group_by)
        table = {"POS Shift Profile": self.profiles, "POS Profile": self.shops, "POS Payment Method": self.defaults,
                 "Mode of Payment": self.modes, cof.PERSON: self.people, "POS Opening Entry": self.days,
                 "POS Opening Entry Detail": self.floats, "Cash In Out": self.moves, "POS Closing Entry": self.closes,
                 "Currency Denomination Count": self.notes, cof.ALERT: list(self.alerts.values())}[doctype]
        return [{f: r.get(f) for f in fields} for r in table if all(self._is(r, *f[-3:]) for f in filters)]

    @staticmethod
    def _is(r, field, op, v):
        got = r.get(field)
        return {"=": lambda: got == v, "!=": lambda: got != v, "in": lambda: got in v, ">=": lambda: str(got) >= str(v)}[op]()

    def _sums(self, fields, filters, group_by):
        methods = next((f[-1] for f in filters if f[0] == "Sales Invoice Payment"), None)
        mine = [s for s in self.sales if all(self._is(s, *f) for f in filters if len(f) == 3)]
        out = {}
        for s in mine:
            if methods is None:
                assert "given" in fields[-1] and group_by == "custom_pos_opening_entry, account_for_change_amount", (fields, group_by)
                k = (s["custom_pos_opening_entry"], "Till cash")
                out[k] = out.get(k, 0) + s["base_change_amount"]
            else:
                for m, a in s["pays"]:
                    if m in methods:
                        k = (s["custom_pos_opening_entry"], m, "USD cash" if m == "Cash USD" else "Till cash")
                        was = out.get(k, (0, 0))              # joined to its payment rows, a sale's change is on each of them
                        out[k] = (was[0] + a, was[1] + s["base_change_amount"])
        return [dict(till_day=k[0], account=k[1], given=v) if methods is None else
                dict(till_day=k[0], method=k[1], account=k[2], paid=v[0], given=v[1]) for k, v in out.items()]

    def insert(self, doctype, body, timeout=None):
        assert doctype == cof.ALERT, doctype
        if body["till_day"] in self.refuse_insert:
            raise app.TenantError("refused", 417)
        with self.lock:                          # the service inserts side by side
            self.inserts.append(dict(body))
            name = f"COF-LIM-{len(self.inserts):05d}"
            self.alerts[name] = dict(body, name=name, over_since=self.site_now())
        return self.alerts[name]

    def update(self, doctype, name, body, timeout=None):
        assert doctype == cof.ALERT, doctype
        self.writes.append((name, dict(body)))
        self.alerts[name].update(body)
        return self.alerts[name]


class Limit(unittest.TestCase):
    def setUp(self):
        cof.use_prefix("PP COF")
        self.shop = LimitShop()
        self.svc = self.service(self.shop)

    def service(self, s):
        conf = {f"PP_{k.upper()}_SECRET": "x" for k in app.KEYS}
        return app.Service(conf, s, clock=lambda: s.clock, wall=lambda: s.clock)

    def go(self, minutes=5, s=None, svc=None):
        """One pass, ``minutes`` after the last."""
        s = s or self.shop
        out = (svc or self.svc).pass_site("-", s)
        s.clock += minutes * 60
        return out

    def row(self, n=1):
        return self.shop.alerts[f"COF-LIM-{n:05d}"]

    # ── the figure ──
    def day_of_every_kind(self, s):
        """By hand: float 500 + (150 + 120 + 0 - 100) + 40 - 200 - 30 = 480 handed over; the change is 50 + 80 = 130, so
        350 in the drawer."""
        d = s.open()
        s.sale(d, [("Cash", 150.0)], change=50.0)                       # 100 due
        s.sale(d, [("Cash", 120.0), ("Card", 80.0)])                    # part by card
        s.sale(d, [("Cash USD", 180.0)], change=80.0)                   # paid in foreign cash, change in the store's
        s.sale(d, [("Cash", -100.0)])                                   # the first brought back
        s.sale(d, [("Cash", 9000.0)], docstatus=2)                      # cancelled
        for kind, amount in (("Cash In", 40.0), ("Cash Out", 200.0), ("Expense", 30.0)):
            s.move(d, kind, amount)

    def test_a1_the_figure_turns_at_the_level_to_the_cent_on_both_releases(self):
        for version, figure in ((RELEASE, 480.0), (NEXT, 350.0), ("3.0.0.0", 350.0)):
            for level, over in ((figure - 0.01, True), (figure, True), (figure + 0.01, False)):
                s = LimitShop(version)
                self.day_of_every_kind(s)
                s.profiles[0]["warning_level"] = level
                self.go(s=s, svc=self.service(s))
                self.assertEqual(len(s.inserts), int(over), (version, level))
                if over:
                    self.assertEqual((s.inserts[0]["counted"], s.inserts[0]["in_drawer"]), (figure, 350.0))

    def test_a4_a_second_cash_method_in_the_same_account_keeps_its_own_change(self):
        """The till counts neither that method's cash nor its change: 800 + 300 - 50 = 1,050."""
        s = LimitShop(NEXT)
        d = s.open(float_=800.0)
        s.sale(d, [("Cash", 300.0)], change=50.0)
        s.sale(d, [("Petty till", 130.0)], change=30.0)
        self.go(s=s, svc=self.service(s))
        self.assertEqual((s.inserts[0]["counted"], s.inserts[0]["in_drawer"]), (1050.0, 1050.0))

    def test_a2_which_release_counts_before_change(self):
        before = {v: cof.counts_change(v) for v in ("3.0.0.791", "3.0.0.1", "3.0.0.0", "3.1.0.5", "4.0.0.1", "2.1.0.749", "3.0.0", "", None, "x")}
        self.assertEqual(before, {"3.0.0.791": True, "3.0.0.1": True, "3.0.0.0": False, "3.1.0.5": False, "4.0.0.1": False,
                                  "2.1.0.749": True, "3.0.0": False, "": False, None: False, "x": False})
        cof.NETS_CHANGE = 900
        try:
            self.assertEqual([cof.counts_change(f"3.0.0.{b}") for b in (791, 899, 900, 1200)], [True, True, False, False])
        finally:
            cof.NETS_CHANGE = None

    def test_a3_only_the_default_cash_method_that_counts_towards_the_limit(self):
        for change in (lambda s: s.modes[0].update(custom_affects_tipple_point=0), lambda s: s.modes[0].update(type="Bank"),
                       lambda s: (s.defaults[0].update(default=0), s.defaults[1].update(default=1))):
            s = LimitShop()
            s.open(float_=5000.0)
            change(s)
            self.go(s=s, svc=self.service(s))
            self.assertEqual(s.inserts, [])

    # ── once each time ──
    def test_b1_one_row_while_it_stays_over_and_nothing_written_again(self):
        d = self.shop.open()
        self.go()
        self.assertEqual(self.shop.inserts, [])                        # 500 of 1,000
        self.shop.sale(d, [("Cash", 620.0)], change=20.0)              # 1,120 handed over, 1,100 in the drawer
        for _ in range(3):
            self.go()
        self.assertEqual((len(self.shop.inserts), self.shop.writes), (1, []))
        r = self.shop.inserts[0]
        self.assertEqual((r["store"], r["till"], r["till_day"], r["on_till"], r["state"]),
                         (STORE, "Till 1", "DAY-1", "ben@qs.example", "Over the limit"))
        self.assertEqual((r["counted"], r["in_drawer"], r["most"], r["warning_level"]), (1120.0, 1100.0, 1120.0, 1000.0))
        self.assertEqual(r["told"], [{"user": "head@qs.example"}, {"user": "office@qs.example"}])
        self.assertEqual(r["summary"], "The till has counted 1,120.00 in cash. Its Warning Level is 1,000.00. The till counts "
                                       "cash before change: less the change given, the drawer holds 1,100.00.")
        self.shop.sale(d, [("Cash", 80.0)])
        self.go()
        self.assertEqual(self.shop.writes, [("COF-LIM-00001", {"most": 1200.0})])     # the highest seen, and no message

    def test_b2_twice_over_in_a_day_is_two_rows(self):
        d = self.shop.open(float_=990.0)
        self.shop.sale(d, [("Cash", 20.0)])
        self.go()                                                      # 1,010
        self.shop.sale(d, [("Cash", -20.0)])                           # a refund: 990
        self.go()
        self.shop.sale(d, [("Cash", 30.0)])                            # 1,020
        self.go()
        self.assertEqual(len(self.shop.inserts), 2)
        a, b = self.row(1), self.row(2)
        self.assertEqual((a["state"], a["how"], a["minutes"], a["ended_at"]),
                         ("Ended", "Back under the limit", 5, "2026-09-21 09:05:00"))
        self.assertNotIn("taken_out", a)
        self.assertEqual((b["state"], b["counted"]), ("Over the limit", 1020.0))

    def test_b3_emptied_then_over_again(self):
        self.shop.version = NEXT
        d = self.shop.open(float_=500.0)
        self.shop.move(d, "Cash Out", 10.0, by="early@qs.example")     # before it was over: never on the alert
        self.shop.sale(d, [("Cash", 600.0)])
        self.go()                                                      # 1,090 at 09:00
        self.shop.clock -= 120
        self.shop.move(d, "Cash Out", 700.0, by="head@qs.example")     # at 09:03
        self.shop.clock += 120
        self.go()                                                      # 390
        a = self.row(1)
        self.assertEqual((a["state"], a["how"], a["ended_at"], a["minutes"]), ("Ended", "Cash taken out", "2026-09-21 09:03:00", 3))
        self.assertEqual((a["taken_out"], a["taken_out_at"], a["recorded_by"]), (700.0, "2026-09-21 09:03:00", "head@qs.example"))
        self.shop.sale(d, [("Cash", 610.0)])                           # exactly 1,000
        self.go()
        self.assertEqual((len(self.shop.inserts), self.row(2)["counted"]), (2, 1000.0))
        self.assertNotIn("taken_out", self.row(2))

    def test_b4_a_store_that_names_nobody_still_has_its_row(self):
        self.shop.people = [{"parent": "Other - QS", "parenttype": "Warehouse", "user": "x@qs.example"}]
        self.shop.open(float_=1000.0)
        self.go()
        self.assertEqual((len(self.shop.inserts), self.shop.inserts[0]["told"]), (1, []))

    def test_b5_the_second_level_is_the_same_row(self):
        self.shop.profiles[0].update(lock_out_level=1500.0)
        d = self.shop.open(float_=1000.0)
        self.go()
        self.assertEqual(self.shop.inserts[0]["summary"], "The till has counted 1,000.00 in cash. Its Warning Level is "
                                                          "1,000.00, and at 1,500.00 it takes no more cash.")
        self.shop.sale(d, [("Cash", 500.0)])
        for _ in range(3):
            self.go()
        self.assertEqual(len(self.shop.inserts), 1)
        self.assertEqual(self.shop.writes, [("COF-LIM-00001", {
            "most": 1500.0, "state": "Takes no cash", "summary": "The till has counted 1,500.00 in cash. Its Lock Out Level is "
            "1,500.00: it takes no more cash until some is taken out."})])

    def test_b6_a_till_first_seen_at_the_second_level(self):
        self.shop.profiles[0].update(warning_level=0, lock_out_level=900.0)
        self.shop.open(float_=1000.0)
        self.go()
        self.assertEqual(self.shop.inserts[0]["state"], "Takes no cash")

    def test_b7_on_the_release_a_pick_up_after_much_change_stays_on_the_open_row(self):
        d = self.shop.open(float_=500.0)
        self.shop.sale(d, [("Cash", 1000.0)], change=700.0)            # 1,500 handed over, 800 in the drawer
        self.go()
        self.shop.move(d, "Cash Out", 300.0, by="head@qs.example")     # the till: 1,200, still warning; the drawer: 500
        self.go()
        self.go()
        self.assertEqual(self.shop.writes, [("COF-LIM-00001", {"taken_out": 300.0, "taken_out_at": "2026-09-21 09:05:00",
                                                               "recorded_by": "head@qs.example"})])
        self.shop.move(d, "Cash Out", 250.0, by="ben@qs.example")      # 950
        self.go()
        r = self.row()
        self.assertEqual((r["how"], r["taken_out"], r["taken_out_at"], r["recorded_by"], r["minutes"]),
                         ("Cash taken out", 550.0, "2026-09-21 09:05:00", "ben@qs.example", 15))

    # ── how a row ends ──
    def test_c1_the_day_closed(self):
        for opening_too in (True, False):              # a close still being booked leaves the day reading Open
            s = LimitShop()
            d = s.open(float_=1000.0)
            svc = self.service(s)
            self.go(s=s, svc=svc)
            s.move(d, "Cash Out", 200.0)
            s.close(d, opening_too=opening_too)
            self.go(s=s, svc=svc)
            self.go(s=s, svc=svc)
            r = s.alerts["COF-LIM-00001"]
            self.assertEqual((r["state"], r["how"], r["minutes"], r["taken_out"]), ("Ended", "Day closed", 5, 200.0))
            self.assertEqual((len(s.inserts), len(s.writes)), (1, 1))

    def test_c2_a_draft_close_changes_nothing(self):
        d = self.shop.open(float_=1000.0)
        self.shop.close(d, docstatus=0)
        self.go()
        self.assertEqual(len(self.shop.inserts), 1)

    def test_c3_every_level_back_to_0_ends_the_open_rows(self):
        self.shop.open(float_=1000.0)
        self.go()
        self.shop.profiles[0]["warning_level"] = 0
        self.go()
        self.assertEqual((self.row()["state"], self.row()["how"]), ("Ended", "Back under the limit"))
        self.shop.reads.clear()
        self.assertEqual(self.go(), {"state": "no_levels"})            # then two small reads a pass
        self.assertEqual(sorted(r[0] for r in self.shop.reads), sorted(["POS Shift Profile", cof.ALERT]))

    # ── which tills ──
    def test_d1_a_day_with_a_drawer_only(self):
        self.shop.open("DAY-1", float_=1000.0, drawer=0)               # a phone that takes no cash
        self.shop.open("DAY-2", float_=1000.0, drawer=0)               # opened in Desk: its float was counted by notes
        self.shop.notes = [{"parent": "DAY-2", "parenttype": "POS Opening Entry"}] * 3
        self.go()
        self.assertEqual([r["till_day"] for r in self.shop.inserts], ["DAY-2"])

    def test_d2_the_teams_levels_before_the_cashiers(self):
        self.shop.profiles += [{"name": "Team", "warning_level": 2000.0, "lock_out_level": 0}]
        team = cof.FIELD + "team_profile"
        self.shop.open("DAY-1", float_=1500.0, **{team: "Team"})
        self.shop.open("DAY-2", float_=2000.0, **{team: "Team"})
        self.shop.open("DAY-3", float_=5000.0, **{team: "Deleted since"})                    # the till reads none either
        self.shop.open("DAY-4", float_=5000.0, **{cof.FIELD + "cashier_profile": None})      # opened before the update
        self.go()
        self.assertEqual([r["till_day"] for r in self.shop.inserts], ["DAY-2"])

    def test_d3_a_day_left_open_overnight_and_one_left_for_over_three_days(self):
        self.shop.open("DAY-1", day="2026-09-20")
        self.shop.sale("DAY-1", [("Cash", 600.0)], date="2026-09-20")
        self.shop.open("DAY-2", day="2026-09-18")
        self.shop.sale("DAY-2", [("Cash", 600.0)], date="2026-09-18")
        self.shop.sale("DAY-2", [("Cash", 100.0)])
        self.shop.open("DAY-3", day="2026-09-17", float_=9000.0)
        self.go()
        self.assertEqual({r["till_day"]: r["counted"] for r in self.shop.inserts}, {"DAY-1": 1100.0, "DAY-2": 1200.0})
        self.go(minutes=2 * 1440)
        self.go()
        self.assertEqual([a["state"] for a in self.shop.alerts.values()], ["Over the limit"] * 2)     # still in the till
        self.shop.close("DAY-2")
        self.go()
        two = next(a for a in self.shop.alerts.values() if a["till_day"] == "DAY-2")
        self.assertEqual((two["how"], two["minutes"]), ("Day closed", 2890))

    # ── the retailer's site ──
    def test_e1_a_site_not_yet_updated_is_left_alone(self):
        self.shop.updated = False
        self.shop.open(float_=5000.0)
        self.assertEqual(self.go()["state"], "not_updated")
        self.assertEqual((self.shop.inserts, self.shop.writes), ([], []))

    def test_e2_one_refused_row_does_not_hold_the_others(self):
        for n in (1, 2, 3):
            self.shop.open(f"DAY-{n}", float_=1000.0)
        self.shop.refuse_insert = {"DAY-2"}
        out = self.go()
        self.assertEqual((out["made"], out["failed"]), (2, 1))
        self.shop.refuse_insert = set()
        self.assertEqual(self.go()["made"], 1)

    def test_e3_what_reaches_the_service(self):
        """Two totals a till day from the sales, the named fields of the rest, nothing of a customer."""
        self.day_of_every_kind(self.shop)
        self.shop.open("DAY-2", day="2026-09-18", drawer=0)
        self.shop.profiles[0]["warning_level"] = 100.0
        self.go()
        sales = {f for r in self.shop.reads if r[0] == "POS Invoice" for f in r[1]}
        self.assertEqual(sales, {"custom_pos_opening_entry as till_day", "`tabSales Invoice Payment`.mode_of_payment as method",
                                 "`tabSales Invoice Payment`.account as account", "account_for_change_amount as account",
                                 "sum(`tabSales Invoice Payment`.base_amount) as paid", "sum(base_change_amount) as given"})
        asked = " ".join(f for r in self.shop.reads if len(r) > 1 for f in r[1])
        for word in ("customer", "*", "phone", "email", "item"):
            self.assertNotIn(word, asked)
        self.assertNotIn("User", {r[0] for r in self.shop.reads})
        self.assertTrue(all('"posting_date", ">="' in r[2] for r in self.shop.reads if r[0] == "POS Invoice"))

    def test_e4_no_address_is_longer_than_the_site_takes(self):
        """A site refuses an address over 4,094 bytes: a chain's 150 open tills are read in parts."""
        sent = []
        real = app.Tenant("https://shop-a.ivendnext.com", "k", "s")
        real._open = lambda method, url, *a, **k: (sent.append(url), {"data": [], "message": {}})[1]
        shop, svc = self.shop, self.svc
        for n in range(150):
            shop.open(f"POS-OPE-2026-{n:05d}", float_=1000.0, drawer=n % 2)
        mine = shop.rows

        def rows(doctype, fields, filters, **kw):
            real.rows(doctype, fields, filters, **kw)
            return mine(doctype, fields, filters, **kw)
        shop.rows = rows
        shop.notes = [{"parent": d["name"], "parenttype": "POS Opening Entry"} for d in shop.days]
        self.assertEqual(svc.pass_site("-", shop)["made"], 150)
        self.assertEqual(sum(1 for r in shop.reads if r[0] == "POS Invoice"), 2)       # however many tills are open
        longest = max(len(u) - len("https://shop-a.ivendnext.com") + len("GET  HTTP/1.1") for u in sent)
        self.assertLess(longest, 4094, urllib.parse.unquote(max(sent, key=len))[:300])

    def test_e5_the_version_is_read_once_an_hour(self):
        self.shop.open(float_=1000.0)
        for _ in range(14):
            self.go()
        self.assertEqual(sum(1 for r in self.shop.reads if r == ("versions",)), 2)


class ManyRetailers(unittest.TestCase):
    LIB = {"IVN_LIBRARY_APP": "ivendnext_cof", "COF_PREFIX": "IVENDNEXT COF"}

    def setUp(self):
        self.store = shops.FileStore(os.path.join(tempfile.mkdtemp(), "shops.json"))
        cof.use_prefix("IVENDNEXT COF")
        self.sites = {}
        for n in "ab":
            s = self.sites[f"https://shop-{n}.ivendnext.com"] = LimitShop()
            s.open(float_=1000.0)
            self.store.put(f"shop-{n}.ivendnext.com", {"site": f"shop-{n}.ivendnext.com", "url": f"https://shop-{n}.ivendnext.com",
                                                       "secrets": {"user:cof@x": f"key-{n}:sec-{n}"}})
        self.store.put("shop-c.ivendnext.com", {"site": "shop-c.ivendnext.com", "url": "https://shop-c.ivendnext.com", "secrets": {}})
        self.svc = lambda: app.Service(self.LIB, store=self.store, tenants=lambda url, key: self.sites[url], wall=lambda: T0)

    def tearDown(self):
        cof.use_prefix("PP COF")

    def made(self):
        return [len(s.inserts) for s in self.sites.values()]

    def test_m1_each_retailer_in_its_own_site_and_one_without_a_key_left_alone(self):
        out = self.svc().pass_all(300)
        self.assertEqual(self.made(), [1, 1])
        self.assertEqual(out["shop-c.ivendnext.com"], {"state": "not_set_up"})
        self.svc().pass_all(300)                                       # the claims were given back
        self.assertEqual(self.made(), [1, 1])

    def test_m2_two_copies_at_once_make_one_row(self):
        import function
        held = function.Claimed(self.store, 300)
        self.assertEqual(len(held.sites()), 3)                         # another copy is at work on every site
        self.assertEqual(self.svc().pass_all(300), {})
        self.assertEqual(self.made(), [0, 0])

    def test_m3_a_retailer_that_does_not_answer_does_not_stop_the_next(self):
        def broken(*a, **k):
            raise app.TenantError("GET -> URLError")
        self.sites["https://shop-a.ivendnext.com"].rows = broken
        out = self.svc().pass_all(300)
        self.assertIn("error", out["shop-a.ivendnext.com"])
        self.assertEqual(self.made(), [0, 1])

    def test_m5_one_retailers_odd_record_does_not_stop_the_next(self):
        self.sites["https://shop-a.ivendnext.com"].profiles[0]["name"] = ["not a name"]
        out = self.svc().pass_all(300)
        self.assertEqual((out["shop-a.ivendnext.com"], self.made()), ({"error": "TypeError"}, [0, 1]))

    def test_m4_the_schedule_calls_the_pass(self):
        import function
        seen = []
        handler = function.entry(self.svc, app.handle, scheduled=lambda svc, name, s: seen.append((name, s)) or svc.pass_all(s))
        self.assertEqual(handler({"ivn_schedule": "pass"}), {"schedule": "pass", "shops": 3})
        self.assertEqual((seen, self.made()), ([("pass", 900)], [1, 1]))
        with open(os.path.join(os.path.dirname(HERE), "app.json")) as f:
            conf = json.load(f)
        self.assertEqual((conf["schedule"], conf["timeout"]), ({"pass": "rate(5 minutes)"}, 900))


class Rules(unittest.TestCase):
    def test_a_level_of_three_places_is_not_rounded_to_the_cent(self):
        self.assertEqual(cof.limit_state(cof.exact(99.996), (D("100"), D("0"))), "")
        self.assertEqual(cof.limit_state(cof.exact("100.000"), (D("100"), D("0"))), "Over the limit")
        self.assertEqual(cof.limit_state(D("5"), (D("0"), D("0"))), "")


if __name__ == "__main__":
    unittest.main()
