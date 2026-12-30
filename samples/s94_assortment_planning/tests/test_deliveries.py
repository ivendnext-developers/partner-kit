"""Goods sent out to stores, end to end against the stand-in retailer: a receipt picked on the page *Send to stores*, worked out, corrected
and sent; the draft transfers; what became of them; a cancel; and the retailer's own steps. The figures are worked out by hand."""

import copy
import json
import unittest

from standin import NOW
from test_page import PageCase
from test_service import TODAY, ago, ahead, app, rng

import send  # noqa: E402

SE, MR, SED = "Stock Entry", "Material Request", "Stock Entry Detail"
#          store: (units it sold in 90 days, what it has of size 10, what it gets of 42): the design's example B
FLAGSHIP = {"Harbour Mall": (62, 2, 10), "Pier Nine": (48, 0, 12), "Union Square": (44, 5, 7), "Riverside": (36, 4, 5), "Northgate": (30, 6, 2), "Old Town": (26, 3, 4), "Station Hall": (22, 4, 2), "Airport": (12, 4, 0)}


class Out(PageCase):
    def setUp(self):
        super().setUp()
        self.d.store("Depot", custom_is_retail_store=0)
        for s in FLAGSHIP:
            self.d.store(s)
        self.d.cluster("Flagship", *FLAGSHIP)
        self.new = self.d.style("TR2", ("9", "10"), ("Slate",), warehouse="Depot")
        self.ten, self.nine = self.new["Slate", "10"], self.new["Slate", "9"]
        self.d.item("SOCK")
        for s, (sold, has, _gets) in FLAGSHIP.items():
            self.d.sold("SOCK", s, sold)
            self.d.put("Bin", f"{self.ten}@{s}", item_code=self.ten, warehouse=s, actual_qty=has, ordered_qty=0, indented_qty=0)
        self.range("TR2", "Flagship")
        self.d.brought("PR-1", "Depot", (self.ten, 42, 3), (self.nine, 16))
        self.open(page="deliver")

    def range(self, item, cluster="", store="", color="", **more):
        self.d.insert(rng.RANGE, {"item": item, "color": color, "cluster": cluster, "store": store, "in_range": 1, "from_date": ago(30), "to_date": None, "stop_on": None, "pair_key": rng.key_of(item, cluster, store, color), **more})

    def out(self, verb, **body):
        a = self.ask(f"out_{verb}", "deliver", **body)
        self.assertEqual(a["state"], "ok", a)
        return a

    def begin(self, items=None, receipt="PR-1", **more):
        return self.out("new", warehouse="Depot", receipt=receipt, items=items or [self.ten], **more)["name"]

    def work(self, name, **more):
        while not (a := self.out("work", name=name, **more))["done"]:
            more["since"] = a["since"]
        return a

    def item_of(self, name, item):
        return next(x for x in self.d.all(rng.ALLOCATION_ITEM, allocation=name) if x["item"] == item)

    def gets(self, name, item=None):
        return {s["store"]: s["gets"] for s in self.item_of(name, item or self.ten)["stores"]}

    def set(self, name, item=None, **body):
        return self.out("set", name=name, items=[self.item_of(name, item or self.ten)["name"]], **body)

    def example(self, **more):
        name = self.begin(**more)
        self.work(name)
        self.set(name, set={"least": 1, "most": 12})
        return name

    def a(self, name):
        return self.d.t[rng.ALLOCATION][name]

    def drafts(self, name):
        return {e[rng.FOR_STORE]: e for e in self.d.all(SE) if e[rng.SENT_FROM] == name}


class PickTest(Out):
    def test_the_receipts_of_the_last_thirty_days_the_newest_first(self):
        self.d.brought("PR-0", "Depot", (self.nine, 1), on=ago(31))
        self.d.brought("PR-2", "Depot", (self.ten, 5), on=ago(3))
        self.d.brought("PR-3", "Oak Street", (self.ten, 5))
        self.d.brought("PR-4", "Depot", (self.ten, 5))
        self.d.t["Purchase Receipt"]["PR-4"]["is_return"] = 1
        self.assertEqual(self.out("receipts", warehouse="Depot")["receipts"], [["PR-1", TODAY.isoformat(), 2, 58, 0, "", ""], ["PR-2", ago(3), 1, 5, 0, "", ""]])

    def test_what_a_receipt_brought_is_what_was_accepted(self):
        got = self.out("goods", warehouse="Depot", receipt="PR-1")["goods"]
        self.assertEqual(got, [["TR2", "Slate", "TR2", [self.ten, self.nine], 58, 58, 8]])      # 42 and 16: the 3 rejected are not among them

    def test_the_part_held_back_is_what_a_receipt_has_left_the_second_time(self):
        name = self.begin()
        self.work(name)
        self.set(name, set={"send_percent": 60})
        self.out("send", name=name)
        self.assertEqual(self.out("receipts", warehouse="Depot")["receipts"][0][4], 1)
        self.d.sold(self.ten, "Depot", 0, stock=500)         # there is plenty from before
        self.assertEqual(self.out("goods", warehouse="Depot", receipt="PR-1")["goods"][0][4:6], [17 + 16, 17 + 16])
        again = self.begin()
        self.work(again)
        self.assertEqual(self.item_of(again, self.ten)["send_now"], 17)

    def test_what_is_there_of_an_item_group(self):
        self.d.item("LACE", group="Boots")
        self.d.sold("LACE", "Depot", 0, stock=9)
        self.d.sold("SOCK", "Depot", 0, stock=30)
        got = self.out("goods", warehouse="Depot", group="Shoes")["goods"]
        self.assertEqual([(g[0], g[5], g[6]) for g in got], [("SOCK", 30, 0), ("TR2", 58, 8)])      # nobody ranges the socks: said, and not to be ticked

    def test_a_store_limited_person_is_told_whose_job_it_is(self):
        self.d.put("User Permission", "UP1", user="sam@ace.example", allow="Warehouse", for_value="Airport", applicable_for=None)
        a = self.open("sam@ace.example", "deliver")
        self.assertIn("Goods are sent out for the whole chain", a["elsewhere"])
        self.assertNotIn("warehouses", a)
        for verb in ("receipts", "goods", "new", "show", "set", "send", "work", "stores"):
            self.assertEqual(self.ask(f"out_{verb}", "deliver", warehouse="Depot", name="x")["state"], "refused", verb)

    def test_the_warehouses_offered_are_those_goods_are_kept_at(self):
        self.d.store("Road", custom_is_retail_store=0, warehouse_type="Transit")
        self.d.store("Rejects", custom_is_retail_store=0, is_rejected_warehouse=1)
        got = [w[0] for w in self.open(page="deliver")["warehouses"]]
        self.assertEqual((got[0], "Road" in got, "Rejects" in got, "Oak Street" in got), ("Depot", False, False, True))

    def test_its_calls_are_its_own_pages(self):
        self.open()
        self.assertEqual(self.ask("out_receipts", "plan", warehouse="Depot")["state"], "unknown")
        self.assertEqual(self.ask("lines", "deliver", **self.about())["state"], "unknown")
        self.open(page="look")
        self.assertEqual(self.ask("out_receipts", "look", warehouse="Depot")["state"], "unknown")

    def test_the_page_is_served(self):
        code, raw, hdrs = self.svc.handle("GET", "/rng/deliver/", {}, b"")
        self.assertEqual((code, b"deliver.js" in raw, "default-src 'none'" in hdrs["Content-Security-Policy"]), (200, True, True))
        self.assertEqual([self.svc.handle("GET", f"/rng/deliver/{x}", {}, b"")[0] for x in ("deliver.js", "page.css", "deliveries.py")], [200, 200, 404])

    def test_too_many_at_once_is_said(self):
        self.assertIn("Send at most 500 at once", self.ask("out_new", "deliver", warehouse="Depot", items=[f"I{i}" for i in range(501)])["why"])


