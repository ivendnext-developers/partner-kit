"""The view *Buy* against the stand-in retailer: what it shows is what the send writes, a share typed there moves one line alone, packs,
one store's own sizes, a style planned color by color, and a store that follows its cluster again. The day is 12 February 2027."""

import datetime
import json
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

    def test_the_planner_reads_before_the_send_what_the_approver_reads_after_it(self):
        """What needed a look was read once the change had gone, and nothing took a word with it."""
        self.d.item("NEW", warehouse="Central")
        self.d.store("Central", custom_is_retail_store=0)
        for s in ("Oak Street", "Mill Road"):                # these are filled from the warehouse, which nobody told to buy it
            self.d.sold("CAP" if "CAP" in self.d.t["Item"] else self.d.item("CAP"), s, 90)
            self.d.level("CAP", s, 7, 28, kind="Transfer")
        self.read()
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 7}), ("TR2/Sand", "Main street", {"first_order": buy.SHARED, "share_total": 40, "held_back": 25}), ("NEW", "Small", {"similar_item": "CAP"}))
        was = json.dumps(self.d.t, sort_keys=True, default=str)
        self.d.calls.clear()
        a = self.call("check", c)
        self.assertEqual((json.dumps(self.d.t, sort_keys=True, default=str) == was, [k for k in self.d.calls if k[0] in ("insert", "update", "delete", "insert_many", "update_many")]), (True, []))
        self.assertEqual((a["ready"], a["later"], a["reason"], [k for k in self.d.calls if k[0] == "report"]), (1, "", "", []))      # from the sales the page read
        self.assertEqual(self.ask("send", **self.about(change=c, reason="More of Slate, on purpose."))["waits"], 1)
        d = self.c(c)
        plain = lambda ws: [w.split(", take the change back")[0].split(", type a share")[0].replace(f" Planned by {self.who}.", "").split(" See its size curve")[0].split(" Its size curve says why")[0] for w in ws]      # noqa: E731
        self.assertEqual(plain(a["look"]), plain(d["needs_look"].split("\n")))
        self.assertEqual((a["totals"], a["first"], a["starts_on"], a["stops_on"], d["reason"]), (d["totals"], d["first_orders"], d["starts_on"], d["stops_on"], "More of Slate, on purpose."))

    def test_the_look_before_the_send_says_the_budget_too(self):
        self.d.insert(rng.BUDGET, {"item_group": "Shoes", "month": rng.day(ahead(30)).replace(day=1).isoformat(), "company": "Ace", "budget": 100})
        for z in self.new.values():
            self.d.put("Item Price", f"P-{z}", item_code=z, price_list="Buying", price_list_rate=50, buying=1, uom=None, supplier=None, valid_from=None, valid_upto=None, currency="USD", packing_unit=0)
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        a = self.call("check", c)
        self.ask("send", **self.about(change=c))
        self.assertTrue(a["budget"] and "It passes the budget by 800." in a["budget"][0], a["budget"])
        self.assertEqual(a["budget"][0], self.c(c)["against_budget"].split("\n")[0])

    def test_what_must_be_put_right_is_said_before_the_send(self):
        c = self.launch(("TR2", "Main street", {**SAME, "a_store_gets": 6}))
        a = self.call("check", c)
        self.assertEqual((a["ready"], "A first order is given color by color" in a["look"][0]), (0, True))
        c = self.launch(("TR2/Slate", "Main street", {"first_order": buy.SHARED, "share_total": 3, "least_a_store": 5}))      # only the working out finds it
        a = self.call("check", c)
        self.assertEqual((a["ready"], "cannot be shared out" in a["look"][0]), (0, True))
        self.ask("send", **self.about(change=c))
        self.assertEqual(a["look"], self.c(c)["needs_look"].split("\n"))

    def test_a_change_of_more_than_the_group_on_the_screen_runs_the_report(self):
        self.d.item("BOOT", group="Boots")
        self.d.sold("BOOT", "Oak Street", 90)
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}), ("BOOT", "Main street", {"similar_item": None}))
        self.d.calls.clear()
        a = self.call("check", c)
        self.assertEqual((a["ready"], len([k for k in self.d.calls if k[0] == "report"])), (1, 3))
        self.assertIn("18 units for 3 stores", a["first"])

    def test_the_look_goes_by_todays_sales_as_the_send_does(self):
        """Read two days ago and still on her screen: the look had said that all was well."""
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        for r in self.d.all(rng.READING):
            r["read_at"] = f"{ago(2)} 08:00:00"
        self.d.calls.clear()
        self.call("check", c)
        self.assertEqual(len([k for k in self.d.calls if k[0] == "report"]), 3)

    def test_a_budget_that_cannot_be_read_holds_nothing_up(self):
        self.d.insert(rng.BUDGET, {"item_group": "Shoes", "month": rng.day(ahead(30)).replace(day=1).isoformat(), "company": "Ace", "budget": 100})
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        self.d.fail = lambda what, *about: app.TenantError("GET -> timeout") if what == "rows" and about[0] == "Purchase Receipt" else None
        a = self.call("check", c)
        self.assertEqual((a["ready"], a["budget"], "18 units" in a["first"]), (1, ["What is open to buy could not be read just now. The change says it once it is sent."], True))

    def test_a_change_too_large_is_said_before_it_is_worked_out(self):
        was, app.PAIRS_MAX = app.PAIRS_MAX, 5
        self.addCleanup(setattr, app, "PAIRS_MAX", was)
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        a = self.call("check", c)
        self.assertEqual((a["ready"], a["look"]), (0, ["It is about 6 pairs of a store and a size, too many for one change. Send it for fewer clusters or fewer items at a time."]))

    def test_a_reader_cannot_ask_for_it_and_one_sent_meanwhile_is_said(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        self.ask("send", **self.about(change=c))
        self.assertIn("This change was sent meanwhile.", self.ask("check", **self.about(change=c))["why"])

    def test_a_color_may_bring_a_rule_with_a_figure_typed_over_it(self):
        self.d.insert(rng.RULE, {"rule_name": "Launch", "share_by": buy.BY_CATEGORY, "least_a_store": 4, "most_a_store": 24, "held_back": 40})
        rule = self.d.all(rng.RULE)[0]["name"]
        c = self.launch(("TR2/Slate", "Main street", {}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        got = self.type(c, x, first_order=buy.SHARED, share_total=40, share_rule=rule, share_by=buy.BY_SIMILAR, least_a_store=4, most_a_store=24, held_back=0)["figs"][x]["line"]
        self.assertEqual((got["share_rule"], got["share_by"], got["least_a_store"], got["held_back"]), (rule, buy.BY_SIMILAR, 4, 0))      # as its style's last color has them
        self.ask("send", **self.about(change=c))
        self.assertEqual(self.d.t[rng.LINE][x]["held_back"], 0)      # and the send puts none of the rule's back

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
        self.d.item("GONE", disabled=1)                      # nor does one that no send would take
        c = self.launch(("GONE", "Main street", {}), ("TR2/Slate", "Small", {**SAME, "a_store_gets": 6}))
        n = self.names(c)
        f = self.call("split", c, items=["GONE", "TR2"])["figs"]
        self.assertIn("so nothing can order it", f[n["GONE", "", "Main street"]]["wrong"])
        self.assertEqual(f[n["TR2", "Slate", "Small"]]["units"], 6)

    def test_a_store_that_has_it_on_its_way_gets_no_second(self):
        first = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        self.ask("send", **self.about(change=first))
        self.d.step(first, "Approve")
        self.run_pass()
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}), ("TR2/Sand", "Main street", {**SAME, "a_store_gets": 6}))
        f, n = self.split(c), self.names(c)
        self.assertEqual([(f[n["TR2", k, "Main street"]]["sent"], f[n["TR2", k, "Main street"]]["units"]) for k in ("Slate", "Sand")], [(0, 18), (18, 18)])

    def test_nothing_is_written_by_looking(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        self.d.calls.clear()
        self.call("buy", c, cluster="Main street")
        self.split(c, full=x)
        self.assertEqual([k for k in self.d.calls if k[0] in ("insert", "update", "delete", "insert_many")], [])
        self.assertEqual(self.d.all(rng.CURVE), [])
        # nor on a curve of hers with a share typed in Desk since: the send puts it right, the view only shows it
        mine = self.d.insert(rng.CURVE, {"curve_title": "Mine", "pair_key": "", "sizes": [{"size": z, "sold": 10, "yours": y, "share": 0, "note": ""} for z, y in (("9", "75"), ("10", ""))]})["name"]
        self.d.t[rng.LINE][x]["size_curve"] = mine
        self.d.calls.clear()
        self.assertEqual([s[2] for s in self.split(c, full=x)[x]["sizes"]], [75, 25])
        self.assertEqual([k for k in self.d.calls if k[0] in ("insert", "update")], [])

    def test_a_reader_may_look_and_not_write(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        self.open(page="look")
        self.assertEqual(self.ask("split", "look", **self.about(change=c, items=["TR2"]))["state"], "ok")
        for verb in ("first", "share", "colors", "own", "check"):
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

    def test_a_share_for_a_size_the_similar_item_never_had(self):
        z = self.d.item("TR2-Slate-14", of="TR2", attrs={"Color": "Slate", "Size": "14"}, supplier="Shoes Co")
        self.assertIn("none planned of size 14. To plan it, type a share beside it", " ".join(self.split(self.c)[self.x]["look"]))
        a, r = self.share(self.x, size="14", value="20")
        self.assertEqual(r["14"][3:5], ["20", 20.0])         # 18 pairs by 26.7, 53.3 and 20
        self.assertEqual([s[1] for s in a["figs"][self.x]["sizes"]], [5, 10, 3])
        self.ask("send", **self.about(change=self.c))
        self.assertEqual(sum(q for (_s, i), q in self.first(self.c).items() if i == z), 3)

    def test_a_copy_keeps_the_sales_of_the_curve_it_came_from(self):
        other = self.d.insert(rng.CURVE, {"curve_title": "Walkers", "pair_key": "", "item": "WALKER", "cluster": "Main street", "sold": 80, "sizes": [{"size": z, "sold": q, "yours": "", "share": 0, "note": ""} for z, q in (("9", 30), ("10", 10), ("11", 40))]})["name"]
        self.type(self.c, self.y, size_curve=other)
        self.share(self.y, size="10", value="20")            # the other 80 by 30 and 40: 34.3 to size 9. Of 18, by 34.3 and 20: 11.4 and 6.6
        self.ask("send", **self.about(change=self.c))
        self.assertEqual([sum(q for (_s, z), q in self.first(self.c).items() if z == self.new["Sand", z_]) for z_ in SIZES], [11, 7])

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
        self.assertTrue(a["said"].startswith("From every style in Shoes: 234 sold in 3 stores."), a["said"])
        self.ask("send", **self.about(change=self.c))
        self.assertEqual(sum(q for (_s, z), q in self.first(self.c).items() if z == self.new["Slate", "9"]), 12)

    def test_a_share_that_is_no_share_is_refused_in_words(self):
        a = self.ask("share", **self.about(change=self.c, line=self.x, how="type", size="9", value="lots"))
        self.assertEqual((a["state"], a["why"]), ("refused", "Lots is no share: write a number from 0 to 100."))

    def test_a_new_style_nothing_is_known_of_has_its_shares_typed(self):
        z = self.d.style("FRESH", SIZES, ("Slate",))
        c = self.launch(("FRESH", "Main street", {"similar_item": None, **SAME, "a_store_gets": 6}))
        x = self.names(c)["FRESH", "", "Main street"]
        f = self.split(c, "FRESH", full=x)[x]
        self.assertIn("Type the shares", f["wrong"])
        self.assertEqual([(r[0], r[8]) for r in f["full"]["rows"]], [("9", 1), ("10", 1)])
        self.c = c
        self.share(x, size="9", value="50")
        a, _r = self.share(x, size="10", value="50")
        self.assertEqual(([s[1] for s in a["figs"][x]["sizes"]], a["figs"][x].get("wrong")), ([9, 9], None))
        self.assertEqual(self.ask("send", **self.about(change=c))["waits"], 1)
        self.assertEqual({k[1] for k in self.first(c)}, set(z.values()))

    def test_a_change_that_was_sent_takes_nothing_more(self):
        self.ask("send", **self.about(change=self.c))
        for verb, more in (("first", {"put": []}), ("share", {"line": self.x, "how": "own"}), ("colors", {"line": self.x}), ("own", {"line": self.x, "store": "Oak Street"})):
            self.assertIn("This change was sent meanwhile", self.ask(verb, **self.about(change=self.c, **more)).get("why", ""), verb)

    def test_the_levels_of_the_whole_change(self):
        self.call("first", self.c, put=[], levels=0)
        self.assertEqual(self.d.t[rng.CHANGE][self.c]["start_levels"], 0)
        self.ask("send", **self.about(change=self.c))
        self.assertEqual({p["waits"] for p in self.pairs(self.c)}, {0})

    def test_the_curves_of_other_peoples_stores_are_not_offered(self):
        self.share(self.x, size="9", value="50")
        self.assertEqual(len(self.call("curves", self.c)["curves"]), 1)
        self.d.put("User Permission", "UP1", user="kim@ace.example", allow="Warehouse", for_value="Kiosk 7", applicable_for="", hide_descendants=0)
        self.open("kim@ace.example")
        self.assertEqual(self.ask("curves", **self.about(clusters=["Small"]))["curves"], [])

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
        for new, words in (({"in_packs": 1, "a_store_gets": 2}, "say how many units are in a pack"), ({"in_packs": 1, "a_store_gets": 2, "by_size": "7: 1, 14: 2"}, "is not made in size 14, or no longer: it is made in 7, 8, 9, 10, 11, 12, 13"),
                           ({"in_packs": 1, "a_store_gets": 1.5, "pack_size": 12, "by_size": ""}, "a store gets whole packs"), ({"in_packs": 1, "a_store_gets": 2, "by_size": "seven"}, "seven was not understood: write each size and its number"),
                           ({"in_packs": 1, "a_store_gets": 2, "by_size": "7: 1, 7: 2"}, "size 7 is there twice")):
            self.assertIn(words, self.type(self.c, self.x, **SAME, **new)["figs"][self.x]["wrong"])

    def test_a_size_no_longer_sold_is_no_part_of_a_pack(self):
        self.d.t["Item"][self.two["Slate", "13"]]["disabled"] = 1
        self.assertIn("is not made in size 13, or no longer", self.type(self.c, self.x, a_store_gets=2, in_packs=1, by_size="12: 1, 13: 1", **SAME)["figs"][self.x]["wrong"])
        cu = self.d.insert(rng.CURVE, {"curve_title": "Thirteens", "pair_key": "", "sizes": [{"size": "13", "sold": 10, "yours": "", "share": 100, "note": ""}]})["name"]
        self.assertIn("none of its sizes has a share", self.type(self.c, self.x, a_store_gets=2, in_packs=0, by_size="", size_curve=cu, **SAME)["figs"][self.x]["wrong"])

    def test_what_a_warehouse_has_can_break_its_packs_and_that_is_said(self):
        self.d.store("Central", custom_is_retail_store=0)
        for z, i in self.two.items():
            self.d.t["Item"][i]["default_material_request_type"] = "Material Transfer"
        old = [i for i in self.d.t["Item"] if i.startswith("TRAIL-")]
        for s in MAIN:
            for i in old:
                self.d.level(i, s, 1, 4, kind="Transfer")
        self.d.t[rng.READING].clear()
        self.read()
        go = lambda: self.type(self.c, self.x, a_store_gets=1, in_packs=1, pack_size=12, filled_from="Central", **SAME)["figs"][self.x]      # noqa: E731
        self.assertNotIn("whole packs", " ".join(go()["look"]))
        self.d.sold(self.two["Slate", "9"], "Central", 0, stock=1)
        f = go()
        self.assertEqual(f["bought"], 35)
        self.assertIn("the 35 that Central buys are not whole packs of 12", " ".join(f["look"]))

    def test_a_store_whose_pack_is_broken_is_said(self):
        go = lambda: " ".join(self.type(self.c, self.x, a_store_gets=1, in_packs=1, pack_size=12, **SAME)["figs"][self.x]["look"])      # noqa: E731
        self.assertNotIn("whole packs", go())
        self.d.t["Item"][self.two["Slate", "7"]]["min_order_qty"] = 5      # one of size 7 becomes five
        self.assertIn("what 3 stores buy is not whole packs, because some of its sizes are ordered there already, or are raised to what the supplier sells", go())
        self.d.t["Item"][self.two["Slate", "7"]]["min_order_qty"] = 0
        self.d.level(self.two["Slate", "9"], "Oak Street", 2, 4)      # ordered at one of them: no first order for it there
        self.d.t[rng.READING].clear()
        self.read()
        self.assertIn("what 1 store buys is not whole packs", go())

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
        c = self.launch(("TR2/Slate", "Mill Road", {**SAME, "a_store_gets": 6}))      # a change that is hers, and a store that is not
        x = self.names(c)["TR2", "Slate", "Mill Road"]
        self.assertEqual(self.ask("own", **self.about(change=c, line=x, store="Mill Road", sizes=[["9", 1]]))["state"], "ok")
        self.assertEqual(self.ask("own", **self.about(change=c, line=x, store="Oak Street", sizes=[["9", 1]]))["state"], "refused")


class ColorsTest(BuyCase):
    def test_a_style_becomes_a_line_for_each_color_ticked(self):
        c = self.launch(("TR2", "Main street", {}))
        x = self.names(c)["TR2", "", "Main street"]
        self.call("colors", c, line=x, colors=["sand", "Slate", "Pink"])
        self.assertEqual(set(self.names(c)), {("TR2", "Sand", "Main street"), ("TR2", "Slate", "Main street")})
        self.assertTrue(all((ln["similar_item"], ln["from_date"]) == ("RUNNER", ahead(30)) for ln in self.d.all(rng.LINE, range_change=c)))
        self.assertEqual(self.ask("colors", **self.about(change=c, line=x, colors=["Sand"]))["state"], "refused")      # the line is gone

    def test_its_colors_stand_where_the_style_stood(self):
        c = self.launch(("TR2", "Main street", {}), ("OTHER", "Main street", {}))
        self.d.item("OTHER", item_name="Zephyr")
        self.call("colors", c, line=self.names(c)["TR2", "", "Main street"], colors=["Sand", "Slate"])
        self.assertEqual([x["item"] for x in self.call("buy", c, cluster="Main street")["rows"]], ["TR2", "TR2", "OTHER"])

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

    def test_a_store_with_no_line_of_its_own_is_brought_in_line(self):
        self.range("RUNNER")
        c = self.follow()
        self.approve(c)
        self.assertTrue(self.line(c)["what_happens"].startswith("Oak Street follows Main street for RUNNER again."), self.line(c)["what_happens"])
        self.assertEqual(self.d.row(self.old["Black", "9"], "Oak Street")[:2], (1, 4))      # in range, and it had no level

    def test_it_starts_like_the_item_its_cluster_starts_it_like(self):
        self.range("TR2", similar_item="RUNNER")
        self.range("TR2", store="Oak Street", in_range=0)
        c = self.follow("TR2")
        self.approve(c)
        self.assertEqual(self.d.row(self.new["Slate", "9"], "Oak Street")[:2], (1, 4))      # as RUNNER's size 9 there
        self.assertNotIn("no starting level", self.c(c)["needs_look"] or "")

    def test_what_its_cluster_has_changed_while_it_waited(self):
        self.range("RUNNER")
        self.range("RUNNER", store="Oak Street", in_range=0)
        c = self.follow()
        self.send(c)
        out = self.d.change("Out", ("Take out", "RUNNER", "Main street"))
        self.approve(out)
        self.d.step(c, "Approve")
        self.run_pass()
        self.assertIn("Oak Street: what its cluster has for RUNNER changed after this was sent", self.c(c)["needs_look"])
        (again,) = self.d.all(rng.CHANGE, change_title="Oak Street follows its cluster again, once more")
        self.approve(again["name"])                          # sent, it stops what the first one could not know of
        self.assertTrue(all(self.d.row(z, "Oak Street") in (None, (0, 0, 0, ago(0))) for z in self.old.values()), [self.d.row(z, "Oak Street") for z in self.old.values()])

    def test_nothing_is_said_where_the_change_itself_changes_the_cluster(self):
        self.range("RUNNER", store="Oak Street", in_range=0)
        c = self.d.change("Both", ("Add", "RUNNER", "Main street"), (rng.FOLLOW, "RUNNER", "Oak Street"), **{"sales_from": DATES["from"], "sales_to": DATES["to"]})
        self.approve(c)
        self.assertEqual(self.d.all(rng.CHANGE, change_title="Oak Street follows its cluster again, once more"), [])
        self.assertEqual(self.d.row(self.old["Black", "9"], "Oak Street")[:2], (1, 4))

    def test_from_the_page(self):
        self.range("RUNNER")
        self.range("RUNNER", store="Oak Street", in_range=0)
        row = next(r for r in self.ask("store", **self.about(store="Oak Street"))["rows"] if r[0] == "RUNNER")
        self.assertEqual(row[15], 1)
        a = self.put({"item": "RUNNER", "cluster": "", "store": "Oak Street", "does": rng.FOLLOW, "seen": [row[5], row[6]]}, new=1)
        self.assertEqual((a["put"][0]["does"], a["clash"]), (rng.FOLLOW, []))
        self.assertEqual(self.put({"item": "RUNNER", "cluster": "Main street", "store": "", "does": rng.FOLLOW, "seen": [1, []]}, new=1)["put"][0]["does"], "Take out")      # only a store follows


class DaysTest(BuyCase):
    def setUp(self):
        super().setUp()
        self.d.had = {(s, self.old["Black", "10"]): 91 for s in ("Oak Street", "Mill Road")}      # size 10 was gone for half of the 182 days
        self.d.t[rng.READING].clear()
        self.read()

    def test_the_view_shows_the_corrected_split_and_the_send_writes_it(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 10}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        f = self.split(c, full=x)[x]
        self.assertEqual([s[:2] + s[3:] for s in f["sizes"]], [["9", 6, 0], ["10", 24, 0]])      # 39 and 156: a fifth and four fifths, and neither is marked
        self.assertEqual([(r[0], r[1], r[2], r[4], r[5]) for r in f["full"]["rows"]][:2], [("9", 39, 20.0, 20.0, ""), ("10", 78, 80.0, 80.0, "In stock 50% of the time, so 78 sold counts as 156.")])
        self.assertEqual([r[2:4] + r[5:] for r in self.split(c)[x]["sizes"]], [r[2:4] + r[5:] for r in f["sizes"]])      # the same with its sizes closed
        self.assertIn("Corrected for the time out of stock: size 10 (in stock 50% of the time).", f["words"])
        self.ask("send", **self.about(change=c))
        self.run_pass()
        self.assertEqual({(s, self.new["Slate", z]): q for s, got in f["full"]["by"] for (z, *_u), q in zip(f["sizes"], got) if q}, self.first(c))

    def test_a_share_typed_beside_it_and_a_copy_keep_the_days(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 10}), ("TR2/Sand", "Main street", {**SAME, "a_store_gets": 10}))
        x, y = (self.names(c)["TR2", k, "Main street"] for k in ("Slate", "Sand"))
        rows = self.call("share", c, line=x, how="type", size="9", value="30")["figs"][x]["full"]["rows"]
        self.assertEqual([(r[0], r[3], r[4], r[5]) for r in rows][:2], [("9", "30", 30.0, "Your share."), ("10", "", 70.0, "In stock 50% of the time, so 78 sold counts as 156.")])
        own = self.d.t[rng.LINE][x]["size_curve"]
        self.type(c, y, size_curve=own)
        self.call("share", c, line=y, how="type", size="9", value="")      # a copy of the other line's, with her share taken off
        copy = self.d.t[rng.CURVE][self.d.t[rng.LINE][y]["size_curve"]]
        self.assertNotEqual(copy["name"], own)
        self.assertEqual([(r["in_stock"], r["share"]) for r in copy["sizes"]][:2], [(100, 20.0), (50, 80.0)])

    def test_a_whole_category_is_corrected_too(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 10}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        rows = self.call("share", c, line=x, how="category")["figs"][x]["full"]["rows"]
        self.assertEqual([(r[0], r[4]) for r in rows][:2], [("9", 20.0), ("10", 80.0)])

    def test_a_reading_from_before_the_report_said_the_days_is_not_half_corrected(self):
        r = self.d.all(rng.READING, store="Mill Road")[0]
        got = grid.unpack(r["size_figures"])
        got["sizes"] = {k: v[:grid.KEPT.index("days_in_stock")] for k, v in got["sizes"].items()}
        r["size_figures"] = grid.pack(got)
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 9}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        self.assertEqual([s[1] for s in self.split(c)[x]["sizes"]], [9, 18])


