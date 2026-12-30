"""S95's presses and its pass: who may press, what a press answers, what is added, what a press leaves for the pass, one retailer's trouble beside another's."""

import base64
import datetime
import hashlib
import hmac
import json
import threading
import time
import unittest

from standin import TODAY, Door
from test_sums import CONF, Case, app, mdp


def at(*when):
    return datetime.datetime(*when, tzinfo=datetime.timezone.utc).timestamp()


class PressTest(Case):
    def setUp(self):
        super().setUp()
        self.d.store("Duluth")
        self.d.item("CAP", "Knit cap", price=10.0)
        self.d.stock("CAP", "Duluth", 10, 2)
        self.name = self.d.plan("Caps", ["Duluth"], [("2027-01-04", 50)], ["CAP"], last="2027-01-31")

    def press(self, path="/mdp/work", secret="w", doctype=None, inputs=None, headers=None, ago=0, **ctx):
        raw = json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": "dana@ace.example", "records": [{"doctype": doctype or mdp.PLAN, "name": self.name}], "inputs": inputs or {}, **ctx}}).encode()
        ts = str(int(time.time()) - ago)
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        return self.svc.handle("POST", path, {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig, **(headers or {})}, raw)

    def test_a_signed_press_works_the_plan_out_and_the_form_is_read_again(self):
        code, body = self.press()
        self.assertEqual((code, body["refresh"], body["message"]["level"], body["message"]["title"]), (200, True, "success", "Markdown plan"))
        self.assertEqual(self.d.t[mdp.PLAN][self.name]["on_hand"], 10)
        self.assertLessEqual(len(body["message"]["body"]), 280)

    def test_a_press_that_is_not_the_retailers_reads_nothing(self):
        for more in ({"secret": "a"}, {"ago": 400}, {"headers": {"X-iVendNext-Signature": ""}}):
            self.assertEqual(self.press(**more), (401, {"error": "the signature does not match"}))
        self.assertEqual((self.press(doctype="Item")[0], self.press(records=[])[0], self.press("/mdp/none")[0], self.svc.handle("GET", "/", {}, b"")[0]), (400, 400, 404, 404))
        self.assertEqual(self.d.calls, [])

    def test_a_save_in_between_is_never_written_over(self):
        def meanwhile(what, *about):
            if what == "rows" and about[0] == "Bin":
                self.d.t[mdp.PLAN][self.name].update(modified="999", plan_title="Hers")
        self.d.fail = meanwhile
        self.assertEqual(self.press()[1]["message"]["body"], "Someone saved the plan a moment ago. Press again.")
        self.assertEqual(self.d.t[mdp.PLAN][self.name]["on_hand"], 0)

    def test_what_a_refusal_says(self):
        for e, says in ((app.TenantError("x", 403), app.REFUSED), (app.TenantError("x"), app.SLOW), (app.TenantError("x", 417, "ValidationError", "No such store"), "iVendNext refused it: No such store")):
            self.d.fail = lambda *a, e=e: e
            self.assertEqual(self.press()[1]["message"], {"title": "Markdown plan", "body": says, "level": "warning"})

    def test_a_plan_too_large_for_a_press_is_left_to_the_pass(self):
        was, app.PRESS_S = app.PRESS_S, -1
        self.addCleanup(setattr, app, "PRESS_S", was)
        self.assertEqual(self.press()[1]["message"], {"title": "Markdown plan", "body": app.LATER, "level": "info"})
        p = self.d.t[mdp.PLAN][self.name]
        self.assertEqual((p["asked"], p["progress"]), (1, "Being worked out"))
        self.assertEqual(self.svc.pass_all()["ace.example"], {"asked": 1})
        self.assertEqual((p["asked"], p["progress"], p["on_hand"]), (0, "", 10))

    def test_a_press_answers_though_a_read_does_not_come_back(self):
        """A chain with a long history: the read of what its tills hold outlasts the press. The buyer is told, and the pass works it out."""
        self.d.fail = lambda what, *about: app.Late() if what == "rows" and about[0] == "POS Invoice" else None
        began = time.monotonic()
        self.assertEqual(self.press()[1]["message"], {"title": "Markdown plan", "body": app.LATER, "level": "info"})
        self.assertLess(abs(self.d.ends[0] - began - app.PRESS_S - 1), 1)
        self.d.fail = None
        self.assertEqual(self.svc.pass_all()["ace.example"], {"asked": 1})
        self.assertEqual((self.d.t[mdp.PLAN][self.name]["on_hand"], len(self.d.ends)), (10, 1))      # and the pass has its own time