class WorkTest(Out):
    def test_a_truck_of_two_categories_shares_each_by_its_own(self):
        """The walk of 26 December 2026: oxfords, loafers and canvas shoes came on one truck, and each was shared by what a store sells of everything. Airport sells no boots: it gets shoes, and no boots."""
        self.d.item("BOOT", group="Boots", warehouse="Depot")
        self.range("BOOT", "Flagship")
        self.d.sold("BOOT", "Harbour Mall", 90)
        for s in FLAGSHIP:
            s == "Harbour Mall" or self.d.sold("BOOT", s, 0, stock=0)
        self.d.brought("PR-5", "Depot", (self.ten, 42), ("BOOT", 20))
        name = self.begin(receipt="PR-5", items=[self.ten, "BOOT"])
        self.work(name)
        week = lambda i: {s["store"]: round(s["a_week"], 2) for s in self.item_of(name, i)["stores"]}      # noqa: E731
        self.assertEqual({s: w for s, w in week("BOOT").items() if w}, {"Harbour Mall": 7.0})      # 90 in 90 days; its 62 pairs of shoes are not in it
        self.assertAlmostEqual(week(self.ten)["Harbour Mall"], 4.82, 2)
        self.assertEqual({s: g for s, g in self.gets(name, "BOOT").items() if g}, {"Harbour Mall": 20})

    def test_a_store_whose_season_is_over_counts_for_nothing(self):
        """What sold is what a plan is sized by; a delivery goes by what the report says will sell."""
        self.d.over = {("Airport", "SOCK"), ("Airport", self.ten)}
        name = self.begin()
        self.work(name)
        a_week = lambda: {s["store"]: round(s["a_week"], 2) for s in self.item_of(name, self.ten)["stores"]}      # noqa: E731
        self.assertEqual((a_week()["Airport"], a_week()["Old Town"]), (0, 2.02))      # 26 in 90 days
        for s in FLAGSHIP:
            self.d.sold(self.ten, s, 9)
        by_item = self.begin(share_by=send.BY_ITEM)
        self.work(by_item)
        self.assertEqual({s["store"]: s["a_week"] > 0 for s in self.item_of(by_item, self.ten)["stores"] if s["store"] in ("Airport", "Old Town")}, {"Airport": False, "Old Town": True})

    def test_the_designs_example(self):
        name = self.example()
        self.assertEqual(self.gets(name), {s: v[2] for s, v in FLAGSHIP.items()})
        x = self.item_of(name, self.ten)
        self.assertEqual((x["available"], x["received"], x["send_now"], x["goes_out"], self.a(name)["worked"], self.a(name)["share_by"]), (42, 42, 42, 42, 1, send.BY_CATEGORY))
        # a week: 62 sold in 90 days
        self.assertAlmostEqual(next(s["a_week"] for s in x["stores"] if s["store"] == "Harbour Mall"), 4.822, 2)

    def test_what_stores_have_asked_for_is_taken_off_and_counted_as_coming(self):
        """480 received, 288 asked for by eight stores: 192, whether the requests are drafts or submitted."""
        self.d.brought("PR-9", "Depot", (self.ten, 438))
        for s in FLAGSHIP:
            self.d.insert(MR, {"material_request_type": "Material Transfer", "transaction_date": TODAY.isoformat(), "title": "x", "items": [{"item_code": self.ten, "qty": 36, "warehouse": s, "from_warehouse": "Depot", "schedule_date": ahead(3)}]})
        seen = []
        for submitted in (False, True):
            if submitted:
                for r in self.d.all(MR):
                    self.d.submit(r["name"])
                    self.d.t["Bin"][f"{self.ten}@{r['items'][0]['warehouse']}"]["indented_qty"] = 36
            name = self.begin(receipt="", items=[self.ten])
            self.work(name)
            x = self.item_of(name, self.ten)
            seen.append((x["available"], {s["coming"] for s in x["stores"]}))
        self.assertEqual(seen, [(192, {36}), (192, {36})])

    def test_two_allocations_never_promise_the_same_goods(self):
        a = self.example()
        self.out("send", name=a)
        b = self.begin(receipt="", items=[self.ten, self.nine])
        self.work(b)
        x = self.item_of(b, self.ten)
        self.assertEqual((x["available"], x["goes_out"], {s["store"]: s["coming"] for s in x["stores"]}), (0, 0, {s: v[2] for s, v in FLAGSHIP.items()}))
        self.assertEqual(self.item_of(b, self.nine)["available"], 16)

    def test_goods_on_their_way_through_another_warehouse_are_coming(self):
        a = self.example()
        self.out("send", name=a)
        e = self.drafts(a)["Pier Nine"]["name"]
        for share, coming in ((0, 12), (0.5, 6), (1, 0)):
            self.d.move(e, by_way_of="Road") if not share else self.d.take_in(e, share)
            b = self.begin(receipt="", items=[self.ten])
            self.work(b)
            s = next(s for s in self.item_of(b, self.ten)["stores"] if s["store"] == "Pier Nine")
            self.assertEqual((s["coming"], s["has"] + s["coming"]), (coming, 12), share)

    def test_one_a_request_asked_for_is_on_its_way_to_the_requests_store(self):
        self.d.put(MR, "MR-1", docstatus=1, status="Transferred", material_request_type="Material Transfer", items=[{"name": "MR-1/0", "item_code": self.ten, "warehouse": "Airport", "from_warehouse": "Depot", "stock_qty": 5, "ordered_qty": 5}])
        self.d.put(SE, "SE-1", docstatus=1, add_to_transit=1, per_transferred=0, **{rng.FOR_STORE: "", rng.SENT_FROM: ""}, items=[{"item_code": self.ten, "s_warehouse": "Depot", "t_warehouse": "Road", "transfer_qty": 5, "transferred_qty": 0, "material_request_item": "MR-1/0"}])
        name = self.begin()
        self.work(name)
        self.assertEqual(next(s["coming"] for s in self.item_of(name, self.ten)["stores"] if s["store"] == "Airport"), 5)

    def test_which_stores_are_listed_and_ticked(self):
        self.range("TR2", store="Oak Street", from_date=ahead(30))       # joins in a month: there, not ticked
        self.range("TR2", store="Mill Road", from_date=ahead(9))         # its goods must leave today: a week and two days
        self.range("TR2", store="Pier 9", stop_on=ago(1))                # not ordered there any more
        self.d.level("TR2", "Airport", 0, 0, stop=ago(2))                # stopped by hand, in the report
        self.d.store("Far away", company="Other")
        self.range("TR2", store="Far away")
        name = self.begin()
        self.work(name)
        got = {s["store"]: (s["ticked"], s["note"]) for s in self.item_of(name, self.ten)["stores"]}
        self.assertEqual({s: got.get(s) for s in ("Oak Street", "Mill Road", "Pier 9", "Airport", "Far away", "Riverside", "Depot")},
                         {"Oak Street": (0, "Joins on 14 Mar 2027"), "Mill Road": (1, ""), "Pier 9": None, "Airport": None, "Far away": None, "Riverside": (1, ""), "Depot": None})

    def test_a_store_another_warehouse_fills_is_there_to_be_ticked(self):
        self.d.store("North depot", custom_is_retail_store=0)
        self.d.brought("PR-N", "North depot", (self.ten, 10))
        name = self.out("new", warehouse="North depot", receipt="PR-N", items=[self.ten])["name"]
        self.work(name)
        x = self.item_of(name, self.ten)
        self.assertEqual(({(s["ticked"], s["note"]) for s in x["stores"]}, x["stays"]), ({(0, "Filled from Depot")}, "No store is ticked."))
        self.set(name, store="Airport", ticked=1)
        self.assertEqual(self.gets(name)["Airport"], 10)

    def test_a_stores_own_maximum_is_its_ceiling(self):
        self.d.level("TR2", "Pier Nine", 1, 4, most=8)
        name = self.begin()
        self.work(name)
        self.assertEqual(list(self.gets(name).values()), [0, 14, 2, 4, 8, 5, 2, 7])      # by name: Airport, Harbour Mall, Northgate, Old Town, Pier Nine, Riverside, Station Hall, Union Square

    def test_shared_by_the_items_own_sales(self):
        # SOCK sells 28 at Airport and 14 at Riverside in the last four weeks; size 9 and size 10 count together
        self.d.sold(self.nine, "Airport", 20, stock=0)
        self.d.sold(self.ten, "Airport", 8, stock=0)
        self.d.sold(self.ten, "Riverside", 14, stock=0)
        name = self.begin(share_by=send.BY_ITEM)
        self.work(name)
        x = self.item_of(name, self.ten)
        self.assertEqual({s["store"]: s["a_week"] for s in x["stores"] if s["a_week"]}, {"Airport": 7, "Riverside": 3.5})
        self.assertEqual((self.gets(name)["Airport"], self.gets(name)["Riverside"]), (28, 14))
        report = [c for c in self.d.calls if c[0] == "report"][-1][2]
        self.assertEqual((report["from_date"], report["to_date"]), (ago(28), ago(1)))

    def test_worked_out_again_what_a_person_typed_and_unticked_stands(self):
        name = self.example()
        self.set(name, store="Airport", gets=2)
        self.set(name, store="Pier Nine", ticked=0)
        self.d.sold(self.ten, "Old Town", 0, stock=9)
        self.day = 0.001                                     # a minute later
        self.work(name)
        got = {s["store"]: (s["ticked"], s["typed"], s["gets"], s["has"]) for s in self.item_of(name, self.ten)["stores"]}
        self.assertEqual((got["Airport"], got["Pier Nine"][:3], got["Old Town"][3]), ((1, 1, 2, 4), (0, 0, 0), 9))
        self.assertEqual(sum(v[2] for v in got.values()), 42)

    def test_the_work_goes_on_where_a_call_left_it(self):
        import deliveries
        was, deliveries.WORK_S = deliveries.WORK_S, 0.0
        self.addCleanup(setattr, deliveries, "WORK_S", was)
        name = self.begin()
        a = self.out("work", name=name)
        self.assertEqual((a["done"], a["stores"]), (0, [0, 8]))
        deliveries.WORK_S = was
        b = self.out("work", name=name, since=a["since"])
        self.assertEqual((b["done"], b["stores"], b["items"]), (1, [8, 8], [1, 1]))
        self.d.calls.clear()
        self.assertEqual(self.out("work", name=name, since=a["since"])["done"], 1)
        self.assertFalse([c for c in self.d.calls if c[0] == "report"])      # asked again, no store is read twice

    def test_whole_cases(self):
        self.d.item("CORN", purchase_uom="Case", uoms=[{"uom": "Case", "conversion_factor": 12}], warehouse="Depot")
        self.range("CORN", "Flagship")
        self.d.brought("PR-C", "Depot", ("CORN", 100))
        name = self.begin(items=["CORN"], receipt="PR-C")
        self.work(name)
        x = self.item_of(name, "CORN")
        self.assertEqual((x["in_cases"], x["case_size"], x["goes_out"], x["stays"], {s["gets"] % 12 for s in x["stores"]}), (1, 12, 96, "4 not sent: less than a case.", {0}))
        self.set(name, "CORN", set={"in_cases": 0})
        self.assertEqual(self.item_of(name, "CORN")["goes_out"], 100)

    def test_switched_to_cases_what_was_typed_is_whole_cases(self):
        self.d.item("CORN", purchase_uom="Case", uoms=[{"uom": "Case", "conversion_factor": 12}], warehouse="Depot")
        self.range("CORN", "Flagship")
        self.d.brought("PR-C", "Depot", ("CORN", 100))
        name = self.begin(items=["CORN"], receipt="PR-C")
        self.work(name)
        self.set(name, "CORN", set={"in_cases": 0})
        self.set(name, "CORN", store="Airport", gets=20)
        self.set(name, "CORN", set={"in_cases": 1})
        self.assertEqual((self.gets(name, "CORN")["Airport"], {q % 12 for q in self.gets(name, "CORN").values()}), (24, {0}))

    def test_a_tick_on_all_sizes_keeps_what_was_typed_on_those_ticked_already(self):
        name = self.begin(items=[self.ten, self.nine])
        self.work(name)
        both = [self.item_of(name, i)["name"] for i in (self.ten, self.nine)]
        self.set(name, store="Airport", gets=2)
        self.set(name, self.nine, store="Airport", ticked=0)
        self.out("set", name=name, items=both, set={}, store="Airport", ticked=1)
        s = {i: next(s for s in self.item_of(name, i)["stores"] if s["store"] == "Airport") for i in (self.ten, self.nine)}
        self.assertEqual((s[self.ten]["gets"], s[self.ten]["typed"], s[self.nine]["ticked"]), (2, 1, 1))

    def test_its_name_is_kept_as_it_is_typed(self):
        name = self.begin()
        self.out("set", name=name, items=[], title="Spring drop")
        self.assertEqual(self.out("show", name=name)["doc"]["allocation_title"], "Spring drop")

    def test_a_page_left_open_over_night_says_its_own_name(self):
        name = self.begin()
        self.day = 1
        self.assertIn("Open Send to stores again", self.ask("out_show", "deliver", name=name)["why"])
        self.day = 0
        self.open()
        self.day = 1
        self.assertIn("Open Range plan again", self.ask("grid", "plan", **self.about())["why"])

    def test_a_figure_past_what_is_there_or_a_stores_maximum_is_said(self):
        self.d.level("TR2", "Union Square", 1, 4, most=9)
        name = self.begin()
        self.work(name)
        self.assertEqual(self.set(name, store="Union Square", gets=7)["said"], "Union Square keeps a maximum of 9 and has 5 with what is coming, so it gets 4.")
        self.assertIn("42 can be sent, so that is what goes", self.set(name, set={"send_now": 60})["said"])
        self.assertEqual(self.item_of(name, self.ten)["send_now"], 42)


