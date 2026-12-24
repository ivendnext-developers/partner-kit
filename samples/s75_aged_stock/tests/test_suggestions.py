"""S75 0.2.0 on a retailer's site that has the update: a store that sells the item suggested on each line, one store's room
given once over the chain; a blank quantity; a draft for no more than is left; a review half decided over two nights; the
first night after the update; two retailers in one pass; every address short enough for the site.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import os
import sys
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_service as base  # noqa: E402
from test_service import ags, app  # noqa: E402

DAY = "16 Dec 2025"


def old(item, aged, days, stock=None):
    return {"item_code": item, "item_group": "Tools", "qty": stock or aged, "range2": aged, "earliest": days}


class Chain(unittest.TestCase):
    """Four stores hold an old drill; Best sold 50 of it in 90 days and holds 5, so it has room for 45; Web, the web
    orders' warehouse, sold 900 and is no store. By hand: Store A (400 days old, 30) 30, Store B (300 days, 60) the 15 left."""

    def setUp(self):
        self.shop = base.Shop()
        for n in ("Store C", "Best", "Web"):
            self.shop.stores[n] = {"company": "Co", "pp_ags_reviewer": "mgr@c" if n == "Store C" else ""}
        self.shop.tills = [{"warehouse": w} for w in ("Store A", "Store B", "Store C", "Best", "Best")]
        self.shop.ageing = {"Store A": [old("DRILL", 30, 400)], "Store B": [old("DRILL", 60, 300)], "Store C": [old("DRILL", 20, 200)]}
        self.shop.sell("DRILL", "Best", 53)
        self.shop.sell("DRILL", "Best", -3, kind="Delivery Note")                       # brought back
        self.shop.sell("DRILL", "Best", 40, on="2025-08-01")                            # over 90 days ago
        self.shop.sell("DRILL", "Best", 10, kind="Stock Entry")                         # moved, not sold
        self.shop.sell("DRILL", "Web", 900)
        self.shop.bins = {("DRILL", "Best"): {"actual_qty": 2, "indented_qty": 2, "ordered_qty": 1}, ("DRILL", "Store A"): 30,
                          ("DRILL", "Store B"): 60, ("DRILL", "Store C"): 20}
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop, now=lambda: base.NOW)

    def reviewed(self):
        return self.svc.review_site(self.shop, now=True)

    def of(self, store):
        got = [r for r in self.shop.all(ags.REVIEW).values() if r["store"] == store]
        self.assertEqual(len(got), 1, f"{store}: {len(got)} reviews")
        return got[0]

    def line(self, store):
        return self.of(store)["lines"][0]

    def says(self, store):
        ln = self.line(store)
        return ln.get("suggested_store"), ln.get("sold_there"), ln.get("could_send"), ln.get("qty")

    def approve(self, *stores):
        for s in stores:
            self.shop.person(ags.REVIEW, self.of(s)["name"], ags.R_APPROVED)

    def drafts(self):
        return {(i["s_warehouse"], i.get("t_warehouse"), i["item_code"]): i["qty"]
                for d in self.shop.all("Stock Entry").values() for i in d["items"]}

    def actions(self):
        return {a["store"]: a for a in self.shop.all(ags.ACTION).values()}


