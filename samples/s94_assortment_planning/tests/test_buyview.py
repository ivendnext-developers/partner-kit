"""The view *Buy* against the stand-in retailer: what it shows is what the send writes, a share typed there moves one line alone, packs,
one store's own sizes, a style planned color by color, and a store that follows its cluster again. The day is 12 February 2027."""

import time
import unittest

from test_page import DATES, PageCase, ago, ahead, app, rng

import buy  # noqa: E402, I001
import grid  # noqa: E402

SIZES, MAIN = ("9", "10"), ("Oak Street", "Mill Road", "Pier 9")


class BuyCase(PageCase):
    def setUp(self):
        super().setUp()
        # last season's runner: at Oak Street 26 of size 9 and 52 of size 10 in 182 days; at Mill Road half of that; never at Pier 9
        self.old = self.d.style("RUNNER", (*SIZES, "11"), supplier="Shoes Co")
        for s, k in (("Oak Street", 2), ("Mill Road", 1), ("Kiosk 7", 1)):
            self.d.sold(self.old["Black", "9"], s, 13 * k)
            self.d.sold(self.old["Black", "10"], s, 26 * k)
        self.new = self.d.style("TR2", SIZES, ("Slate", "Sand"), supplier="Shoes Co")
        for z in self.new.values():
            self.d.t["Item"][z]["price"] = 120
        self.open()
        self.read()

    def launch(self, *lines, **change):
        """A change of hers, with a line for each (item, where, {more})."""
        return self.d.change("Launch", *(("Add", i, w, {"similar_item": "RUNNER", "from_date": ahead(30), **more}) for i, w, more in lines), asked_by=self.who, **{**{"sales_from": DATES["from"], "sales_to": DATES["to"]}, **change})

    def call(self, verb, change, **more):
        a = self.ask(verb, **self.about(change=change, **more))
        self.assertEqual(a["state"], "ok", a)
        return a

    def names(self, change):
        return {(x["item"], x.get("color") or "", x.get("store") or x.get("cluster")): x["name"] for x in self.d.all(rng.LINE, range_change=change)}

    def split(self, change, item="TR2", full="", **more):
        return self.call("split", change, items=[item], full=full, **more)["figs"]

    def type(self, change, line, full="", **new):
        seen = self.d.t[rng.LINE][line]["modified"]
        return self.call("first", change, put=[{"name": line, "seen": seen, "set": new}], full=full)

    def first(self, change):
        """{(store, size's item): how many} on the notices, once the change was sent."""
        return {(d["store"], p["item"]): p["first_qty"] for d in self.d.all(rng.NOTICE, range_change=change) for p in d["lines"] if p["does"] == rng.JOIN and p["first_qty"]}


SAME = {"first_order": buy.SAME}


