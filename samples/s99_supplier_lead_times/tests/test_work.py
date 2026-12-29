"""The night's work, a press and what a pass finishes, over a stand-in site. The figures are worked out by hand from the orders each test makes."""

import datetime
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from standin import BUYER, NOW, Standin, app, look, on, slt  # noqa: E402


def dairy() -> Standin:
    """A supplier whose five orders took 14 to 18 days against 7 on record; and a bakery whose six took 3 to 5 against 14."""
    s = Standin()
    for code, lead in (("milk", 7), ("cream", 7), ("cheese", 16), ("roll", 14), ("loaf", 14)):
        s.item(code, lead)
    s.bought("Brindle", [14, 15, 16, 17, 18], ["milk", "cream", "cheese"])
    s.bought("Corran", [3, 4, 4, 5, 5], ["roll", "loaf"], asked=14)
    s.bought("Corran", [4], ["roll"], asked=14, first=20)
    return s


class NightTest(unittest.TestCase):
    def test_the_night_writes_each_supplier_and_each_item_that_is_wrong(self):
        s = dairy()
        self.assertEqual(look(s).work()["to_correct"], 3)
        got = {k: (r["supplier"], r["on_record"], r["proposed"], r["state"]) for k, r in s.t[slt.CHANGE].items()}
        self.assertEqual(got, {"milk": ("Brindle", 7, 16, "To decide"), "cream": ("Brindle", 7, 16, "To decide"), "roll": ("Corran", 14, 5, "To decide")})
        b, c = s.line("Brindle"), s.line("Corran")
        self.assertEqual([b[k] for k in ("supplier_name", "on_record", "took", "state", "late", "short", "to_correct")],
                         ["Brindle Ltd", 7, "5 orders took 14 to 18 days, half of them 16 or more", "Slower than on record", 5, 0, 2])
        self.assertEqual([c[k] for k in ("on_record", "state", "late", "to_correct")], [14, "Quicker than on record", 0, 1])
        self.assertEqual([(d["days"], d["how"], d["received_on"]) for d in b["deliveries"]][:2], [(18, "Late", on(65, 18)), (17, "Late", on(70, 17))])
        self.assertEqual((b["takes"], c["takes"]), ("16", "4"))
        self.assertEqual({s.lead(i) for i in ("milk", "cream")}, {7})               # it writes nothing on an item by itself
        self.assertFalse([x for x in s.saves if x[0] == app.ITEM])

    def test_it_works_once_a_night_after_two_and_after_something_was_saved(self):
        s = dairy()
        look(s).work()
        self.assertFalse(look(s).due())
        s.now = NOW + datetime.timedelta(hours=22, minutes=30)                      # 01:30 the next day
        self.assertFalse(look(s).due())
        s.now = NOW + datetime.timedelta(hours=23)
        self.assertTrue(look(s).due())
        look(s).work()
        s.now += datetime.timedelta(minutes=5)
        look(s).for_supplier("Brindle", BUYER)
        self.assertTrue(look(s).due())
        look(s).work()
        self.assertEqual((s.line("Brindle")["on_record"], s.line("Brindle")["state"], s.line("Brindle")["to_correct"]), (16, "As on record", 0))
        self.assertFalse(look(s).due())

    def test_an_order_never_delivered_part_delivered_or_closed_owing_is_short(self):
        s = dairy()
        never = s.order("Brindle", 30, {"milk": 4})
        part = s.order("Brindle", 40, {"milk": 4, "cream": 4})
        s.receive(part, 16, {"milk": 4, "cream": 1})
        closed = s.order("Brindle", 42, {"milk": 4}, status="Closed")
        s.receive(closed, 16, {"milk": 3})
        s.order("Brindle", 3, {"milk": 4})                                         # not due yet
        s.order("Brindle", 30, {"milk": 4}, direct=1)                              # sent straight to a customer
        s.order("Brindle", 30, {"milk": 4}, docstatus=0)
        s.t[app.ITEM]["freight"] = {**s.t[app.ITEM]["milk"], "name": "freight", "is_stock_item": 0}
        s.order("Brindle", 30, {"freight": 1})
        sent_back = s.order("Brindle", 30, {"milk": 4})
        s.t[app.ORDER][sent_back]["items"][0].update(received_qty=1, returned_qty=3)      # it came whole, and three were sent back
        s.order("Tarn", 27, {"milk": 4})                                           # a supplier who has brought nothing
        look(s).work()
        b = s.line("Brindle")
        self.assertEqual((b["short"], b["late"]), (3, 7))
        short = {d["purchase_order"]: d["how"] for d in b["deliveries"] if d["how"] not in ("Late", "On time")}
        self.assertEqual(short, {never: "Never came", part: "Late, short", closed: "Late, short"})
        t = s.line("Tarn")
        self.assertEqual([t[k] for k in ("took", "state", "short", "on_record")], ["No delivery in the last 90 days", "Too few orders", 1, 7])

    def test_the_latest_twenty_are_listed_and_those_still_owed_first(self):
        s = Standin()
        s.item("milk")
        part = s.order("Brindle", 60, {"milk": 4})
        s.receive(part, 14, {"milk": 2}), s.receive(part, 20, {"milk": 2})
        s.receive(s.order("Brindle", 5, {"milk": 4}), 0)                          # paperwork
        never = s.order("Brindle", 80, {"milk": 4})
        s.bought("Brindle", [9] * 30, ["milk"], first=48, step=1)
        look(s).work()
        b = s.line("Brindle")
        self.assertEqual((b["late"], b["short"], len(b["deliveries"])), (31, 1, 20))      # the order in two parts is late once
        self.assertEqual([d["purchase_order"] for d in b["deliveries"]][0], never)
        self.assertNotIn(0, [d["days"] for d in b["deliveries"]])
        self.assertEqual(b["took"], "31 orders took 9 to 17 days, half of them 9 or more")

    def test_what_is_left_out(self):
        s = Standin()
        for i in ("a", "b", "c", "d", "e"):
            s.item(i)
        s.item("old", disabled=1)
        s.bought("Sister", [20, 20, 20], ["a"])
        for o in s.t[app.ORDER].values():
            o["is_internal_supplier"] = 1
        for g in s.t[app.RECEIPT].values():
            g["is_internal_supplier"] = 1
        s.bought("X", [20, 20, 20], ["old"])
        for _ in range(3):
            po = s.order("X", 60, {"b": 4})
            s.receive(po, 20, is_return=1)
            s.receive(po, 20, docstatus=0)
        s.bought("X", [0, 0, 0], ["c"])                                            # paperwork
        s.bought("X", [20, 20, 20], ["d"], first=130)                              # came before the 90 days
        for g in s.bought("X", [20, 20, 20], ["e"]):
            s.t[app.ORDER][s.t[app.RECEIPT][g]["items"][0]["purchase_order"]]["docstatus"] = 2
        look(s).work()
        self.assertEqual(s.t[slt.CHANGE], {})
        self.assertNotIn("Sister", s.t[slt.SUPPLIER])

    def test_an_item_with_none_typed_is_measured_against_the_usual_one(self):
        s = Standin()
        s.item("tea", 0), s.item("bun", 0)
        s.bought("D", [30, 34, 41], ["tea"], asked=7)
        s.bought("C", [3, 4, 4, 5, 5, 4], ["bun"])
        look(s).work()
        self.assertEqual(list(s.t[slt.CHANGE]), ["tea"])                           # 5 days is less than the usual 7: never proposed
        r = s.change("tea")
        self.assertEqual((r["on_record"], r["proposed"]), (0, 34))
        self.assertTrue(r["why"].endswith("No lead time is typed on the item: 7 days are used."))
        self.assertEqual(s.logged, [])                                             # release 26.12.0 has no such setting: asked for in a way its Error Log does not keep
        s.settings["Retail AI Agents"] = {"usual_lead_time": 30}                   # release 27.1.0, the app allowed to read it
        look(s).work_out()
        self.assertIsNone(s.change("tea"))

    def test_no_shorter_lead_time_is_proposed_while_an_order_of_the_item_is_overdue(self):
        """Corran's six orders of rolls took 3 to 5 days against 14; a seventh, due nine days ago, has not come."""
        s = dairy()
        late = s.order("Corran", 23, {"roll": 4}, asked=14)
        milk = s.order("Brindle", 30, {"milk": 4})                                 # overdue too: a longer one is still proposed
        look(s).work()
        self.assertEqual({k: r["proposed"] for k, r in s.t[slt.CHANGE].items()}, {"milk": 16, "cream": 16})
        self.assertEqual((s.line("Corran")["short"], s.line("Corran")["to_correct"], s.line("Corran")["took"]),
                         (1, 0, "6 orders took 3 to 5 days, half of them 4 or more; 1 shorter lead time held back: an order is overdue"))
        self.assertNotIn("held back", s.line("Brindle")["took"])
        s.t[app.ORDER][late]["status"] = "Closed"                                  # the buyer waits no longer: the six stand
        look(s).work_out()
        self.assertEqual(s.change("roll")["proposed"], 5)
        s.t[app.ORDER][late]["status"] = "To Receive and Bill"                     # one still to decide goes again
        look(s).work_out()
        self.assertIsNone(s.change("roll"))
        s.receive(late, 23), s.receive(milk, 30)                                   # it came today, after 23 days: the slowest one counts
        look(s).work_out()
        self.assertIsNone(s.change("roll"))

    def test_an_order_in_stages_counts_by_each_lines_own_day(self):
        """Rolls on call: the first line was due 120 days ago and came; the second was due last week and has not."""
        s = dairy()
        n = s.order("Corran", 134, {"loaf": 4, "roll": 4}, asked=14)
        s.receive(n, 14, {"loaf": 4})
        s.t[app.ORDER][n]["items"][1]["schedule_date"] = on(7)
        look(s).work()
        self.assertEqual((s.line("Corran")["short"], s.change("roll")), (1, None))

    def test_a_right_the_app_has_lost_stops_the_night_and_deletes_nothing(self):
        s = dairy()
        look(s).work()
        was = len(s.t[slt.SUPPLIER]), len(s.t[slt.CHANGE])
        whole = s.list
        s.list = lambda dt, *a: [{k: v for k, v in r.items() if k in ("name", "item_name")} for r in whole(dt, *a)] if dt == app.ITEM else whole(dt, *a)
        with self.assertRaises(app.SiteError) as e:                                # 200, the names alone: what a site answers without *Read* on Item
            look(s).work_out()
        self.assertEqual((e.exception.code, (len(s.t[slt.SUPPLIER]), len(s.t[slt.CHANGE]))), (403, was))

    def test_a_large_chain_is_read_in_pages(self):
        s, page = dairy(), app.PAGE
        want = {k: (r["proposed"], r["why"]) for k, r in (look(s).work(), s.t[slt.CHANGE])[1].items()}
        s2 = dairy()
        app.PAGE = 2
        try:
            look(s2).work()
        finally:
            app.PAGE = page
        self.assertEqual({k: (r["proposed"], r["why"]) for k, r in s2.t[slt.CHANGE].items()}, want)

    def test_the_next_night_drops_what_the_deliveries_no_longer_say(self):
        s = dairy()
        look(s).work()
        s.now += datetime.timedelta(days=89)
        look(s).work()
        self.assertEqual((s.t[slt.CHANGE], s.t[slt.SUPPLIER]), ({}, {}))

    def test_a_night_cut_short_is_done_again(self):
        s = dairy()
        look(s).work()
        s.now += datetime.timedelta(days=1)
        first = s.now

        def cut():                                                                 # one supplier is written, the next is not
            raise app.SiteError("SAVE -> TimeoutError")
        s.before[("SAVE", slt.SUPPLIER)] = lambda: s.before.update({("SAVE", slt.SUPPLIER): cut})
        with self.assertRaises(app.SiteError):
            look(s).work()
        s.now += datetime.timedelta(minutes=5)
        self.assertTrue(look(s).due())
        look(s).work()
        self.assertGreater(s.line("Brindle")["worked_out_on"], first.strftime(app.STAMP))