class ShareTest(Chain):
    def test_three_stores_are_offered_one_stores_room_once(self):
        self.assertEqual(self.reviewed()["made"], 3)
        self.assertEqual([self.says(s) for s in ("Store A", "Store B", "Store C")],
                         [("Best", 50, 30, 0), ("Best", 50, 15, 0), (None, None, None, 0)])

    def test_a_blank_quantity_sends_what_the_store_could_take_and_head_office_reads_it_first(self):
        self.reviewed()
        for s in ("Store A", "Store B", "Store C"):
            self.line(s)["treatment"] = ags.TRANSFER
        self.line("Store C").update(to_store="Best")                                    # its own choice: all 20, over the room
        for s in ("Store A", "Store B", "Store C"):
            self.shop.person(ags.REVIEW, self.of(s)["name"], ags.R_PROPOSED)
        self.assertEqual(self.svc.pass_site(self.shop)["filled"], 3)
        self.assertEqual([(self.line(s)["to_store"], self.line(s)["qty"]) for s in ("Store A", "Store B", "Store C")],
                         [("Best", 30), ("Best", 15), ("Best", 20)])
        self.assertEqual(self.svc.pass_site(self.shop)["filled"], 0)                    # written once
        self.approve("Store A", "Store B", "Store C")
        self.svc.pass_site(self.shop)
        self.assertEqual(self.drafts(), {("Store A", "Best", "DRILL"): 30, ("Store B", "Best", "DRILL"): 15, ("Store C", "Best", "DRILL"): 20})

    def test_approved_before_the_blanks_were_written_the_same_goes(self):
        self.reviewed()
        self.line("Store B")["treatment"] = ags.TRANSFER
        self.approve("Store B")
        self.svc.pass_site(self.shop)
        self.assertEqual(self.drafts(), {("Store B", "Best", "DRILL"): 15})

    def test_a_blank_quantity_for_another_treatment_is_all_of_the_old_stock(self):
        self.reviewed()
        self.line("Store B")["treatment"] = ags.WRITE_OFF
        self.approve("Store B")
        self.svc.pass_site(self.shop)
        self.assertEqual(self.drafts(), {("Store B", None, "DRILL"): 60})

    def test_the_stores_maximum_holds(self):
        self.shop.maxima[("DRILL", "Best")] = 25                                        # 25 - 5 = 20
        self.reviewed()
        self.assertEqual([self.says(s)[:3] for s in ("Store A", "Store B")], [("Best", 50, 20), (None, None, None)])

    def test_a_read_the_site_refuses_leaves_the_review_without_a_suggestion(self):
        self.shop.silent.add("Stock Ledger Entry")
        out = self.reviewed()
        self.assertEqual((out["made"], out["no_suggestions"], self.says("Store A")), (3, 1, (None, None, None, 0)))

    def test_a_stores_reviews_run_out_of_time_what_was_read_is_written(self):
        real, calls = self.shop.report, []

        def slow(name, filters):
            calls.append(filters["warehouse"])
            if len(calls) == 1:
                clock[0] += 1000
            return real(name, filters)
        clock, was = [0.0], app.time.monotonic
        self.shop.report, app.READERS = slow, 1
        app.time.monotonic = lambda: clock[0]
        try:
            out = self.svc.review_site(self.shop, 900, now=True)
        finally:
            app.time.monotonic = was
        self.assertEqual((out["made"], out["later"], calls), (1, 2, ["Store A"]))
        self.assertEqual(self.says("Store A")[:3], ("Best", 50, 30))


class TwoNightsTest(Chain):
    def test_a_line_marked_transfer_keeps_its_store_and_figure_and_no_other_store_is_offered_that_room(self):
        self.reviewed()
        self.line("Store B")["treatment"] = ags.TRANSFER                                # it could send 15, and is left half decided
        self.shop.ageing["Store A"] = [old("DRILL", 44, 401)]                           # more of A's stock grew old
        self.shop.bins[("DRILL", "Store A")] = 44
        self.reviewed()
        self.assertEqual(self.says("Store B"), ("Best", 50, 15, 0))
        self.assertEqual(self.says("Store A"), ("Best", 50, 30, 0))                     # 45 less the 15 B was promised
        self.assertEqual(self.line("Store B")["treatment"], ags.TRANSFER)
        self.reviewed()
        self.assertEqual((self.says("Store B"), self.says("Store A")), (("Best", 50, 15, 0), ("Best", 50, 30, 0)))

    def test_room_is_held_by_a_proposed_review_an_approved_one_and_an_open_transfer(self):
        self.reviewed()
        self.line("Store A")["treatment"] = ags.TRANSFER                                # 30 of the 45
        for step in ("proposed", "approved", "drafted"):
            if step == "proposed":
                self.shop.person(ags.REVIEW, self.of("Store A")["name"], ags.R_PROPOSED)
            elif step == "approved":
                self.approve("Store A")
            else:
                self.svc.pass_site(self.shop)
            self.reviewed()
            self.assertEqual(self.says("Store B")[:3], ("Best", 50, 15), step)
        self.assertEqual(len([r for r in self.shop.all(ags.REVIEW).values() if r["store"] == "Store A"]), 1)     # nothing listed twice

    def test_a_line_not_decided_when_another_store_takes_the_room_shows_what_is_left(self):
        self.reviewed()
        self.line("Store B").update(treatment=ags.TRANSFER, qty=40)                     # 40 of the 45
        self.reviewed()
        self.assertEqual((self.says("Store A")[:3], self.says("Store C")[:3]), (("Best", 50, 5), (None, None, None)))