class AddTest(Case):
    def setUp(self):
        super().setUp()
        self.d.store("Duluth"), self.d.store("Fargo")
        self.d.item("PARKA", "Quilted parka", has_variants=1)
        for z in "SML":
            self.d.item(f"PARKA-{z}", of="PARKA", price=189.0, brand="North")
        self.d.item("CAP", group="Winter", price=10.0), self.d.item("SCARF", price=20.0), self.d.item("CHAIR", group="Garden", price=149.0)
        self.d.item("OLD", price=5.0, disabled=1), self.d.item("CARD", price=50.0, custom_is_gift_card=1), self.d.item("FIT", price=9.0, is_stock_item=0), self.d.item("PART", price=9.0, is_sales_item=0)
        self.d.stock("PARKA-M", "Duluth", 3, 70), self.d.stock("CAP", "Duluth", 5, 2), self.d.stock("SCARF", "Fargo", 5, 2)
        for i in ("OLD", "CARD", "FIT", "PART"):
            self.d.stock(i, "Duluth", 5, 2)

    def add(self, name, **inputs):
        self.said = self.svc.add(self.d, name, {"item_group": "Winter", "brand": "", "in_stock": 1, **inputs})
        return [x["item"] for x in self.d.t[mdp.PLAN][name]["lines"]]

    def plan(self, *lines, stores=("Duluth",)):
        return self.d.plan("P", stores, [("2027-01-04", 30)], lines, last="2027-01-31")

    def test_a_groups_styles_and_items_in_stock_at_the_plans_stores(self):
        name = self.plan()
        self.assertEqual(sorted(self.add(name)), ["CAP", "PARKA"])                 # the style once, a sub-group with it; no garden chair, nothing that cannot be sold from stock
        self.assertEqual(self.said, ("2 lines added. Worked out: 2 lines at 1 store, 8 units on hand, $220.00 at cost, $617.00 at ticket prices. Nothing stands in the way of approval.", "success"))
        self.assertEqual({x["item"]: x["on_hand"] for x in self.d.t[mdp.PLAN][name]["lines"]}, {"CAP": 5, "PARKA": 3})

    def test_everything_sold_from_stock_and_one_brand(self):
        self.assertEqual(sorted(self.add(self.plan(), in_stock=0)), ["CAP", "PARKA", "SCARF"])
        self.assertEqual(self.add(self.plan(), brand="North"), ["PARKA"])

    def test_what_is_on_the_plan_already_is_not_added_twice(self):
        name = self.plan(("CAP", {"own_1": "45"}), "PARKA")
        self.assertEqual(sorted(self.add(name)), ["CAP", "PARKA"])
        self.assertEqual(self.said, ("Nothing to add: every item of Winter in stock at these stores is on the plan already.", "info"))
        self.assertEqual(self.d.t[mdp.PLAN][name]["lines"][0]["own_1"], "45")
        self.add(name, item_group="Garden")
        self.assertEqual(self.said[0], "Nothing to add: no item of Garden is in stock at these stores.")
        self.add(name, item_group="")
        self.assertEqual(self.said[0], "Pick an item group first.")

    def test_a_plan_is_full_at_300_and_says_how_many_it_left_out(self):
        for i in range(305):
            self.d.item(f"G{i:03}", group="Garden", price=5.0)
        name = self.plan("CAP")
        self.assertEqual(len(self.add(name, item_group="Garden", in_stock=0)), 300)
        self.assertTrue(self.said[0].startswith("299 lines added. 7 more left out: a plan holds 300 lines. "), self.said)

    def test_a_search_that_took_the_presss_time_leaves_the_lines_to_the_pass(self):
        was, clock = app.time.monotonic, [0.0]
        self.addCleanup(setattr, app.time, "monotonic", was)
        app.time.monotonic = lambda: clock[0]
        self.d.fail = lambda what, *about: clock.__setitem__(0, 9.0) if what == "rows" and about[0] == "Bin" else None
        name = self.plan()
        self.assertEqual(sorted(self.add(name)), ["CAP", "PARKA"])
        self.assertEqual((self.said[1], self.d.t[mdp.PLAN][name]["asked"], [c for c in self.d.calls if c[1] == "Item Price"]), ("info", 1, []))

    def test_what_was_added_is_kept_when_there_is_no_time_to_work_it_out(self):
        was, app.PRESS_S = app.PRESS_S, -1
        self.addCleanup(setattr, app, "PRESS_S", was)
        name = self.plan()
        self.assertEqual(sorted(self.add(name)), ["CAP", "PARKA"])
        self.assertEqual((self.said, self.d.t[mdp.PLAN][name]["asked"]), (("2 lines added. " + app.LATER, "info"), 1))

    def test_what_was_added_is_kept_when_a_read_does_not_come_back(self):
        name = self.plan()
        self.d.fail = lambda what, *about: app.Late() if what == "rows" and about[0] == "POS Invoice" and self.d.ends else None
        self.assertEqual(sorted(self.add(name)), ["CAP", "PARKA"])
        self.assertEqual((self.said, self.d.t[mdp.PLAN][name]["asked"]), (("2 lines added. " + app.LATER, "info"), 1))