class PressTest(unittest.TestCase):
    def test_one_press_saves_a_suppliers_items_and_the_lead_time_alone(self):
        s = dairy()
        look(s).work()
        t = look(s).for_supplier("Brindle", BUYER)
        self.assertEqual(t.message(), {"title": "Lead times saved", "body": "Saved on 2 items.", "level": "success"})
        self.assertEqual([x for x in s.saves if x[0] == app.ITEM], [(app.ITEM, "cream", {"lead_time_days": 16}), (app.ITEM, "milk", {"lead_time_days": 16})])
        self.assertEqual((s.lead("milk"), s.lead("cream"), s.lead("cheese"), s.lead("roll")), (16, 16, 16, 14))
        r, b = s.change("milk"), s.line("Brindle")
        self.assertEqual((r["state"], r["saved_by"], r["saved_on"]), ("Saved", BUYER, "2027-02-10 03:00:00"))
        self.assertEqual((b["to_correct"], b["saving_for"]), (0, ""))

    def test_pressed_twice_it_is_written_once(self):
        s = dairy()
        look(s).work()
        look(s).for_supplier("Brindle", BUYER)
        n = len([x for x in s.saves if x[0] == app.ITEM])
        self.assertEqual(look(s).for_supplier("Brindle", BUYER).message()["title"], "No lead time saved")
        self.assertEqual(look(s).for_items(["milk"], BUYER).message()["body"], "1 stood there already.")
        self.assertEqual(len([x for x in s.saves if x[0] == app.ITEM]), n)

    def test_a_figure_typed_since_is_left_and_named(self):
        s = dairy()
        look(s).work()
        s.now += datetime.timedelta(minutes=5)
        s.t[app.ITEM]["milk"]["lead_time_days"] = 12
        s.t[app.ITEM]["cream"]["lead_time_days"] = 16
        t = look(s).for_supplier("Brindle", BUYER)
        self.assertEqual(t.message(), {"title": "Lead times saved", "body": "Left (another typed since): Milk. 1 stood there already.", "level": "warning"})
        self.assertEqual((s.lead("milk"), s.change("milk")["state"], s.change("cream")["state"]), (12, "Changed since", "Saved"))
        look(s).for_supplier("Brindle", BUYER)
        self.assertEqual(s.lead("milk"), 12)                                       # a second press changes nothing
        look(s).work()
        self.assertEqual((s.change("milk")["state"], s.change("milk")["on_record"]), ("Changed since", 12))
        s.t[slt.CHANGE]["cheese"] = {**s.t[slt.CHANGE]["cream"], "name": "cheese", "item": "cheese"}
        t = look(s).for_items(["milk", "cheese", "roll"], BUYER)                   # every row ticked: theirs is left, and named
        self.assertEqual((t.changed, s.lead("milk"), s.lead("roll")), (["Milk"], 12, 5))
        look(s).for_items(["milk"], BUYER)                                         # pressed by itself: a new answer
        self.assertEqual(s.lead("milk"), 16)

    def test_a_figure_typed_since_can_be_given_up_at_once(self):
        s = dairy()
        look(s).work()
        s.t[app.ITEM]["milk"]["lead_time_days"] = 12
        self.assertEqual(look(s).for_items(["milk"], BUYER).message()["body"], "Left (another typed since): Milk.")
        self.assertEqual((s.change("milk")["on_record"], s.change("milk")["note"]), (12, slt.TYPED))
        self.assertEqual((look(s).for_items(["milk"], BUYER).saved, s.lead("milk")), (1, 16))

    def test_a_supplier_whose_name_was_changed(self):
        s = dairy()
        look(s).work()

        def rename(rec):
            rec.update({k: "Brindle & Sons" for k in ("supplier",) if rec.get(k) == "Brindle"})
        for table in s.t.values():
            for rec in table.values():
                rename(rec)
        self.assertEqual(look(s).for_supplier("Brindle", BUYER).saved, 2)          # the record keeps its old name until the night
        self.assertEqual((s.line("Brindle")["to_correct"], s.line("Brindle")["saving_for"]), (0, ""))
        s.now += datetime.timedelta(days=1)
        look(s).work()
        self.assertEqual(sorted(s.t[slt.SUPPLIER]), ["Brindle & Sons", "Corran"])
        self.assertEqual(s.line("Brindle & Sons")["worked_out_on"], s.now.strftime(app.STAMP))
        self.assertFalse(look(s).due())

    def test_two_items_made_one_leave_one_record(self):
        s = dairy()
        look(s).work()
        for g in s.t[app.RECEIPT].values():
            for x in g["items"]:
                x["item_code"] = "milk" if x["item_code"] == "cream" else x["item_code"]
        s.t[slt.CHANGE]["cream"]["item"] = "milk"
        s.now += datetime.timedelta(days=1)
        look(s).work()
        self.assertEqual(len([r for r in s.t[slt.CHANGE].values() if r["item"] == "milk"]), 1)

    def test_a_kept_figure_is_passed_over_and_stays(self):
        s = dairy()
        look(s).work()
        s.t[slt.CHANGE]["milk"]["keep"] = 1
        t = look(s).for_supplier("Brindle", BUYER)
        self.assertEqual(t.message()["body"], "Saved on 1 item. 1 passed over: you keep your figure.")
        self.assertEqual(look(s).for_items(["milk"], BUYER).kept, 1)
        look(s).work()
        self.assertEqual((s.lead("milk"), s.change("milk")["state"], s.line("Brindle")["to_correct"]), (7, "Kept", 0))
        s.t[slt.CHANGE]["milk"]["keep"] = 0
        look(s).work()
        self.assertEqual((s.change("milk")["state"], s.line("Brindle")["to_correct"]), ("To decide", 1))

    def test_an_item_the_site_refuses_says_why_and_the_rest_are_saved(self):
        s = dairy()
        look(s).work()
        s.refuse["cream"] = "Tax Category is needed"
        t = look(s).for_supplier("Brindle", BUYER)
        self.assertEqual((t.saved, t.refused, s.lead("milk"), s.lead("cream")), (1, ["Cream"], 16, 7))
        self.assertEqual((s.change("cream")["state"], s.change("cream")["note"], s.line("Brindle")["to_correct"]), ("To put right", "Tax Category is needed", 1))
        s.refuse.clear()
        look(s).for_supplier("Brindle", BUYER)
        self.assertEqual((s.lead("cream"), s.change("cream")["note"]), (16, ""))

    def test_a_press_with_no_time_left_is_finished_by_the_next_pass(self):
        s = dairy()
        look(s).work()
        for listed in (False, True):
            for i in ("milk", "cream"):
                s.t[app.ITEM][i]["lead_time_days"] = 7
                s.t[slt.CHANGE][i].update(state=slt.DECIDE, saved_by="", saved_on=None)
            w = look(s)
            w.site.until = time.monotonic() + app.REST_S - 0.5
            t = w.for_items(["milk", "cream"], BUYER) if listed else w.for_supplier("Brindle", BUYER)
            self.assertEqual(t.message()["body"], "2 items are saved within five minutes.")
            self.assertEqual(s.lead("milk"), 7)
            self.assertEqual(s.change("milk")["state"], "To save" if listed else "To decide")
            self.assertEqual(s.line("Brindle")["saving_for"] or "", "" if listed else BUYER)
            self.assertEqual(look(s).finish()["saved"], 2)
            self.assertEqual((s.lead("milk"), s.change("milk")["saved_by"], s.line("Brindle")["saving_for"], s.line("Brindle")["to_correct"]), (16, BUYER, "", 0))

    def test_what_was_refused_before_is_finished_too(self):
        s = dairy()
        look(s).work()
        s.t[slt.CHANGE]["cream"].update(state=slt.NOT_SAVED, note="Tax Category is needed")
        w = look(s)
        w.site.until = time.monotonic() + app.REST_S - 0.5
        self.assertEqual(w.for_supplier("Brindle", BUYER).later, 2)
        look(s).finish()
        self.assertEqual((s.lead("cream"), s.line("Brindle")["to_correct"]), (16, 0))

    def test_a_press_that_breaks_off_is_finished_by_the_next_pass(self):
        s = dairy()
        look(s).work()

        def cut():
            raise app.SiteError("SAVE Item -> TimeoutError")
        s.before[("SAVE", app.ITEM)] = cut
        with self.assertRaises(app.SiteError):
            look(s).for_supplier("Brindle", BUYER)
        look(s).finish()
        self.assertEqual((s.lead("milk"), s.lead("cream"), s.line("Brindle")["to_correct"]), (16, 16, 0))
        s.before[("SAVE", app.ITEM)] = cut                                         # ticked ones: nothing is promised, and a second press does it
        with self.assertRaises(app.SiteError):
            look(s).for_items(["roll"], BUYER)
        self.assertEqual((s.change("roll")["state"], look(s).for_items(["roll"], BUYER).saved), ("To decide", 1))

    def test_a_record_saved_during_the_night_is_not_written_over(self):
        s = dairy()
        look(s).work()
        s.bought("Brindle", [30, 30, 30, 30, 30, 30], ["milk"], first=60, step=1)      # the figure moves
        s.now += datetime.timedelta(days=1)

        def ticks():
            s.t[slt.CHANGE]["milk"].update(keep=1, modified=s.stamp())
        s.before[("SAVE", slt.CHANGE)] = ticks
        look(s).work_out()
        self.assertEqual((s.change("milk")["keep"], s.change("milk")["proposed"]), (1, 16))

    def test_a_size_says_that_its_style_puts_the_figure_back(self):
        s = Standin()
        s.item("TEE", 7, has_variants=1), s.item("TEE-S", 7, variant_of="TEE"), s.item("TEE-M", 7, variant_of="TEE")
        s.bought("D", [30, 34, 41], ["TEE-S", "TEE-M"], asked=7)
        look(s).work()
        self.assertEqual(look(s).for_items(["TEE-S"], BUYER).message()["body"], "Saved on 1 item.")      # this site copies nothing
        s.settings["Item Variant Settings"]["fields"] = [{"field_name": "lead_time_days"}]
        self.assertEqual(look(s).for_items(["TEE-M"], BUYER).message()["body"], "Saved on 1 item. Set it on the style too: TEE.")
        s.t[app.ITEM]["TEE-S"]["lead_time_days"] = 7                               # the style was saved
        s.now += datetime.timedelta(days=1)
        look(s).work()
        self.assertEqual(s.change("TEE-S")["state"], "To decide")
        self.assertIn("Its style was saved since", s.change("TEE-S")["why"])


if __name__ == "__main__":
    unittest.main()