class SentTest(Out):
    def test_a_draft_transfer_for_each_store_and_nothing_submitted(self):
        name = self.example()
        a = self.out("send", name=name, title="Spring drop")
        self.assertEqual((a["sent"], a["said"]), (1, "7 transfers: 7 drafts."))
        got = self.drafts(name)
        self.assertEqual({s: sum(x["qty"] for x in e["items"]) for s, e in got.items()}, {s: v[2] for s, v in FLAGSHIP.items() if v[2]})      # Airport gets none, and no transfer
        self.assertTrue(all(e["docstatus"] == 0 and e["from_warehouse"] == "Depot" and e["to_warehouse"] == s and e["remarks"] == f"For {s}: Spring drop" for s, e in got.items()))
        self.assertEqual((self.a(name)["workflow_state"], self.a(name)["drafting"], len(self.a(name)["transfers"])), (rng.SENT_OUT, "", 7))
        self.assertIn("sent to the warehouse already", self.ask("out_set", "deliver", name=name, items=[], set={})["why"])

    def test_fewer_there_than_when_it_was_worked_out(self):
        name = self.example()
        self.d._shelf(self.ten, "Depot", -4)
        a = self.out("send", name=name)
        self.assertEqual(a["look"], [f"{self.ten}: 38 can be sent now, not 42. Shared again: Northgate, Old Town, Station Hall, Union Square get 1 fewer each."])
        self.assertEqual({s: sum(x["qty"] for x in e["items"]) for s, e in self.drafts(name).items()}, {"Harbour Mall": 10, "Pier Nine": 12, "Union Square": 6, "Riverside": 5, "Northgate": 1, "Old Town": 3, "Station Hall": 1})

    def test_what_cannot_be_sent_is_said_before_anything_moves(self):
        name = self.example()
        self.set(name, set={"least": 12})
        a = self.out("send", name=name)
        self.assertEqual((a["sent"], a["said"], len(a["look"])), (0, "Put 1 item right first.", 1))
        self.assertIn("needs 26 more than the 42 being sent", a["look"][0])
        self.set(name, set={"least": 1})
        self.set(name, store="Airport", gets=2)
        self.assertIn("2 more than the 42 there. Lower a store's figure.", self.out("send", name=name)["look"][0])
        self.assertEqual((self.a(name)["workflow_state"], self.d.all(SE)), (rng.DRAFT, []))
        new = self.begin()
        self.assertIn("Work it out first", self.ask("out_send", "deliver", name=new)["why"])

    def test_a_cut_off_press_is_finished_by_the_pass_and_no_store_gets_two(self):
        name = self.example()
        self.d.fail = lambda what, *a: app.TenantError("POST Stock Entry -> timeout") if what == "insert" and a[0] == SE and len(self.d.all(SE)) == 3 else None
        a = self.out("send", name=name)
        self.assertIn("being drafted", a["said"])
        self.assertEqual((len(self.d.all(SE)), self.a(name)["drafting"]), (3, ""))
        self.d.fail = None
        self.run_pass()
        self.assertEqual((sorted(self.drafts(name)), len(self.d.all(SE)), self.a(name)["how_far"]), (sorted(s for s, v in FLAGSHIP.items() if v[2]), 7, "7 transfers: 7 drafts. Read at 06:00 on 12 Feb 2027."))

    def test_a_draft_whose_answer_was_lost_is_found_and_not_made_again(self):
        name, insert = self.example(), self.d.insert

        def lost(doctype, body):
            out = insert(doctype, body)
            if doctype == SE:
                raise app.TenantError("POST Stock Entry -> TimeoutError")
            return out
        self.d.insert = lost
        self.out("send", name=name)
        self.assertEqual((len(self.d.all(SE)), [r.get("transfer") for r in self.a(name)["transfers"]]), (1, [None]))
        self.d.insert = insert
        self.run_pass()
        self.assertEqual((len(self.d.all(SE)), len(self.drafts(name)), len(self.a(name)["transfers"])), (7, 7, 7))

    def test_a_deleted_draft_is_not_made_again_when_another_is_tried_again(self):
        self.d.item("LACE", warehouse="Depot", refused=1)
        self.range("LACE", store="Oak Street")
        self.d.brought("PR-L", "Depot", ("LACE", 5), (self.ten, 1))
        name = self.begin(items=[self.ten, "LACE"], receipt="")
        self.work(name)
        self.out("send", name=name)
        gone = self.drafts(name)["Pier Nine"]["name"]
        self.d.delete(SE, gone)
        self.d.t["Item"]["LACE"]["refused"] = 0
        self.run_pass(1)
        got = {r["store"]: r["state"] for r in self.a(name)["transfers"]}
        self.assertEqual((got["Oak Street"], got["Pier Nine"], "Pier Nine" in self.drafts(name)), ("Drafted", "Deleted", False))

    def test_the_press_and_the_pass_never_draft_one_twice(self):
        name = self.example()
        self.d.step(name, "Send to the warehouse")
        self.a(name)["drafting"] = str(int(self.svc.now()) - 60)      # the press is at it
        self.run_pass()
        self.assertEqual(self.d.all(SE), [])
        self.a(name)["drafting"] = str(int(self.svc.now()) - 1000)     # it died
        self.run_pass()
        self.assertEqual(len(self.d.all(SE)), 7)

    def test_sent_under_actions_the_pass_drafts(self):
        name = self.begin()
        with self.assertRaises(app.TenantError):              # not offered before it is worked out
            self.d.step(name, "Send to the warehouse")
        self.work(name)
        self.d.step(name, "Send to the warehouse")
        self.run_pass()
        self.assertEqual(sum(x["qty"] for e in self.drafts(name).values() for x in e["items"]), 42)

    def test_one_the_site_refuses_is_said_and_tried_again_the_next_day(self):
        name = self.example()
        self.d.t["Item"][self.ten]["refused"] = 1
        a = self.out("send", name=name)
        self.assertIn(f"Valuation Rate for the Item {self.ten} is required", a["look"][0])
        self.d.t["Item"][self.ten]["refused"] = 0
        self.run_pass()
        self.assertEqual(self.d.all(SE), [])
        self.run_pass(1)
        self.assertEqual((len(self.d.all(SE)), self.a(name)["how_far"], self.a(name)["needs_look"]), (7, "7 transfers: 7 drafts. Read at 06:00 on 13 Feb 2027.", ""))

    def test_a_transfer_that_has_gone_is_read_by_the_next_pass(self):
        name = self.example()
        self.out("send", name=name)
        one = next(iter(self.drafts(name).values()))
        one["docstatus"] = 1
        self.d._stamp(one)
        self.run_pass()
        self.assertTrue(self.a(name)["how_far"].startswith("7 transfers: 6 drafts, 1 submitted or received."), self.a(name)["how_far"])

    def test_the_warehouses_list_names_the_shoe_the_color_and_the_size(self):
        """*Charlotte 111*: of what, in which sizes? The warehouse could not pick from it."""
        name = self.example(items=[self.ten, self.nine], receipt="")
        got = self.out("picks", name=name)["list"]
        hand = {(s["store"], x["item"]): s["gets"] for x in self.d.all(rng.ALLOCATION_ITEM) for s in x["stores"] if s["gets"]}
        self.assertEqual({(s, i): q for s, _n, _c, _z, i, q in got}, hand)
        about = {i: (self.d.t["Item"][self.d.t["Item"][i]["variant_of"]]["item_name"], *(a["attribute_value"] for a in self.d.t["Item"][i]["attributes"])) for i in (self.ten, self.nine)}
        self.assertTrue(all((n, c, z) == about[i] for _s, n, c, z, i, _q in got), got[:3])
        self.assertEqual([r[0] for r in got], sorted(r[0] for r in got))      # a store at a time, 9 before 10
        both = [z for s in {r[0] for r in got} if len(z := [r[3] for r in got if r[0] == s]) == 2]
        self.assertTrue(both and all(z == ["9", "10"] for z in both), both)
        self.out("send", name=name)
        self.assertEqual(sum(q for *_x, q in got), sum(x["qty"] for e in self.drafts(name).values() for x in e["items"]))

    def test_a_list_too_long_to_copy_says_so(self):
        import deliveries
        was, deliveries.PICKS_MAX = deliveries.PICKS_MAX, 3
        self.addCleanup(setattr, deliveries, "PICKS_MAX", was)
        a = self.ask("out_picks", "deliver", name=self.example())
        self.assertIn("too many to copy. Each store's transfer lists its own.", a["why"])

    def test_a_style_of_501_sizes_is_two_transfers(self):
        import deliveries
        for i in range(501):
            self.d.item(f"Z{i:03}", warehouse="Depot")
            self.range(f"Z{i:03}", store="Airport")
        self.d.brought("PR-Z", "Depot", *((f"Z{i:03}", 1) for i in range(501)))
        was, deliveries.ITEMS_MAX = deliveries.ITEMS_MAX, 501
        self.addCleanup(setattr, deliveries, "ITEMS_MAX", was)
        name = self.begin(items=[f"Z{i:03}" for i in range(501)], receipt="PR-Z")
        self.work(name)
        self.out("send", name=name)
        self.assertEqual(sorted(len(e["items"]) for e in self.d.all(SE)), [1, 500])