class PaceTest(BuyCase):
    """From release 27.1.0 the report says what will sell from now on: 0 for a season that is over. Beside a plan stands what did sell."""

    def season_over(self, had=None):
        self.d.over, self.d.had = {(s, z) for s in ("Oak Street", "Mill Road", "Kiosk 7") for z in self.old.values()}, had
        self.d.t[rng.READING].clear()
        self.read()

    def test_a_season_that_is_over_reads_as_it_sold(self):
        self.season_over()
        sold, sellers, a_week = self.cell(self.grid(), "RUNNER")[1][:3]
        self.assertEqual((sold, sellers), (117, 2))
        self.assertAlmostEqual(a_week, 2.25, delta=0.051)      # 117 in 26 weeks, in two stores
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 9}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        self.assertEqual(self.split(c)[x]["week"], 2.2)

    def test_a_store_that_ran_out_sold_faster_than_the_season_says(self):
        # Oak Street had both sizes on 104 of the 182 days: 78 in them is 5.25 a week; Mill Road 39 in 26 weeks is 1.5
        self.season_over({("Oak Street", self.old["Black", z]): 104 for z in SIZES})
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 9}))
        self.assertEqual(self.split(c)[self.names(c)["TR2", "Slate", "Main street"]]["week"], 3.4)      # 6.75 in two stores
        self.assertEqual(self.cell(self.grid(), "RUNNER")[1][:3], [117, 2, 3.4])

    def test_too_little_says_nothing_of_a_shelf_that_stood_empty(self):
        first, last = rng.day("2026-06-01"), rng.day("2026-08-30")      # 91 days
        a_week = lambda **r: round(rng.pace({"a_day": 0, **r}, first, last) * 7, 2)      # noqa: E731
        self.assertEqual(a_week(sold=26, days_in_stock=91), 2)
        self.assertEqual(a_week(sold=26, days_in_stock=45), 4.04)      # 26 in 45 days
        self.assertEqual((a_week(sold=26, days_in_stock=61), a_week(sold=26, days_in_stock=60)), (2, 3.03))      # gone for less than a third: days without it after a rush
        self.assertEqual((a_week(sold=4, days_in_stock=40), a_week(sold=5, days_in_stock=40)), (0.31, 0.88))      # four sold say too little
        self.assertEqual(a_week(sold=26, days_in_stock=10), 6)      # a launch sells most in its first days: three times the two a week, never the eighteen
        self.assertEqual((a_week(sold=9, days_in_stock=6), a_week(sold=9, days_in_stock=0), a_week(sold=9)), (0.69, 0.69, 0.69))      # a delivery sold in a day; a site that does not say
        self.assertEqual(a_week(sold=26, days_in_stock=28, first_here="2026-08-03"), 6.5)      # it came four weeks before the last day


    def test_the_empty_days_after_a_sell_off_are_left_out_once(self):
        """60 at one a day, 30 more in 20 days at half price, then none left for 102 days: seven a week at full price. The rate of the days at full price leaves the empty ones out already."""
        ten = self.old["Black", "10"]
        self.d.sales.clear()
        self.d.sold(ten, "Oak Street", 90, stock=0)
        first = rng.day(DATES["from"])
        on = lambda n: (first + datetime.timedelta(days=n)).isoformat()      # noqa: E731
        for n in range(60):
            self.d.rang(ten, 100, 1, on(n), store="Oak Street")
        for n in range(60, 80):
            self.d.rang(ten, 75, 1.5, on(n), store="Oak Street")
        self.season_over({("Oak Street", ten): 80})
        (f,) = self.split(self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 9}))).values()
        self.assertEqual(f["week"], 7)
        self.assertIn("sold mostly at 30% off or more", f["cut"])

    def test_a_store_that_ran_out_weighs_what_it_sold(self):
        """Forty sizes, each gone after 60 of the 182 days: six of each at one store and four at the other. A shared total goes 240 to 160, and not by which of them passed five."""
        first, last = rng.day(DATES["from"]), rng.day(DATES["to"])
        items = rng.Items([{"name": f"B-{n}", "item_group": "Shoes"} for n in range(40)])
        week = [grid.about_store(grid.by_size(items, {f"B-{n}": {"sold": q, "a_day": 0, "days_in_stock": 60} for n in range(40)}, first, last), {"Shoes"})[0] for q in (6, 4)]
        self.assertEqual([round(w, 2) for w in week], [9.23, 6.15])      # 240 and 160 in 26 weeks
        ten = self.old["Black", "10"]
        self.season_over({("Oak Street", ten): 60})
        site = app.Site(self.d, self.svc.now())
        site.sold(["Oak Street", "Mill Road"], "Shoes", first, last, None, time.monotonic() + 60)
        self.assertEqual([round(site.weeks[s], 2) for s in ("Oak Street", "Mill Road")], [3, 1.5])      # 78 and 39
        c = self.launch(("TR2/Slate", "Main street", {"first_order": buy.SHARED, "share_total": 30, "share_by": buy.BY_SIMILAR}))
        by = {}
        x = self.names(c)["TR2", "Slate", "Main street"]
        for s, got in self.split(c, full=x)[x]["full"]["by"]:
            by[s] = sum(got)
        self.assertEqual((by["Oak Street"], by["Mill Road"]), (20, 10))

    def test_a_new_item_like_one_whose_season_is_over_says_why_it_gets_no_level(self):
        self.season_over()
        c = self.launch(("TR2/Slate", "Main street", {}))
        self.ask("send", **self.about(change=c))
        self.assertIn("no starting level in 3 stores. Nothing will be ordered for it there. What it starts like had ended its season by the last of the days compared: compare with days that end while it still sold", self.d.t[rng.CHANGE][c]["needs_look"])

    def test_what_a_delivery_goes_by_where_the_report_gives_no_figure(self):
        first, last = rng.day("2026-06-01"), rng.day("2026-08-30")
        self.assertEqual((rng.a_day({"a_day": 0, "sold": 26}, first, last), rng.a_day({"a_day": None, "sold": 14, "first_here": "2026-08-17"}, first, last)), (0, 1))      # over by then; 14 in its first 14 days
        self.assertEqual(rng.a_day({"a_day": None, "a_day_from_sales": 0, "sold": 45}, first, last), 0)      # a level kept until a day: its season is over all the same