class ShownTest(BuyCase):
    def test_what_the_view_shows_is_what_the_send_writes(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 7}), ("TR2/Sand", "Main street", {**SAME, "a_store_gets": 5, "for_warehouse": 0}))
        (x, y) = (self.names(c)["TR2", k, "Main street"] for k in ("Slate", "Sand"))
        shown = {}
        for name, color in ((x, "Slate"), (y, "Sand")):
            f = self.split(c, full=name)[name]
            shown.update({(s, self.new[color, z]): q for s, got in f["full"]["by"] for (z, *_u), q in zip(f["sizes"], got) if q})
        words = self.split(c)[x]["words"]
        self.assertEqual(self.ask("send", **self.about(change=c))["waits"], 1)
        self.assertEqual(shown, self.first(c))
        self.assertIn(" ".join(words), self.d.t[rng.LINE][x]["what_happens"])

    def test_a_line_before_a_quantity_shows_what_its_similar_item_sells(self):
        c = self.launch(("TR2/Slate", "Main street", {}))
        a = self.call("buy", c, cluster="Main street")
        self.assertEqual([(r["item"], r["color"], r["first"], r["similar_name"]) for r in a["rows"]], [("TR2", "Slate", 0, "RUNNER")])
        self.assertEqual((a["of"], a["start_levels"], a["items"], a["left"]), (3, 1, ["TR2"], 0))
        f = self.split(c)[a["rows"][0]["name"]]
        self.assertEqual((f["week"], f["whose"], f["units"], f["sizes"]), (2.2, "RUNNER", 0, []))      # 78 and 39 in 26 weeks

    def test_a_typed_quantity_is_saved_and_its_split_comes_back(self):
        c = self.launch(("TR2/Slate", "Main street", {}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        f = self.type(c, x, a_store_gets=6, **SAME)["figs"][x]
        # a third and two thirds, dealt over three stores of six
        self.assertEqual((f["units"], f["stores"], f["sizes"], f["value"]), (18, 3, [["9", 6, 33.3, 0], ["10", 12, 66.7, 0]], 2160))
        self.assertEqual((self.d.t[rng.LINE][x]["first_order"], self.d.t[rng.LINE][x]["a_store_gets"]), (buy.SAME, 6))

    def test_a_line_somebody_changed_meanwhile_is_given_back_and_not_written(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        old = self.d.t[rng.LINE][x]["modified"]
        self.type(c, x, a_store_gets=8)
        a = self.call("first", c, put=[{"name": x, "seen": old, "set": {"a_store_gets": 20}}])
        self.assertEqual((a["clash"], a["figs"][x]["units"], a["figs"][x]["line"]["a_store_gets"]), ([x], 24, 8))

    def test_a_line_that_cannot_be_worked_out_says_why_and_the_others_stand(self):
        c = self.launch(("TR2", "Main street", {**SAME, "a_store_gets": 6}), ("TR2/Slate", "Small", {**SAME, "a_store_gets": 6}))
        n = self.names(c)
        f = self.split(c)
        self.assertIn("A first order is given color by color", f[n["TR2", "", "Main street"]]["wrong"])
        self.assertEqual(f[n["TR2", "", "Main street"]]["colors"], ["Sand", "Slate"])
        self.assertEqual(f[n["TR2", "Slate", "Small"]]["units"], 6)

    def test_nothing_is_written_by_looking(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        self.d.calls.clear()
        self.call("buy", c, cluster="Main street")
        self.split(c, full=x)
        self.assertEqual([k for k in self.d.calls if k[0] in ("insert", "update", "delete", "insert_many")], [])
        self.assertEqual(self.d.all(rng.CURVE), [])

    def test_a_reader_may_look_and_not_write(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        self.open(page="look")
        self.assertEqual(self.ask("split", "look", **self.about(change=c, items=["TR2"]))["state"], "ok")
        for verb in ("first", "share", "colors", "own"):
            self.assertEqual(self.ask(verb, "look", **self.about(change=c))["state"], "refused", verb)

    def test_two_lines_of_one_item_share_a_warehouses_stock(self):
        # stores filled from Central, which has 10 of HONEY: they are taken off once, not for each cluster
        self.d.store("Central", custom_is_retail_store=0)
        self.d.item("OAT")
        self.d.item("HONEY", warehouse="Central", supplier="Foods Co")
        for s in (*MAIN, "Kiosk 7"):
            self.d.sold("OAT", s, 270)
            self.d.level("OAT", s, 21, 84, kind="Transfer")
        self.d.sold("HONEY", "Central", 0)
        self.d.t[rng.READING].clear()
        self.read()
        c = self.launch(*(("HONEY", w, {**SAME, "similar_item": "OAT", "a_store_gets": 6}) for w in ("Main street", "Small")))
        f = self.split(c, "HONEY")
        self.assertEqual((sum(x["units"] for x in f.values()), sum(x["bought"] for x in f.values())), (24, 14))
        self.assertEqual(self.ask("send", **self.about(change=c))["waits"], 1)
        self.assertEqual({k: v for k, v in self.first(c).items()}, {(s, "HONEY"): 6 for s in (*MAIN, "Kiosk 7")})


class SharesTest(BuyCase):
    def setUp(self):
        super().setUp()
        self.c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}), ("TR2/Sand", "Main street", {**SAME, "a_store_gets": 6}))
        self.x, self.y = (self.names(self.c)["TR2", k, "Main street"] for k in ("Slate", "Sand"))

    def share(self, line, how="type", **more):
        a = self.call("share", self.c, line=line, how=how, **more)
        return a, {r[0]: r for r in a["figs"][line]["full"]["rows"]}

    def test_a_typed_share_is_this_lines_own_and_the_send_uses_it(self):
        a, r = self.share(self.x, size="9", value="50")
        # half of 18 is 9; the others share the other half: size 11 sold none
        self.assertEqual((r["9"][3:5], r["10"][4], a["figs"][self.x]["sizes"]), (["50", 50.0], 50.0, [["9", 9, 50.0, 0], ["10", 9, 50.0, 0]]))
        self.assertEqual([s[1] for s in a["figs"][self.y]["sizes"]], [6, 12])
        self.assertEqual(self.ask("send", **self.about(change=self.c))["waits"], 1)
        got = self.first(self.c)
        self.assertEqual([sum(q for (_s, z), q in got.items() if z == self.new[c, z_]) for c in ("Slate", "Sand") for z_ in SIZES], [9, 9, 6, 12])

    def test_another_curve_is_picked_and_a_share_changed_on_it_makes_a_copy(self):
        self.share(self.x, size="9", value="100")
        ((picked, title, _sold),) = self.call("curves", self.c)["curves"]
        self.assertEqual(title, "TR2, Slate at Main street")
        self.assertEqual([s[1] for s in self.type(self.c, self.y, size_curve=picked)["figs"][self.y]["sizes"]], [18, 0])
        a, r = self.share(self.y, size="9", value="50")
        self.assertEqual(([s[1] for s in a["figs"][self.y]["sizes"]], [s[1] for s in a["figs"][self.x]["sizes"]]), ([9, 9], [18, 0]))      # the one it came from, and its line, stay
        mine = self.d.t[rng.CURVE][self.d.t[rng.LINE][self.y]["size_curve"]]
        self.assertEqual((mine["pair_key"], mine["copied_from"]), (self.y, "TR2, Slate at Main street"))
        self.ask("send", **self.about(change=self.c))
        self.assertEqual(sum(q for (_s, z), q in self.first(self.c).items() if z == self.new["Sand", "9"]), 9)      # it stands at the send, and is not read over
        self.assertEqual([r["yours"] for r in self.d.t[rng.CURVE][picked]["sizes"]], ["100", "", ""])

    def test_back_to_its_own_sales(self):
        self.share(self.x, size="9", value="100")
        a, r = self.share(self.x, "own")
        self.assertEqual(([s[1] for s in a["figs"][self.x]["sizes"]], r["9"][3]), ([6, 12], ""))

    def test_the_whole_category_when_the_style_sold_too_few(self):
        other = self.d.style("WALKER", SIZES)
        self.d.sold(other["Black", "9"], "Oak Street", 117)
        self.d.t[rng.READING].clear()
        self.read()
        a, r = self.share(self.x, "category")                # 39 + 117 of size 9, 78 of size 10: two thirds and a third
        self.assertEqual(([s[1] for s in a["figs"][self.x]["sizes"]], r["9"][1:3]), ([12, 6], [156, 66.7]))
        self.assertTrue(a["said"].startswith("Read: 234 sold in 3 stores."), a["said"])
        self.ask("send", **self.about(change=self.c))
        self.assertEqual(sum(q for (_s, z), q in self.first(self.c).items() if z == self.new["Slate", "9"]), 12)

    def test_a_share_that_is_no_share_is_refused_in_words(self):
        a = self.ask("share", **self.about(change=self.c, line=self.x, how="type", size="9", value="lots"))
        self.assertEqual((a["state"], a["why"]), ("refused", "Lots is no share: write a number from 0 to 100."))

    def test_what_is_known_of_each_size_is_beside_it(self):
        self.d.moved("Purchase Receipt", self.old["Black", "11"], "Oak Street", 5, on=ago(200))
        r = {x[0]: x for x in self.split(self.c, full=self.x)[self.x]["full"]["rows"]}
        self.assertEqual((r["11"][5], r["11"][8]), ("Received in 1 store, sold none. None planned: type a share to keep it.", 0))      # and TR2 is not made in it


class PackTest(BuyCase):
    """Example D: 12 to a pack by 7 sizes; and the supplier's own."""

    def setUp(self):
        super().setUp()
        seven = ("7", "8", "9", "10", "11", "12", "13")
        old = self.d.style("TRAIL", seven)
        for z, q in zip(seven, (95, 238, 317, 348, 301, 190, 95)):
            self.d.sold(old["Black", z], "Oak Street", q)
        self.two = self.d.style("TRAIL2", seven, ("Slate",))
        self.d.t[rng.READING].clear()
        self.read()
        self.c = self.launch(("TRAIL2/Slate", "Main street", {"similar_item": "TRAIL"}))
        self.x = self.names(self.c)["TRAIL2", "Slate", "Main street"]

    def sent(self):
        a = self.ask("send", **self.about(change=self.c))
        self.assertEqual(a["waits"], 1, a)
        got = self.first(self.c)
        return {s: [got.get((s, z), 0) for z in self.two.values()] for s in MAIN}

    def test_a_pack_from_the_shares(self):
        f = self.type(self.c, self.x, self.x, a_store_gets=2, in_packs=1, pack_size=12, **SAME)["figs"][self.x]
        self.assertEqual((f["full"]["pack"], f["units"], f["a_store"]), ([1, 2, 2, 3, 2, 1, 1], 72, 24))
        self.assertTrue(f["words"][0].startswith("First order: 2 packs of 12, 24 for each of 3 stores, 72 in all (7: 6, 8: 12, 9: 12, 10: 18, 11: 12, 12: 6, 13: 6)."), f["words"])
        self.assertEqual(self.sent(), {s: [2, 4, 4, 6, 4, 2, 2] for s in MAIN})

    def test_the_suppliers_own_pack(self):
        f = self.type(self.c, self.x, self.x, a_store_gets=2, in_packs=1, by_size="7: 1, 8: 2, 9: 3, 10: 3, 11: 2, 12: 1", **SAME)["figs"][self.x]
        self.assertEqual((f["full"]["pack"], f["units"]), ([1, 2, 3, 3, 2, 1, 0], 72))
        self.assertEqual(self.sent(), {s: [2, 4, 6, 6, 4, 2, 0] for s in MAIN})

    def test_what_is_wrong_with_a_pack_is_said(self):
        for new, words in (({"in_packs": 1, "a_store_gets": 2}, "say how many units are in a pack"), ({"in_packs": 1, "a_store_gets": 2, "by_size": "7: 1, 14: 2"}, "is not made in size 14: it is made in 7, 8, 9, 10, 11, 12, 13"),
                           ({"in_packs": 1, "a_store_gets": 1.5, "pack_size": 12, "by_size": ""}, "a store gets whole packs"), ({"in_packs": 1, "a_store_gets": 2, "by_size": "seven"}, "seven was not understood: write each size and its number"),
                           ({"in_packs": 1, "a_store_gets": 2, "by_size": "7: 1, 7: 2"}, "size 7 is there twice")):
            self.assertIn(words, self.type(self.c, self.x, **SAME, **new)["figs"][self.x]["wrong"])

    def test_a_pack_for_the_warehouse_is_a_pack_too(self):
        self.d.store("Central", custom_is_retail_store=0)
        f = self.type(self.c, self.x, self.x, a_store_gets=1, in_packs=1, pack_size=12, for_warehouse=3, filled_from="Central", **SAME)["figs"][self.x]
        self.assertEqual((f["units"], f["full"]["held"], f["bought"]), (36, [3, 6, 6, 9, 6, 3, 3], 36))      # these stores buy direct: only what is kept is bought for Central


class OwnTest(BuyCase):
    def setUp(self):
        super().setUp()
        self.c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        self.x = self.names(self.c)["TR2", "Slate", "Main street"]

    def own(self, store, *sizes, **more):
        return self.call("own", self.c, line=self.x, store=store, sizes=[list(s) for s in sizes], **more)["line"]

    def test_a_stores_sizes_typed_become_its_own_line(self):
        y = self.own("Oak Street", ("9", 5), ("10", 4))
        ln = self.d.t[rng.LINE][y]
        self.assertEqual((ln["store"], ln.get("cluster"), ln["color"], ln["by_size"], ln["a_store_gets"], ln["similar_item"], ln["from_date"]), ("Oak Street", None, "Slate", "9: 5, 10: 4", 9, "RUNNER", ahead(30)))
        f = self.split(self.c, full=y)
        self.assertEqual((f[y]["units"], f[self.x]["units"], f[self.x]["stores"]), (9, 12, 2))      # the cluster's line is for the two others
        self.assertEqual(self.ask("send", **self.about(change=self.c))["waits"], 1)
        got = self.first(self.c)
        self.assertEqual([got["Oak Street", self.new["Slate", z]] for z in SIZES], [5, 4])
        self.assertEqual(sum(got.values()), 21)

    def test_typed_again_it_is_the_same_line_and_nothing_for_a_store_is_no_first_order(self):
        y = self.own("Oak Street", ("9", 5), ("10", 4))
        self.assertEqual(self.own("Oak Street", ("9", 1), ("10", 0)), y)
        self.assertEqual(self.d.t[rng.LINE][y]["by_size"], "9: 1, 10: 0")
        self.own("Oak Street", ("9", 0), ("10", 0))
        self.assertEqual((self.d.t[rng.LINE][y]["first_order"], self.d.t[rng.LINE][y]["by_size"]), (buy.NONE, ""))

    def test_an_item_with_no_sizes(self):
        self.d.item("CAP")
        self.d.item("CAP2")
        for s in MAIN:
            self.d.sold("CAP", s, 26)
        c = self.launch(("CAP2", "Main street", {**SAME, "similar_item": "CAP", "a_store_gets": 4}))
        x = self.names(c)["CAP2", "", "Main street"]
        y = self.call("own", c, line=x, store="Pier 9", sizes=[["", 9]])["line"]
        self.assertEqual((self.d.t[rng.LINE][y]["by_size"], self.d.t[rng.LINE][y]["a_store_gets"]), ("", 9))
        self.ask("send", **self.about(change=c))
        self.assertEqual(self.first(c), {("Oak Street", "CAP2"): 4, ("Mill Road", "CAP2"): 4, ("Pier 9", "CAP2"): 9})

    def test_a_person_kept_to_other_stores_may_not(self):
        self.d.put("User Permission", "UP1", user="kim@ace.example", allow="Warehouse", for_value="Mill Road", applicable_for="", hide_descendants=0)
        self.open("kim@ace.example")
        a = self.ask("own", **self.about(change=self.c, line=self.x, store="Oak Street", sizes=[["9", 1]]))
        self.assertEqual(a["state"], "refused")


class ColorsTest(BuyCase):
    def test_a_style_becomes_a_line_for_each_color_ticked(self):
        c = self.launch(("TR2", "Main street", {}))
        x = self.names(c)["TR2", "", "Main street"]
        self.call("colors", c, line=x, colors=["sand", "Slate", "Pink"])
        self.assertEqual(set(self.names(c)), {("TR2", "Sand", "Main street"), ("TR2", "Slate", "Main street")})
        self.assertTrue(all((ln["similar_item"], ln["from_date"]) == ("RUNNER", ahead(30)) for ln in self.d.all(rng.LINE, range_change=c)))
        self.assertEqual(self.ask("colors", **self.about(change=c, line=x, colors=["Sand"]))["state"], "refused")      # the line is gone

    def test_the_grid_does_not_make_a_color_of_it_a_line_of_the_style(self):
        c = self.launch(("TR2/Slate", "Main street", {}))
        a = self.put({"item": "TR2", "cluster": "Main street", "does": "Add", "from_date": ahead(5), "seen": [None, []]}, change=c)
        self.assertEqual(len(a["put"]), 1)
        self.assertEqual(set(self.names(c)), {("TR2", "", "Main street"), ("TR2", "Slate", "Main street")})

    def test_a_new_size_of_a_color_with_a_line_of_its_own_is_named_and_started(self):
        self.range("TR2", color="Slate", sizes='["%s", "%s"]' % tuple(self.new["Slate", z] for z in SIZES), read_on=ago(60), pair_key="k")
        self.assertNotIn("fresher", (self.cell(self.grid(), "TR2") + [{}])[2])      # Sand was never planned: it is no new size
        z = self.d.item("TR2-Slate-11", of="TR2", attrs={"Color": "Slate", "Size": "11"}, creation="2027-02-01 09:00:00")
        self.d.item("TR2-Sand-11", of="TR2", attrs={"Color": "Sand", "Size": "11"}, creation="2027-02-01 09:00:00")
        m = self.cell(self.grid(), "TR2")[2]
        self.assertEqual((m["fresher"], m.get("fresh")), ({"Slate": ["11"]}, None))
        self.d.sold(self.old["Black", "11"], "Oak Street", 26)
        a = self.put({"item": "TR2", "color": "Slate", "cluster": "Main street", "does": "Add", "from_date": ahead(0), "similar_item": "RUNNER", "seen": [None, []]}, new=1)
        self.approve(a["change"])
        self.assertIn(z, {p["item"] for p in self.pairs(a["change"])})
        row = next(r for r in self.ask("store", **self.about(store="Oak Street"))["rows"] if r[0] == "TR2")
        self.assertEqual((row[14], row[15]), ({}, 0))


class FollowTest(BuyCase):
    """Oak Street has a line of its own for the runner; it is taken away, and its cluster's decides again."""

    def follow(self, item="RUNNER", store="Oak Street", **more):
        return self.d.change("Follow", (rng.FOLLOW, item, store, more), **{"sales_from": DATES["from"], "sales_to": DATES["to"]})

    def test_a_store_that_kept_an_item_out_takes_it_again(self):
        self.range("RUNNER", similar_item="")
        own = self.range("RUNNER", store="Oak Street", in_range=0)
        c = self.follow()
        self.approve(c)
        self.assertNotIn(own, self.d.t[rng.RANGE])
        self.assertEqual({(p["item"], p["does"], p["result"]) for p in self.pairs(c)}, {(self.old["Black", "9"], "Join", "Started"), (self.old["Black", "10"], "Join", "Started"), (self.old["Black", "11"], "Join", "No level")})
        self.assertEqual(self.d.row(self.old["Black", "9"], "Oak Street")[:2], (1, 4))      # 26 in 182 days: one a week, four in 28 days
        self.assertIn("Its own line goes: Oak Street follows Main street for RUNNER again.", self.line(c)["what_happens"])
        self.assertEqual(self.c(c)["totals"], "Oak Street: 1 item follows its cluster again.")

    def test_a_store_that_alone_had_it_stops(self):
        self.range("RUNNER", store="Oak Street")
        self.d.level(self.old["Black", "9"], "Oak Street", 3, 9)
        c = self.follow()
        self.approve(c)
        self.assertEqual(self.d.all(rng.RANGE), [])
        self.assertEqual(self.d.row(self.old["Black", "9"], "Oak Street"), (0, 0, 0, ago(0)))

    def test_canceled_before_it_began_the_line_comes_back(self):
        self.range("RUNNER")
        own = dict(self.d.t[rng.RANGE][self.range("RUNNER", store="Oak Street", in_range=0, to_date=ago(3))])
        c = self.follow()
        self.send(c)
        self.d.step(c, "Approve")
        self.svc.approved(self.d, app.Site(self.d, self.svc.now()), time.monotonic() + 60)
        self.assertEqual(len(self.d.all(rng.RANGE)), 1)
        self.d.step(c, "Cancel")
        self.run_pass()
        (back,) = self.d.all(rng.RANGE, store="Oak Street")
        self.assertEqual({k: back.get(k) for k in ("item", "in_range", "to_date", "pair_key", "range_change")}, {k: own.get(k) for k in ("item", "in_range", "to_date", "pair_key", "range_change")})

    def test_a_season_its_cluster_has_ends_for_the_store_too(self):
        self.range("RUNNER", stop_on=ahead(20), to_date=ahead(50))
        self.range("RUNNER", store="Oak Street", in_range=0)
        c = self.follow()
        self.send(c)
        self.assertEqual({(p["does"], p["day"]) for p in self.pairs(c) if p["item"] == self.old["Black", "9"]}, {("Join", ago(0)), ("Leave", ahead(20))})

    def test_a_store_with_no_line_of_its_own_changes_nothing(self):
        self.range("RUNNER")
        c = self.follow()
        self.send(c)
        self.assertEqual((self.pairs(c), self.line(c)["what_happens"]), ([], "Oak Street has no line of its own for RUNNER: nothing changes."))

    def test_from_the_page(self):
        self.range("RUNNER")
        self.range("RUNNER", store="Oak Street", in_range=0)
        row = next(r for r in self.ask("store", **self.about(store="Oak Street"))["rows"] if r[0] == "RUNNER")
        self.assertEqual(row[15], 1)
        a = self.put({"item": "RUNNER", "cluster": "", "store": "Oak Street", "does": rng.FOLLOW, "seen": [row[5], row[6]]}, new=1)
        self.assertEqual((a["put"][0]["does"], a["clash"]), (rng.FOLLOW, []))
        self.assertEqual(self.put({"item": "RUNNER", "cluster": "Main street", "store": "", "does": rng.FOLLOW, "seen": [1, []]}, new=1)["put"][0]["does"], "Take out")      # only a store follows


class ReadingTest(BuyCase):
    def test_a_store_read_before_its_figures_were_kept_by_size_is_read_again(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        r = self.d.all(rng.READING, store="Oak Street")[0]
        r["size_figures"] = ""
        self.assertEqual((self.call("buy", c, cluster="Main street")["left"], self.call("split", c, items=["TR2"])["left"]), (1, 1))
        self.assertEqual(self.read()["done"], 4)
        self.assertEqual(self.call("buy", c, cluster="Main street")["left"], 0)

    def test_the_figures_by_size_say_what_the_report_said(self):
        site = app.Site(self.d, self.svc.now())
        seen = self.svc.page_session({"t": self.t["plan"]})[2]
        first, last = rng.day(DATES["from"]), rng.day(DATES["to"])
        want = site.sold(["Oak Street"], "Shoes", first, last, None, time.monotonic() + 60)["Oak Street"]
        got = grid.unpack(self.d.all(rng.READING, store="Oak Street")[0]["size_figures"])
        back = grid.sized(got, set(want), "Oak Street")
        self.assertIsNotNone(seen)
        self.assertEqual({i: {k: v for k, v in r.items() if k in grid.KEPT and v not in (None, "")} for i, r in back.items()}, {i: {k: int(r[k]) if isinstance(r[k], bool) else r[k] for k in grid.KEPT if r.get(k) not in (None, "")} for i, r in want.items()})
        week, mostly = grid.about_store(got, {"Shoes"})
        self.assertEqual((round(week, 6), mostly), (round(site.weeks["Oak Street"], 6), site.mostly["Oak Street"]))


if __name__ == "__main__":
    unittest.main()
