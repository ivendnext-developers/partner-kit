"""S84's service against a stand-in site (standin.py): the design's cases, each check that keeps a discount right.

    python3 -m unittest discover -s samples/s84_store_groups/tests -p 'test_*.py'
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import standin  # noqa: E402

sg, row = app.sg, standin.store_row
NOW = 1798100000            # 24 Dec 2026, 07:33 UTC
P, C = sg.PROMOTION, sg.COUPON


def marked(*stores):
    return [(s, s) for s in stores]


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=object(), now=lambda: NOW)
        self.site = self.svc.tenant = standin.Site()
        self.site.group("Coast", "ABC")

    def run_job(self, job, seconds=900):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            got = self.svc.run(job, seconds)["shop.example"]
        self.log = out.getvalue()
        return got

    def feed(self):
        return self.run_job("feed")

    def compare(self):
        return self.run_job("compare")

    # ── the groups' stores arrive, join and leave ──

    def test_a_promotion_that_names_a_group_gets_every_store_of_it(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.assertEqual(self.feed()["saved"], 1)
        self.assertEqual(self.site.stores("Winter"), marked(*"ABC"))
        self.assertEqual(self.site.events, [])

    def test_a_store_that_joins_a_group_joins_its_promotions_and_coupons_and_one_that_leaves_goes(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.site.put(C, "TEN", ["A"], ["Coast"])
        self.feed()
        self.site.group("Coast", "ABCD")
        self.feed()
        for n, dt in (("Winter", P), ("TEN", C)):
            self.assertEqual(self.site.stores(n, dt), marked(*"ABCD"))
        self.site.group("Coast", "CD")
        self.feed()
        for n, dt in (("Winter", P), ("TEN", C)):
            self.assertEqual(self.site.stores(n, dt), marked(*"CD"))

    def test_two_groups_and_a_store_in_both(self):
        self.site.group("Airport", "CE")
        self.site.put(P, "Winter", ["A"], ["Coast", "Airport"])
        self.feed()
        self.assertEqual(self.site.stores("Winter"), marked(*"ABCE"))
        self.site.group("Coast", "AB")                  # C leaves one of its two groups
        self.feed()
        self.assertEqual(self.site.stores("Winter"), marked(*"ABCE"))
        self.site.group("Airport", "E")                 # and then the other
        self.feed()
        self.assertEqual(self.site.stores("Winter"), marked(*"ABE"))

    def test_a_groups_store_a_person_deletes_comes_back(self):
        self.site.put(P, "Winter", [row("A", "A"), row("B", "B")], ["Coast"])
        self.feed()
        self.assertEqual(self.site.stores("Winter"), marked(*"ABC"))

    def test_a_typed_store_outside_the_groups_stays_and_so_does_a_marked_row_retyped(self):
        self.site.put(P, "Winter", ["A", "E", row("F", "C")], ["Coast"])
        self.feed()
        self.compare()
        self.assertEqual(self.site.stores("Winter"), [("A", "A"), ("E", None), ("F", "C"), ("B", "B"), ("C", "C")])

    def test_a_duplicate_follows_its_groups(self):
        self.site.put(P, "Winter 2", [row("A", "A"), row("B", "B"), row("C", "C"), "E"], ["Coast"])
        self.site.group("Coast", "AB")
        self.feed()
        self.assertEqual(self.site.stores("Winter 2"), [*marked(*"AB"), ("E", None)])

    # ── what is never written ──

    def test_a_record_that_names_no_group_is_never_read_whole_nor_written(self):
        self.site.put(P, "Plain", ["A", row("B", "B")], [])
        self.feed()
        self.compare()
        self.assertEqual((self.site.saves, self.site.stores("Plain")), ([], [("A", None), ("B", "B")]))
        self.assertEqual(self.site.events, [])
        self.assertFalse([a for a in self.site.asked if "Detail" in a[1]])

    def test_taking_every_group_off_keeps_the_stores_and_their_marks(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.feed()
        self.site.touch(P, "Winter", **{sg.GROUPS: []})
        self.site.group("Coast", "D")
        self.feed()
        self.compare()
        self.assertEqual(self.site.stores("Winter"), marked(*"ABC"))
        self.site.touch(P, "Winter", **{sg.GROUPS: [{"store_group": "Coast"}]})     # picked again: the marked rows follow
        self.feed()
        self.assertEqual(self.site.stores("Winter"), marked("D"))

    def test_a_promotion_that_ended_two_days_ago_is_left_alone_and_one_extended_is_not(self):
        for n, end in (("Ended", "2026-12-22"), ("Yesterday", "2026-12-23")):
            self.site.put(P, n, ["A"], ["Coast"], has_valid_date=1, end_date=end)
        self.site.put(P, "Unticked", ["A"], ["Coast"], has_valid_date=0, end_date="2020-01-01")
        self.feed()
        self.compare()
        self.assertEqual(sorted(self.site.saves), ["Unticked", "Yesterday"])
        self.assertEqual(self.site.stores("Ended"), [("A", None)])
        self.site.touch(P, "Ended", end_date="2027-01-31")
        self.feed()
        self.assertEqual(self.site.stores("Ended"), marked(*"ABC"))

    def test_ended_records_are_left_out_at_the_site(self):
        for n in range(3):
            self.site.put(P, f"Old {n}", ["A"], ["Coast"], has_valid_date=1, end_date="2026-01-31")
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.assertEqual(self.compare()["records"], 1)

    def test_a_promotion_that_ends_between_the_reads_is_left_alone(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.once("list", "Winter", lambda: self.site.touch(P, "Winter", has_valid_date=1, end_date="2026-12-01"))
        self.compare()
        self.assertEqual(self.site.saves, [])

    def test_one_that_is_switched_off_is_kept_in_step(self):
        self.site.put(P, "Winter", ["A"], ["Coast"], active=0)
        self.feed()
        self.assertEqual(self.site.stores("Winter"), marked(*"ABC"))

    def test_a_second_pass_with_nothing_changed_saves_nothing_and_opens_no_rows(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.feed()
        self.site.asked.clear()
        self.assertEqual((self.compare()["saved"], self.site.saves), (0, ["Winter"]))
        self.assertFalse([a for a in self.site.asked if "Detail" in a[1]])

    # ── a person's save wins ──

    def once(self, what, name, act):
        """``act`` runs once, just before the site answers that call for that record."""
        def before(w, n):
            if (w, n) == (what, name) and not getattr(self, "acted", False):
                self.acted = True
                act()
        self.acted, self.site.before = False, before

    def test_a_persons_save_just_before_ours_wins_and_the_next_pass_writes(self):
        for what in ("save", "rows", "group"):
            with self.subTest(what):
                self.site.put(P, "Winter", ["A"], ["Coast"])
                name = "Coast" if what == "group" else "Winter"
                acts = [0]

                def before(w, n, what=what, name=name):
                    # the group is read twice: once to see the record is behind, once for the plan
                    if (w, n) == (what, name):
                        acts[0] += 1
                        if acts[0] == (2 if what == "group" else 1):
                            rows = self.site.recs[P]["Winter"][sg.TABLE] + [self.site.row({**row("E"), sg.MARK: None})]
                            self.site.touch(P, "Winter", **{sg.TABLE: rows})
                self.site.before = before
                self.assertEqual(self.feed()["later"], 1)
                self.assertEqual(self.site.stores("Winter"), [("A", None), ("E", None)])
                self.assertEqual({e["doc_name"] for e in self.site.events} & {"Winter"}, {"Winter"})
                self.site.before = lambda *_: None
                self.feed()
                self.assertEqual(self.site.stores("Winter"), [("A", "A"), ("E", None), ("B", "B"), ("C", "C")])
                self.assertEqual(self.site.events, [])

    def test_groups_taken_off_after_the_compare_read_bring_nothing_back(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.feed()
        self.site.group("Coast", "ABCD")

        def person():
            rows = [r for r in self.site.recs[P]["Winter"][sg.TABLE] if r["source"] == "A"]
            self.site.touch(P, "Winter", **{sg.GROUPS: [], sg.TABLE: rows})
        self.once("list", "Winter", person)
        self.compare()
        self.assertEqual((self.site.stores("Winter"), self.site.saves), (marked("A"), ["Winter"]))

    def test_groups_taken_off_between_the_record_and_its_rows_bring_nothing_back(self):
        """The rows are the same rows, so only the stamp read before them tells."""
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.once("rows", "Winter", lambda: self.site.touch(P, "Winter", **{sg.GROUPS: []}))
        self.assertEqual(self.feed()["later"], 1)
        self.assertEqual((self.site.stores("Winter"), self.site.saves), ([("A", None)], []))

    def test_a_pass_that_holds_an_older_list_of_a_group_writes_the_newer(self):
        """The compare read the group before someone changed it; the feed's pass has already brought the promotion in step."""
        self.site.put(P, "Winter", marked_rows(*"ABC"), ["Coast"])
        self.site.put(P, "Spring", ["A"], ["Coast"])

        def person():
            self.site.group("Coast", "AB")
            self.site.put(P, "Winter", marked_rows(*"AB"), ["Coast"])
        old = app.Pass(self.site, app.datetime.date(2026, 12, 24))
        found = old.find(P, [])
        old.known("Coast")
        person()
        with contextlib.redirect_stdout(io.StringIO()):
            old.work([(P, r) for r in found])
        self.assertEqual((self.site.stores("Winter"), self.site.stores("Spring")), (marked(*"AB"), marked(*"AB")))

    # ── a read that did not bring everything ──

    def test_more_than_twenty_stores_and_promotions_and_a_typed_store_at_row_25(self):
        stores = [f"S{n:02d}" for n in range(24)]
        self.site.group("Big", stores)
        for n in range(23):
            self.site.put(P, f"P{n:02d}", ["S00"], ["Big", "Coast"])
        self.site.put(P, "Typed", [*({**row(s), "mark": s} for s in stores), "E"], ["Big"])
        self.feed()
        self.site.group("Big", stores + ["S24"])
        self.compare()
        for n in range(23):
            self.assertEqual({s for s, m in self.site.stores(f"P{n:02d}") if s == m}, {*stores, "S24", *"ABC"})
        self.assertIn(("E", None), self.site.stores("Typed"))
        self.assertEqual(len(self.site.stores("Typed")), 26)

    def test_the_tables_of_many_records_are_read_a_batch_at_a_time(self):
        for n in range(120):
            self.site.put(P, f"P{n:03d}", marked_rows(*"ABC"), ["Coast"])
        self.assertEqual(self.compare()["records"], 120)
        asked = [len(json.loads(q["filters"])[-1][-1]) for _, path, q in self.site.asked if path.endswith(P) and sg.TABLE in q["fields"]]
        self.assertEqual(asked, [50, 50, 20])

    def test_groups_taken_off_between_the_names_and_the_tables_change_nothing(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        listed = self.site.listed

        def late(dt, q):
            got = listed(dt, q)
            if dt == P and sg.TABLE not in q["fields"]:
                self.site.touch(P, "Winter", **{sg.GROUPS: []})
            return got
        self.site.listed = late
        self.assertEqual((self.compare()["later"], self.site.saves), (0, []))

    def test_a_read_cut_short_changes_nothing(self):
        self.site.put(P, "Winter", [row(f"S{n:02d}") for n in range(25)], ["Coast"])
        listed = self.site.listed
        self.site.listed = lambda dt, q: listed(dt, q)[:20] if dt in sg.ROW.values() else listed(dt, q)
        self.assertEqual((self.feed()["later"], self.site.saves), (1, []))
        self.assertTrue(self.site.events)

    def test_a_missing_mark_column_changes_nothing(self):
        self.site.put(P, "Winter", marked_rows(*"ABCD"), ["Coast"])
        self.site.lost = {sg.MARK}
        self.assertEqual((self.feed()["later"], self.site.saves), (1, []))

    def test_a_record_read_with_no_store_row_changes_nothing(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        listed = self.site.listed
        self.site.listed = lambda dt, q: [] if dt in sg.ROW.values() else listed(dt, q)
        self.assertEqual((self.feed()["later"], self.site.saves), (1, []))

    def test_one_of_two_groups_that_cannot_be_read_changes_nothing(self):
        self.site.group("Airport", "D")
        self.site.put(P, "Winter", marked_rows(*"ABCD"), ["Coast", "Airport"])
        self.site.recs[sg.GROUP]["Airport"]["stores"] = []
        self.assertEqual((self.feed()["later"], self.site.saves), (1, []))
        self.site.broken = {f"{sg.GROUP}/Airport": (500, "")}
        self.assertEqual((self.compare()["later"], self.site.saves), (1, []))
        self.assertEqual(self.site.stores("Winter"), marked(*"ABCD"))

    def test_every_other_column_and_field_is_as_it_was(self):
        self.site.put(P, "Winter", [{**row("A"), "note": "ann's"}, {**row("GOLD", None, "Loyalty Level"), "note": "kept"}], ["Coast"], active=1)
        was = json.loads(json.dumps(self.site.recs[P]["Winter"]))
        self.feed()
        now = self.site.recs[P]["Winter"]
        self.assertEqual({k: v for k, v in now.items() if k not in (sg.TABLE, "modified")}, {k: v for k, v in was.items() if k not in (sg.TABLE, "modified")})
        for a, b in zip(was[sg.TABLE], now[sg.TABLE]):
            self.assertEqual({k: v for k, v in a.items() if k != sg.MARK}, {k: b[k] for k in a if k != sg.MARK})
        self.assertEqual(now[sg.TABLE][1][sg.MARK], None)

    # ── what a refusal says ──

    def test_a_refused_save_shows_on_the_group_after_the_compare_and_goes_once_it_is_right(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.site.refuse["Winter"] = ("ValidationError", "Item <b>MILK</b> is added in the exclusion list.")
        got = self.feed()
        self.assertEqual((got["refused"], self.site.events, self.site.says("Coast")), (1, [], ""))
        self.compare()
        self.assertEqual(self.site.says("Coast"), "Promotion Winter: Item MILK is added in the exclusion list.")
        self.assertNotIn("Winter", self.log)
        self.assertNotIn("MILK", self.log)
        self.assertEqual(self.compare()["notes"], 0)                # said once
        self.site.refuse.clear()
        self.compare()
        self.assertEqual((self.site.says("Coast"), self.site.stores("Winter")), ("", marked(*"ABC")))

    def test_the_line_goes_when_the_record_drops_the_group_or_ends(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.site.put(P, "Spring", ["A"], ["Coast"])
        self.site.refuse = {"Winter": ("ValidationError", "No."), "Spring": ("ValidationError", "No.")}
        self.compare()
        self.assertEqual(self.site.says("Coast"), "Promotion Spring: No.\nPromotion Winter: No.")
        self.site.touch(P, "Winter", **{sg.GROUPS: []})
        self.compare()
        self.assertEqual(self.site.says("Coast"), "Promotion Spring: No.")
        self.site.touch(P, "Spring", has_valid_date=1, end_date="2026-12-01")
        self.compare()
        self.assertEqual(self.site.says("Coast"), "")

    def test_a_line_stays_while_its_record_is_held_by_another_save(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.site.refuse["Winter"] = ("ValidationError", "No.")
        self.compare()
        self.site.refuse["Winter"] = ("QueryDeadlockError", "")
        self.compare()
        self.assertEqual(self.site.says("Coast"), "Promotion Winter: No.")

    def test_a_refusal_with_no_words_says_so_and_never_the_code(self):
        self.site.put(C, "TEN", ["A"], ["Coast"])
        self.site.refuse["TEN"] = ("SomethingError", "")
        self.compare()
        self.assertEqual(self.site.says("Coast"), "Coupon TEN: iVendNext refused the save and gave no reason.")

    def test_a_save_in_the_way_writes_no_line_and_the_event_waits(self):
        for kind in ("TimestampMismatchError", "QueryDeadlockError", "QueryTimeoutError", "DocumentLockedError", "DoesNotExistError"):
            with self.subTest(kind):
                self.site.put(P, "Winter", ["A"], ["Coast"])
                self.site.refuse["Winter"] = (kind, "Try again")
                self.assertEqual(self.feed()["later"], 1)
                self.assertEqual({e["doc_name"] for e in self.site.events}, {"Coast", "Winter"})
                self.compare()
                self.assertEqual(self.site.says("Coast"), "")
                self.site.refuse.clear()
                self.feed()
                self.assertEqual((self.site.events, self.site.stores("Winter")), ([], marked(*"ABC")))
                self.site.group("Coast", "ABC")

    def test_a_group_someone_is_saving_keeps_their_save(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.site.refuse["Winter"] = ("ValidationError", "No.")
        answer = self.site.answer

        def meanwhile(method, *a):
            if method == "PUT":
                self.site.group("Coast", "ABCD")
            return answer(method, *a)
        self.site.answer = meanwhile
        self.assertEqual(self.compare()["notes"], 0)
        self.assertEqual([r["store"] for r in self.site.recs[sg.GROUP]["Coast"]["stores"]], list("ABCD"))

    def test_a_group_someone_saves_after_the_list_keeps_their_save(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.site.refuse["Winter"] = ("ValidationError", "No.")
        update = self.site.update

        def late(*a):
            stamps.append(a[2]["modified"])
            self.site.group("Coast", "ABCD")
            return update(*a)
        stamps, listed = [], self.site.recs[sg.GROUP]["Coast"]["modified"]
        self.site.update = late
        self.compare()
        self.assertEqual((stamps, self.site.says("Coast")), ([listed], ""))

    # ── the events ──

    def test_the_event_of_a_group_waits_for_every_promotion_that_names_it(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.site.put(P, "Spring", ["A"], ["Coast"])
        self.feed()
        self.site.group("Coast", "ABCD")
        self.site.group("Airport", "E")
        self.site.refuse["Spring"] = ("QueryDeadlockError", "")
        self.feed()
        self.assertEqual([e["doc_name"] for e in self.site.events], ["Coast"])
        self.assertEqual(self.site.stores("Winter"), marked(*"ABCD"))

    def test_an_event_lost_is_made_good_by_the_compare(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.site.events.clear()
        self.assertEqual(self.feed()["saved"], 0)
        self.assertEqual(self.compare()["saved"], 1)
        self.assertEqual(self.site.stores("Winter"), marked(*"ABC"))

    def test_a_pass_that_runs_out_of_time_stops_between_two_records_and_the_next_carries_on(self):
        for n in range(6):
            self.site.put(P, f"P{n}", ["A"], ["Coast"])
        left = iter([True, True, False])
        more = app.Pass.__init__
        self.addCleanup(setattr, app.Pass, "__init__", more)
        app.Pass.__init__ = lambda s, door, today, m=None: more(s, door, today, lambda: next(left, False))
        got = self.feed()
        self.assertEqual((got["saved"], got["later"], len(self.site.saves)), (2, 4, 2))
        self.assertEqual(len([e for e in self.site.events if e["doc_type"] == P]), 4)
        self.assertIn("Coast", {e["doc_name"] for e in self.site.events})
        app.Pass.__init__ = more
        self.feed()
        self.assertEqual((len(self.site.saves), self.site.events), (6, []))

    def test_a_long_list_of_events_and_of_names_stays_under_the_sites_line(self):
        for n in range(620):
            self.site.put(P, f"Знижка на морському узбережжі номер {n:03d}", ["A"], ["Coast"] if n % 100 == 0 else [])
        got = self.feed()
        self.assertEqual((got["events"], got["done"], got["saved"], self.site.events), (621, 621, 7, []))

    def test_a_record_deleted_since_its_event_is_done(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        del self.site.recs[P]["Winter"]
        self.feed()
        self.assertEqual(self.site.events, [])

    # ── what arrives and what is written down ──

    def test_no_item_no_discount_and_no_coupon_code_arrives_and_the_log_names_nothing(self):
        self.site.put(C, "TEN", ["A"], ["Coast"])
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.feed()
        log = self.log
        self.compare()
        self.assertNotIn("SECRET", json.dumps(self.site.answers))
        for word in ("TEN", "Winter", "Coast", "ann@"):
            self.assertNotIn(word, log + self.log)

    def test_the_refusals_kind_is_read_from_the_trace_and_a_trace_is_never_shown(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.site.refuse["Winter"] = ("ValidationError", "First line.\nSecond line.")
        self.compare()
        self.assertEqual(self.site.says("Coast"), "Promotion Winter: First line. Second line.")

    def test_a_retailer_that_cannot_be_reached_is_said_and_nothing_is_marked(self):
        self.site.put(P, "Winter", ["A"], ["Coast"])
        self.site.broken = {"feed.events": (None, "")}
        self.assertIn("error", self.feed())
        self.assertEqual(len(self.site.events), 2)


def marked_rows(*stores):
    return [row(s, s) for s in stores]


class ManyTest(unittest.TestCase):
    """Many retailers: the handshake's store, a claim for each job, each retailer on its own."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(sg.use_prefix, "PP GRP")
        self.doors = {}
        conf = {"IVN_LIBRARY_APP": "ivendnext_grp", "GRP_PREFIX": "IVENDNEXT GRP", "IVN_SHOPS_FILE": os.path.join(self.dir.name, "shops.json")}
        self.svc = app.Service(conf, tenants=lambda url, key: self.doors[url], now=lambda: NOW)
        for n in ("one", "two"):
            url = f"https://{n}.example"
            self.svc.store.put(f"{n}.example", {"url": url, "secrets": {"user:ivendnext_grp@integration.example": "k:s"}})
            self.doors[url] = site = standin.Site()
            site.group("Coast", "ABC")
            site.put(P, "Winter", ["A"], ["Coast"])

    def run_job(self, job):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.svc.run(job)

    def test_each_retailer_is_brought_in_step_and_one_ones_trouble_stops_no_other(self):
        self.doors["https://one.example"].broken = {"feed.events": (500, "")}
        got = self.run_job("feed")
        self.assertIn("error", got["one.example"])
        self.assertEqual(self.doors["https://two.example"].stores("Winter"), marked(*"ABC"))
        self.assertIn("ivendnext_grp_store", self.doors["https://two.example"].recs[P]["Winter"][sg.TABLE][0])

    def test_sites_that_do_not_answer_hold_up_no_other(self):
        """Two sites take their first call and say nothing until the third retailer's pass is over. A pass that starts meanwhile
        serves the third again and leaves those two alone."""
        store = self.svc.store
        store.put("zoe.example", {"url": "https://zoe.example", "secrets": {"user:x@y": "k:s"}})
        for job, what in (("feed", "feed.events"), ("compare", "")):
            with self.subTest(job):
                over, gone, waited, out, delete = threading.Event(), threading.Event(), [], {}, app.shops.FileStore.delete
                self.doors["https://zoe.example"] = good = standin.Site()
                good.group("Coast", "ABC")
                good.put(P, "Winter", ["A"], ["Coast"])

                class Silent:
                    def call(self, *a):
                        waited.append(over.wait(10))
                        raise app.TenantError("POST -> TimeoutError")

                    rows = lambda self, *a, **k: self.call()  # noqa: E731
                self.doors["https://one.example"] = self.doors["https://two.example"] = Silent()

                def released(name):
                    delete(store, name)
                    if name == f"{job}|zoe.example":
                        gone.set()
                store.delete = released
                with contextlib.redirect_stdout(io.StringIO()):
                    first = threading.Thread(target=lambda: out.update(self.svc.run(job)))
                    first.start()
                    self.assertTrue(gone.wait(5), "the third retailer waited for the two that do not answer")
                    self.assertEqual(good.stores("Winter"), marked(*"ABC"))
                    self.assertEqual(sorted(self.svc.run(job)), ["zoe.example"])
                    over.set()
                    first.join()
                self.assertEqual((waited, out["one.example"], out["zoe.example"]["saved"]), ([True, True], {"error": "POST -> TimeoutError"}, 1))
                self.assertFalse([k for k in json.load(open(store.path)) if "|" in k])

    def test_no_record_is_begun_in_a_passs_last_seconds(self):
        """The time is nearly up when the events have been read: nothing is saved, no event is marked done, and the next pass does it."""
        clock, site = [0.0], self.doors["https://one.example"]
        self.svc.store.delete("two.example")
        self.svc.clock, before = lambda: clock[0], site.before
        site.before = lambda what, name: clock.__setitem__(0, 900 - app.SPARE_S + 1)
        got = self.run_job("feed")["one.example"]
        self.assertEqual((got["later"], got["saved"], got["done"]), (1, 0, 0))
        clock[0], site.before = 0.0, before
        got = self.run_job("feed")["one.example"]
        self.assertEqual((got["later"], got["saved"]), (0, 1))

    def test_a_retailer_with_no_key_yet_is_not_set_up(self):
        self.svc.store.put("one.example", {"url": "https://one.example", "secrets": {}})
        self.assertEqual(self.run_job("feed")["one.example"], {"state": "not_set_up"})

    def test_one_job_for_one_retailer_runs_once_at_a_time_and_the_other_job_beside_it(self):
        self.assertTrue(self.svc.store.claim("feed|one.example", 4_000_000_000, 1))
        self.assertEqual(sorted(self.run_job("feed")), ["two.example"])
        self.assertEqual(sorted(self.run_job("compare")), ["one.example", "two.example"])

    def test_the_schedules_names_choose_the_job(self):
        ran = []
        self.svc.run = lambda job, seconds: ran.append(job) or {}
        for n in ("feed", "compare"):
            app.scheduled(self.svc, n)
        self.assertEqual(ran, ["feed", "compare"])

    def test_the_library_copy_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_grp"}, store=object())

    def test_health_the_handshake_and_nothing_else(self):
        self.assertEqual(self.svc.handle("GET", "/health", {}, b""), (200, {"ok": 1}))
        self.assertEqual(self.svc.handle("GET", "/", {}, b"")[0], 404)
        self.assertIn(self.svc.handle("POST", app.shops.CONNECT, {}, b"{}")[0], (400, 401, 403))


if __name__ == "__main__":
    unittest.main()
