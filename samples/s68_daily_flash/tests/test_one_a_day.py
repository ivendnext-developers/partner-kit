"""S68 0.10: one target, and one door count, for a store and day. A record's name holds its day as it was typed, so one loaded from a sheet
(*A-2026-12-09 00:00:00*) used to stand beside one from a text file or the form, and the month added both up. The manifest now lets no second
one in; where a site already has two, the one changed (a door count: made) last counts, and the screens name the day. By hand.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import datetime
import json
import os
import unittest

import test_service as T  # sets the paths
import app
import fls
import fakesite as S
import visits
import test_periods as P  # the modules, so their own tests are not run twice
import test_visitors as V
from test_core import A, B, CO, TARGETS, flash
from test_visitors import D8, D9

D = datetime.date
SHEET = " 00:00:00"


class Flash(unittest.TestCase):
    def test_the_one_changed_last_counts_whole_and_the_flash_names_the_store(self):
        first, second = {"name": "x", "store": A, "amount": 650.0, "last_year": 80.0, "modified": "2026-12-01 10:00:00"}, {"name": "y", "store": A, "amount": 700.0, "last_year": 90.0, "modified": "2026-12-02 10:00:00"}
        ly = dict(ly_till_rows=[], ly_invoice_rows=[])
        for rows in ([first, second], [second, first]):
            f = flash(targets=[*rows, {"store": B, "amount": 2500.0}], **ly)
            by = {r["store"]: r for r in f["store_lines"]}
            self.assertEqual((by[A]["target"], by[A]["last_year"], f["target"], f["last_year"]), (700.0, 90.0, 3200.0, 90.0))
            self.assertTrue(f["summary"].endswith(f" More than one target: {A}. The one changed last counts. An Accounts Manager deletes the wrong one in Daily flash target; then press Work out again."), f["summary"])
        first["modified"] = "2026-12-03 10:00:00"           # the first is corrected after: it counts
        self.assertEqual({r["store"]: r["target"] for r in flash(targets=[first, second])["store_lines"]}[A], 650.0)

    def test_the_morning_flash_reads_which_was_changed_last(self):
        """Through the service: the site answers the older target last, and only the fields it was asked for."""
        door, held = T.FakeTenant(), [{"name": "new", "store": A, "target_date": T.DAY, "amount": 700.0, "last_year": 0, "modified": "2026-12-02 10:00:00"},
                                      {"name": "old", "store": A, "target_date": T.DAY, "amount": 650.0, "last_year": 0, "modified": "2026-12-01 10:00:00"}]
        rows = door.rows
        door.rows = lambda dt, fields, *a, **k: [{f: r[f] for f in fields} for r in held] if dt == fls.TARGET else rows(dt, fields, *a, **k)
        got = app.Service(T.CONF, tenant=door, now=lambda: T.NOW, clock=T.Clock()).read(door, D.fromisoformat(T.DAY), CO, app.Clock(None, 5.0, T.Clock()))
        self.assertEqual([r["name"] for r in fls.one_a_day(got["targets"])[0]], ["new"])

    def test_an_ordinary_day_and_another_companys_store_say_nothing(self):
        self.assertNotIn("More than one", flash()["summary"])
        self.assertNotIn("More than one", flash(targets=TARGETS + [{"store": "Elsewhere - OT", "amount": 1.0}])["summary"])

    def test_whichever_is_deleted_the_other_counts_and_the_flash_says_no_more(self):
        rows = [{"store": A, "amount": 650.0, "modified": "2026-12-01 10:00:00"}, {"store": A, "amount": 700.0, "modified": "2026-12-02 10:00:00"}]
        for left, amount in ((rows[:1], 650.0), (rows[1:], 700.0)):
            f = flash(targets=left)
            self.assertEqual(({r["store"]: r["target"] for r in f["store_lines"]}[A], "More than one" in f["summary"]), (amount, False))

    def test_five_are_named_and_the_rest_counted(self):
        self.assertIn(": a, b, c, d, e and 1,195 more. The", fls.more_than_one([*"abcde", *["z"] * 1195]))
        self.assertIn(": a, b, c, d, e. The", fls.more_than_one([*"abcde"]))


class Month(P.Periods):
    def twice(self):
        self.ordinary()
        self.target(D(2026, 12, 20), A, 650.0)              # 500 before it
        self.target(D(2026, 12, 9), "Elsewhere", 1.0)       # another company's, twice

    def test_two_targets_for_a_day_count_once_and_the_month_names_the_day(self):
        self.twice()
        self.work()
        d = self.record()
        self.assertEqual({x["store"]: x["target_whole"] for x in d["lines"]}[A], 12150.0)       # 12,000, with 650 in place of 500
        self.assertEqual(d["target_whole"], 12250.0)
        self.assertTrue(d["summary"].endswith(f" More than one target: {A} on 20 Dec 2026. The one changed last counts. An Accounts Manager deletes the wrong one in Daily flash target."), d["summary"])
        self.assertEqual(self.work(), {"made": 0, "written": 0})
        old = min((n for n, x in self.s.t[fls.TARGET].items() if (x["store"], x["target_date"]) == (A, "2026-12-20")), key=lambda n: self.s.t[fls.TARGET][n]["modified"])
        del self.s.t[fls.TARGET][old]
        self.assertEqual(self.work(), {"made": 0, "written": 1})
        self.assertEqual((self.record()["target_whole"], "More than one" in self.record()["summary"]), (12250.0, False))

    def test_a_flash_already_made_may_still_hold_both_and_the_month_says_what_to_do_first(self):
        self.flash(D(2026, 12, 8), (A, 980.0, 2000.0))              # approved when both were added up: 1,000 twice
        for amount in (1000.0, 1000.0):
            self.target(D(2026, 12, 8), A, amount)
        self.work()
        d = self.record()
        self.assertEqual((d["target"], d["target_whole"], d["against"]), (2000.0, 1000.0, -1020.0))
        self.assertTrue(d["summary"].endswith(f" More than one target: {A} on 8 Dec 2026. The one changed last counts. Note the days. An Accounts Manager deletes the wrong one in Daily flash target; "
                                              "then press Work out again on each flash already made for them, an approved one reopened first."), d["summary"])
        self.s.t[fls.REPORT][f"FLS-2026-12-08-{CO}"]["store_lines"][0]["target"] = 1000.0             # worked out again
        self.work()
        self.assertEqual((self.record()["target"], self.record()["against"]), (1000.0, -20.0))

    def test_a_file_loaded_twice_is_said_by_day(self):
        self.ordinary()
        for day in range(20, 27):
            self.target(D(2026, 12, day), A, 650.0)
        self.work()
        self.assertIn(" More than one target: 20 Dec 2026, 21 Dec 2026, 22 Dec 2026, 23 Dec 2026, 24 Dec 2026 and 2 more. The", self.record()["summary"])

    def test_every_target_is_read_only_where_a_day_has_two(self):
        self.ordinary()
        self.work()
        self.assertEqual([x for x in self.fields_read() if "amount" in x], [])
        self.target(D(2026, 12, 20), A, 650.0)
        self.s.asked = []
        self.work()
        self.assertTrue([x for x in self.fields_read() if "amount" in x])

    def setUp(self):
        super().setUp()
        self.s.asked, rows = [], self.s.rows

        def noted(doctype, fields, *a, **k):
            self.s.asked.append((doctype, fields))
            return rows(doctype, fields, *a, **k)
        self.s.rows = noted

    def fields_read(self):
        return [f for dt, f in self.s.asked if dt == fls.TARGET]


for _n in [n for n in dir(P.Periods) if n.startswith("test_")]:     # the shapes are test_periods.py's, its tests are not run twice
    setattr(Month, _n, None)


class Counts(V.Visitors):
    def pair(self, day, first=10, second=20):
        """A count the counter's system sent, then one loaded from a sheet."""
        one = self.count(day, [(9, first)])
        two = self.s.add(fls.VISITORS, "someone@x", store=A, day=str(day), name=f"{one}{SHEET}", hours=[{"hour": "9", "visitors": second}])["name"]
        self.rung(day, "09:05:00")
        return one, two

    def seen(self, name):
        d = self.s.t[fls.VISITORS][name]
        return d["share"], d["week_share"], d["note"]

    def test_the_one_made_last_counts_and_each_says_so(self):
        one, two = self.pair(D9)
        self.work()
        self.assertEqual(self.seen(one), ("", "5.0% (1 day)", visits.LEFT_OUT))
        self.assertEqual(self.seen(two), ("5.0%", "5.0% (1 day)", visits.COUNTS))
        self.assertEqual(self.work(), {"written": 0, "left": 0})
        self.s.put(fls.VISITORS, one, {"hours": [{"hour": "9", "visitors": 11}]})       # the counter's system goes on writing its own
        self.work()
        self.assertEqual([self.seen(n)[0] for n in (one, two)], ["", "5.0%"])

    def test_a_pair_from_before_is_found_whatever_its_day_and_mended_when_one_is_deleted(self):
        old = D(2026, 10, 1)
        one, two = self.pair(old)
        for n in (one, two):                    # as the version before left them: each worked out, saved by the app
            self.s.t[fls.VISITORS][n].update(modified_by=S.ME, share="1.0%", week_share="1.0% (1 day)", note="", visitors=10, bought=1)
        self.assertEqual(self.work()["written"], 2)
        self.assertEqual([self.seen(n)[2] for n in (one, two)], [visits.LEFT_OUT, visits.COUNTS])
        del self.s.t[fls.VISITORS][two]
        self.assertEqual(self.work()["written"], 1)
        self.assertEqual(self.seen(one), ("10.0%", "10.0% (1 day)", ""))
        self.assertEqual(self.work()["written"], 0)

    def test_a_second_count_of_an_old_day_changes_the_first_and_its_week(self):
        old = D(2026, 10, 1)
        one, after = self.count(old, [(9, 10)]), self.count(D(2026, 10, 2), [(9, 10)])
        self.rung(old, "09:05:00")
        self.work()
        self.assertEqual(self.seen(after)[1], "5.0% (2 days)")
        two = self.s.add(fls.VISITORS, "someone@x", store=A, day=str(old), name=f"{one}{SHEET}", hours=[{"hour": "9", "visitors": 40}])["name"]
        self.work()
        self.assertEqual([self.seen(n) for n in (one, two, after)], [("", "2.5% (1 day)", visits.LEFT_OUT), ("2.5%", "2.5% (1 day)", visits.COUNTS), ("0.0%", "2.0% (2 days)", "")])
        self.s.put(fls.VISITORS, one, {"hours": [{"hour": "9", "visitors": 5}]})        # the first corrected alone: it still does not count
        self.work()
        self.assertEqual([self.seen(n)[0] for n in (one, two)], ["", "2.5%"])

    def test_the_one_made_last_counts_when_the_sheet_came_first(self):
        two = self.s.add(fls.VISITORS, "someone@x", store=A, day=str(D9), name=f"{A}-{D9}{SHEET}", hours=[{"hour": "9", "visitors": 20}])["name"]
        one = self.count(D9, [(9, 10)])
        self.rung(D9, "09:05:00")
        self.work()
        self.assertEqual([self.seen(n)[0] for n in (one, two)], ["10.0%", ""])

    def test_the_other_store_and_the_other_day_are_no_second_count(self):
        n = [self.count(D8, [(9, 10)]), self.count(D9, [(9, 10)]), self.count(D9, [(9, 10)], store=B)]
        self.work()
        self.assertEqual([self.seen(x)[2] for x in n], ["", "", ""])


for _n in [n for n in dir(V.Visitors) if n.startswith("test_")]:
    setattr(Counts, _n, None)


class Manifest(unittest.TestCase):
    def test_the_site_lets_no_second_one_in_and_reads_the_day_by_an_index(self):
        m = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json")))
        types = {d["name"]: {f["fieldname"]: f for f in d["fields"]} for d in m["doctypes"]}
        rules = {r["record_type"]: r for r in m["save_rules"] if r["kind"] == "unique_across"}
        self.assertEqual({k: (r["field"], r["scope_fields"], r["mode"]) for k, r in rules.items()},
                         {"PP FLS Target": ("target_date", ["store"], "refuse"), "PP FLS Store Visitors": ("day", ["store"], "refuse")})
        for k, r in rules.items():
            self.assertEqual(types[k][r["field"]]["search_index"], 1)      # a site with over 10,000 targets refuses the rule, and so the update, without it
            self.assertLessEqual(len(r["message"]), 140)


if __name__ == "__main__":
    unittest.main()