class SoldMeanwhileTest(Chain):
    def approved(self, treatment, left):
        self.reviewed()
        self.line("Store A").update(treatment=treatment, note="agreed by phone")
        self.shop.bins[("DRILL", "Store A")] = left                                     # sold while head office decided
        self.approve("Store A")
        self.svc.pass_site(self.shop)

    def test_the_draft_the_action_and_the_todo_are_for_what_is_left(self):
        self.approved(ags.TRANSFER, 22)
        self.assertEqual(self.drafts(), {("Store A", "Best", "DRILL"): 22})
        a = self.actions()["Store A"]
        self.assertEqual((a["qty"], a["note"]), (22, f"30 approved, 22 in stock on {DAY}."))
        todo = next(t for t in self.shop.all("ToDo").values() if t["reference_name"] == a["name"])
        self.assertIn("Transfer 22 of DRILL", todo["description"])

    def test_with_none_left_there_is_no_action_and_the_line_says_so(self):
        for left in (0, -4):
            with self.subTest(left):
                self.setUp()
                self.approved(ags.WRITE_OFF, left)
                self.assertEqual((self.drafts(), self.actions()), ({}, {}))
                self.assertEqual(self.line("Store A")["note"], f"None left on {DAY}. agreed by phone")
                self.assertEqual(self.of("Store A")["actions_made"], 1)

    def test_a_pass_that_got_no_answer_makes_no_second_draft(self):
        real, sent = self.shop.insert, []

        def insert(doctype, body):
            made = real(doctype, body)
            if doctype == "Stock Entry" and not sent:
                sent.append(made)
                raise app.TenantError("POST Stock Entry -> TimeoutError")               # made, but the answer never came
            return made
        self.shop.insert = insert
        self.approved(ags.TRANSFER, 30)
        self.assertEqual(self.of("Store A")["actions_made"], 0)
        self.svc.pass_site(self.shop)
        self.assertEqual((len(self.shop.all("Stock Entry")), self.actions()["Store A"]["draft"]), (1, sent[0]["name"]))

    def test_a_cancelled_step_lets_go_of_its_draft_and_says_what_to_do_with_it(self):
        self.approved(ags.TRANSFER, 30)
        a = self.actions()["Store A"]
        name = a["draft"]
        self.shop.person(ags.ACTION, a["name"], ags.A_CANCELLED)
        self.assertEqual(self.svc.pass_site(self.shop)["dropped"], 1)
        self.assertEqual((a["draft"], a["done_note"]), (None, f"Cancelled: before anyone submits the draft {name}, take this item off it, or delete it"))
        self.assertEqual(self.svc.pass_site(self.shop)["dropped"], 0)

    def test_a_strangers_entry_with_a_deleted_drafts_number_finishes_nothing(self):
        self.approved(ags.TRANSFER, 30)
        name = self.actions()["Store A"]["draft"]
        self.shop.all("Stock Entry")[name].update(docstatus=1, items=[{"item_code": "SOAP", "s_warehouse": "Store A", "qty": 1}])
        self.assertEqual(self.svc.pass_site(self.shop)["done"], 0)
        self.shop.all("Stock Entry")[name]["items"] = [{"item_code": "DRILL", "s_warehouse": "Store A", "qty": 28}]
        self.assertEqual(self.svc.pass_site(self.shop)["done"], 1)                      # 28 on the shelf, not 30: done all the same
        self.assertEqual((self.actions()["Store A"]["workflow_state"], self.actions()["Store A"]["finished_as"]), (ags.A_DONE, ags.DONE))


class UpdateTest(Chain):
    def test_the_first_night_after_the_update_keeps_the_choices_and_clears_what_the_app_wrote(self):
        self.shop.new = False
        self.shop.steps = {k: None for k in self.shop.steps}
        self.reviewed()
        self.assertEqual([self.line(s)["qty"] for s in ("Store A", "Store B", "Store C")], [30, 60, 20])      # as 0.1.0 made it
        self.assertFalse(set(self.line("Store A")) & set(ags.SUGGESTED))
        self.line("Store B").update(treatment=ags.TRANSFER, to_store="Best")            # the app's own 60
        self.line("Store C").update(treatment=ags.MARK_DOWN)
        self.shop.new = True
        self.reviewed()
        self.assertEqual([self.says(s) for s in ("Store A", "Store B", "Store C")],
                         [("Best", 50, 30, 0), ("Best", 50, 15, 0), (None, None, None, 20)])
        self.assertEqual([self.line(s).get("treatment") or "" for s in ("Store A", "Store B", "Store C")], ["", ags.TRANSFER, ags.MARK_DOWN])
        self.line("Store B")["qty"] = 60                                                # now the manager's own word
        self.reviewed()
        self.assertEqual(self.line("Store B")["qty"], 60)