class PromisedTest(Out):
    """Nothing is promised twice, whatever stands between a split and its transfers."""

    def units(self):
        return sum(x["qty"] for e in self.d.all(SE) if e["docstatus"] < 2 for x in e["items"] if x["item_code"] == self.ten)

    def test_what_a_cut_off_press_has_not_drafted_is_promised_all_the_same(self):
        a, b = self.example(), self.begin(receipt="", items=[self.ten])
        self.d.fail = lambda what, *x: app.TenantError("POST Stock Entry -> timeout") if what == "insert" and x[0] == SE and len(self.d.all(SE)) == 3 else None
        self.out("send", name=a)
        self.d.fail = None
        self.work(b)
        x = self.item_of(b, self.ten)
        self.assertEqual((x["available"], {s["store"]: s["coming"] for s in x["stores"]}), (0, {s: v[2] for s, v in FLAGSHIP.items()}))
        self.run_pass()
        self.assertEqual(self.units(), 42)

    def test_a_refused_transfers_goods_are_not_given_away(self):
        a = self.example()
        self.d.t["Item"][self.ten]["refused"] = 1
        self.out("send", name=a)
        self.d.t["Item"][self.ten]["refused"] = 0
        b = self.begin(receipt="", items=[self.ten])
        self.work(b)
        self.assertEqual(self.item_of(b, self.ten)["available"], 0)
        self.run_pass(1)
        self.assertEqual(self.units(), 42)

    def test_a_first_order_does_not_count_goods_that_are_being_sent_out(self):
        import retailer
        self.out("send", name=self.example())
        site = retailer.Site(self.d, self.svc.now())
        self.assertEqual(site.requested({self.ten})[0], {(self.ten, "Depot"): 42})
        first = self.drafts(self.d.all(rng.ALLOCATION)[0]["name"])["Pier Nine"]
        self.d.move(first["name"])                           # submitted: it is off the shelf itself
        self.assertEqual(site.requested({self.ten})[0], {(self.ten, "Depot"): 30})
        for r in self.d.all(rng.ALLOCATION)[0]["transfers"]:
            if r["store"] == "Riverside":                    # refused: given, and not drafted
                self.d.delete(SE, r["transfer"])
                r["transfer"] = ""
        self.assertEqual(site.requested({self.ten})[0], {(self.ten, "Depot"): 30})

    def test_two_splits_of_one_receipt_send_it_once(self):
        self.d._shelf(self.ten, "Depot", 100)                # there is older stock: the shelf alone would let both go
        a, b = self.example(), self.example()
        self.out("send", name=a)
        r = self.ask("out_send", "deliver", name=b)
        self.assertEqual(self.units(), 42)
        self.assertIn("0 can be sent now, not 42", r["look"][0])

    def test_two_parts_of_one_receipt_have_two_names(self):
        """The hosted walk of 27 December 2026: both read *Receipt MAT-PRE-2026-00001*, and the buyer could not tell which one was on the trucks."""
        self.d.t["Purchase Receipt"]["PR-1"]["supplier_name"] = "Northgate Shoe Works"
        a = self.example()
        self.assertEqual(self.a(a)["allocation_title"], f"Northgate Shoe Works, {rng.said(TODAY)} (PR-1)")
        self.out("send", name=a)
        self.assertEqual(self.a(self.begin(items=["T10"]))["allocation_title"], f"Part 2: Northgate Shoe Works, {rng.said(TODAY)} (PR-1)")
        self.assertEqual(self.a(self.begin(items=["T10"]))["allocation_title"], f"Part 3: Northgate Shoe Works, {rng.said(TODAY)} (PR-1)")

    def test_a_receipt_whose_drafts_were_deleted_can_be_sent_again(self):
        a = self.example()
        self.out("send", name=a)
        self.assertEqual(self.out("goods", warehouse="Depot", receipt="PR-1")["goods"][0][4], 16)
        for e in list(self.drafts(a).values()):
            self.d.delete(SE, e["name"])
        self.run_pass(1)
        self.day = 0                                         # the page is opened anew
        self.assertEqual((self.a(a)["carried_out"], self.out("goods", warehouse="Depot", receipt="PR-1")["goods"][0][4]), (1, 58))

    def test_a_canceled_one_gives_its_receipt_back(self):
        a = self.example()
        self.out("send", name=a)
        self.d.step(a, "Cancel")
        self.run_pass()
        self.assertEqual(self.out("goods", warehouse="Depot", receipt="PR-1")["goods"][0][4], 58)

    def test_a_receipt_sent_out_whole_has_nothing_to_offer(self):
        self.d.brought("PR-T", "Depot", (self.ten, 5))
        a = self.begin(receipt="PR-T")
        self.work(a)
        self.out("send", name=a)
        self.assertEqual(self.out("goods", warehouse="Depot", receipt="PR-T")["goods"], [])

    def test_only_what_came_to_this_warehouse(self):
        self.d.put("Purchase Receipt", "PR-2W", docstatus=1, is_return=0, posting_date=TODAY.isoformat(), items=[{"name": "a", "item_code": self.ten, "warehouse": "Depot", "stock_qty": 5}, {"name": "b", "item_code": self.ten, "warehouse": "North", "stock_qty": 7}])
        self.assertEqual(self.out("goods", warehouse="Depot", receipt="PR-2W")["goods"][0][4], 5)

    def test_a_store_that_has_asked_for_its_own_since_is_not_sent_past_its_maximum(self):
        self.d.level("TR2", "Pier Nine", 1, 4, most=12)
        name = self.example()
        self.assertEqual(self.gets(name)["Pier Nine"], 12)
        self.d.t["Bin"][f"{self.ten}@Pier Nine"]["indented_qty"] = 9      # bought from its supplier, meanwhile
        a = self.out("send", name=name)
        self.assertIn("Pier Nine keeps a maximum of 12 and has 9 by now, so it gets 3.", a["look"][0])
        self.assertEqual(self.drafts(name)["Pier Nine"]["items"][0]["qty"], 3)

    def test_what_was_shared_again_is_said_though_the_call_was_cut_off_between_two_parts(self):
        import deliveries
        was, deliveries.AT_ONCE = deliveries.AT_ONCE, 1
        self.addCleanup(setattr, deliveries, "AT_ONCE", was)
        name = self.begin(items=[self.ten, self.nine])
        self.work(name)
        self.d._shelf(self.ten, "Depot", -4)
        self.d._shelf(self.nine, "Depot", -4)
        reads = []
        self.d.fail = lambda what, *x: (reads.append(1), app.TenantError("GET Bin -> timeout") if len(reads) == 2 else None)[1] if what == "rows" and x[0] == "Bin" else None
        self.out("send", name=name)
        self.d.fail = None
        self.run_pass()
        said = self.a(name)["shared_again"]
        self.assertEqual((said.count("can be sent now, not"), sum(x["qty"] for e in self.d.all(SE) for x in e["items"])), (2, 38 + 12), said)

    def test_two_that_read_the_same_record_do_not_both_draft(self):
        name = self.example()
        self.d.step(name, "Send to the warehouse")
        doc = self.svc.head(self.d, name)
        self.assertTrue(self.svc.claimed(self.d, doc))
        self.assertFalse(self.svc.claimed(self.d, doc))

    def test_a_canceled_entry_is_not_taken_for_a_draft(self):
        name = self.example()
        self.d.put(SE, "SE-X", docstatus=2, **{rng.SENT_FROM: name, rng.FOR_STORE: "Pier Nine"}, items=[{"item_code": self.ten, "transfer_qty": 12}])
        self.out("send", name=name)
        self.assertNotIn("SE-X", [r["transfer"] for r in self.a(name)["transfers"]])

    def test_canceled_while_it_is_drafted_it_waits_for_the_drafting_to_end(self):
        name = self.example()
        self.out("send", name=name)
        self.d.step(name, "Cancel")
        self.a(name)["drafting"] = str(int(self.svc.now()) - 10)
        self.run_pass()
        self.assertEqual((len(self.d.all(SE)), self.a(name).get("canceled_on")), (7, None))
        self.a(name)["drafting"] = ""
        self.run_pass()
        self.assertEqual(self.d.all(SE), [])


