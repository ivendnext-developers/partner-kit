"""The page *Range plan* against the stand-in retailer: opened by the site's signed context, one category and its clusters, a
change made cell by cell, a spreadsheet pasted, the first plan from what sold, one store, and what a person kept to two stores
sees. The figures are worked out by hand in the comments."""

import base64
import gzip
import hashlib
import hmac
import json
import time
import unittest

from test_service import AT, CONF, SEASON, TODAY, Case, ago, ahead, app, rng

import grid  # noqa: E402, I001
import page  # noqa: E402

DATES = {"from": SEASON["sales_from"], "to": SEASON["sales_to"]}      # 3 August 2026 to 31 January 2027: 182 days
ZIPPED = {"Accept-Encoding": "gzip, br"}


def context(user="dana@ace.example", secret=CONF["IVN_PLAN_SECRET"], at=None, **more):
    """A page's context as the retailer's site signs it."""
    now = int(at or AT.timestamp())
    raw = json.dumps({"v": 1, "page": "p", "nonce": "n" * 32, "iat": now, "exp": now + 900, "lang": "en", "theme": {"mode": "light", "vars": {}}, "user": user, **more}, separators=(",", ":"), sort_keys=True).encode()
    b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()      # noqa: E731
    return f"{b(raw)}.{b(hmac.new(secret.encode(), raw, hashlib.sha256).digest())}"


class PageCase(Case):
    who = "dana@ace.example"

    def setUp(self):
        super().setUp()
        self.d.cluster("Small", "Kiosk 7")
        self.d.store("Kiosk 7")
        self.d.put("POS Profile", "Oak till", warehouse="Oak Street", disabled=0)
        self.t = {}

    def ask(self, verb, place="plan", **body):
        code, raw, hdrs = self.svc.handle("POST", f"/rng/api/{verb}", ZIPPED, json.dumps({**({"t": self.t[place]} if verb != "open" else {}), **body}).encode())
        self.assertEqual(code, 200)
        return json.loads(gzip.decompress(raw) if hdrs.get("Content-Encoding") else raw)

    def open(self, user=None, page="plan", **body):
        a = self.ask("open", ctx=context(user or self.who, CONF[f"IVN_{page.upper()}_SECRET"]), **body)
        self.t[page] = a.get("t")
        return a

    def about(self, **more):
        return {"group": "Shoes", "clusters": ["Main street", "Small"], **DATES, **more}

    def read(self, page="plan", **more):
        while (a := self.ask("read", page, **self.about(**more)))["done"] < a["of"]:
            more["since"] = a["since"]
        return a

    def grid(self, page="plan", **more):
        a = self.ask("grid", page, **self.about(**more))
        self.assertEqual(a["state"], "ok", a)
        return a

    def cell(self, a, item, cluster="Main street"):
        k = [c[0] for c in a["clusters"]].index(cluster)
        return next(r for r in a["rows"] if r[0] == item)[8][k]

    def seen(self, a, item, cluster="Main street"):
        c = self.cell(a, item, cluster)
        return [c[0], (c[2] if len(c) > 2 else {}).get("w") or []]

    def put(self, *lines, **more):
        return self.ask("lines", **self.about(put=[dict(x) for x in lines], **more))

    def range(self, item, cluster="Main street", store="", **more):
        """A line of the range as an approved change left it."""
        return self.d.insert(rng.RANGE, {"item": item, "cluster": "" if store else cluster, "store": store, "in_range": 1, "from_date": ago(60), "stop_on": None, "to_date": None, "similar_item": "", "range_change": "C0", "sizes": "", "was": "",
                                         "pair_key": rng.key_of(item, "" if store else cluster, store), **more})["name"]