class PassTest(Case):
    def setUp(self):
        super().setUp()
        self.d.store("Duluth")
        self.d.item("CAP", price=10.0)
        self.d.stock("CAP", "Duluth", 10, 2)

    def night(self, *when):
        self.svc = app.Service(CONF, tenant=self.d, now=lambda: at(*when))
        return self.svc.pass_all()["ace.example"]

    def test_once_a_night_from_two_oclock_every_plan_that_is_not_over(self):
        live, over = (self.d.plan("P", ["Duluth"], [("2026-12-01", 50)], ["CAP"], last=last) for last in ("2027-01-31", "2026-12-27"))
        self.d.plan("Begun", [], [], [])
        self.assertEqual(self.night(2026, 12, 28, 1, 59), {})
        self.assertEqual(self.night(2026, 12, 28, 2, 3), {"night": 1})
        self.assertEqual((self.d.t[mdp.PLAN][live]["worked_out_at"], self.d.t[mdp.PLAN][over]["worked_out_at"]), ("2026-12-28 02:03:00", None))
        self.assertEqual(self.night(2026, 12, 28, 2, 8), {})
        self.assertEqual(self.night(2026, 12, 29, 2, 1), {"night": 1})
        self.assertEqual(self.night(2027, 1, 31, 9, 0)["night"], 1)                     # its last day still
        self.assertEqual(self.night(2027, 2, 1, 2, 1).get("night", 0), 0)

    def test_a_plan_begun_today_is_left_to_her_until_the_night(self):
        name = self.d.plan("P", ["Duluth"], [("2027-01-04", 50)], ["CAP"], last="2027-01-31", creation="2026-12-28 10:02:11")
        self.assertEqual(self.night(2026, 12, 28, 10, 5).get("night", 0), 0)
        self.assertEqual(self.night(2026, 12, 29, 2, 5)["night"], 1)
        self.assertEqual(self.d.t[mdp.PLAN][name]["on_hand"], 10)

    def test_a_plan_of_too_many_lines_is_told_once_and_then_left_alone(self):
        name = self.d.plan("P", ["Duluth"], [("2027-01-04", 50)], [f"I{i}" for i in range(301)], last="2027-01-31")
        saves = lambda: len([c for c in self.d.calls if c[0] == "update"])      # noqa: E731
        self.night(2026, 12, 28, 2, 5)
        self.assertEqual((saves(), self.d.t[mdp.PLAN][name]["in_the_way"][:23]), (1, "The plan has 301 lines."))
        for minute in (10, 15):
            self.night(2026, 12, 28, 2, minute)
        self.assertEqual(saves(), 1)

    def test_a_plan_that_fails_does_not_stop_the_next(self):
        a, b = (self.d.plan(t, ["Duluth"], [("2027-01-04", 50)], ["CAP"], last="2027-01-31") for t in "AB")
        self.d.fail = lambda what, *about: app.TenantError("GET -> HTTP 500", 500) if what == "doc" and about[1] == a else None
        got = self.night(2026, 12, 28, 3, 0)
        self.assertEqual((got["night"], got["failed"]), (1, "TenantError GET -> HTTP 500"))
        self.assertEqual(self.d.t[mdp.PLAN][b]["on_hand"], 10)

    def test_one_odd_plan_does_not_stop_the_next(self):
        a, b = (self.d.plan(t, ["Duluth"], [("2027-01-04", 50)], ["CAP"], last="2027-01-31") for t in "AB")
        self.d.t[mdp.PLAN][a]["lines"] = [{}]
        self.d.t[mdp.PLAN][a]["steps"] = 7
        got = self.night(2026, 12, 28, 3, 0)
        self.assertEqual((got["night"], got["failed"]), (1, "TypeError"))
        self.assertEqual(self.d.t[mdp.PLAN][b]["on_hand"], 10)

    def test_the_night_is_the_sites_own(self):
        self.d.t["System Settings"]["System Settings"]["time_zone"] = "America/Chicago"
        self.d.plan("P", ["Duluth"], [("2027-01-04", 50)], ["CAP"], last="2027-01-31")
        self.assertEqual(self.night(2026, 12, 28, 7, 30).get("night", 0), 0)                   # half past one in Duluth
        self.assertEqual(self.night(2026, 12, 28, 8, 5)["night"], 1)

    def test_one_retailers_trouble_never_stops_the_nexts_plans(self):
        good, odd, away = self.d, Door(mdp, app, TODAY), Door(mdp, app, TODAY)
        name = good.plan("P", ["Duluth"], [("2027-01-04", 50)], ["CAP"], last="2027-01-31")
        odd.rows = lambda *a, **k: [{}["nothing"]]
        away.fail = lambda *a: app.TenantError("GET -> URLError")

        class Shops:
            def sites(self):
                return ["away.example", "good.example", "new.example", "odd.example"]

            def get(self, site):
                return None if site == "new.example" else {"url": f"https://{site}", "secrets": {"user:x": "k:s"}}

            def claim(self, *a):
                return True

            def delete(self, *a):
                pass
        doors = {"https://good.example": good, "https://odd.example": odd, "https://away.example": away}
        svc = app.Service({"IVN_LIBRARY_APP": "acme_mdp", "MDP_PREFIX": "PP MDP"}, store=Shops(), tenants=lambda url, key: doors[url], now=lambda: at(2026, 12, 28, 9))
        out = svc.pass_all(900)
        self.assertEqual((out["new.example"], out["odd.example"], out["away.example"], out["good.example"]), ({"state": "not_set_up"}, {"error": "KeyError"}, {"error": "GET -> URLError"}, {"night": 1}))
        self.assertEqual(good.t[mdp.PLAN][name]["on_hand"], 10)

    def test_sites_that_do_not_answer_hold_up_no_other(self):
        """Two sites take their first call and say nothing until the third retailer's pass is over. A pass that starts meanwhile
        serves the third again and leaves those two alone."""
        over, gone, waited, claims, out = threading.Event(), threading.Event(), [], {}, {}
        name = self.d.plan("P", ["Duluth"], [("2027-01-04", 50)], ["CAP"], last="2027-01-31")

        class Shops:
            def sites(self):
                return ["a.example", "b.example", "c.example"]

            def get(self, site):
                return {"url": site, "secrets": {"user:x": "k:s"}}

            def claim(self, n, now, _stale):
                return claims.setdefault(n, now) == now

            def delete(self, n):
                claims.pop(n)
                if n == "pass|c.example":
                    gone.set()

        class Silent:
            def rows(self, *a, **k):
                waited.append(over.wait(10))
                raise app.TenantError("GET -> TimeoutError")
        svc = app.Service({"IVN_LIBRARY_APP": "acme_mdp", "MDP_PREFIX": "PP MDP"}, store=Shops(), tenants=lambda url, key: self.d if url == "c.example" else Silent(), now=lambda: at(2026, 12, 28, 9))
        first = threading.Thread(target=lambda: out.update(svc.pass_all(900)))
        first.start()
        self.assertTrue(gone.wait(5), "the third retailer waited for the two that do not answer")
        self.assertEqual(self.d.t[mdp.PLAN][name]["on_hand"], 10)
        self.assertEqual(svc.pass_all(900), {"c.example": {}})
        over.set()
        first.join()
        self.assertEqual((waited, out), ([True, True], {"a.example": {"error": "GET -> TimeoutError"}, "b.example": {"error": "GET -> TimeoutError"}, "c.example": {"night": 1}}))
        self.assertEqual(claims, {})

    def test_two_plans_are_worked_at_once_whoever_they_are(self):
        """Five retailers' nights fall at one hour, and a large plan's reads fill much memory: two are in hand at a time, and all five are done."""
        now, most, lock = [0], [0], threading.Lock()

        def night(door, site, name, end):
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            time.sleep(0.05)
            with lock:
                now[0] -= 1
        svc = self.many(dict.fromkeys("abcde", 1), [])
        svc._night = night
        self.assertEqual(svc.pass_all(900), {f"{n}.example": {"night": 1} for n in "abcde"})
        self.assertEqual(most[0], 2)

    def test_two_long_lists_hold_up_no_other(self):
        """Two retailers with many plans have both places: the third is left to the next pass, its claim freed while they still work."""
        was, app.ROOM_S = app.ROOM_S, 0.1
        self.addCleanup(setattr, app, "ROOM_S", was)
        freed, over, both = [], threading.Event(), threading.Barrier(3)
        svc = self.many({"a": 3, "b": 3, "c": 1}, freed)
        first = []

        def night(door, site, name, end):
            if door not in first:
                first.append(door)
                if len(first) <= 2:
                    both.wait(5)
                    self.assertTrue(over.wait(5))
        svc._night, delete = night, svc.store.delete
        real = svc.pass_site

        def pass_site(door, seconds):
            if door is svc.doors["c.example"]:
                both.wait(5)                                 # it comes once the other two have a place each
            return real(door, seconds)

        def released(name):
            delete(name)
            over.set()
        svc.pass_site, svc.store.delete = pass_site, released
        out = svc.pass_all(900)
        self.assertEqual((freed[0], out), ("pass|c.example", {"a.example": {"night": 3}, "b.example": {"night": 3}, "c.example": {"later": 1}}))

    def many(self, plans: dict, freed: list):
        """The hosted service over ``{retailer: how many plans of its are due}``; ``freed``: the claims, as they are freed."""
        doors = {f"{n}.example": Door(mdp, app, TODAY) for n in plans}
        for n, count in plans.items():
            for _ in range(count):
                doors[f"{n}.example"].plan("P", [], [], [], last="2027-01-31")

        class Shops:
            def sites(self):
                return list(doors)

            def get(self, site):
                return {"url": site, "secrets": {"user:x": "k:s"}}

            def claim(self, *a):
                return True

            def delete(self, name):
                freed.append(name)
        svc = app.Service({"IVN_LIBRARY_APP": "acme_mdp", "MDP_PREFIX": "PP MDP"}, store=Shops(), tenants=lambda url, key: doors[url], now=lambda: at(2026, 12, 28, 9))
        svc.doors = doors
        return svc

    def test_the_librarys_copy_must_say_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "acme_mdp"}, store=object())


if __name__ == "__main__":
    unittest.main()