class FollowTest(Out):
    def setUp(self):
        super().setUp()
        self.name = self.example()
        self.out("send", name=self.name)
        self.e = {s: x["name"] for s, x in self.drafts(self.name).items()}

    def state(self):
        return {r["store"]: r["state"] for r in self.a(self.name)["transfers"]}

    def test_the_list_says_what_became_of_a_delivery_as_the_page_opens(self):
        """The walk of 26 December 2026: six of nine transfers had gone, and the list still said *9 drafts* until she opened it."""
        self.d.move(self.e["Riverside"])
        a = self.open(page="deliver")
        self.assertEqual(next(o[4] for o in a["open"] if o[0] == self.name), "7 transfers: 6 drafts, 1 submitted or received")

    def test_what_became_of_each(self):
        self.d.move(self.e["Riverside"])
        self.d.move(self.e["Old Town"], by_way_of="Road")
        self.d.delete(SE, self.e["Northgate"])
        self.run_pass(1)
        got = self.state()
        self.assertEqual([got[s] for s in ("Riverside", "Old Town", "Northgate", "Pier Nine")], ["Submitted on 12 Feb 2027", "On its way", "Deleted", "Drafted"])
        self.assertEqual((self.a(self.name)["how_far"], self.a(self.name)["carried_out"], self.a(self.name)["needs_look"]), ("7 transfers: 4 drafts, 1 on its way, 1 submitted or received, 1 deleted or canceled. Read at 06:00 on 13 Feb 2027.", 0, ""))
        self.run_pass(3)
        self.assertIn("Still drafts, 3 days on: ", self.a(self.name)["needs_look"])
        self.assertIn([self.name, "Receipt PR-1", "Sent to the warehouse", 1, "needs a look"], self.svc.out_list(self.d, TODAY))
        for s in ("Harbour Mall", "Pier Nine", "Union Square", "Station Hall"):
            self.d.move(self.e[s])
        self.d.take_in(self.e["Old Town"])
        self.run_pass(4)
        self.assertEqual((self.a(self.name)["carried_out"], self.a(self.name)["needs_look"], self.state()["Old Town"]), (1, "", "Received"))
        self.assertEqual(len(self.d.all(SE)), 6)             # a deleted one is not made again

    def test_opened_on_the_page_it_is_looked_at_now(self):
        self.d.move(self.e["Riverside"])
        d = self.out("show", name=self.name)["doc"]
        self.assertIn(["Riverside", self.e["Riverside"], 5, 5, "Submitted on 12 Feb 2027"], d["transfers"])

    def test_canceled_and_amended_it_goes_on_under_its_new_number(self):
        old = self.d.t[SE][self.e["Riverside"]]
        old["docstatus"] = 2
        self.d.t[SE]["SE-NEW"] = {**copy.deepcopy(old), "name": "SE-NEW", "docstatus": 0, "amended_from": old["name"]}
        self.run_pass(1)
        r = next(r for r in self.a(self.name)["transfers"] if r["store"] == "Riverside")
        self.assertEqual((r["transfer"], r["state"]), ("SE-NEW", "Drafted"))

    def test_a_deleted_draft_frees_its_goods_at_once(self):
        self.d.delete(SE, self.e["Pier Nine"])
        b = self.begin(receipt="", items=[self.ten])
        self.work(b)
        self.assertEqual(self.item_of(b, self.ten)["available"], 12)

    def test_a_cancel_deletes_the_drafts_and_names_those_submitted(self):
        self.d.move(self.e["Riverside"], self.e["Old Town"])
        self.d.t[SE][self.e["Northgate"]]["items"].append({"item_code": "SOCK", "s_warehouse": "Depot", "t_warehouse": "Northgate", "qty": 1, "transfer_qty": 1})
        self.d.step(self.name, "Cancel")
        self.run_pass()
        a = self.a(self.name)
        self.assertEqual(sorted(self.d.t[SE]), sorted(self.e[s] for s in ("Riverside", "Old Town", "Northgate")))
        self.assertIn(f"2 transfers were submitted before this was canceled: {', '.join(sorted((self.e['Riverside'], self.e['Old Town'])))}.", a["needs_look"])
        self.assertIn(f"{self.e['Northgate']}: somebody added an item, so it was left.", a["needs_look"])
        self.assertEqual((a["how_far"], a["canceled_on"]), ("Canceled: 4 drafts deleted, 2 submitted before.", TODAY.isoformat()))
        self.assertNotIn(self.name, [o[0] for o in self.out("show", name=self.begin())["open"]])

    def test_an_old_ones_items_go(self):
        self.d.move(*self.e.values())
        self.run_pass(1)
        self.run_pass(399)
        self.assertTrue(self.d.all(rng.ALLOCATION_ITEM))
        self.run_pass(401)
        self.assertEqual((self.d.all(rng.ALLOCATION_ITEM), len(self.d.all(rng.ALLOCATION))), ([], 1))