class ManyTest(unittest.TestCase):
    """Two retailers in one run, the first a slow one: each has its share of the time."""

    class Store:
        def __init__(self, *names):
            self.names, self.claims = names, set()

        def sites(self):
            return list(self.names)

        def claim(self, name, now, stale):
            self.claims.add(name)
            return True

        def delete(self, name):
            self.claims.discard(name)

        def get(self, site):
            return {"url": site, "secrets": {"user:1": "k:s"}}

    def run_all(self, job, zones):
        shops_, given = {}, {}
        for site, zone in zones.items():
            shops_[site] = base.Shop()
            shops_[site].zone = zone
        store = self.Store(*zones)
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_ags", "AGS_PREFIX": "PP AGS"}, store=store, tenants=lambda url, key: shops_[url],
                          now=lambda: base.NOW)
        for name in ("review_site", "pass_site"):
            real = getattr(svc, name)

            def timed(door, seconds=900, _real=real, **k):
                given[next(s for s, d in shops_.items() if d is door)] = seconds
                return _real(door, seconds, **k)
            setattr(svc, name, timed)
        out = svc.pass_all(900, job)
        self.assertEqual(store.claims, set())
        return out, given

    def test_the_review_shares_its_time_between_those_whose_hour_it_is(self):
        two = "America/Los_Angeles"
        out, given = self.run_all("review", {"one": two, "noon": "UTC", "two": two, "three": two})
        self.assertEqual(out["noon"], {"state": "not_the_hour"})
        self.assertEqual([out[s]["made"] for s in ("one", "two", "three")], [1, 1, 1])
        self.assertAlmostEqual(given["one"], 290, delta=2)                              # (900 - 30) / 3
        self.assertAlmostEqual(given["three"], 870, delta=5)

    def test_the_pass_gives_each_an_equal_share(self):
        _out, given = self.run_all("pass", {"one": "UTC", "two": "UTC"})
        self.assertAlmostEqual(given["one"], 435, delta=2)


class AddressTest(Chain):
    def test_every_address_stays_under_the_sites_limit(self):
        door, longest = app.Tenant("https://a-retailer-with-a-long-name.ivendnext.com", "k", "s"), {}

        def seen(method, url, what, body):
            u = urllib.parse.urlsplit(url)
            longest[what] = max(longest.get(what, 0), len(f"{method} {u.path}?{u.query} HTTP/1.1"))
            return {"data": []}
        door._open = seen
        names = [f"قميص-{i:05d}-أزرق" for i in range(400)] + [f"SHIRT-BLUE-{i:05d}" for i in range(400)]
        lines = [(st, "Co", {"item": n, "item_group": "Tools", "aged_qty": 1, "oldest_days": 200}) for st in ("Store A",) for n in names]
        real = door.rows
        door.rows = lambda dt, *a, **k: ([{"name": "Store B", "company": "Co"}] if dt == "Warehouse" else [{"warehouse": "Store B"}] if dt == "POS Profile"
                                         else [{"item_code": n, "warehouse": "Store B", "moved": -3} for n in names] + real(dt, *a, **k)[:0]
                                         if dt == "Stock Ledger Entry" else real(dt, *a, **k))
        stores = {"Store A": {"company": "Co", "reviewer": "m"}}
        ready = {"Store A": ({}, [w[2] for w in lines], False)}
        self.svc.suggest(door, ready, stores, {"Tools": 180}, base.datetime.date(2025, 12, 16), [], [])
        self.svc.blanks(door, {f"IVN-AGS-{i:05d}" for i in range(300)})
        self.svc.on_hand(door, "A store with a long name in a long street - Co", [dict(w[2], treatment=ags.TRANSFER) for w in lines])
        self.svc.drafts_submitted(door, True)
        self.assertEqual(set(longest) >= {"Stock Ledger Entry", "Bin", "Item", ags.REVIEW}, True, longest)
        self.assertLess(max(longest.values()), 4094, longest)


if __name__ == "__main__":
    unittest.main()
