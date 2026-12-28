"""S95 from the yes to the tills: the promotions of the design's example A, a change of a running plan, the compare, a stop, the end and its results, and
what each store is told."""

import datetime
import itertools
import json
import unittest

import test_sums
from standin import OFFER
from test_sums import Case, app, mdp

import offers


def d(text):
    return datetime.date.fromisoformat(text)


class TillsCase(Case):
    """A pass at a time on the site's clock, and the presses and steps of its people."""

    when = datetime.datetime(2026, 12, 28, 9, 31)

    def at(self, *when):
        self.when = datetime.datetime(*when)
        self.d.today = self.when.date()
        self.svc.now = lambda: self.when.replace(tzinfo=datetime.timezone.utc).timestamp()

    def run_pass(self, *when):
        if when:
            self.at(*when)
        self.did = self.svc.pass_site(self.d)
        self.assertNotIn("failed", self.did)
        return self.did

    def p(self, name=None):
        return self.d.t[mdp.PLAN][name or self.name]

    def send(self, name=None):
        self.said, self.level = self.svc.send_for_approval(self.d, name or self.name, {})
        return self.said

    def approve(self, name=None, who="nadia@ace.example"):
        """Sent, approved, and set up by the next pass."""
        self.send(name)
        self.assertEqual(self.level, "success", self.said)
        self.d.step(name or self.name, "Approve", who)
        self.run_pass()

    def notices(self, store=None, status=mdp.CURRENT):
        return [n for n in self.d.t.get(mdp.NOTICE, {}).values() if n["status"] == status and (not store or n["store"] == store)]


class SeasonTest(TillsCase):
    """Example A: winter outerwear at 18 cold-weather stores, sent on 28 December, approved, and followed to its end."""

    def setUp(self):
        super().setUp()
        test_sums.cold(self)
        self.at(2026, 12, 28, 9, 31)
        self.approve()

    def test_three_promotions_each_with_its_own_dates_and_each_lines_own_percentage(self):
        got = self.d.offers()
        self.assertEqual({n[len(self.name):]: (a, b) for n, (a, b, _r) in got.items()}, {"-S1-1": ("2027-01-04", "2027-01-17"), "-S2-1": ("2027-01-18", "2027-01-31"), "-S3-1": ("2027-02-01", "2027-02-14")})
        first, second, third = (got[f"{self.name}-S{n}-1"][2] for n in (1, 2, 3))
        self.assertEqual({i.split("-")[0]: p for i, p in first.items()}, {"OVERCOAT": 40, "JACKET": 30, "VEST": 30, "KIDS": 30})       # the parka is held back
        self.assertEqual((len(second), set(second.values()), len(third), set(third.values())), (10, {50}, 10, {70}))                    # every size
        one = self.d.t[OFFER][f"{self.name}-S1-1"]
        self.assertEqual((one["description"], one["sequence_number"], len(one["table_applicable_source"])), ("Winter outerwear, cold-weather stores: 30% to 40% off", 8700, 18))
        self.assertEqual([self.d.t[OFFER][f"{self.name}-S{n}-1"]["description"] for n in (2, 3)], ["Winter outerwear, cold-weather stores: 50% off", "Winter outerwear, cold-weather stores: 70% off"])
        for day in ("2027-01-17", "2027-01-18", "2027-01-31", "2027-02-01", "2027-02-14"):
            self.assertEqual(len(self.d.offers(day)), 1, day)
        self.assertEqual(self.d.offers("2027-01-03"), {})
        self.assertEqual(self.d.offers("2027-02-15"), {})

    def test_a_season_that_ran_before_the_update_gets_the_new_words_once_and_no_other_news(self):
        for n, p in ((1, "30%"), (2, "50%"), (3, "70%")):                                            # as 0.2.2 wrote them
            self.d.t[OFFER][f"{self.name}-S{n}-1"]["description"] = f"Winter outerwear, cold-weather stores: step {n}, {p} off"
        prices, notices = self.d.offers(), len(self.d.t[mdp.NOTICE])
        self.run_pass(2026, 12, 29, 2, 1)                                                             # the night after: no save of a promotion tells the pass sooner
        self.assertEqual(self.d.t[OFFER][f"{self.name}-S2-1"]["description"], "Winter outerwear, cold-weather stores: 50% off")
        self.assertEqual((self.d.offers(), len(self.d.t[mdp.NOTICE])), (prices, notices))              # not a price, and no store is told again

    def test_what_the_plan_says_of_it(self):
        p = self.p()
        self.assertEqual((p["stage"], p["on_tills"], p["behind"], p["approved_by"], p["approved_on"]), (mdp.LIVE, 1, 0, "nadia@ace.example", "2026-12-28 09:31:00"))
        self.assertEqual(p["tills_words"], "The tills follow this plan as nadia@ace.example approved it on 28 December 2026.")
        self.assertEqual([s["at_tills"] for s in p["steps"]], ["30% from 4 January to 17 January", "50% from 18 January to 31 January", "70% from 1 February to 14 February"])
        self.assertEqual(json.loads(p["as_approved"])["lines"]["PARKA"], [0, 50, 70])

    def test_each_store_is_told_its_own_prices(self):
        self.assertEqual(len(self.notices()), 18)
        n = self.notices("Cold 01")[0]
        self.assertEqual((n["date_1"], n["date_2"], n["date_3"], n["date_4"], n["last_day"]), ("Monday 4 January 2027", "Monday 18 January 2027", "Monday 1 February 2027", None, "Sunday 14 February 2027"))
        row = {x["item"]: x for x in n["lines"]}
        self.assertEqual([row["OVERCOAT"][k] for k in ("ticket_price", "price_1", "price_2", "price_3")], ["$249.00", "$149.40", "$124.50", "$74.70"])
        self.assertEqual([row["PARKA"][k] for k in ("ticket_price", "price_1", "price_2", "price_3")], ["$189.00", "same", "$94.50", "$56.70"])
        self.assertEqual([m for m in self.d.mail if m[0] == "Store notice"][0][2], "cold.00@ace.example")
        self.assertEqual(sum(float(r["units"]) for x in self.notices() for r in x["lines"]), 1755)

    def test_a_pass_that_finds_everything_right_writes_nothing(self):
        saves = lambda: len([c for c in self.d.calls if c[0] in ("update", "insert")])      # noqa: E731
        n = saves()
        for minute in (32, 45, 59):
            self.run_pass(2026, 12, 28, 9, minute)
        self.assertEqual((saves() - n, len(self.notices())), (0, 18))

    def test_the_seasons_end_as_recorded(self):
        """The design's table: 1,646 on the eve, 1,415 on the steps for $101,013.90, 78 with no step, nine other movements, 162 left at $9,848.00."""
        self.at(2027, 1, 4, 2, 5)
        eve = {"PARKA": 371, "OVERCOAT": 375, "JACKET": 510, "VEST": 255, "KIDS": 135}
        left = {"PARKA": 26, "OVERCOAT": 51, "JACKET": 44, "VEST": 36, "KIDS": 5}
        sold = {"PARKA": (0, 168, 101), "OVERCOAT": (96, 112, 119), "JACKET": (148, 170, 150), "VEST": (58, 74, 88), "KIDS": (52, 49, 30)}
        price = {k: x for k, _n, _h, _c, x, _s, _f in test_sums.COLD}
        cost = {k: c for k, _n, _h, c, _x, _s, _f in test_sums.COLD}
        hold = lambda of: [self.d.stock(f"{i}-{z}", s, 0, cost[i]) for i in of for z in "SL" for s in self.stores] and [self.d.stock(f"{i}-S", "Cold 01", n, cost[i]) for i, n in of.items()]      # noqa: E731
        hold(eve)
        self.run_pass()
        self.assertEqual(sum(n for by in json.loads(self.p()["as_approved"])["eve"].values() for n in by.values()), 1646)
        for n, day in ((1, "2027-01-09"), (2, "2027-01-20"), (3, "2027-02-10")):
            for i, by in sold.items():
                if by[n - 1]:
                    off = 40 if (i, n) == ("OVERCOAT", 1) else (30, 50, 70)[n - 1]
                    each = round(price[i] * (1 - off / 100), 2)
                    self.d.rung(f"{i}-S", "Cold 01", by[n - 1], on=day, promo=(f"{self.name}-S{n}-1", round((price[i] - each) * by[n - 1], 2)), net_amount=round(each * by[n - 1], 2))
        self.d.rung("PARKA-L", "Cold 02", 78, on="2027-01-06", net_amount=78 * 189.0)
        self.d.rung("VEST-S", "Cold 01", -2, on="2027-01-30", back=1, promo=(f"{self.name}-S2-1", 79.0, 2), net_amount=-79.0)                 # a return copies its sale's row
        self.d.rung("VEST-S", "Cold 01", 5, mode="Delivery", on="2027-01-30", promo=(f"{self.name}-S2-1", 197.5), net_amount=197.5)          # an order's goods handed over
        for x in self.d.t["POS Invoice"].values():
            x["consolidated_invoice"] = "SI-1"
        hold(left)
        self.run_pass(2027, 2, 14, 2, 5)
        self.assertEqual((self.p()["workflow_state"], self.p()["over"]), (mdp.APPROVED, 0))                                                   # its last day still
        self.assertEqual(self.run_pass(2027, 2, 15, 2, 5), {"night": 1})
        p = self.p()
        self.assertEqual((p["workflow_state"], p["stage"], p["over"], p["on_tills"], self.d.offers()), (mdp.ENDED, mdp.ENDED_AS, 1, 0, {}))
        self.assertEqual([(s["units_sold"], s["sales"], s["discount_given"]) for s in p["steps"]], [(354, 33117.80, 17608.20), (573, 45038.50, 45038.50), (488, 22857.60, 53334.40)])
        self.assertEqual((p["left_units"], p["left_cost"]), (162, 9848.0))
        self.assertEqual(p["results"].split("\n"), [
            "Step 1, 4 January to 17 January: 354 units sold, $33,117.80 of sales without tax, $17,608.20 discount given.", "Step 2, 18 January to 31 January: 573 units sold, $45,038.50 of sales without tax, $45,038.50 discount given.",
            "Step 3, 1 February to 14 February: 488 units sold, $22,857.60 of sales without tax, $53,334.40 discount given.", "In all: 1,415 units, $101,013.90 of sales without tax, $115,981.10 discount given.",
            "Sold at the tills in the plan's days with no step on the line: 78 units.", "1,646 on hand when it began, less 1,415 and 78 sold, and 9 of other stock movements, is 162 left. Other movements are goods received, moved, brought back, written off or counted, and any sale not rung at a till.",
            "Left: 162 units, $9,848.00 at cost, in 1 store.", "Left by store: Cold 01 162."])
        parka = next(x for x in p["lines"] if x["item"] == "PARKA")
        self.assertEqual((parka["sold_on_steps"], parka["left_units"], parka["left_cost"]), (269, 26, 1872.0))
        self.assertEqual(parka["result"].split("\n"), ["Step 2: 168 sold, $15,876.00, $15,876.00 discount given", "Step 3: 101 sold, $5,726.70, $13,362.30 discount given", "Sold in the plan's days with no step on the line: 78",
                                                       "On hand when it began 371, other stock movements +2", "Left 26, $1,872.00 at cost"])
        self.assertEqual(self.run_pass(2027, 2, 16, 2, 5), {})