class StepsTest(Out):
    """The retailer's own steps in the allocation's workflow."""

    def changed(self):
        flow = copy.deepcopy(self.d.out_flow)
        flow["states"] += [{"state": "Head office checked"}, {"state": "Filed"}]
        for t in flow["transitions"]:
            if t["next_state"] == rng.SENT_OUT:
                t["next_state"] = "Head office checked"
        flow["transitions"] += [{"state": "Head office checked", "action": "Release", "next_state": rng.SENT_OUT, "allowed": "Head office"}, {"state": "Head office checked", "action": "Send back", "next_state": rng.DRAFT, "allowed": "Head office"}, {"state": rng.SENT_OUT, "action": "File", "next_state": "Filed", "allowed": "Head office"}]
        return flow

    def test_a_step_before_it_is_sent_holds_everything_and_one_after_it_loses_nothing(self):
        plain = self.example()
        self.out("send", name=plain)
        want = {s: [(x["item_code"], x["qty"]) for x in e["items"]] for s, e in self.drafts(plain).items()}
        self.d.t[SE].clear()
        self.d.out_flow = self.changed()
        name = self.example(receipt="")
        a = self.out("send", name=name)
        self.assertEqual((a["sent"], a["waits"]), (0, 1))
        self.assertIn("It stands at Head office checked.", a["said"])
        self.run_pass(1)                                     # the first one's transfers are gone: it is carried out
        before = self.standing()
        self.run_pass(2)
        self.run_pass(3)
        self.day, NOW[0] = 0, TODAY
        self.assertEqual(self.standing(), before)      # nothing moved while it waits there
        for verb, body in (("set", {"items": [], "set": {"least": 2}}), ("work", {}), ("send", {})):
            self.assertIn("It stands at Head office checked. To change it,", self.ask(f"out_{verb}", "deliver", name=name, **body)["why"])
        self.d.step(name, "Release")
        self.d.step(name, "File")                            # moved on before the app has looked
        self.run_pass()
        self.assertEqual({s: [(x["item_code"], x["qty"]) for x in e["items"]] for s, e in self.drafts(name).items()}, want)
        self.d.move(*(e["name"] for e in self.drafts(name).values()))
        self.run_pass(1)
        self.assertEqual((self.a(name)["workflow_state"], self.a(name)["carried_out"], len(self.d.all(SE))), ("Filed", 1, 7))

    def test_sent_back_it_can_be_corrected_and_sent_again(self):
        self.d.out_flow = self.changed()
        name = self.example()
        self.out("send", name=name)
        self.d.step(name, "Send back")
        self.set(name, set={"send_percent": 50})
        self.out("send", name=name)
        self.d.step(name, "Release")
        self.run_pass()
        self.assertEqual(sum(x["qty"] for e in self.drafts(name).values() for x in e["items"]), 21)

    def test_a_workflow_without_the_apps_own_step_is_said_in_words(self):
        self.d.out_flow = copy.deepcopy(self.d.out_flow)
        self.d.out_flow["transitions"] = [t for t in self.d.out_flow["transitions"] if t["allowed"] != "PP RNG Integration"]
        name = self.example()
        self.assertIn("take the next step under Actions", self.out("send", name=name)["said"])
        self.assertEqual(self.a(name)["workflow_state"], rng.DRAFT)


if __name__ == "__main__":
    unittest.main()