class OpenTest(PageCase):
    def test_the_sites_context_opens_it_and_a_forged_or_an_old_one_does_not(self):
        a = self.open()
        self.assertEqual((a["state"], a["plans"], a["user"], a["today"]), ("ok", True, "dana@ace.example", "2027-02-12"))
        self.assertEqual(a["clusters"], [["Main street", 3, ""], ["Small", 1, ""]])
        self.assertEqual([g[:2] for g in a["groups"]], [["All Item Groups", 0], ["Shoes", 1], ["Boots", 1]])
        self.assertEqual(self.ask("open", ctx=context(secret="forged"))["state"], "unknown")
        self.assertEqual(self.ask("open", ctx=context(at=AT.timestamp() - 1000))["state"], "late")
        self.assertEqual(self.ask("open", ctx=context(user=""))["state"], "unknown")

    def test_a_session_runs_out_and_cannot_be_made_up(self):
        self.open()
        self.assertEqual(self.ask("grid", **self.about())["state"], "ok")
        body, sig = self.t["plan"].split(".")
        claims = json.loads(base64.urlsafe_b64decode(body + "=="))
        other = base64.urlsafe_b64encode(json.dumps({**claims, "u": "boss@ace.example"}).encode()).rstrip(b"=").decode()
        self.t["plan"] = f"{other}.{sig}"
        self.assertEqual(self.ask("grid", **self.about())["state"], "late")
        self.t["plan"] = f"{body}.{sig}"
        self.day = 1
        self.assertEqual(self.ask("grid", **self.about())["state"], "late")

    def test_who_reads_cannot_change(self):
        a = self.open("leo@ace.example", "look")
        self.assertFalse(a["plans"])
        self.assertEqual(self.ask("grid", "look", **self.about())["state"], "ok")
        for verb in ("lines", "paste", "start", "send"):
            self.assertEqual(self.ask(verb, "look", **self.about())["state"], "refused")

    def test_opened_from_a_cluster_or_a_change_it_starts_on_that_category(self):
        self.d.t[rng.CLUSTER]["Small"]["item_group"] = "Boots"
        self.d.item("RUNNER")
        c = self.d.change("Spring", ("Add", "RUNNER", "Main street"))
        self.assertEqual(self.open(cluster="Small")["group"], "Boots")
        self.assertEqual(self.open(change=c)["group"], "Shoes")
        self.assertEqual(self.open()["group"], "")

    def test_the_button_opens_the_page_on_its_record(self):
        def press(*records):
            raw = json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": "dana@ace.example", "records": [{"doctype": d, "name": n} for d, n in records]}}).encode()
            ts = str(int(time.time()))
            sig = base64.b64encode(hmac.new(b"four", ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
            code, out, _h = self.svc.handle("POST", "/rng/open", {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig, "Host": "apps.example"}, raw)
            return code, json.loads(out)
        self.assertEqual(press((rng.CLUSTER, "Main street")), (200, {"open_page": {"url": "https://apps.example/rng/plan/?cluster=Main+street"}}))
        self.assertEqual(press((rng.CHANGE, "RNG-1")), (200, {"open_page": {"url": "https://apps.example/rng/plan/?change=RNG-1"}}))
        self.assertIn("Tick one change", press((rng.CHANGE, "RNG-1"), (rng.CHANGE, "RNG-2"))[1]["message"]["body"])
        self.assertEqual(press(("Item", "RUNNER"))[0], 400)

    def test_the_page_is_served_with_its_own_rules(self):
        for path, kind in (("/rng/plan/", "text/html"), ("/rng/look/page.js", "text/javascript"), ("/rng/plan/ivn-kit.css", "text/css")):
            code, raw, hdrs = self.svc.handle("GET", path, {}, b"")
            self.assertEqual((code, hdrs["Content-Type"].split(";")[0]), (200, kind))
            self.assertIn("default-src 'none'; script-src 'self'", hdrs["Content-Security-Policy"])
        self.assertEqual(self.svc.handle("GET", "/rng/plan/app.py", {}, b"")[0], 404)


class GridTest(PageCase):
    def test_a_clusters_figures_are_the_reports(self):
        # RUNNER sold 26 at Oak Street in 182 days (1.0 a week) and 6 at Mill Road since 42 days (1.0 a week): 32 in 2 of 3 stores, 1 a week in those 2
        s = self.d.style("RUNNER", ("9", "10"), brand="Northpeak")
        self.d.sold(s["Black", "9"], "Oak Street", 20, stock=7)
        self.d.sold(s["Black", "10"], "Oak Street", 6, stock=2)
        self.d.sold(s["Black", "9"], "Mill Road", 6, 42, stock=4)
        self.d.level(s["Black", "9"], "Oak Street", 1, 4)
        self.d.level(s["Black", "9"], "Pier 9", 2, 6)
        self.d.ran_out.add(("Mill Road", s["Black", "9"]))
        self.d.t["Bin"][f"{s['Black', '9']}@Oak Street"].update(ordered_qty=3, indented_qty=1)
        self.open()
        self.assertEqual(self.grid()["left"], 4)
        a = self.read()
        self.assertEqual((a["done"], a["of"]), (4, 4))
        a = self.grid()
        self.assertEqual((a["left"], a["read_at"], a["from"], a["to"]), (0, "2027-02-12 06:00:00", "2026-08-03", "2027-01-31"))
        # sold, stores that sold it, a week, in stock, on order, stores that order it, ran out, stores that order it outside the range
        self.assertEqual(self.cell(a, "RUNNER"), [None, [32, 2, 1, 13, 4, 2, 1, 2, 0, 71.1]])      # 32 of the 45 there were
        self.assertEqual(self.cell(a, "RUNNER", "Small"), [None, 0])
        self.assertEqual(next(r for r in a["rows"] if r[0] == "RUNNER")[:7], ["RUNNER", "RUNNER", "Northpeak", "", 0, 1, ""])

    def test_a_store_with_a_level_kept_for_its_season_orders_it(self):
        self.d.item("COAT")
        self.d.sold("COAT", "Oak Street", 26)
        self.d.level("COAT", "Oak Street", 30, 60, kept="2027-04-01")
        self.d.level("COAT", "Pier 9", 0, 0, stop="2027-01-01")
        self.open()
        self.read()
        self.assertEqual(self.cell(self.grid(), "COAT")[1][5], 1)

    def test_the_page_and_the_change_say_the_same_figures(self):
        s = self.d.style("RUNNER", ("9", "10"))
        for store, units, new in (("Oak Street", 24, None), ("Mill Road", 6, 42), ("Pier 9", 50, None)):
            self.d.sold(s["Black", "9"], store, units, new)
        self.open()
        self.read()
        sold, sellers, week, *_ = self.cell(self.grid(), "RUNNER")[1]
        c = self.d.change("Look", ("Add", "RUNNER", "Main street"), **SEASON)
        self.send(c)
        x = self.line(c)
        self.assertEqual((sold, sellers, week), (x["sold"], x["stores_sold"], x["a_week"]))

    def test_a_store_is_read_once_a_day_and_again_when_asked(self):
        self.d.item("RUNNER")
        self.d.sold("RUNNER", "Oak Street", 9)
        self.open()
        self.read()
        self.d.sold("RUNNER", "Oak Street", 10)
        reports = lambda: sum(c[0] == "report" for c in self.d.calls)      # noqa: E731
        was = reports()
        self.assertEqual(self.read()["done"], 4)
        self.assertEqual((reports() - was, self.cell(self.grid(), "RUNNER")[1][0]), (0, 9))
        self.day = 0.01                                      # a quarter of an hour on
        self.read(again=True)
        self.assertEqual((reports() - was, self.cell(self.grid(), "RUNNER")[1][0]), (4, 10))
        self.assertEqual(len(self.d.all(rng.READING)), 4)     # the reading is kept once for each store

    def test_two_people_who_read_one_store_at_once(self):
        self.d.item("RUNNER")
        self.d.sold("RUNNER", "Oak Street", 9)
        self.open()

        def other(what, *about):                             # somebody else's reading arrives first
            if what == "insert" and about[0] == rng.READING:
                self.d.fail = None
                self.d.insert(rng.READING, about[1])
        self.d.fail = other
        self.assertEqual(self.read()["done"], 4)
        self.assertEqual(len(self.d.all(rng.READING)), 4)

    def test_how_an_item_stands(self):
        for i in ("IN", "NEW", "LEAVES", "GONE", "OFF"):
            self.d.item(i)
        self.range("IN")
        self.range("NEW", from_date=ahead(10))
        self.range("LEAVES", stop_on=ahead(5), to_date=ahead(40))
        self.range("GONE", stop_on=ago(3), in_range=0)
        self.range("OFF", in_range=0, stop_on=ahead(4))      # never in the range: its ordering will stop
        self.open()
        a = self.grid()
        self.assertEqual({i: self.cell(a, i)[0] for i in ("IN", "NEW", "LEAVES", "GONE", "OFF")},
                         {"IN": 1, "NEW": [1, ahead(10), "", ""], "LEAVES": [1, "", ahead(5), ahead(40)], "GONE": None, "OFF": [0, "", ahead(4), ""]})
        self.assertEqual(a["clusters"], [["Main street", 3, 1], ["Small", 1, 0]])

    def test_a_stores_own_line_is_named_and_not_counted_as_outside(self):
        self.d.item("RUNNER")
        self.d.sold("RUNNER", "Oak Street", 9)
        self.d.sold("RUNNER", "Mill Road", 9)
        for s in ("Oak Street", "Mill Road"):
            self.d.level("RUNNER", s, 1, 4)
        self.range("RUNNER", store="Oak Street")
        self.open()
        self.read()
        c = self.cell(self.grid(), "RUNNER")
        self.assertEqual((c[1][7], c[2]["own"]), (1, {"Oak Street": 1}))

    def test_a_size_made_after_the_plan_is_shown_until_it_has_a_level(self):
        s = self.d.style("RUNNER", ("9",))
        self.d.sold(s["Black", "9"], "Oak Street", 26)
        c = self.d.change("Spring", ("Add", "RUNNER", "Main street"), **SEASON)
        self.approve(c)
        self.open()
        self.read()
        self.assertNotIn("fresh", (self.cell(self.grid(), "RUNNER") + [{}])[2])
        self.d.item("RUNNER-Black-13", of="RUNNER", attrs={"Color": "Black", "Size": "13"})
        self.assertEqual(self.cell(self.grid(), "RUNNER")[2]["fresh"], ["Black 13"])
        # she adds the style again: the size ordered already keeps its level, and the new one is planned
        a = self.put({"item": "RUNNER", "cluster": "Main street", "does": "Add", "from_date": "2027-02-12", "similar_item": "RUNNER", "seen": self.seen(self.grid(), "RUNNER")})
        self.approve(a["change"])
        got = {(p["store"], p["item"]): p["result"] for p in self.pairs(a["change"])}
        self.assertEqual(got["Oak Street", "RUNNER-Black-13"], rng.NO_LEVEL)      # that size sold nowhere, and the change said so
        self.assertNotIn("fresh", (self.cell(self.grid(), "RUNNER") + [{}])[2])

    def test_a_color_made_after_the_plan_starts_like_its_own_styles_best(self):
        # Black sold 26 at Oak Street in 182 days: 0.143 a day, so 1 and 4. White is new: it starts from Black, and the change says so
        s = self.d.style("RUNNER", ("9",), ("Black", "Sand"))
        self.d.sold(s["Black", "9"], "Oak Street", 26)
        self.d.sold(s["Sand", "9"], "Oak Street", 6)
        self.d.level(s["Black", "9"], "Oak Street", 1, 4)
        self.range("RUNNER", sizes=json.dumps(sorted(s.values())))
        white = self.d.item("RUNNER-White-9", of="RUNNER", attrs={"Color": "White", "Size": "9"})
        self.open()
        self.assertEqual(self.cell(self.grid(), "RUNNER")[2]["fresh"], ["White 9"])
        a = self.put({"item": "RUNNER", "cluster": "Main street", "does": "Add", "from_date": "2027-02-12", "similar_item": "RUNNER", "seen": self.seen(self.grid(), "RUNNER")})
        self.send(a["change"])
        got = {(p["store"], p["item"]): (p["level"], p["qty"], p["already"], p["result"]) for p in self.pairs(a["change"])}
        self.assertEqual((got["Oak Street", white], got["Oak Street", s["Black", "9"]][2]), ((1, 4, 0, ""), 1))
        self.assertIn("RUNNER, White: it has no sales yet, so 1 size starts from Black, the color that sold most in these stores.", self.c(a["change"])["needs_look"])

    def test_a_category_too_large_for_one_page_says_what_to_pick(self):
        self.addCleanup(setattr, page, "ROWS_MAX", page.ROWS_MAX)
        page.ROWS_MAX = 2
        for i in range(3):
            self.d.item(f"I{i}", disabled=int(i == 2))
        self.open()
        self.assertEqual(self.grid()["state"], "ok")          # what is switched off does not count
        self.d.item("I3")
        self.assertIn("Pick one of the item groups under it", self.ask("grid", **self.about())["why"])

    def test_prices_are_the_tills_and_a_styles_is_its_first_sizes(self):
        s = self.d.style("RUNNER", ("9", "10"))
        self.d.t["Item"][s["Black", "10"]]["price"] = 129
        self.d.item("SOCK", price=9.5)
        self.d.item("FREE")
        self.open()
        self.assertEqual(self.ask("prices", **self.about(items=["RUNNER", "SOCK", "FREE"]))["prices"], {"RUNNER": 129, "SOCK": 9.5})

    def test_an_answer_of_thousands_of_items_is_zipped(self):
        for i in range(400):
            self.d.item(f"I{i:04}")
        self.open()
        code, raw, hdrs = self.svc.handle("POST", "/rng/api/grid", ZIPPED, json.dumps({"t": self.t["plan"], **self.about()}).encode())
        self.assertEqual((hdrs["Content-Encoding"], len(json.loads(gzip.decompress(raw))["rows"])), ("gzip", 400))
        app._KEPT["svc"] = self.svc
        self.addCleanup(app._KEPT.clear)
        out = app.lambda_handler({"httpMethod": "POST", "path": "/rng/api/grid", "headers": {"accept-encoding": "gzip"}, "body": json.dumps({"t": self.t["plan"], **self.about()})})
        self.assertTrue(out["isBase64Encoded"])
        self.assertEqual(json.loads(gzip.decompress(base64.b64decode(out["body"])))["state"], "ok")


class ChangeTest(PageCase):
    def setUp(self):
        super().setUp()
        self.d.item("RUNNER")
        self.d.item("PACK")
        self.d.sold("RUNNER", "Oak Street", 26)
        self.open()

    def add(self, item="RUNNER", cluster="Main street", a=None, **more):
        return {"item": item, "cluster": cluster, "does": "Add", "from_date": "2027-03-01", "seen": self.seen(a or self.grid(), item, cluster), **more}

    def test_a_press_is_a_line_and_a_second_press_changes_it(self):
        a = self.put(self.add())
        self.assertEqual((len(a["put"]), a["clash"], self.c(a["change"])["asked_by"], self.c(a["change"])["change_title"]), (1, [], self.who, "Shoes, 12 Feb 2027"))
        self.assertEqual((self.c(a["change"])["sales_from"], self.c(a["change"])["sales_to"]), (SEASON["sales_from"], SEASON["sales_to"]))
        g = self.grid()                                      # opened again, it is on her draft
        self.assertEqual((g["change"], [(x["item"], x["cluster"], x["from_date"]) for x in g["lines"]]), (a["change"], [("RUNNER", "Main street", "2027-03-01")]))
        self.assertEqual(self.cell(g, "RUNNER")[0], None)     # her own line is hers to see beside the range, not in it
        b = self.put(self.add(from_date="2027-03-08"), change=a["change"])
        self.assertEqual((b["put"][0]["name"], b["put"][0]["from_date"], len(self.d.all(rng.LINE))), (a["put"][0]["name"], "2027-03-08", 1))
        c = self.put(change=a["change"], drop=[a["put"][0]["name"]])
        self.assertEqual((c["dropped"], self.d.all(rng.LINE)), ([a["put"][0]["name"]], []))

    def test_two_merchandisers_on_one_cluster_at_once(self):
        both = self.grid()                                   # Dana and Sam open the page together
        dana = self.put(self.add(a=both))
        self.open("sam@ace.example")
        sam = self.put(self.add(a=both, from_date="2027-04-01"), self.add("PACK", a=both))
        # what Dana changed meanwhile is given back and not written; the rest of Sam's press is
        now = [None, [["dana@ace.example", 1, "2027-03-01", "", "", 0, "Shoes, 12 Feb 2027", ""]]]
        self.assertEqual((sam["clash"], [x["item"] for x in sam["put"]]), ([{"item": "RUNNER", "cluster": "Main street", "store": "", "now": now}], ["PACK"]))
        # he has seen it, and decides to add it all the same
        again = self.put({**self.add(a=both), "seen": now}, change=sam["change"])
        self.assertEqual((again["clash"], len(again["put"])), ([], 1))
        self.assertNotEqual(sam["change"], dana["change"])

    def test_a_change_approved_meanwhile_is_a_change_of_the_cell(self):
        both = self.grid()
        dana = self.put(self.add(a=both))
        self.approve(dana["change"])
        self.open("sam@ace.example")
        sam = self.put(self.add(a=both))
        self.assertEqual((sam["put"], sam["clash"][0]["now"]), ([], [[1, "2027-03-01", "", ""], []]))

    def test_what_waits_for_its_approver_is_on_the_page_at_any_step_of_the_retailers(self):
        a = self.put(self.add())
        s = self.ask("send", **self.about(change=a["change"], title="Spring"))
        self.assertEqual((s["sent"], s["level"], self.c(a["change"])["change_title"], self.c(a["change"])["workflow_state"]), (1, "success", "Spring", rng.WAITING))
        for state in (rng.WAITING, "Finance checks"):
            self.c(a["change"])["workflow_state"] = state
            w = self.cell(self.grid(), "RUNNER")[2]["w"]
            self.assertEqual(w, [[self.who, 1, "2027-03-01", "", "", 1, "Spring", ""]])
        self.c(a["change"])["workflow_state"] = rng.REJECTED
        self.assertEqual(len(self.cell(self.grid(), "RUNNER")), 2)

    def test_the_days_a_change_is_compared_with_stay_its_own(self):
        a = self.put(self.add())
        plain = {"group": "Shoes", "clusters": ["Main street", "Small"]}
        g = self.ask("grid", **plain)                        # opened again the next day: the page names no days
        self.assertEqual((g["change"], g["days"], g["from"], g["to"]), (a["change"], 1, SEASON["sales_from"], SEASON["sales_to"]))
        g = self.ask("grid", **plain, picked=1)              # she picks the last 90 days
        self.assertEqual((g["days"], g["from"], g["to"]), (0, "2026-11-14", "2027-02-11"))
        self.assertEqual(self.ask("grid", **plain, new=1)["days"], 0)      # a new change starts from the last 90 days, and is on no draft
        self.assertEqual(self.ask("grid", **plain, new=1)["change"], "")

    def test_a_large_change_is_worked_out_by_the_pass(self):
        self.addCleanup(setattr, app, "SMALL", app.SMALL)
        app.SMALL = 2
        a = self.put(self.add())
        s = self.ask("send", **self.about(change=a["change"]))
        self.assertEqual((s["sent"], s["waits"], self.d.all(rng.NOTICE)), (1, 0, []))
        self.run_pass()
        self.assertEqual(self.c(a["change"])["workflow_state"], rng.WAITING)

    def test_one_approved_a_moment_ago_reads_so(self):
        a = self.put(self.add())
        self.ask("send", **self.about(change=a["change"]))
        self.d.step(a["change"], "Approve")                  # the pass has not come by yet
        self.assertEqual(self.seen(self.grid(), "RUNNER")[1][0][5], 2)

    def test_only_a_line_of_the_change_is_taken_off(self):
        a = self.put(self.add())
        other = self.d.change("Sam's", ("Add", "PACK", "Main street"), asked_by="sam@ace.example")
        self.put(change=a["change"], drop=[self.line(other)["name"], "gone"])
        self.assertEqual(len(self.d.all(rng.LINE)), 2)

    def test_a_cell_store_by_store(self):
        self.d.level("RUNNER", "Pier 9", 1, 4)
        self.read()
        a = self.ask("item", **self.about(item="RUNNER", cluster="Main street"))
        # 26 in 182 days is 1.0 a week; Pier 9 orders it and sold none; the last figure: its sales were read
        self.assertEqual(a["stores"], [["Mill Road", 0, 0, 0, 0, 0, 0, 1], ["Oak Street", 26, 1.0, 10, 0, 0, 0, 1], ["Pier 9", 0, 0, 0, 0, 1, 0, 1]])

    def test_what_nothing_can_order_is_marked(self):
        self.d.item("DEAD", disabled=1)
        self.d.sold("DEAD", "Oak Street", 9)
        self.d.style("OLD", ("9",), end_of_life=ago(3))
        self.read()
        g = self.grid()
        self.assertEqual({r[0]: r[9] for r in g["rows"]}, {"RUNNER": 1, "PACK": 1, "DEAD": 0})      # a style whose sizes have all ended is shown only where it sold

    def test_a_change_sent_from_another_window_takes_no_more_lines(self):
        a = self.put(self.add())
        self.ask("send", **self.about(change=a["change"]))
        b = self.put(self.add("PACK"), change=a["change"])
        self.assertEqual((b["state"], "sent meanwhile" in b["why"]), ("refused", True))
        self.assertEqual(self.grid()["change"], "")          # and the page starts a new one

    def test_the_whole_way_from_the_cell_to_the_level(self):
        # 26 sold in 182 days: 0.143 a day; x 7 = 1.0, so 1; x 28 = 4.0, so 4
        a = self.put(self.add())
        self.ask("send", **self.about(change=a["change"]))
        self.d.step(a["change"], "Approve")
        self.run_pass()
        self.run_pass(8)                                     # 1 March less 7 days less 2: 20 February
        self.assertEqual(self.d.row("RUNNER", "Oak Street"), (1, 4, 0, None))
        self.assertEqual(self.d.all(rng.RANGE)[0]["sizes"], '["RUNNER"]')

    def test_a_change_drafted_for_a_store_that_moved_is_offered(self):
        self.range("RUNNER", "Small")
        self.d.t[rng.CLUSTER]["Small"]["stores"].append({"store": "Pier 9"})
        self.run_pass()
        g = self.grid()
        self.assertEqual((g["moved"], [d[1] for d in g["drafts"]]), (["Pier 9"], ["Pier 9 joins Small"]))
        self.assertEqual(g["change"], "")                    # it is nobody's: she picks it
        self.assertEqual([(x["store"], x["moved"]) for x in self.grid(change=g["drafts"][0][0])["lines"]], [("Pier 9", 1)])

    def test_five_hundred_lines_at_one_press(self):
        for i in range(250):
            self.d.item(f"I{i:03}")
        g = self.grid()
        a = self.put(*[self.add(f"I{i:03}", c, g) for i in range(250) for c in ("Main street", "Small")])
        self.assertEqual((len(a["put"]), len(self.d.all(rng.LINE))), (500, 500))
        self.assertEqual(max(len(c[1]) for c in self.d.calls if c[0] == "insert_many"), 200)


class ColorTest(PageCase):
    """A color planned by a line of its own, typed on the change's form: the page shows it and never writes over it."""

    def setUp(self):
        super().setUp()
        self.z = self.d.style("TR2", ("9",), ("Slate", "Sand"))
        self.d.sold(self.z["Slate", "9"], "Oak Street", 26)
        self.d.level(self.z["Slate", "9"], "Oak Street", 1, 4)
        self.range("TR2", color="Slate", pair_key="k1")
        self.open()
        self.read()

    def test_a_cell_names_the_colors_in_range(self):
        c = self.cell(self.grid(), "TR2")
        self.assertEqual((c[0], c[2]), (None, {"colors": ["Slate"]}))
        a = self.ask("store", **self.about(store="Oak Street"))
        self.assertEqual(next(r for r in a["rows"] if r[0] == "TR2")[13], ["Slate"])

    def test_a_press_on_the_style_leaves_the_colors_line_in_the_change_as_it_is(self):
        c = self.d.change("Mine", ("Add", "TR2/Sand", "Main street", {"first_order": "The same for each store", "a_store_gets": 6}))
        a = self.grid(change=c)
        self.assertEqual([(x["item"], x["color"]) for x in a["lines"]], [("TR2", "Sand")])
        self.put({"item": "TR2", "cluster": "Main street", "store": "", "does": "Add", "from_date": ahead(9), "seen": self.seen(a, "TR2")}, change=c)
        self.assertEqual({(x.get("color") or "", x.get("a_store_gets")) for x in self.d.all(rng.LINE, range_change=c)}, {("Sand", 6), ("", None)})

    def test_somebody_elses_line_for_a_color_does_not_lock_the_style(self):
        self.d.change("Theirs", ("Add", "TR2/Sand", "Main street"))
        self.assertEqual((self.cell(self.grid(), "TR2")[2].get("w"), self.cell(self.grid(), "TR2")[2]["coming"]), (None, ["Sand"]))      # but the cell says so: the style whole beside it would be one shoe twice


class PasteTest(PageCase):
    def setUp(self):
        super().setUp()
        for i in ("RUNNER", "RUNNER2", "PACK"):
            self.d.item(i)
        self.d.style("BOOT", ("9",))
        self.range("PACK")
        self.open()

    def paste(self, heads, *rows, **more):
        return self.ask("paste", **self.about(heads=heads, rows=[list(r) for r in rows], **more))

    def lines(self):
        return sorted((x["item"], x["does"], x["cluster"] or "", x["store"] or "", x["similar_item"] or "", x["from_date"] or x["stop_on"]) for x in self.d.all(rng.LINE))

    def test_each_difference_from_the_range_becomes_a_line(self):
        a = self.paste(["main street", "Small"], ["runner2", ["Yes", "no"], "RUNNER", "2027-03-01"], ["PACK", ["No", ""], "", "1 Mar 2027"], ["RUNNER", ["", ""], "", ""])
        self.assertEqual((a["same"], a["wrong"], len(a["put"])), (1, [], 2))
        self.assertEqual(self.lines(), [("PACK", "Take out", "Main street", "", "", "2027-03-01"), ("RUNNER2", "Add", "Main street", "", "RUNNER", "2027-03-01")])

    def test_a_store_that_does_not_exist_is_said_and_the_rest_goes_in(self):
        a = self.paste(["Main street", "Dockside"], ["RUNNER", ["Yes", "Yes"], "", ""])
        self.assertEqual(a["wrong"], ["There is no cluster or store called Dockside: its column was left out"])
        self.assertEqual(self.lines(), [("RUNNER", "Add", "Main street", "", "", "2027-02-12")])

    def test_a_column_may_be_one_store(self):
        self.paste(["Oak Street"], ["PACK", ["No"], "", ""], ["RUNNER", ["Yes"], "", ""])
        self.assertEqual(self.lines(), [("PACK", "Take out", "", "Oak Street", "", "2027-02-12"), ("RUNNER", "Add", "", "Oak Street", "", "2027-02-12")])

    def test_what_cannot_be_read_is_named_and_never_guessed(self):
        a = self.paste(["Main street"], ["NOPE", ["Yes"], "", ""], ["BOOT-Black-9", ["Yes"], "", ""], ["RUNNER", ["Yes"], "", "03/04/2027"], ["RUNNER2", ["maybe"], "", ""], ["RUNNER2", ["Yes"], "GHOST", ""], ["RUNNER2", ["Yes"], "", "soon"])
        self.assertEqual(self.lines(), [])
        self.assertEqual(a["wrong"], ["the item NOPE was not found", "BOOT-Black-9 is one size: use its style, BOOT", "RUNNER: the date 03/04/2027 can be read two ways: write it as 2027-04-03 or 2027-03-04",
                                      "RUNNER2 at Main street: write Yes or No, not maybe", "RUNNER2: the similar item GHOST was not found", "RUNNER2: the date soon was not understood: write it as 2027-03-01"])

    def test_a_corrected_sheet_corrects_the_change(self):
        a = self.paste(["Main street"], ["RUNNER", ["Yes"], "", ""], ["PACK", ["No"], "", ""])
        self.assertEqual(len(self.lines()), 2)
        b = self.paste(["Main street"], ["RUNNER", ["No"], "", ""], ["PACK", ["Yes"], "", ""], change=a["change"])
        self.assertEqual((self.lines(), b["taken_off"], b["same"], b["put"]), ([], 2, 0, []))

    def test_a_style_planned_by_color_is_not_pasted_whole_beside_its_colors(self):
        self.d.style("TR2", ("9",), ("Sand", "Slate"))
        c = self.d.change("Launch", ("Add", "TR2/Slate", "Main street"), asked_by=self.who)
        a = self.paste(["Main street", "Small"], ["TR2", ["Yes", "Yes"], "", ""], ["RUNNER", ["Yes", ""], "", ""], change=c)
        self.assertEqual(sorted((x["item"], x.get("color") or "", x["cluster"]) for x in self.d.all(rng.LINE, range_change=c)), [("RUNNER", "", "Main street"), ("TR2", "", "Small"), ("TR2", "Slate", "Main street")])
        said = "TR2 at Main street is planned color by color: its colors stand as they are. To add the whole style too, press its cell"
        self.assertEqual(a["wrong"], [said])
        self.d.delete(rng.CHANGE, c)
        for x in list(self.d.t[rng.LINE]):
            self.d.delete(rng.LINE, x)
        other = self.d.change("Theirs", ("Add", "TR2/Slate", "Main street"), asked_by="sam@ace.example")      # a colleague's
        self.assertEqual((self.paste(["Main street"], ["TR2", ["Yes"], "", ""])["wrong"], len(self.d.all(rng.LINE))), ([said], 1))
        self.approve(other) if hasattr(self, "approve") else None
        self.range("TR2", color="Slate") if not self.d.all(rng.RANGE, item="TR2") else None      # and one in the range
        self.assertEqual(self.paste(["Main street"], ["TR2", ["Yes"], "", ""])["wrong"], [said])

    def test_an_item_on_two_rows_is_one_line_and_the_later_row_stands(self):
        self.paste(["Main street"], ["RUNNER", ["Yes"], "", "2027-03-01"], ["RUNNER", ["Yes"], "", "2027-03-08"])
        self.assertEqual(self.lines(), [("RUNNER", "Add", "Main street", "", "", "2027-03-08")])

    def test_no_to_an_item_that_is_leaving_leaves_its_days(self):
        self.d.t[rng.RANGE][self.d.all(rng.RANGE)[0]["name"]].update(stop_on=ahead(30), to_date=ahead(60))
        self.assertEqual((self.paste(["Main street"], ["PACK", ["No"], "", ""])["same"], self.lines()), (1, []))
        self.paste(["Main street"], ["PACK", ["No"], "", "2027-02-20"])      # with a day of its own it is a change
        self.assertEqual(self.lines(), [("PACK", "Take out", "Main street", "", "", "2027-02-20")])

    def test_a_sheet_says_a_season_and_names_things_as_the_page_shows_them(self):
        """The walk of 26 December 2026: a name for the item and the similar item, a store without its company's letters, a date as the site writes it, and a last day: each had been refused or left out."""
        for i, name in (("RUNNER", "Trail Runner"), ("RUNNER2", "Trail Runner 2")):
            self.d.t["Item"][i]["item_name"] = name
        a = self.paste(["Oak Street"], ["Trail Runner 2", ["Yes"], "Trail Runner", "2027-03-01", "2027-08-31"])
        self.assertEqual((a["wrong"], [(x["item"], x["similar_item"], x["from_date"], x["last_day"]) for x in a["put"]]), ([], [("RUNNER2", "RUNNER", "2027-03-01", "2027-08-31")]))
        self.assertIn("RUNNER2: its last day is before its first", self.paste(["Oak Street"], ["RUNNER2", ["Yes"], "", "2027-03-01", "2027-02-01"])["wrong"])
        a = self.paste(["Main street"], ["PACK", ["Yes"], "", "", "2027-08-31"])      # in the range already: its last day is what the sheet adds, and the stop is worked out when it is sent
        self.assertEqual([(x["item"], x["does"], x["last_day"], x["stop_on"]) for x in a["put"]], [("PACK", "Take out", "2027-08-31", "")])
        self.assertEqual([str(grid.a_day("3/1/2027", x)) for x in ("mm-dd-yyyy", "dd-mm-yyyy")], ["2027-03-01", "2027-01-03"])
        self.assertIn("can be read two ways", grid.a_day("3/1/2027"))
        self.assertEqual([page.bare(x) for x in ("Asheville - WXC", "Winston-Salem - WXC", "Oak Street")], ["Asheville", "Winston-Salem", "Oak Street"])

    def test_a_sheet_of_what_the_stores_sell_already_is_a_starting_range(self):
        self.d.sold("RUNNER", "Oak Street", 26)
        self.read()
        a = self.paste(["Small", "Main street"], ["RUNNER", ["", "Yes"], "", ""], starting=1)
        self.ask("send", **self.about(change=a["change"]))
        self.d.step(a["change"], "Approve")
        self.run_pass()
        c = self.c(a["change"])
        self.assertEqual((c["starting_range"], c["carried_out"], self.line(a["change"])["sold"], self.d.row("RUNNER", "Oak Street"), self.d.all(rng.NOTICE)), (1, 1, 26, None, []))

    def test_dates_as_spreadsheets_show_them(self):
        for text, want in (("2027-03-01", "2027-03-01"), ("2027-03-01 00:00:00", "2027-03-01"), ("1-Mar-27", "2027-03-01"), ("1 March 2027", "2027-03-01"), ("Mar 1, 2027", "2027-03-01"), ("31/03/2027", "2027-03-31"), ("3/31/27", "2027-03-31"), ("4/4/2027", "2027-04-04")):
            self.assertEqual(str(grid.a_day(text)), want)
        self.assertIsNone(grid.a_day(" "))
        self.assertIsInstance(grid.a_day("31/02/2027"), str)

    def test_an_item_in_somebody_elses_change_is_left_as_it_is(self):
        self.d.change("Sam's", ("Add", "RUNNER", "Main street"), asked_by="sam@ace.example")
        a = self.paste(["Main street"], ["RUNNER", ["Yes"], "", ""])
        self.assertEqual((a["put"], a["wrong"]), ([], ["RUNNER at Main street is in another change, Sam's, so it was left as it is"]))

    def test_yes_to_an_item_that_is_leaving_keeps_it(self):
        self.d.t[rng.RANGE][self.d.all(rng.RANGE)[0]["name"]]["stop_on"] = ahead(9)
        self.paste(["Main street"], ["PACK", ["Yes"], "", ""])
        self.assertEqual(self.lines(), [("PACK", "Add", "Main street", "", "", "2027-02-12")])


class StartTest(PageCase):
    def test_the_first_plan_is_made_from_what_sold_and_reads_no_sales_again(self):
        for i, units in (("RUNNER", 26), ("PACK", 9)):
            self.d.item(i)
            self.d.sold(i, "Oak Street", units)
        self.open()
        self.read()
        self.assertEqual([c[2] for c in self.grid()["clusters"]], [0, 0])
        was = sum(c[0] == "report" for c in self.d.calls)
        a = self.ask("start", **self.about(put=[["RUNNER", "Main street"]]))
        self.ask("start", **self.about(put=[["PACK", "Main street"], ["RUNNER", "Main street"]], change=a["change"]))      # an answer that was lost is sent again
        c = self.c(a["change"])
        self.assertEqual((c["starting_range"], c["change_title"], len(self.d.all(rng.LINE))), (1, "Starting range: Shoes", 2))
        s = self.ask("send", **self.about(change=a["change"], title="Starting range: Shoes"))
        self.assertEqual((s["sent"], s["level"], sum(x[0] == "report" for x in self.d.calls) - was), (1, "success", 0))
        self.d.step(a["change"], "Approve")
        self.run_pass()
        self.assertEqual({(r["item"], r["cluster"], r["in_range"], r["sold"], r["stores_sold"]) for r in self.d.all(rng.RANGE)}, {("RUNNER", "Main street", 1, 26, 1), ("PACK", "Main street", 1, 9, 1)})
        self.assertEqual((self.d.all(rng.NOTICE), self.d.mail, self.d.row("RUNNER", "Oak Street"), self.c(a["change"])["carried_out"]), ([], [], None, 1))
        g = self.grid()
        self.assertEqual((self.cell(g, "RUNNER")[0], [c[2] for c in g["clusters"]]), (1, [1, 0]))

    def test_an_answer_that_was_lost_makes_no_second_draft(self):
        for i in ("RUNNER", "PACK"):
            self.d.item(i)
        self.open()
        a = self.ask("start", **self.about(first=1, put=[["RUNNER", "Main street"], ["PACK", "Main street"]]))
        b = self.ask("start", **self.about(first=1, put=[["RUNNER", "Main street"], ["RUNNER", "Small"]]))      # the page never heard; she corrected the suggestion
        self.assertEqual((a["change"], len(self.d.all(rng.CHANGE))), (b["change"], 1))
        self.assertEqual({(x["item"], x["cluster"]) for x in self.d.all(rng.LINE)}, {("RUNNER", "Main street"), ("RUNNER", "Small")})

    def test_a_line_changed_in_desk_has_its_own_sales_read(self):
        for i, units in (("RUNNER", 26), ("PACK", 9)):
            self.d.item(i)
            self.d.sold(i, "Oak Street", units)
        self.open()
        self.read()
        a = self.ask("start", **self.about(put=[["RUNNER", "Main street"]]))
        x = self.d.all(rng.LINE)[0]
        self.d.update(rng.LINE, x["name"], {"item": "PACK"})
        self.ask("send", **self.about(change=a["change"]))
        self.assertEqual((self.line(a["change"])["sold"], self.line(a["change"])["sizes"]), (9, '["PACK"]'))

    def test_a_line_added_to_a_rejected_first_plan_has_its_figures_too(self):
        for i, units in (("RUNNER", 26), ("PACK", 9)):
            self.d.item(i)
            self.d.sold(i, "Oak Street", units)
        self.open()
        self.read()
        a = self.ask("start", **self.about(put=[["RUNNER", "Main street"]]))
        self.ask("send", **self.about(change=a["change"]))
        self.d.step(a["change"], "Reject")
        self.d.step(a["change"], "Edit and send again")
        was = sum(c[0] == "report" for c in self.d.calls)
        g = self.grid()
        self.put({"item": "PACK", "cluster": "Main street", "does": "Add", "seen": self.seen(g, "PACK")}, change=g["change"])
        self.assertEqual(self.ask("send", **self.about(change=g["change"]))["sent"], 1)
        self.assertEqual((self.line(g["change"], "PACK")["sold"], sum(c[0] == "report" for c in self.d.calls) - was), (9, 0))

    def test_a_starting_range_of_many_sizes_is_not_too_large(self):
        self.addCleanup(setattr, app, "PAIRS_MAX", app.PAIRS_MAX)
        app.PAIRS_MAX = 3
        self.d.style("RUNNER", ("9", "10"))
        self.open()
        a = self.ask("start", **self.about(put=[["RUNNER", "Main street"]]))      # three stores by two sizes
        self.assertEqual(self.ask("send", **self.about(change=a["change"]))["sent"], 1)


class StoreTest(PageCase):
    def rows(self, a):
        return {r[0]: r for r in a["rows"]}

    def test_one_stores_range_beside_its_own_sales(self):
        s = self.d.style("RUNNER", ("9", "10"))
        self.d.sold(s["Black", "9"], "Oak Street", 26, stock=7)
        self.d.level(s["Black", "9"], "Oak Street", 1, 4)
        self.d.level(s["Black", "10"], "Oak Street", 2, 8)
        for i in ("PACK", "ONLY", "NOT", "NONE"):
            self.d.item(i)
        self.d.sold("PACK", "Oak Street", 13)
        self.range("RUNNER")
        self.range("ONLY", store="Oak Street")
        self.range("NOT")
        self.range("NOT", store="Oak Street", in_range=0, stop_on=ago(2))
        self.open()
        self.ask("read", **self.about(store="Oak Street"))
        a = self.ask("store", **self.about(store="Oak Street"))
        r = self.rows(a)
        self.assertEqual((a["member"], {k for k, x in r.items() if x[10]}), (["Main street"], {"RUNNER", "PACK", "ONLY"}))
        self.assertEqual(set(r) - {"RUNNER", "PACK", "ONLY"}, {"NOT", "NONE"})      # the rest is there to be found and added
        # sold 26, 26 / 182 a day; both sizes ordered, levels of 1 to 2 and quantities of 4 to 8
        self.assertEqual(r["RUNNER"][3:9], [1, 2, 1, [], ["Main street"], [26, 0.1429, 7, 0, 2, 0, 1, 2, 4, 8, 0]])
        self.assertEqual((r["PACK"][5], r["PACK"][7], r["ONLY"][5], r["ONLY"][7]), (None, [], 1, [""]))

    def test_a_size_made_after_the_stores_own_line_is_named_there(self):
        s = self.d.style("RUNNER", ("9",))
        self.d.level(s["Black", "9"], "Oak Street", 1, 4)
        self.range("RUNNER", store="Oak Street", sizes=json.dumps(sorted(s.values())))
        self.d.item("RUNNER-Black-13", of="RUNNER", attrs={"Color": "Black", "Size": "13"})
        self.open()
        rows = lambda store: self.rows(self.ask("store", **self.about(store=store)))["RUNNER"][12]      # noqa: E731
        self.assertEqual((rows("Oak Street"), rows("Pier 9")), (["Black 13"], []))

    def test_a_line_for_this_store_only(self):
        self.d.item("RUNNER")
        self.range("RUNNER")
        self.open()
        a = self.ask("store", **self.about(store="Oak Street"))
        r = self.rows(a)["RUNNER"]
        x = {"item": "RUNNER", "store": "Oak Street", "does": "Take out", "stop_on": "2027-02-20", "seen": [r[5], r[6]]}
        b = self.put(x)
        self.assertEqual((b["put"][0]["store"], b["put"][0]["cluster"]), ("Oak Street", ""))
        self.approve(b["change"])
        self.run_pass(8)
        self.assertEqual({r["store"] or r["cluster"]: rng.Book.live(r, TODAY + (rng.day(ahead(8)) - TODAY)) for r in self.d.all(rng.RANGE)}, {"Main street": True, "Oak Street": False})

    def test_a_change_of_its_cluster_is_seen_at_the_store(self):
        self.d.item("RUNNER")
        self.d.change("Sam's", ("Add", "RUNNER", "Main street", {"from_date": "2027-03-01"}), asked_by="sam@ace.example")
        self.open()
        r = self.rows(self.ask("store", **self.about(store="Oak Street")))["RUNNER"]
        self.assertEqual(r[6], [["sam@ace.example", 1, "2027-03-01", "", "", 0, "Sam's", ""]])


class FenceTest(PageCase):
    """The site's own user permissions, kept to by the service itself."""
    who = "oak@ace.example"

    def limit(self, allow, value, **more):
        self.d.put("User Permission", f"{allow} {value}", user=self.who, **{"allow": allow, "for_value": value, **more})

    def test_a_person_kept_to_two_stores(self):
        self.limit("Warehouse", "Oak Street")
        self.limit("Warehouse", "Pier 9")
        self.d.item("RUNNER")
        a = self.open()
        self.assertEqual((a["stores"], a["clusters"], a["elsewhere"]), (["Oak Street", "Pier 9"], [], "This view plans ranges for groups of stores. Your stores are under One store."))
        self.assertEqual(self.ask("grid", **self.about())["why"], a["elsewhere"])
        self.assertEqual(self.ask("store", **self.about(store="Oak Street"))["state"], "ok")
        self.assertEqual(self.ask("store", **self.about(store="Mill Road"))["state"], "refused")
        for where in ({"store": "Mill Road"}, {"cluster": "Main street"}):
            self.assertIn("You cannot plan", self.put({"item": "RUNNER", "does": "Add", "seen": [None, []], **where})["why"])
        self.assertIn("no cluster or store called Mill Road", self.ask("paste", **self.about(heads=["Mill Road", "Oak Street"], rows=[["RUNNER", ["Yes", "Yes"], "", ""]]))["wrong"][0])
        self.assertEqual([x["store"] for x in self.d.all(rng.LINE)], ["Oak Street"])
        self.assertEqual(self.ask("start", **self.about(put=[["RUNNER", "Main street"]]))["state"], "refused")

    def test_a_person_kept_to_one_company_plans_its_clusters(self):
        for s in ("Kiosk 7",):
            self.d.t["Warehouse"][s]["company"] = "Bay"
        self.limit("Company", "Ace")
        self.assertEqual([c[0] for c in self.open()["clusters"]], ["Main street"])

    def test_a_region_of_stores_is_a_limit_too(self):
        self.d.put("Warehouse", "North", is_group=1, disabled=0, lft=1, rgt=6)
        for i, s in enumerate(("Oak Street", "Mill Road")):
            self.d.t["Warehouse"][s].update(lft=2 + 2 * i, rgt=3 + 2 * i)
        self.limit("Warehouse", "North")
        self.assertEqual(self.open()["stores"], ["Mill Road", "Oak Street"])

    def test_a_region_that_hides_its_stores_opens_none_of_them(self):
        self.d.put("Warehouse", "North", is_group=1, disabled=0, lft=1, rgt=6)
        for i, s in enumerate(("Oak Street", "Mill Road")):
            self.d.t["Warehouse"][s].update(lft=2 + 2 * i, rgt=3 + 2 * i)
        self.limit("Warehouse", "North", hide_descendants=1)
        self.limit("Warehouse", "Oak Street")
        self.assertEqual(self.open()["stores"], ["Oak Street"])

    def test_a_parent_company_stands_for_the_companies_under_it(self):
        self.d.put("Company", "Group", lft=1, rgt=4)
        self.d.put("Company", "Ace", lft=2, rgt=3)
        self.d.put("Company", "Bay", lft=5, rgt=6)
        self.d.t["Warehouse"]["Kiosk 7"]["company"] = "Bay"
        self.limit("Company", "Group")
        self.assertEqual([c[0] for c in self.open()["clusters"]], ["Main street"])

    def test_a_person_with_no_selling_store_is_told_whom_to_ask(self):
        self.d.store("Depot", custom_is_retail_store=0)
        self.limit("Warehouse", "Depot")
        self.assertIn("Ask your administrator", self.open()["elsewhere"])

    def test_a_change_about_other_stores_is_not_theirs_to_read_change_or_send(self):
        self.d.item("RUNNER")
        self.limit("Warehouse", "Oak Street")
        other = self.d.change("Mill Road only", ("Add", "RUNNER", "Mill Road"), asked_by="sam@ace.example")
        moved = self.d.change("Oak Street joins", ("Add", "RUNNER", "Oak Street", {"moved": 1}))
        self.open()
        a = self.ask("store", **self.about(store="Oak Street", change=other))
        self.assertEqual(([d[0] for d in a["drafts"]], a["change"], a["lines"], a["moved"]), ([moved], "", [], ["Oak Street"]))
        for verb, more in (("send", {}), ("lines", {"drop": [self.line(other)["name"]]}), ("lines", {"put": [{"item": "RUNNER", "store": "Oak Street", "does": "Add", "seen": [None, [["", 1, "", "", "", 0, "Oak Street joins", ""]]]}]})):
            self.assertIn("not yours to change or send", self.ask(verb, **self.about(change=other, **more)).get("why", ""), verb)
        self.assertEqual((len(self.d.all(rng.LINE)), self.c(other)["workflow_state"]), (2, rng.DRAFT))

    def test_a_permission_on_another_record_type_is_none_here(self):
        self.limit("Warehouse", "Oak Street", applicable_for="Stock Entry")
        self.assertEqual(len(self.open()["stores"]), 4)


class ManyTest(PageCase):
    """The App library's app: one service, many retailers, each with its own secrets and its own door."""

    def test_a_context_opens_its_own_retailer_and_a_session_reaches_no_other(self):
        doors = {s: self.d for s in ("ace.example", "bay.example")}
        doors["bay.example"] = type(self.d)(rng, app)
        doors["bay.example"].store("Bay Street")

        class Store:
            sites = staticmethod(lambda: sorted(doors))
            get = staticmethod(lambda s: {"url": f"https://{s}", "secrets": {"user:x": s, **{f"ivendnext_rng:sub:{k}": f"{s} {k}" for k in ("plan", "look")}}} if s in doors else None)
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_rng", "RNG_PREFIX": "PP RNG"}, store=Store, tenants=lambda url, key: doors[key], now=lambda: AT.timestamp())
        a = svc.api("open", json.dumps({"ctx": context(secret="bay.example plan")}).encode())
        self.assertEqual((a["state"], a["stores"]), ("ok", ["Bay Street"]))
        body, sig = a["t"].split(".")
        claims = json.loads(base64.urlsafe_b64decode(body + "=="))
        self.assertEqual(claims["s"], "bay.example")
        for change in ({"s": "ace.example"}, {"p": "look"}):
            forged = base64.urlsafe_b64encode(json.dumps({**claims, **change}, separators=(",", ":")).encode()).rstrip(b"=").decode()
            self.assertEqual(svc.api("grid", json.dumps({"t": f"{forged}.{sig}", "group": "Shoes"}).encode())["state"], "late")


class OldTest(PageCase):
    def test_a_reading_nobody_opened_again_goes(self):
        self.d.item("RUNNER")
        self.d.sold("RUNNER", "Oak Street", 9)
        self.open()
        self.read()
        self.run_pass(10)
        self.assertEqual(sum(bool(r.get("store")) for r in self.d.all(rng.READING)), 4)
        self.run_pass(15)
        self.assertEqual([r["compared"] for r in self.d.all(rng.READING)], ["Sales at cost, Ace"])      # the day's own


if __name__ == "__main__":
    unittest.main()