class ChangeTest(TillsCase):
    """A small plan on the tills: changed, compared, stopped."""

    def setUp(self):
        super().setUp()
        self.d.store("Duluth"), self.d.store("Fargo"), self.d.store("Bangor")
        self.d.item("CAP", "Knit cap", price=20.0), self.d.item("SCARF", "Wool scarf", price=50.0), self.d.item("GLOVE", "New glove", price=30.0)
        for i in ("CAP", "SCARF", "GLOVE"):
            for s in ("Duluth", "Fargo", "Bangor"):
                self.d.stock(i, s, 10, 5)
        self.name = self.d.plan("Knitwear", ["Duluth", "Fargo"], [("2027-01-04", 30), ("2027-01-18", 50), ("2027-02-01", 70)], ["CAP", "SCARF"], last="2027-02-14")
        self.at(2026, 12, 28, 9, 31)
        self.approve()

    def change(self, **body):
        self.d.step(self.name, "Change the plan", "dana@ace.example")
        self.d.person(self.name, **body)

    def rows(self, *percents, days=("2027-01-04", "2027-01-18", "2027-02-01")):
        return [{**s, "from_date": a, "percent": p} for s, a, p in zip(self.p()["steps"], days, percents)]

    # ---- changed while it runs ----

    def test_a_running_plan_that_is_changed_leaves_the_tills_as_approved_until_the_yes(self):
        self.run_pass(2027, 1, 20, 2, 5)
        was = self.d.offers()
        self.change(steps=self.rows(30, 60, 70))
        for when in ((2027, 1, 20, 10, 0), (2027, 1, 20, 10, 15), (2027, 1, 21, 2, 5)):
            self.run_pass(*when)
            self.assertEqual(self.d.offers(), was)
        self.send()
        self.assertEqual((self.d.offers(), self.p()["changes"]), (was, "Step 2: 50% becomes 60%."))
        self.d.step(self.name, "Approve")
        self.run_pass()
        self.assertEqual(self.d.offers("2027-01-21"), {f"{self.name}-S2-1": ("2027-01-18", "2027-01-31", {"CAP": 60, "SCARF": 60})})       # it keeps its start
        self.assertEqual(self.d.t[OFFER][f"{self.name}-S2-1"]["sequence_number"], 8500)                                                  # and its place in the chain's order
        self.assertEqual({n["whats_new"] for n in self.notices()}, {"New prices from today, so put new signs up now: Knit cap and Wool scarf. This notice takes the place of the one before."})
        self.assertEqual((len(self.notices()), len(self.notices(status=mdp.REPLACED))), (2, 2))

    def test_what_a_change_says_to_its_approver(self):
        self.change(steps=self.rows(30, 50, 75, days=("2027-01-04", "2027-01-20", "2027-02-01")), last_day="2027-02-21", stores=[{"name": "s0", "store": "Duluth"}, {"name": "s9", "store": "Bangor"}],
                    lines=[{**self.p()["lines"][0], "item": "CAP", "own_2": "60"}, {"name": "l9", "idx": 2, "item": "GLOVE"}])
        self.send()
        self.assertEqual(self.p()["changes"].split("\n"), ["Step 2 starts on 20 January, not 18 January.", "Step 3: 70% becomes 75%.", "The last day is 21 February, not 14 February.", "1 store added: Bangor.", "1 store taken out: Fargo.",
                                                           "1 line added: New glove.", "1 line taken off, back at the ticket price: Wool scarf.", "Knit cap at step 2: 50% becomes 60%."])
        self.assertIn(("Plan to approve (e-mail)", self.name, ""), self.d.mail)
        self.d.step(self.name, "Approve")
        self.run_pass()
        self.assertEqual(self.d.offers("2027-01-19"), {f"{self.name}-S1-1": ("2027-01-04", "2027-01-19", {"CAP": 30, "GLOVE": 30})})
        self.assertEqual({r["source"] for r in self.d.t[OFFER][f"{self.name}-S2-1"]["table_applicable_source"]}, {"Duluth", "Bangor"})
        for day in (29, 30):
            self.run_pass(2026, 12, day, 2, 5)
        self.assertEqual(len(self.notices("Fargo")) + len(self.notices("Fargo", mdp.REPLACED)), 2)            # told once
        gone = self.notices("Fargo")[0]
        self.assertEqual((gone["headline"], gone["lines"]), ("Off the plan: Knitwear", []))
        self.assertIn("take the price signs down today", gone["whats_new"])

    def test_a_started_step_keeps_its_day(self):
        self.run_pass(2027, 1, 20, 2, 5)
        self.change(steps=self.rows(30, 50, 70, days=("2027-01-04", "2027-01-25", "2027-02-01")))
        self.assertIn("Step 2 started on 18 January: its first day can no longer change. Put 18 January 2027 back.", self.send())
        self.assertEqual((self.level, self.p()["workflow_state"], self.p()["checked"]), ("warning", mdp.DRAFT, 0))
        self.d.person(self.name, steps=self.rows(30, 50, 70)[:1])
        self.assertIn("Step 2 started on 18 January, and it is not on the plan any more. Put it back, or stop the plan.", self.send())

    def test_a_step_taken_out_before_its_day_is_unticked(self):
        self.change(steps=self.rows(30, 50)[:2])
        self.approve()
        self.assertEqual({(n["whats_new"], n["date_3"]) for n in self.notices()}, {("The dates were changed: read them again. This notice takes the place of the one before.", None)})
        self.assertEqual({n[-4:]: x[:2] for n, x in self.d.offers().items()}, {"S1-1": ("2027-01-04", "2027-01-17"), "S2-1": ("2027-01-18", "2027-02-14")})

    def test_a_line_taken_off_is_back_at_the_ticket_price(self):
        self.run_pass(2027, 1, 20, 2, 5)
        self.change(lines=[x for x in self.p()["lines"] if x["item"] == "CAP"])
        self.approve()
        self.assertEqual({n["whats_new"] for n in self.notices()}, {"Back at the ticket price, so take their signs down today: Wool scarf. This notice takes the place of the one before."})
        self.assertEqual([set(r) for _a, _b, r in self.d.offers("2027-01-20").values()], [{"CAP"}])

    def test_what_was_changed_after_the_check_is_not_set_up(self):
        self.send()
        was = self.d.offers()
        self.change()
        self.send()
        self.d.person(self.name, "dana@ace.example", steps=self.rows(30, 50, 90))      # over the API, behind the read-only form
        self.d.step(self.name, "Approve")
        self.run_pass()
        self.assertEqual((self.d.offers(), self.p()["stage"]), (was, mdp.HELD))
        self.assertIn("changed after it was checked", self.p()["in_the_way"])
        self.assertIn("they keep the plan approved before", self.p()["tills_words"])
        self.assertIn(("Plan not on the tills (e-mail)", self.name, ""), self.d.mail)
        self.d.step(self.name, "Change the plan", "dana@ace.example")
        self.approve()
        self.assertEqual({r for _a, _b, x in self.d.offers("2027-02-02").values() for r in x.values()}, {90})

    def test_a_line_or_a_step_that_joins_with_a_percentage_of_its_own_is_said(self):
        self.change(steps=[*self.rows(30, 50, 70), {"name": "t9", "idx": 4, "from_date": "2027-02-08", "percent": 75}], lines=[{**self.p()["lines"][0], "item": "CAP", "own_4": "95"}, self.p()["lines"][1], {"name": "l9", "idx": 3, "item": "GLOVE", "own_1": "90", "own_2": "90", "own_3": "90", "own_4": "90"}])
        self.send()
        got = self.p()["changes"].split("\n")
        self.assertEqual((got[:2], sorted(got[2:])), (["Step 4 is new: 75% off from 8 February.", "1 line added: New glove."], ["Knit cap at step 4: 95%.", *(f"New glove at step {n}: 90%." for n in (1, 2, 3, 4))]))

    def test_a_stop_taken_while_the_pass_was_busy_stands(self):
        self.change(steps=self.rows(40, 60, 70))
        self.send()
        self.d.step(self.name, "Approve")
        first, real = [], self.d.doc

        def busy(doctype, name):
            if doctype == mdp.PLAN and not first:
                first.append(1)
                self.d.step(self.name, "Stop the plan")
            return real(doctype, name)
        self.d.doc = busy
        self.run_pass()
        self.d.doc = real
        self.run_pass()
        self.assertEqual((self.d.offers(), self.p()["stage"], self.p()["over"]), ({}, mdp.STOPPED_AS, 1))

    def test_a_stop_taken_while_the_plan_was_being_read_stands(self):
        self.change(steps=self.rows(40, 60, 70))
        self.send()
        self.d.step(self.name, "Approve")
        self.d.fail = lambda what, *about: self.d.step(self.name, "Stop the plan") if what == "rows" and about[0] == "Bin" and self.p()["stage"] == mdp.ASKS else None
        self.assertIn("409", self.svc.pass_site(self.d)["failed"])
        self.d.fail = None
        self.run_pass()
        self.assertEqual((self.d.offers(), self.p()["over"]), ({}, 1))

    def test_taking_out_a_step_that_never_ran_names_the_step(self):
        name = self.d.plan("Late", ["Bangor"], [("2026-12-20", 30), ("2026-12-27", 50), ("2027-02-01", 70)], ["GLOVE"], last="2027-02-14")
        self.approve(name)
        self.d.step(name, "Change the plan", "dana@ace.example")
        self.assertNotIn("starts as soon", self.p(name)["to_know"] if self.svc.work(self.d, name, {}) else "")
        self.assertIn("Sent for approval", self.send(name))                             # nothing changed: the planned day still stands, though the step began on the yes
        self.d.step(name, "Take it back", "dana@ace.example")
        self.d.person(name, steps=self.p(name)["steps"][1:])
        self.assertIn("Step 2 started on 28 December, and it is step 1 now. Put back the step you took out before it", self.send(name))

    def test_a_size_on_one_plan_and_its_style_on_another(self):
        self.d.item("PARKA", "Parka", has_variants=1)
        self.d.item("PARKA-S", "Parka S", of="PARKA", price=100.0)
        a, b = self.d.plan("Style", ["Bangor"], [("2027-01-04", 30)], ["PARKA"], last="2027-02-14"), self.d.plan("Size", ["Bangor"], [("2027-01-04", 30)], ["PARKA-S"], last="2027-02-14")
        self.approve(a)
        self.assertIn('Parka S is also on the plan "Style"', self.send(b))

    # ---- approved after a step's day ----

    def test_a_plan_approved_after_its_steps_days(self):
        name = self.d.plan("Late", ["Bangor"], [("2026-12-20", 30), ("2026-12-27", 50), ("2027-02-01", 70)], ["GLOVE"], last="2027-02-14")
        self.approve(name)
        self.assertEqual({n[len(name):]: x[:2] for n, x in self.d.offers().items() if n.startswith(name)}, {"-S2-1": ("2026-12-28", "2027-01-31"), "-S3-1": ("2027-02-01", "2027-02-14")})
        self.assertEqual([s["at_tills"] for s in self.p(name)["steps"]][:2], ["Not run: the plan was approved after its dates.", "50% from 28 December to 31 January, planned for 27 December"])
        self.assertEqual(self.notices("Bangor")[0]["whats_new"], "Step 2 has started: put its price signs up today.")
        self.assertIn("Step 1 was to start on 20 December: it will not run.\nStep 2 was to start on 27 December: it starts as soon as the plan is approved.", self.p(name)["to_know"])

    def test_a_plan_that_begins_in_the_middle_of_a_day_counts_that_days_earlier_sales(self):
        self.d.rung("GLOVE", "Bangor", 4, on="2026-12-28", net_amount=120.0)
        name = self.d.plan("Noon", ["Bangor"], [("2026-12-28", 30)], ["GLOVE"], last="2027-02-14")
        self.approve(name)
        self.assertEqual(json.loads(self.p(name)["as_approved"])["eve"], {"GLOVE": {"Bangor": 10}})             # six on hand, and the four sold before the yes

    def test_a_change_approved_on_the_day_a_step_began(self):
        name = self.d.plan("Today", ["Bangor"], [("2026-12-28", 30), ("2027-01-10", 50)], ["GLOVE"], last="2027-02-14")
        self.approve(name)
        self.d.step(name, "Change the plan", "dana@ace.example")
        self.d.person(name, steps=[{**s, "from_date": a} for s, a in zip(self.p(name)["steps"], ("2026-12-28", "2026-12-29"))])
        self.approve(name)
        self.assertEqual({n[len(name):]: x[:2] for n, x in self.d.offers().items() if n.startswith(name)}, {"-S1-1": ("2026-12-28", "2026-12-28"), "-S2-1": ("2026-12-29", "2027-02-14")})

    # ---- the compare ----

    def test_a_promotion_somebody_edited_is_put_right_and_one_the_copy_does_not_name_is_unticked(self):
        o, right = self.d.t[OFFER], self.d.offers()
        one = f"{self.name}-S1-1"
        o[one]["table_get_items"][0]["discount"] = 90
        o[one]["modified"] = "edited"
        o[f"{self.name}-S2-1"].update(active=0, modified="unticked")
        self.d.put(OFFER, f"{self.name}-S7-1", **{**{k: v for k, v in o[one].items() if k != "name"}, "sequence_number": 1})
        self.run_pass(2026, 12, 28, 9, 40)
        self.assertNotEqual(self.d.offers(), right)                                    # looked at every 15 minutes
        self.run_pass(2026, 12, 28, 9, 45)
        self.assertEqual(self.d.offers(), right)
        self.assertEqual(self.d.t[OFFER][f"{self.name}-S7-1"]["active"], 0)
        self.assertEqual(self.p()["workflow_state"], mdp.APPROVED)

    def test_the_hours_the_days_or_what_must_be_bought_changed_by_hand(self):
        one = self.d.t[OFFER][f"{self.name}-S1-1"]
        for k, change in enumerate((lambda: one["table_applicability"][3].update(enabled=0), lambda: one["table_buy_items"][0].update(source_type="Item", source_key="SCARF"), lambda: one.update(discount_percent=5), lambda: one["table_applicability"][0].update(end_time="12:00:00"))):
            change()
            one["modified"] = f"x{k}"
            self.run_pass(2026, 12, 28, 10, 15 * k)
            self.assertFalse(offers.stands(one)["odd"], k)

    def test_the_chains_own_order_of_offers_is_left_alone(self):
        for i, pid in enumerate(self.d.offers(), start=1):
            self.d.t[OFFER][pid].update(sequence_number=i, modified=f"h{i}")
        self.d.t[OFFER][f"{self.name}-S1-1"]["end_date"] = "2027-01-10"
        self.run_pass(2026, 12, 28, 9, 45)
        self.assertEqual([(o["sequence_number"], o["end_date"]) for _n, o in sorted(self.d.t[OFFER].items())], [(1, "2027-01-17"), (2, "2027-01-31"), (3, "2027-02-14")])

    def test_a_save_the_site_refuses_is_said_and_tried_again(self):
        self.change(steps=self.rows(40, 60, 70))
        self.send()
        self.d.step(self.name, "Approve")
        self.d.fail = lambda what, *about: app.TenantError("PUT -> HTTP 417", 417, "ValidationError", "Percentage is odd.") if what == "update" and about[0] == OFFER else None
        self.run_pass()
        self.assertEqual((self.p()["behind"], self.p()["at_tills"]), (2, "Not every step is on the tills as approved: steps 1 and 2. Percentage is odd. It is tried again every 15 minutes."))
        self.assertEqual({n["whats_new"] for n in self.notices()}, {""})               # nobody is told of prices no till has
        self.d.fail = None
        self.run_pass(2026, 12, 28, 9, 50)
        self.assertEqual(self.p()["behind"], 2)
        self.run_pass(2026, 12, 28, 10, 0)
        self.assertEqual((self.p()["behind"], self.p()["at_tills"], {r for _a, _b, x in self.d.offers("2027-01-05").values() for r in x.values()}), (0, "", {40}))

    def test_a_size_and_a_pack_made_after_the_yes_join_overnight(self):
        self.d.item("PARKA", "Parka", has_variants=1)
        self.d.item("PARKA-S", of="PARKA", price=100.0, uoms=[{"uom": "Nos", "conversion_factor": 1}, {"uom": "Box", "conversion_factor": 6}, {"uom": "Case", "conversion_factor": 24}], sales_uom="Box")
        name = self.d.plan("Parkas", ["Bangor"], [("2027-01-04", 30)], ["PARKA"], last="2027-02-14")
        self.approve(name)
        self.d.item("PARKA-M", of="PARKA", price=100.0)
        self.run_pass(2026, 12, 29, 2, 5)
        self.assertEqual(sorted((r["source_key"], r["uom"], r["discount"]) for r in self.d.t[OFFER][f"{name}-S1-1"]["table_get_items"]), [("PARKA-M", "Nos", 30), ("PARKA-S", "Box", 30), ("PARKA-S", "Case", 30), ("PARKA-S", "Nos", 30)])

    # ---- beside another plan and other offers ----

    def test_an_item_is_on_one_approved_plan_at_a_store_at_a_time(self):
        name = self.d.plan("Second", ["Fargo", "Bangor"], [("2027-02-10", 30)], ["SCARF"], last="2027-03-14")
        self.assertIn('Not sent. 1 thing stands in the way of approval. Wool scarf is also on the plan "Knitwear" at 1 of these stores in these dates. Take it off this plan, or change that one.', self.send(name))
        self.d.person(name, stores=[{"name": "s1", "store": "Bangor"}])
        self.assertIn("Sent for approval", self.send(name))
        after = self.d.plan("Third", ["Fargo"], [("2027-02-15", 30)], ["SCARF"], last="2027-03-14")
        self.assertIn("Sent for approval", self.send(after))                           # the day after the other one ends

    def test_two_plans_sent_before_either_was_approved(self):
        a, b = (self.d.plan(t, ["Bangor"], [("2027-01-04", 30)], ["GLOVE"], last="2027-02-14") for t in "AB")
        self.send(a), self.send(b)
        self.d.step(a, "Approve"), self.d.step(b, "Approve")
        self.run_pass()
        self.assertEqual((self.p(a)["stage"], self.p(b)["stage"]), (mdp.LIVE, mdp.HELD))
        self.assertIn('also on the plan "A"', self.p(b)["in_the_way"])
        self.assertEqual([n for n in self.d.offers() if n.startswith(b)], [])

    def test_the_other_offers_on_these_goods_and_which_a_till_gives(self):
        self.d.offer("WEEKEND", ["CAP"], ["Duluth"], "2027-01-20", "2027-01-22", title="Members' weekend, 10% off")
        self.d.offer("FIRST", ["Coats"], ["Duluth", "Fargo"], "2027-01-10", "2027-01-20", place=1, group=True, title="Coats first")
        self.d.offer("BILL", [], ["Fargo"], "2027-01-10", "2027-01-20", bill=10, title="Ten off the bill")
        self.d.offer("SPARES", [], ["Fargo"], "2027-01-10", "2027-01-20", bill=10, spares=1, title="Ten off the rest")
        self.d.offer("BUYS", ["GLOVE"], ["Fargo"], "2027-01-05", "2027-01-06", place=2, buys=["SCARF"], title="Buy a scarf")
        for far in (("ELSEWHERE", ["CAP"], ["Bangor"], "2027-01-20", "2027-01-22"), ("OVER", ["CAP"], ["Duluth"], "2026-11-01", "2026-11-22"), ("OTHER", ["GLOVE"], ["Duluth"], "2027-01-20", "2027-01-22")):
            self.d.offer(*far)
        self.work(self.name)
        self.assertEqual(self.p()["other_offers"].split("\n"), [
            "Ten off the bill, from 10 January to 20 January, at 1 store: comes off the whole bill, on top of the step's price.", "Buy a scarf, from 5 January to 6 January, at 1 store: stands before step 1: where a sale meets its conditions the till gives that offer, not the step's price.",
            "Coats first, from 10 January to 20 January, at 2 stores: stands before steps 1 and 2: where a sale meets its conditions the till gives that offer, not the step's price.", "Ten off the rest, from 10 January to 20 January, at 1 store: leaves out discounted items, so the step's price stands.",
            "Members' weekend, 10% off, from 20 January to 22 January, at 1 store: stands after the plan: the till gives the step's price."])
        self.run_pass(2026, 12, 29, 2, 5)
        self.assertEqual({n["store"]: n["whats_new"] for n in self.notices()}, dict.fromkeys(("Duluth", "Fargo"), "Another promotion on these goods was changed, added or taken off. This notice takes the place of the one before."))
        self.assertNotIn("Ten off the bill", self.notices("Duluth")[0]["other_offers"])
        self.run_pass(2026, 12, 30, 2, 5)
        self.assertEqual(len(self.notices(status=mdp.REPLACED)), 2)                     # said once

    # ---- a price that changed, goods that came in ----

    def test_a_ticket_price_changed_since_the_yes(self):
        self.d.price("CAP", 10.0, since="2027-01-20")
        self.run_pass(2026, 12, 29, 2, 5)
        self.assertEqual(self.p()["price_news"], "Knit cap: a price dated later was changed since approval. At step 3 the till charges $3.00, not $6.00.")
        self.run_pass(2027, 1, 20, 2, 5)
        self.assertEqual(self.p()["price_news"], "Knit cap: price changed since approval: was $20.00, now $10.00. At step 2 the till charges $5.00, not $10.00. At step 3 the till charges $3.00, not $6.00.")
        self.assertEqual({x["item"]: x["price_2"] for x in self.notices("Duluth")[0]["lines"]}, {"CAP": "$5.00", "SCARF": "$25.00"})

    def test_a_notice_a_cut_off_pass_left_beside_its_follower(self):
        first = self.notices("Duluth")[0]
        self.d.t[mdp.NOTICE] = {"MDP-N-OLD": {**first, "name": "MDP-N-OLD"}, **self.d.t[mdp.NOTICE]}       # the older one first, as the site lists them
        self.run_pass(2026, 12, 29, 2, 5)
        self.assertEqual([n["name"] for n in self.notices("Duluth")], [first["name"]])

    def test_a_step_that_is_over_is_no_news_to_a_store(self):
        self.d.t["Selling Settings"]["Selling Settings"]["validate_selling_price"] = 1
        for i in ("CAP", "SCARF"):
            self.d.t["Item"][i]["last_purchase_rate"] = 11
        self.d.offer("FIRST", ["CAP"], ["Duluth", "Fargo"], "2027-01-01", "2027-01-20", place=1)
        self.run_pass(2026, 12, 29, 2, 5)
        for t in (mdp.NOTICE,):
            self.d.t[t] = {k: n for k, n in self.d.t[t].items() if n["status"] == mdp.CURRENT}
        for day in (4, 5, 18, 19, 21, 22):                      # a step ends, then the other promotion does
            self.run_pass(2027, 1, day, 2, 5)
        self.assertEqual((len(self.notices()), len(self.notices(status=mdp.REPLACED))), (2, 0))

    def test_what_came_in_since_the_yes(self):
        self.d.put("Stock Ledger Entry", "IN1", item_code="CAP", warehouse="Duluth", actual_qty=12, posting_date="2026-12-29", voucher_type="Purchase Receipt", is_cancelled=0, creation="2026-12-29 10:00:00")
        self.d.put("Stock Ledger Entry", "BACK", item_code="CAP", warehouse="Fargo", actual_qty=1, posting_date="2026-12-29", voucher_type="Sales Invoice", is_cancelled=0, creation="2026-12-29 10:00:00")
        self.run_pass(2026, 12, 30, 2, 5)
        self.assertEqual({x["item"]: x.get("since_approval") or "" for x in self.p()["lines"]}, {"CAP": "12 came in at 1 store since approval.", "SCARF": ""})

    # ---- stopped ----

    def stop_and_read(self, *when):
        self.d.step(self.name, "Stop the plan")
        self.run_pass(*when)
        return [(s["units_sold"], s["sales"], s["discount_given"]) for s in self.p()["steps"]][0]

    def test_a_till_writes_down_thirty_of_a_larger_line(self):
        self.run_pass(2027, 1, 5, 2, 5)
        self.d.rung("CAP", "Duluth", 31, on="2027-01-05", promo=(f"{self.name}-S1-1", 186.0, 30), net_amount=434.0)
        self.assertEqual(self.stop_and_read(2027, 1, 6, 10, 2), (31, 434.0, 186.0))

    def test_a_sale_of_two_lines(self):
        self.run_pass(2027, 1, 5, 2, 5)
        name = self.d.rung("CAP", "Duluth", 1, on="2027-01-05", promo=(f"{self.name}-S1-1", 6.0), net_amount=14.0)
        r = self.d.t["POS Invoice"][name]
        r["items"].append({**r["items"][0], "idx": 2, "item_code": "SCARF", "stock_qty": 2, "net_amount": 70.0})
        r["custom_promotions"].append({**r["custom_promotions"][0], "item_row_reference": 2, "item_code": "SCARF", "discount_amount": "30.0"})
        self.assertEqual(self.stop_and_read(2027, 1, 6, 10, 2), (3, 84.0, 36.0))

    def test_an_order_that_was_changed_or_canceled_counts_once(self):
        self.run_pass(2027, 1, 5, 2, 5)
        row = lambda n: {"on": "2027-01-05", "promo": (f"{self.name}-S1-1", 6.0 * n), "net_amount": 14.0 * n, "mode": "Order"}      # noqa: E731
        first = self.d.rung("CAP", "Duluth", 2, **row(2))
        self.d.rung("CAP", "Duluth", 3, older=first, **row(3))
        gone = self.d.rung("CAP", "Duluth", 5, **row(5))
        self.d.rung("CAP", "Duluth", -5, on="2027-01-06", mode="Order", back=1, against=gone)
        self.assertEqual(self.stop_and_read(2027, 1, 6, 10, 2), (3, 42.0, 18.0))

    def test_what_a_line_and_a_store_sold_before_they_were_taken_off_is_still_the_plans(self):
        self.run_pass(2027, 1, 4, 2, 5)
        for i, store, n, off, net in (("CAP", "Duluth", 2, 12.0, 28.0), ("SCARF", "Duluth", 4, 60.0, 140.0), ("CAP", "Fargo", 3, 18.0, 42.0)):
            self.d.rung(i, store, n, on="2027-01-05", promo=(f"{self.name}-S1-1", off), net_amount=net, invoice="SI")
            self.d.stock(i, store, 10 - n, 5)
        self.at(2027, 1, 6, 10, 0)
        self.change(stores=[{"name": "s0", "store": "Duluth"}, {"name": "s8", "store": "Bangor"}], lines=[x for x in self.p()["lines"] if x["item"] == "CAP"])
        self.approve()
        self.assertEqual(self.stop_and_read(2027, 1, 7, 10, 0), (9, 210.0, 90.0))
        self.assertEqual(self.p()["results"].split("\n")[1:4], ["Of these, 7 units were of lines or at stores taken off the plan since: the figures below leave those lines and stores out.",
                         "Sold at the tills in the plan's days with no step on the line: 0 units.", "20 on hand when it began, less 2 and 0 sold, and 0 of other stock movements, is 18 left. Other movements are goods received, moved, brought back, written off or counted, and any sale not rung at a till."])

    def test_a_size_switched_off_in_the_season_keeps_what_it_sold(self):
        self.d.item("PARKA", "Parka", has_variants=1)
        self.d.item("PARKA-S", "Parka S", of="PARKA", price=100.0)
        self.name = self.d.plan("Parkas", ["Bangor"], [("2026-12-28", 30)], ["PARKA"], last="2027-02-14")
        self.approve()
        self.d.rung("PARKA-S", "Bangor", 10, promo=(f"{self.name}-S1-1", 300.0), net_amount=700.0)
        self.d.t["Item"]["PARKA-S"]["disabled"] = 1
        self.assertEqual(self.stop_and_read(2026, 12, 29, 10, 0), (10, 700.0, 300.0))

    def test_a_copy_somebody_made_of_a_promotion_is_theirs(self):
        one = self.d.t[OFFER][f"{self.name}-S1-1"]
        self.d.put(OFFER, f"{self.name}-S1-1-VIP", **{**{k: v for k, v in one.items() if k != "name"}, "description": "For our members", "end_date": "2027-03-31"})
        was = dict(self.d.t[OFFER][f"{self.name}-S1-1-VIP"])
        self.run_pass(2026, 12, 29, 2, 5)
        self.assertEqual((self.d.t[OFFER][f"{self.name}-S1-1-VIP"], one["active"]), (was, 1))

    def test_a_held_plan_keeps_its_reason_overnight(self):
        self.change()
        self.send()
        self.d.person(self.name, steps=self.rows(30, 50, 90))
        self.d.step(self.name, "Approve")
        self.run_pass()
        self.run_pass(2026, 12, 29, 2, 5)
        self.assertIn("changed after it was checked", self.p()["in_the_way"])

    def test_a_stopped_plan_leaves_no_active_offer_and_tells_its_stores(self):
        self.run_pass(2027, 1, 5, 2, 5)
        self.d.rung("CAP", "Duluth", 3, on="2027-01-05", promo=(f"{self.name}-S1-1", 18.0), net_amount=42.0)
        self.run_pass(2027, 1, 6, 10, 1)
        self.d.step(self.name, "Stop the plan", "dana@ace.example")
        self.assertEqual(self.run_pass(2027, 1, 6, 10, 2), {"stopped": 1})
        p = self.p()
        self.assertEqual((self.d.offers(), p["workflow_state"], p["stage"], p["over"], p["tills_words"]), ({}, mdp.STOPPED, mdp.STOPPED_AS, 1, "Stopped on 6 January 2027: its promotions are switched off."))
        self.assertTrue(p["results"].startswith("Step 1, 4 January to 6 January: 3 units sold, $42.00 of sales without tax, $18.00 discount given."), p["results"])
        self.assertEqual({(n["headline"], n["last_day"]) for n in self.notices()}, {("Stopped: Knitwear", None)})
        self.assertEqual(self.d.actions(self.name), {})
        self.assertEqual(self.run_pass(2027, 1, 7, 2, 2), {})

    def test_stopped_before_its_first_step(self):
        self.d.step(self.name, "Stop the plan")
        self.run_pass()
        self.assertEqual((self.d.offers(), self.p()["results"]), ({}, "No step had started, so nothing was sold on it."))
        self.assertIn("put up no signs", self.notices("Duluth")[0]["whats_new"])

    def test_a_stop_that_was_cut_off_is_finished_by_the_next_pass(self):
        self.d.step(self.name, "Stop the plan")
        self.d.fail = lambda what, *about: app.TenantError("GET -> timed out") if what == "rows" and about[0] == "Bin" else None
        self.assertIn("failed", self.svc.pass_site(self.d))
        self.assertEqual((self.d.offers(), self.p()["over"], {n["headline"] for n in self.notices()}), ({}, 0, {"Stopped: Knitwear"}))                 # off the tills first, then the stores
        self.d.fail = None
        self.run_pass()
        self.assertEqual((self.p()["over"], len(self.notices())), (1, 2))

    def test_a_change_still_open_when_the_last_day_passes(self):
        self.change(last_day="2027-03-14")
        self.run_pass(2027, 2, 15, 2, 5)
        self.assertEqual((self.p()["workflow_state"], self.p()["stage"], self.d.offers()), (mdp.ENDED, mdp.ENDED_AS, {}))

    # ---- what the approver reads ----

    def test_what_to_know_before_the_yes(self):
        self.d.t["Selling Settings"]["Selling Settings"]["validate_selling_price"] = 1
        self.d.t["Retail Setting"]["Retail Setting"]["refund_for_promotional_items"] = 0
        self.d.t["Item"]["CAP"]["last_purchase_rate"] = 9
        self.d.t["Warehouse"]["Bangor"]["email_id"] = None
        self.d.price("GLOVE", 5.0, batch_no="LOT")
        name = self.d.plan("Known", ["Bangor"], [("2027-03-04", 50), ("2027-03-18", 60)], ["CAP", "GLOVE"], last="2027-04-14")
        self.approve(name)
        self.assertEqual(self.p(name)["to_know"].split("\n")[:5], [
            "Below cost from step 2: 1 line, 10 units. The stock on hand at that step's prices is $100.00 over cost.", "Your site refuses a sale below cost. From 18 March the tills will refuse 1 line, or a store will not be able to close its day: Knit cap. In Selling Settings, switch off Validate selling price for Item against purchase or valuation rate, or keep the step above cost.",
            "Your site does not refund promotional items (Retail Setting): nothing sold at a step's price can be returned.", "1 store has no e-mail address, so the notice will be in iVendNext Desk only: Bangor.",
            "Some lots of New glove have a price of their own: the step's percentage comes off that price."])
        self.assertIn("From 18 March a till may refuse Knit cap, or the day may not close, because your site refuses a sale below cost.", self.notices("Bangor")[0]["other_offers"])
        self.assertNotIn(("Store notice", self.notices("Bangor")[0]["name"], ""), self.d.mail)

    def test_a_till_that_has_not_been_in_touch(self):
        for t, seen in (("T1", "2026-12-28 09:00:00"), ("T2", "2026-12-28 09:40:00")):
            self.d.put("Retail Device Trust", t, device_label=t, claimed_terminal=None, outlet_profile="Duluth till", last_contact=seen, status="Enrolled")
        self.run_pass(2026, 12, 29, 2, 5)
        self.assertEqual(self.p()["in_touch"], "1 of 2 tills in touch since then. Not yet: Duluth: T1. Until it is, a till charges what it had before.")
        self.d.t["Retail Device Trust"]["T1"]["last_contact"] = "2026-12-29 09:00:00"
        self.run_pass(2026, 12, 29, 9, 15)
        self.assertEqual(self.p()["in_touch"], "2 of 2 tills in touch since then.")

    def test_tills_that_were_replaced_are_left_out_and_two_of_one_name_said_once(self):
        till = lambda t, name, seen: self.d.put("Retail Device Trust", t, device_label=name, claimed_terminal=None, outlet_profile="Duluth till", last_contact=seen, status="Enrolled")      # noqa: E731
        for i in range(12):
            till(f"OLD{i}", "Mac (BYOD)", "2025-12-20 09:00:00")
        self.run_pass(2026, 12, 29, 2, 5)
        self.assertEqual(self.p()["in_touch"], "No till at these stores has been in touch for 30 days.")
        for i, (name, seen) in enumerate((*[(f"Till {n}", "2026-12-29 08:00:00") for n in range(5)], ("iPad (BYOD)", "2026-12-27 09:00:00"), ("iPad (BYOD)", "2026-12-27 09:00:00"), ("Front till", "2026-12-01 09:00:00"))):
            till(f"NEW{i}", name, seen)
        self.run_pass(2026, 12, 29, 9, 15)                                                                     # looked at again though nothing read *Not yet*
        self.assertEqual(self.p()["in_touch"], "5 of 8 tills in touch since then. Not yet: Duluth: Front till and Duluth: iPad (BYOD) (2). Until it is, a till charges what it had before.\n12 more at Duluth have not been in touch for 30 days and are left out.")
        self.run_pass(2027, 1, 1, 9, 15)                                                                       # the front till's thirty days are over
        self.assertEqual(self.p()["in_touch"], "5 of 7 tills in touch since then. Not yet: Duluth: iPad (BYOD) (2). Until it is, a till charges what it had before.\n13 more at Duluth have not been in touch for 30 days and are left out.")
        self.run_pass(2027, 1, 28, 9, 15)                                                                      # the iPads' too; a till in touch since the yes still counts
        self.assertTrue(self.p()["in_touch"].startswith("5 of 5 tills in touch since then.\n15 more"))

    def test_a_till_left_out_that_comes_back_is_counted_the_same_hour(self):
        till = lambda t, name, seen: self.d.put("Retail Device Trust", t, device_label=name, claimed_terminal=None, outlet_profile="Duluth till", last_contact=seen, status="Enrolled")      # noqa: E731
        till("T1", "Front", "2026-12-29 01:00:00")
        till("T2", "Closed for winter", "2026-10-31 18:00:00")
        self.run_pass(2026, 12, 29, 2, 5)
        self.assertEqual(self.p()["in_touch"], "1 of 1 till in touch since then.\n1 more at Duluth has not been in touch for 30 days and is left out.")
        till("T2", "Closed for winter", "2026-12-29 09:00:00")
        self.run_pass(2026, 12, 29, 9, 15)
        self.assertEqual(self.p()["in_touch"], "2 of 2 tills in touch since then.")
        for i in range(12):
            till(f"N{i}", f"A{i:02}", "2026-12-27 09:00:00")
        for i in range(5):
            till(f"M{i}", "iPad", "2026-12-27 09:00:00")
        self.run_pass(2026, 12, 30, 2, 5)                                                                      # thirteen names, seventeen tills
        self.assertIn("2 of 19 tills in touch since then. Not yet: Duluth: A00, ", self.p()["in_touch"])
        self.assertIn("Duluth: A11 and 5 more. Until it is", self.p()["in_touch"])