class ReadingTest(BuyCase):
    def test_a_store_not_read_by_size_yet_is_said(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 6}))
        self.d.all(rng.READING, store="Oak Street")[0]["size_figures"] = ""
        self.assertEqual(self.call("split", c, items=["TR2"])["left"], 1)

    def test_a_change_of_more_than_the_group_on_the_screen_shows_no_split(self):
        # the send splits by the sales of the smallest group that holds the whole change: All Item Groups for shoes and boots
        self.d.item("BOOT", group="Boots")
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 7}), ("BOOT", "Main street", {"similar_item": None}))
        a = self.call("split", c, items=["TR2"])
        self.assertEqual((a["figs"], a["wider"]), ({}, "All Item Groups"))
        line = a["lines"][self.names(c)["TR2", "Slate", "Main street"]]      # what it holds is said all the same: the next number typed on it is on that
        self.assertEqual((line["a_store_gets"], line["first"], line["shared"], bool(line["modified"])), (7, 1, 0, True))
        self.assertIn("Pick All Item Groups under Item group first", self.ask("share", **self.about(change=c, line=self.names(c)["TR2", "Slate", "Main street"], how="category"))["why"])
        self.read(group="All Item Groups")
        x = self.names(c)["TR2", "Slate", "Main street"]
        f = self.call("split", c, items=["TR2"], full=x, group="All Item Groups")["figs"][x]
        self.assertEqual(self.ask("send", **self.about(change=c, group="All Item Groups"))["waits"], 1)
        self.assertEqual({(s, self.new["Slate", z]): q for s, got in f["full"]["by"] for (z, *_u), q in zip(f["sizes"], got) if q}, self.first(c))

    def test_a_cluster_of_many_stores_and_its_whole_category(self):
        more = [f"Street {i}" for i in range(8)]
        for i, s in enumerate(more):
            self.d.store(s)
            self.d.sold(self.old["Black", "9"], s, 5 + i)
            self.d.sold(self.old["Black", "10"], s, 9)
        self.d.cluster("Wide", *more)
        c = self.launch(("TR2/Slate", "Wide", {**SAME, "a_store_gets": 5}))
        x = self.names(c)["TR2", "Slate", "Wide"]
        self.read(clusters=["Wide"])
        self.call("share", c, line=x, how="type", size="9", value="50")
        a = self.call("share", c, line=x, how="category")
        f = a["figs"][x]
        # worked out at once, and her share stands: half of 40
        self.assertEqual(([r[3] for r in f["full"]["rows"] if r[0] == "9"], [s[1] for s in f["sizes"]]), (["50"], [20, 20]))
        self.ask("send", **self.about(change=c, clusters=["Wide"]))
        self.run_pass()
        self.assertEqual({(s, self.new["Slate", z]): q for s, got in f["full"]["by"] for (z, *_u), q in zip(f["sizes"], got) if q}, self.first(c))

    def test_a_level_kept_for_its_season_is_ordered_on_the_view_too(self):
        items, first, last = rng.Items([{"name": "COAT", "item_group": "Shoes"}]), rng.day(DATES["from"]), rng.day(DATES["to"])
        line = {"sold": 9, "level_now": 30, "qty_now": 60, "level_from_sales": 2, "qty_from_sales": 5}
        back = lambda r: grid.sized(grid.by_size(items, {"COAT": r}, first, last), {"COAT"}, "Oak Street")["COAT"]      # noqa: E731
        self.assertEqual((rng.ordered(back({**line, "kept_until": "2027-04-01"})), rng.ordered(back(line))), (True, False))

    def test_the_figures_by_size_say_what_the_report_said(self):
        site = app.Site(self.d, self.svc.now())
        seen = self.svc.page_session({"t": self.t["plan"]})[2]
        first, last = rng.day(DATES["from"]), rng.day(DATES["to"])
        want = site.sold(["Oak Street"], "Shoes", first, last, None, time.monotonic() + 60)["Oak Street"]
        got = grid.unpack(self.d.all(rng.READING, store="Oak Street")[0]["size_figures"])
        back = grid.sized(got, set(want), "Oak Street")
        self.assertIsNotNone(seen)
        # what the plan and the first orders read of a line (``rng.py``, ``buy.py``)
        keys = ("sold", "a_day", "in_stock", "ran_out", "level_now", "qty_now", "max_now", "level_new", "qty_new", "max_new", "level_from_sales", "qty_from_sales", "request_type", "first_here", "days_in_stock", "kept_until", "season_over")
        self.assertEqual({i: {k: r.get(k) for k in keys} for i, r in back.items()}, {i: {k: int(r[k]) if isinstance(r.get(k), bool) else r.get(k) for k in keys} for i, r in want.items()})
        week, mostly = grid.about_store(got, {"Shoes"})
        self.assertEqual((round(week, 6), mostly), (round(site.weeks["Oak Street"], 6), site.mostly["Oak Street"]))


if __name__ == "__main__":
    unittest.main()