class SendTest(TillsCase):
    def setUp(self):
        super().setUp()
        self.d.store("Duluth")
        self.d.item("CAP", "Knit cap", price=20.0)
        self.d.stock("CAP", "Duluth", 10, 5)
        self.name = self.d.plan("Caps", ["Duluth"], [("2027-01-04", 50)], ["CAP"], last="2027-01-31")
        self.at(2026, 12, 28, 9, 31)

    def test_a_plan_with_something_in_the_way_is_not_sent(self):
        self.d.person(self.name, steps=[{"name": "t0", "idx": 1, "from_date": "2027-01-04", "percent": 0}])
        self.assertEqual(self.send(), "Not sent. 1 thing stands in the way of approval. Step 1 has no percentage. Type one between 1 and 99.")
        self.assertEqual((self.p()["workflow_state"], self.d.mail), (mdp.DRAFT, []))

    def test_a_step_left_blank_goes(self):
        self.d.person(self.name, steps=[*self.p()["steps"], {"name": "t1", "idx": 2, "from_date": None, "percent": 0}, {"name": "t2", "idx": 3, "from_date": "2027-01-18", "percent": 60}])
        self.assertIn("Sent for approval", self.send())
        self.assertEqual([(s["idx"], s["percent"]) for s in self.p()["steps"]], [(1, 50), (2, 60)])

    def test_only_the_button_sends_and_only_a_checked_plan_is_approved(self):
        self.assertEqual(set(self.d.actions(self.name)), set())                       # nothing is offered to a person on a draft
        self.d.person(self.name, own_step="Send")
        self.assertEqual(set(self.d.actions(self.name)), set())
        self.send()
        self.assertEqual(set(self.d.actions(self.name)), {"Approve", "Send back", "Take it back"})
        self.d.t[mdp.PLAN][self.name]["checked"] = 0
        self.assertEqual(set(self.d.actions(self.name)), {"Send back", "Take it back"})

    def test_a_price_gone_while_it_waits_takes_the_approve_away(self):
        self.send()
        self.d.t["Item Price"].clear()
        self.run_pass(2026, 12, 29, 2, 5)
        self.assertEqual((self.p()["checked"], "Approve" in self.d.actions(self.name)), (0, False))
        self.assertIn("Knit cap has no price on the price list of Duluth.", self.p()["in_the_way"])

    def test_a_plan_too_large_for_a_press_is_sent_by_the_pass(self):
        was, app.PRESS_S = app.PRESS_S, -1
        self.addCleanup(setattr, app, "PRESS_S", was)
        self.assertEqual(self.send(), app.LATER)
        self.assertEqual((self.p()["asked"], self.p()["progress"]), (app.SEND, "Being worked out, then sent for approval"))
        self.run_pass()
        self.assertEqual((self.p()["workflow_state"], self.p()["asked"], [m[0] for m in self.d.mail]), (mdp.WAITING, 0, ["Plan to approve (bell)", "Plan to approve (e-mail)"]))

    def test_a_press_at_the_wrong_time_says_so(self):
        self.send()
        self.assertEqual(self.send(), "This plan waits for its approver already.")
        self.assertIn("Lines are added while the plan is a Draft.", self.svc.add(self.d, self.name, {"item_group": "Coats"})[0])
        self.d.step(self.name, "Approve")
        self.assertIn("was approved", self.send())
        self.run_pass()
        self.assertEqual(self.send(), "This plan is approved. To change it, take Change the plan under Actions first.")
        self.d.step(self.name, "Stop the plan")
        self.run_pass()
        self.assertIn("use Duplicate", self.send())
        self.assertIn("This plan is over", self.svc.work(self.d, self.name, {})[0])

    def test_a_plan_never_approved_is_not_stopped_or_ended(self):
        self.assertNotIn("Stop the plan", self.d.actions(self.name))
        self.run_pass(2027, 3, 1, 2, 5)
        self.assertEqual(self.p()["workflow_state"], mdp.DRAFT)


class OrderTest(unittest.TestCase):
    """The order of the saves: whichever fails, every day from today on charges a step of one of the two approved plans."""

    TODAY = d("2027-01-10")

    def copy(self, firsts, percents, last="2027-02-14", lines=("A", "B"), stores=("S",)):
        day = lambda n: (d("2027-01-04") + datetime.timedelta(days=n)).isoformat()      # noqa: E731
        return {"title": "t", "stores": list(stores), "last": last, "steps": [{"n": n, "date": day(f), "first": day(f), "percent": p} for n, (f, p) in enumerate(zip(firsts, percents), 1)], "lines": {i: [float(p) for p in percents] for i in lines}}

    def want(self, copy, had=None):
        return offers.wanted("MDP-1", copy, {i: {i: ["Nos"]} for i in copy["lines"]}, had or {}, self.TODAY)

    def test_every_change_of_a_small_plan(self):
        plans = [self.want(self.copy(f, deep[:len(f)], lines=its)) for f in (*itertools.combinations((0, 8, 10, 14, 22), 2), *itertools.combinations((0, 8, 10, 14, 22), 3)) if f[0] == 0 for deep in ((30, 50, 70), (30, 60, 70), (40, 50, 70)) for its in (("A", "B"), ("A",))]
        days = [(self.TODAY + datetime.timedelta(days=n)).isoformat() for n in range(36)]
        for a, b in itertools.product(plans, plans):
            order, live = offers.in_order(a, b, self.TODAY), dict(a)
            for pid in order:
                live[pid] = b.get(pid) or {**a[pid], "active": 0}
                for day in days:
                    now, was, will = (offers.charged(x, day) for x in (live, a, b))
                    for k in {*now, *was, *will}:
                        self.assertIn(now.get(k), (was.get(k), will.get(k)), (order, pid, day))
            self.assertEqual([offers.charged(live, x) for x in days], [offers.charged(b, x) for x in days])

    def test_a_large_plan_is_cut_into_parts_and_an_item_keeps_its_own(self):
        copy = self.copy((0, 14), (30, 50), lines=[f"I{n:04}" for n in range(1201)], stores=[f"S{n}" for n in range(40)])
        had = self.want(copy)
        self.assertEqual({p: len(w["rows"]) for p, w in had.items()}, {"MDP-1-S1-1": 500, "MDP-1-S1-2": 500, "MDP-1-S1-3": 201, "MDP-1-S2-1": 500, "MDP-1-S2-2": 500, "MDP-1-S2-3": 201})
        fewer = json.loads(json.dumps(copy))
        del fewer["lines"]["I0003"]
        fewer["lines"]["NEW"] = [30.0, 50.0]
        want = self.want(fewer, had)
        self.assertEqual(offers.to_write(had, want, self.TODAY), ["MDP-1-S1-1", "MDP-1-S2-1"])              # the others are as they were
        self.assertIn(("NEW", "Nos"), want["MDP-1-S1-1"]["rows"])
        self.assertEqual(sorted(offers.in_order(had, want, self.TODAY)), ["MDP-1-S1-1", "MDP-1-S2-1"])

    def test_a_step_that_is_over_is_left_as_it_ran(self):
        copy = self.copy((-10, 4), (30, 50))
        had = {p: w for p, w in offers.wanted("MDP-1", copy, {i: {i: ["Nos"]} for i in "AB"}, {}, d("2026-12-25")).items()}
        self.assertEqual(sorted(self.want(copy, had)), ["MDP-1-S2-1"])
        self.assertEqual(offers.to_write(had, self.want(copy, had), self.TODAY), [])


if __name__ == "__main__":
    unittest.main()
