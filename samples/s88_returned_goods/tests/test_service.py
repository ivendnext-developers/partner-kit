"""S88's service against a stand-in site: the count, the names, Send on, the pass, the retailer's own steps, the refusals, and what arrives.

    python3 -m unittest discover -s samples/s88_returned_goods/tests -p 'test_*.py'
"""

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakeshop import APP_USER, BACK, CO, FIX, MAIN, OUTBOUND, Clock, Shop, app, rgc  # noqa: E402

CONF = {"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s", "IVN_REFRESH_SECRET": "r", "IVN_SEND_SECRET": "x"}
ONE, TWO, THREE = f"{BACK} 1", f"{BACK} 2", f"{BACK} 3"
SHELF, FIXED, SUP, OFF = ({"outcome": rgc.SHELF}, {"outcome": rgc.REPAIR, "finding": "Faulty", "goes_to": FIX}, {"outcome": rgc.SUPPLIER, "finding": "Damaged", "goes_to": OUTBOUND},
                          {"outcome": rgc.WRITE_OFF, "finding": "Damaged"})
CHECKED = "Manager checked"


class Case(unittest.TestCase):
    release = 27

    def setUp(self):
        self.shop, self.clock = Shop(self.release), Clock()
        self.svc = app.Service(CONF, tenant=self.shop, now=self.clock, clock=self.clock)

    def run_pass(self):
        return self.svc.pass_site(self.shop, "shop.example", self.clock() + 800)

    def press(self, sub, name):
        t = app.Clock(app.BUDGET_S, app.READ_S, self.clock)
        sheet = self.shop.doc(rgc.SHEET, name)
        words, level = self.svc.send(self.shop, sheet, t) if sub == "send" else self.svc.pressed_refresh(self.shop, sheet, t)
        self.assertLessEqual(len(words), 280, words)
        return words

    def refresh(self, name):
        return self.press("refresh", name)

    def send(self, name):
        return self.press("send", name)

    def rows(self, name, *fields):
        return [tuple(p.get(f) for f in fields) for p in self.shop.sheet(name)["pieces"]]

    def qty(self, name):
        return rgc.num(sum(p["qty"] for p in self.shop.sheet(name)["pieces"]))

    def one_open(self):
        got = [s["name"] for s in self.shop.t[rgc.SHEET] if s["store"] == BACK and not s.get("sent_at")]
        self.assertEqual(len(got), 1, got)
        return got[0]


class Count(Case):
    """Section 9, 4: the pieces on the sheet are what the store holds less what waits to leave it."""

    def three_with_one_drafted(self):
        self.shop.came_back(("JACKET", 3))
        self.run_pass()
        self.shop.person(ONE, ("JACKET", {**SHELF, "qty": 1}))
        self.assertEqual(self.send(ONE), "1 stock entry drafted: 1 to Main store. Submit it to move the stock. 2 pieces are on your new sheet, Returns - DR 2.")
        return self.shop.drafts()[0]["name"]

    def test_holds_three_one_drafted_shows_two(self):
        self.three_with_one_drafted()
        self.assertEqual(self.rows(TWO, "item", "qty", "return_no"), [("JACKET", 2, "R-001")])

    def test_the_draft_deleted_shows_three_and_the_piece_keeps_its_return(self):
        d = self.three_with_one_drafted()
        self.shop.delete(d)
        self.assertEqual(self.refresh(TWO), "The list is up to date: 3 pieces.")
        self.assertEqual({r[1] for r in self.rows(TWO, "qty", "return_no")}, {"R-001"})
        self.assertIn(f"Stock entry {d} was deleted.", [r[0] for r in self.rows(TWO, "not_moved_because")])
        self.assertEqual(self.rows(ONE, "result", "settled")[0], ("Not moved", 1))
        self.refresh(TWO)
        self.assertEqual(self.qty(TWO), 3)

    def test_a_deleted_drafts_number_on_somebody_elses_entry_is_not_the_apps(self):
        for link in (None, TWO):
            with self.subTest(names=link):          # the site gives the number to the next entry made
                self.setUp()
                d = self.three_with_one_drafted()
                other = {**self.shop.entry(d), "docstatus": 1, "owner": "manager@shop.example", "pp_rgc_sheet": link, "items": []}
                self.shop.delete(d)
                self.shop.t["Stock Entry"].append(other)
                self.refresh(TWO)
                self.assertEqual((self.qty(TWO), self.rows(ONE, "result")[0]), (3, ("Not moved",)))
                self.assertIn(f"Stock entry {d} was deleted.", [r[0] for r in self.rows(TWO, "not_moved_because")])

    def test_submitted_two_then_canceled_three_then_amended_two(self):
        for between in (True, False):
            with self.subTest(refresh_between=between):
                self.setUp()
                d = self.three_with_one_drafted()
                self.shop.submit(d)
                self.refresh(TWO)
                self.assertEqual((self.qty(TWO), self.rows(ONE, "result")[0]), (2, ("Moved",)))
                self.shop.cancel(d)
                if between:
                    self.refresh(TWO)
                    self.assertEqual(self.qty(TWO), 3)
                    self.assertIn(f"Stock entry {d} was canceled.", [r[0] for r in self.rows(TWO, "not_moved_because")])
                self.shop.amend(d)
                self.refresh(TWO)
                self.assertEqual(self.qty(TWO), 2)

    def test_a_draft_of_two_lowered_to_one(self):
        self.shop.came_back(("JACKET", 3))
        self.run_pass()
        self.shop.person(ONE, ("JACKET", {**SHELF, "qty": 2}))
        self.send(ONE)
        self.assertEqual(self.qty(TWO), 1)
        self.shop.drafts()[0]["items"][0].update(qty=1, transfer_qty=1)
        self.refresh(TWO)
        self.assertEqual(self.qty(TWO), 2)

    def test_a_draft_duplicated_names_no_sheet_and_changes_nothing(self):
        d = self.three_with_one_drafted()
        self.shop.t["Stock Entry"].append({**self.shop.entry(d), "name": "STE-COPY", "pp_rgc_sheet": None})
        self.refresh(TWO)
        self.assertEqual(self.qty(TWO), 2)

    def test_twelve_ten_decided_leaves_two(self):
        self.shop.came_back(*((f"I{n:02d}", 1) for n in range(12)))
        self.run_pass()
        self.shop.person(ONE, *((f"I{n:02d}", SHELF if n < 8 else OFF) for n in range(10)))
        self.assertEqual(self.send(ONE), "2 stock entries drafted: 8 to Main store and 2 written off. Submit them to move the stock. 2 pieces are on your new sheet, Returns - DR 2.")
        self.assertEqual(self.rows(TWO, "item"), [("I10",), ("I11",)])

    def test_one_with_a_finding_stays_when_one_is_moved_by_hand(self):
        self.shop.came_back(("LAMP", 1), on="2026-12-20")
        self.shop.came_back(("LAMP", 1), on="2026-12-22")
        self.run_pass()
        self.shop.person(ONE, (1, {"finding": "Opened"}))          # the older of the two
        self.shop.by_hand("LAMP", 1)
        self.refresh(ONE)
        self.assertEqual(self.rows(ONE, "qty", "finding"), [(1, "Opened")])

    def test_the_rest_of_a_row_gets_a_row_of_its_own(self):
        self.shop.came_back(("LAMP", 3), reason="FAULT")
        self.run_pass()
        self.shop.person(ONE, ("LAMP", {**OFF, "qty": 1}))
        self.refresh(ONE)
        self.assertEqual(sorted(self.rows(ONE, "qty", "return_no", "reason")), [(1, "R-001", "Does not work"), (2, "R-001", "Does not work")])

    def test_the_first_sheet_is_made_within_a_pass_and_a_second_pass_changes_nothing(self):
        self.shop.stock("OLD", 4)
        self.assertEqual(self.run_pass()["made"], 1)
        self.assertEqual(self.run_pass(), {"drafted": 0, "made": 0, "refreshed": 0, "later": 0, "failed": 0})
        self.assertEqual(self.rows(ONE, "qty", "return_no", "here_since"), [(4, "Came in another way, before 24 Dec 2026", None)])
        self.clock.on(days=1)
        self.assertEqual(self.run_pass()["refreshed"], 1)
        self.assertEqual(self.rows(ONE, "return_no"), [("Came in another way, before 24 Dec 2026",)])        # the day it was first listed stays

    def test_the_night_is_after_two_on_the_sites_clock(self):
        self.run_pass()
        self.clock.at = Clock("2026-12-25T01:55:00-05:00").at
        self.assertEqual(self.run_pass()["refreshed"], 0)
        self.clock.on(minutes=10)
        self.assertEqual(self.run_pass()["refreshed"], 1)
        self.assertEqual(self.run_pass()["refreshed"], 0)

    def test_a_store_a_till_sells_from_is_never_listed(self):
        self.shop.till("Back-1", BACK)
        self.shop.stock("SHIRT", 9)
        self.assertEqual(self.run_pass()["made"], 0)

    def test_two_hundred_untouched_rows_the_newest_and_every_touched_one(self):
        for n in range(202):
            self.shop.came_back((f"I{n:03d}", 1), on="2026-11-01")
        self.shop.stock("AGES", 1)
        self.run_pass()
        s = self.shop.sheet(ONE)
        self.assertEqual((len(s["pieces"]), s["more"], s["top_line"]), (200, 3, "200 of 203 rows shown, the newest."))
        self.assertNotIn("AGES", [p["item"] for p in s["pieces"]])          # a piece with no return named is older than any with one
        held = s["pieces"][-1]["item"]
        self.shop.person(ONE, (held, {"note": "ask the vendor"}))
        self.shop.came_back(("TODAY", 1), on="2026-12-24")
        self.assertEqual(self.refresh(ONE), "The list is up to date: 201 pieces. 201 of 204 rows shown.")
        self.assertLessEqual({held, "TODAY"}, {p["item"] for p in s["pieces"]})

    def test_a_draft_that_asks_for_more_than_there_is(self):
        d = self.three_with_one_drafted()
        self.shop.by_hand("JACKET", 3)
        self.refresh(TWO)
        self.assertEqual(self.shop.sheet(TWO)["top_line"], f"Draft {d} asks for 1 Jacket and the store holds none. Take that line off and save, or delete the draft if it has no other, then press Refresh list.")
        self.assertEqual(self.rows(TWO, "item"), [])


    def test_a_piece_back_once_however_often_the_note_on_the_old_sheet_fails(self):
        self.shop.came_back(("JACKET", 3))
        self.run_pass()
        self.shop.person(ONE, ("JACKET", {**OFF, "qty": 1}))
        self.send(ONE)
        self.shop.delete(self.shop.drafts()[0]["name"])

        def no(what):
            if what[:3] == ("update", rgc.SHEET, ONE):
                raise app.TenantError("PUT -> TimeoutError")
        self.shop.fail = no
        for _ in range(3):
            self.refresh(TWO)
        self.assertEqual(sorted(self.rows(TWO, "qty", "finding"), key=str), [(1, "Damaged"), (2, None)])

    def test_a_canceled_entry_of_another_store_is_not_read(self):
        self.three_with_one_drafted()
        self.refresh(TWO)
        asked = [json.loads(c[2])[1] for c in self.shop.calls if c[:2] == ("rows", "Stock Entry") and '["docstatus", "=", 2]' in c[2]]
        self.assertTrue(asked and all(["Stock Entry Detail", "s_warehouse", "=", BACK] in f for f in asked))

    def test_a_returns_store_a_closed_till_once_sold_from(self):
        self.shop.till("Old-1", BACK, disabled=1)
        self.run_pass()
        self.clock.on(days=1)
        self.assertEqual(self.run_pass()["refreshed"], 1)


class Names(Case):
    """Section 9, 5: which return a row names, and why it came back."""

    def named(self, *fields):
        self.run_pass()
        return self.rows(ONE, "item", *(fields or ("qty", "return_no", "reason")))

    def test_two_items_without_a_receipt_each_with_its_own_reason(self):
        self.shop.came_back(("CUP", 1), ("BOWL", 1), mode="Item Return", posted="sale", reason=["SIZE", "FAULT"])
        self.assertEqual(self.named(), [("BOWL", 1, "R-001", "Does not work"), ("CUP", 1, "R-001", "Wrong size")])

    def test_one_reason_for_a_whole_return_with_a_receipt(self):
        self.shop.came_back(("CUP", 1), ("BOWL", 1), reason="SIZE")
        self.assertEqual({r[3] for r in self.named()}, {"Wrong size"})

    def test_two_returns_of_one_item_newest_first_until_the_count(self):
        self.shop.came_back(("CUP", 2), on="2026-12-01")
        self.shop.came_back(("CUP", 1), on="2026-12-20")
        self.shop.by_hand("CUP", 1)
        self.assertEqual(sorted(self.named("qty", "return_no", "here_since")), [("CUP", 1, "R-001", "2026-12-01"), ("CUP", 1, "R-002", "2026-12-20")])

    def test_a_set_is_listed_as_its_parts(self):
        self.shop.came_back({"item": "SET", "qty": 1, "parts": [{"item": "BODY", "qty": 1, "serial": "SN-9"}, {"item": "LENS", "qty": 2}]}, reason="FAULT")
        self.assertEqual(self.named("qty", "return_no", "reason", "serial_or_lot"), [("BODY", 1, "R-001", "Does not work", "SN-9"), ("LENS", 2, "R-001", "Does not work", None)])

    def test_serials_lots_and_both(self):
        self.shop.lot("L1", "2026-12-01")
        self.shop.lot("L2", disabled=1)
        self.shop.came_back({"item": "PHONE", "qty": 2, "serial": "A1\nA2"}, {"item": "MILK", "qty": 3, "lot": "L1"}, {"item": "PUMP", "qty": 1, "serial": "P1", "lot": "L2"})
        self.assertEqual(self.named("qty", "serial_or_lot", "return_no"), [("MILK", 3, "Expired · L1", "R-001"), ("PHONE", 1, "A1", "R-001"), ("PHONE", 1, "A2", "R-001"), ("PUMP", 1, "Recalled · P1 · L2", "R-001")])

    def test_a_line_with_only_a_bundle(self):
        self.shop.stock("PHONE", 1, serial="A1")
        self.shop.lot("L1")
        self.shop.stock("MILK", 2, lot="L1")
        self.shop.came_back({"item": "PHONE", "qty": 1, "bundle": [{"serial_no": "A1", "qty": -1}]}, {"item": "MILK", "qty": 2, "bundle": [{"batch_no": "L1", "qty": -2}]}, stock=False)
        self.assertEqual({r[2] for r in self.named()}, {"R-001"})

    def test_a_weighed_item_and_what_the_site_rounded_as_it_posted(self):
        self.shop.came_back(("CHEESE", 0.345))
        self.shop.stock("CHEESE", 0.005)
        self.assertEqual(self.named("qty", "return_no"), [("CHEESE", 0.35, "R-001")])
        self.assertEqual(self.refresh(ONE), "The list is up to date: 1 piece.")

    def test_three_rounded_weights_and_what_an_earlier_one_left(self):
        for _ in range(3):
            self.shop.came_back(("CHEESE", 0.345))
        self.shop.stock("CHEESE", 0.015)
        self.assertEqual(sorted(self.named("qty", "return_no")), [("CHEESE", 0.345, "R-002"), ("CHEESE", 0.345, "R-003"), ("CHEESE", 0.36, "R-001")])
        self.setUp()
        self.shop.came_back(("CHEESE", 0.344), on="2026-12-20")     # posted as 0.34, and sent on
        self.shop.stock("CHEESE", -0.004)
        self.run_pass()
        self.shop.person(ONE, ("CHEESE", OFF))
        self.send(ONE)
        self.shop.submit()
        self.shop.came_back(("CHEESE", 0.345))
        self.shop.stock("CHEESE", 0.005)
        self.refresh(TWO)
        self.assertEqual(self.rows(TWO, "qty", "return_no"), [(0.35, "R-002")])

    def test_a_set_that_went_back_on_the_shelf_names_nothing_here(self):
        self.shop.came_back({"item": "SET", "qty": 1, "parts": [{"item": "BODY", "qty": 1}]}, stock=False)
        next(r for r in self.shop.t["POS Invoice Item"] if r["item_code"] == "SET")["warehouse"] = MAIN
        self.shop.stock("BODY", 1)
        self.assertEqual(self.named("return_no"), [("BODY", "Came in another way, before 24 Dec 2026")])

    def test_never_named(self):
        for why, more in {"canceled at the till": {"posted": None}, "paid, never handed over": {"handed": False}, "older than 180 days": {"on": "2026-06-01"}}.items():
            with self.subTest(why):
                self.setUp()
                self.shop.came_back(("CUP", 1), **more)
                self.assertEqual(self.named("return_no"), [("CUP", "Came in another way, before 24 Dec 2026")])
        self.setUp()
        self.shop.came_back(("CUP", 1), handed=True)
        self.assertEqual(self.named("return_no"), [("CUP", "R-001")])

    def test_a_serial_that_came_back_twice_names_the_newer_return(self):
        self.shop.came_back({"item": "PHONE", "qty": 1, "serial": "A1"}, on="2026-12-01")
        self.run_pass()
        self.shop.person(ONE, ("A1", SHELF))
        self.send(ONE)
        self.shop.submit()
        self.shop.stock("PHONE", -1, MAIN, serial="A1")
        self.shop.came_back({"item": "PHONE", "qty": 1, "serial": "A1"}, on="2026-12-23")
        self.refresh(TWO)
        self.assertEqual(self.rows(TWO, "serial_no", "return_no"), [("A1", "R-002")])

    def test_a_return_sent_on_is_not_named_twice(self):
        self.shop.came_back(("CUP", 1), on="2026-12-22")
        self.run_pass()
        self.shop.person(ONE, ("CUP", SHELF))
        self.send(ONE)
        self.shop.submit()
        self.shop.stock("CUP", 1)                                   # one more, that no return explains
        self.refresh(TWO)
        self.assertEqual(self.rows(TWO, "return_no"), [("Came in another way, before 24 Dec 2026",)])

    def test_forty_empties_are_one_row_from_27_1_0(self):
        self.shop.item("CRATE", container=1)
        for _ in range(4):
            self.shop.came_back(("CRATE", 10), mode="Item Return", posted="sale")
        self.assertEqual(self.named("qty", "return_no"), [("CRATE", 40, "Returnable container")])


class Late(Case):
    """Section 9, 1: at a chain with a million sales a press has no time to find the returns. The pieces are listed, and the pass names them."""

    def slow(self, on=True):
        def late(what):
            if what[:2] == ("rows", "POS Invoice Item"):
                raise app.TenantError("GET POS Invoice Item -> TimeoutError")
        self.shop.fail = late if on else None

    def test_a_press_lists_and_the_pass_names(self):
        self.run_pass()
        self.shop.came_back(("CUP", 1), ("LAMP", 2), ("FAN", 1), reason="FAULT")
        self.shop.stock("OLD", 1)
        self.slow()
        self.assertEqual(self.refresh(ONE), "The list is up to date: 5 pieces. The return beside 5 of them is added within 5 minutes: reload the page then, before you check them.")
        self.shop.person(ONE, ("LAMP", {**OFF, "qty": 1}))          # worked on before its return is there
        self.assertEqual(self.refresh(ONE), "The list is up to date: 5 pieces. The return beside 5 of them is added within 5 minutes: reload the page then, before you check them.")
        self.slow(False)
        self.assertEqual(self.run_pass()["refreshed"], 1)
        self.assertEqual(sorted(self.rows(ONE, "item", "qty", "return_no", "reason", "outcome"), key=str), sorted([
            ("CUP", 1, "R-001", "Does not work", None), ("FAN", 1, "R-001", "Does not work", None), ("LAMP", 1, "R-001", "Does not work", "Write off"), ("LAMP", 1, "R-001", "Does not work", None),
            ("OLD", 1, "Came in another way, before 24 Dec 2026", None, None)], key=str))
        self.assertEqual(self.run_pass()["refreshed"], 0)

    def test_a_row_worked_on_too_soon_takes_each_of_its_returns(self):
        self.run_pass()
        self.shop.came_back(("CUP", 1), on="2026-12-22", reason="SIZE")
        self.shop.came_back(("CUP", 1), reason="FAULT")
        self.slow()
        self.refresh(ONE)
        self.shop.person(ONE, ("CUP", {"finding": "Opened"}))
        self.slow(False)
        self.run_pass()
        self.assertEqual(sorted(self.rows(ONE, "qty", "return_no", "reason", "finding")), [(1, "R-001", "Wrong size", "Opened"), (1, "R-002", "Does not work", "Opened")])

    def test_a_late_return_does_not_join_goods_that_came_another_way(self):
        self.shop.stock("CUP", 1)
        self.run_pass()
        self.clock.on(days=1)
        self.shop.came_back(("CUP", 1), on="2026-12-25", reason="SIZE")
        self.slow()
        self.refresh(ONE)
        self.slow(False)
        self.run_pass()
        self.assertEqual(sorted(self.rows(ONE, "qty", "return_no")), [(1, "Came in another way, before 24 Dec 2026"), (1, "R-001")])

    def test_sent_on_before_its_return_was_found(self):
        self.run_pass()
        self.shop.came_back(("CUP", 1))
        self.slow()
        self.refresh(ONE)
        self.shop.person(ONE, ("CUP", OFF))
        self.shop.came_back(("LAMP", 1))
        self.assertTrue(self.send(ONE).endswith("The return beside 1 of them is added within 5 minutes: reload the page then, before you check them."))
        self.assertEqual(self.rows(ONE, "return_no", "result"), [(None, "Drafted")])
        self.assertNotIn("5 minutes", self.shop.drafts()[0]["remarks"])

    def test_a_refusal_is_no_delay(self):
        self.run_pass()
        self.shop.came_back(("CUP", 1))

        def no(what):
            if what[:2] == ("rows", "POS Invoice Item"):
                raise app.TenantError("no", 403)
        self.shop.fail = no
        with self.assertRaises(app.TenantError):
            self.refresh(ONE)


class Sending(Case):
    """Section 9, 7."""

    def two(self):
        self.shop.came_back(("CUP", 1), ("LAMP", 1), reason="FAULT")
        self.run_pass()
        self.shop.person(ONE, ("CUP", SHELF), ("LAMP", {**OFF, "note": "cracked"}))

    def test_the_drafts_say_what_moves_and_nothing_is_submitted(self):
        self.two()
        self.send(ONE)
        move, off = self.shop.drafts()
        self.assertEqual((move["stock_entry_type"], move["purpose"], move["company"], move["pp_rgc_sheet"]), ("Material Transfer", "Material Transfer", CO, ONE))
        self.assertEqual({k: move["items"][0].get(k) for k in ("item_code", "qty", "uom", "stock_uom", "conversion_factor", "s_warehouse", "t_warehouse")},
                         {"item_code": "CUP", "qty": 1, "uom": "Nos", "stock_uom": "Nos", "conversion_factor": 1, "s_warehouse": BACK, "t_warehouse": MAIN})
        self.assertEqual((off["stock_entry_type"], off["purpose"], off["items"][0].get("t_warehouse"), off["remarks"]), ("Write-off (damaged)", "Material Issue", None, f"{ONE}\n1 × Lamp: Damaged, R-001"))
        self.assertFalse([k for e in (move, off) for k in (*e, *e["items"][0]) if "rate" in k or "date" in k])
        self.assertEqual((self.shop.drafts(1), self.shop.sheet(ONE)["workflow_state"], self.shop.sheet(ONE).get("checked_move")), ([], rgc.SENT, None))
        self.assertEqual(self.rows(ONE, "item", "result", "draft", "goes_to"), [("CUP", "Drafted", move["name"], MAIN), ("LAMP", "Drafted", off["name"], None)])

    def test_a_second_press_drafts_nothing(self):
        self.two()
        old = self.shop.doc(rgc.SHEET, ONE)
        self.send(ONE)
        self.assertEqual(self.send(ONE), app.ALREADY)
        words, _ = self.svc.send(self.shop, old, app.Clock(8, 5, self.clock))       # this one read the sheet before the other's step
        self.assertEqual((words, len(self.shop.drafts())), ("Cup (row 1): you picked 1 and none is free to send. Clear its outcome. 1 more waits in stock entries not submitted yet.", 2))

    def test_two_presses_that_both_checked(self):
        self.two()
        self.shop.before = lambda: self.send(ONE)
        self.assertEqual(self.send(ONE), app.ALREADY)
        self.assertEqual(len(self.shop.drafts()), 2)
        self.assertEqual(self.one_open(), TWO)

    def test_a_save_while_the_press_works_wins(self):
        self.two()
        self.shop.before = lambda: self.shop.person(ONE)
        self.assertEqual((self.send(ONE), self.shop.drafts(), self.shop.sheet(ONE).get("sent_at")), (app.MEANWHILE, [], None))

    def test_a_save_while_a_refresh_works_wins(self):
        self.two()
        self.shop.before = lambda: self.shop.person(ONE)
        with self.assertRaises(app.TenantError) as e:
            self.refresh(ONE)
        self.assertEqual(e.exception.kind, app.STALE)

    def test_an_answer_lost_while_a_draft_is_made(self):
        """The site made the draft and the answer never came: the rows wait with no Result, and the pass finds it and makes no second."""
        self.two()
        real = self.shop.insert

        def lost(doctype, body, timeout=None):
            got = real(doctype, body, timeout)
            if doctype == "Stock Entry" and body["purpose"] == "Material Issue":
                raise app.TenantError("POST Stock Entry -> TimeoutError")
            return got
        self.shop.insert = lost
        self.assertEqual(self.send(ONE), app.FOLLOWS)
        self.assertEqual((self.rows(ONE, "result"), len(self.shop.t[rgc.SHEET])), ([("Drafted",), (None,)], 1))
        self.shop.insert = real
        self.assertEqual(self.run_pass()["drafted"], 0)             # 30 seconds after: the press's own
        self.clock.on(minutes=11)
        self.assertEqual(self.run_pass()["drafted"], 1)
        self.assertEqual((len(self.shop.drafts()), self.rows(ONE, "result"), self.qty(TWO)), (2, [("Drafted",), ("Drafted",)], 0))
        self.assertEqual(self.run_pass()["drafted"], 0)

    def test_the_pass_leaves_a_press_that_is_still_at_work(self):
        """An insert that lands three minutes late: the pass at two minutes makes none beside it, and at eleven finds it."""
        self.two()
        real, late = self.shop.insert, []

        def slow(doctype, body, timeout=None):
            if doctype == "Stock Entry":
                late.append(body)
                raise app.TenantError("POST Stock Entry -> TimeoutError")
            return real(doctype, body, timeout)
        self.shop.insert = slow
        self.send(ONE)
        self.shop.insert = real
        self.clock.on(minutes=2)
        self.assertEqual(self.run_pass()["drafted"], 0)
        for body in late:
            real("Stock Entry", body)
        self.clock.on(minutes=9)
        self.assertEqual((self.run_pass()["drafted"], len(self.shop.drafts())), (1, 2))

    def test_a_draft_not_made_yet_still_waits_to_leave(self):
        self.two()

        def down(what):
            if what[:2] == ("insert", "Stock Entry"):
                raise app.TenantError("POST Stock Entry -> TimeoutError")
        self.shop.fail = down
        self.assertEqual(self.send(ONE), app.FOLLOWS)
        self.assertEqual((self.shop.drafts(), self.run_pass()["made"]), ([], 0))
        self.clock.on(minutes=11)
        self.run_pass()                                             # the site is still down for stock entries: the store has its list all the same
        self.assertEqual((self.shop.drafts(), self.qty(self.one_open())), ([], 0))
        self.shop.fail = None
        self.run_pass()
        self.assertEqual((len(self.shop.drafts()), self.qty(self.one_open())), (2, 0))

    def test_out_of_time_before_the_new_sheet_the_pass_makes_it(self):
        self.two()

        def down(what):
            if what[:2] == ("insert", rgc.SHEET):
                raise app.TenantError("the press ran out of time")
        self.shop.fail = down
        self.assertEqual(self.send(ONE), app.FOLLOWS)
        self.shop.fail = None
        self.assertEqual(self.run_pass()["made"], 1)
        self.assertEqual((self.one_open(), len(self.shop.drafts())), (TWO, 2))

    def refused(self, words="Expense account is missing for <b>Lamp</b>.<br>Set one."):
        self.two()

        def no(what):
            if what[:2] == ("insert", "Stock Entry") and "Material Issue" in what[2]:
                raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "ValidationError", words)
        self.shop.fail = no
        said = self.send(ONE)
        self.shop.fail = None
        return said

    def test_a_refused_draft_comes_back_with_the_sites_words(self):
        self.assertEqual(self.refused(), "1 stock entry drafted. The write-off was not: Expense account is missing for Lamp. Set one. Its 1 piece is on your new sheet, Returns - DR 2.")
        self.assertEqual(self.rows(TWO, "item", "return_no", "reason", "finding", "note", "outcome", "result", "not_moved_because"),
                         [("LAMP", "R-001", "Does not work", "Damaged", "cracked", None, None, "Expense account is missing for Lamp. Set one.")])
        self.assertEqual(self.rows(ONE, "item", "result"), [("CUP", "Drafted"), ("LAMP", "Not moved")])
        self.refresh(TWO)
        self.assertEqual(self.qty(TWO), 1)
        self.shop.person(TWO, ("LAMP", OFF))                        # put right: the same piece goes on, and its old words go
        self.assertEqual(self.send(TWO), "1 stock entry drafted: 1 written off. Submit it to move the stock. Your new sheet, Returns - DR 3, is empty.")
        self.assertEqual(self.rows(TWO, "result", "not_moved_because"), [("Drafted", None)])

    def test_a_long_refusal_is_cut_to_the_answer(self):
        self.assertTrue(self.refused("word " * 200).endswith("… Its 1 piece is on your new sheet, Returns - DR 2."))

    def test_the_store_last_picked_and_the_tills_own(self):
        self.shop.till("North-1", "North - DR", BACK)
        self.shop.t["Warehouse"].append({"name": "North - DR", "warehouse_name": "North", "company": CO, "is_group": 0, "disabled": 0})
        self.shop.came_back(("CUP", 1), till="North-1")
        self.shop.came_back(("LAMP", 1))
        self.shop.stock("OLD", 1)
        self.run_pass()
        self.shop.person(ONE, ("CUP", SHELF), ("LAMP", {"outcome": rgc.REPAIR, "finding": "Faulty"}))
        self.assertEqual(self.send(ONE), "Row 2: pick the store it goes to.")
        self.shop.sheet(ONE)["pieces"][1]["goes_to"] = FIX
        self.assertIn("1 to North and 1 to Repairs", self.send(ONE))
        self.shop.came_back(("FAN", 1))
        self.refresh(TWO)
        self.shop.person(TWO, ("FAN", {"outcome": rgc.REPAIR, "finding": "Faulty"}))
        self.assertIn("1 to Repairs", self.send(TWO))
        self.shop.person(THREE, ("OLD", SHELF))                     # no return named, and two selling stores name this one
        self.assertEqual(self.send(THREE), "Row 1: pick the store it goes to.")

    def test_a_piece_that_comes_back_forgets_where_it_was_going(self):
        self.shop.came_back(("PHONE", 1))
        self.run_pass()
        self.shop.person(ONE, ("PHONE", SHELF))
        self.send(ONE)
        self.shop.delete(self.shop.drafts()[0]["name"])
        self.refresh(TWO)
        self.assertEqual(self.rows(TWO, "outcome", "goes_to", "return_no"), [(None, None, "R-001")])
        self.shop.person(TWO, ("PHONE", {"outcome": rgc.REPAIR, "finding": "Faulty"}))
        self.assertEqual(self.send(TWO), "Row 1: pick the store it goes to.")

    def test_what_was_typed_on_a_row_nobody_decided_is_on_the_next_sheet(self):
        self.two()
        self.shop.came_back(("FAN", 1), reason="SIZE")
        self.refresh(ONE)
        self.shop.person(ONE, ("FAN", {"finding": "Opened", "note": "ask the vendor"}))
        self.send(ONE)
        self.assertEqual(self.rows(TWO, "item", "finding", "note", "reason"), [("FAN", "Opened", "ask the vendor", "Wrong size")])

    def test_a_like_piece_and_its_note_stay_while_a_draft_is_late(self):
        """The site made the write-off and its answer was lost: counted once as a draft and once as a row with no Result, it would take the other
        jacket off a sheet made now."""
        self.shop.came_back(("JACKET", 2), reason="FAULT")
        self.run_pass()
        self.shop.person(ONE, ("JACKET", {**OFF, "qty": 1}))
        self.refresh(ONE)
        self.shop.person(ONE, ("JACKET", {"note": "box torn, ask the buyer"}))
        real = self.shop.insert

        def lost(doctype, body, timeout=None):
            got = real(doctype, body, timeout)
            if doctype == "Stock Entry":
                raise app.TenantError("POST Stock Entry -> TimeoutError")
            return got
        self.shop.insert = lost
        self.assertEqual(self.send(ONE), app.FOLLOWS)
        self.shop.insert = real
        self.assertEqual(self.run_pass()["made"], 0)
        self.clock.on(minutes=11)
        self.run_pass()
        self.assertEqual((self.rows(TWO, "item", "qty", "note"), len(self.shop.drafts())), ([("JACKET", 1, "box torn, ask the buyer")], 1))

    def test_an_entry_a_person_added_to_the_sheet_is_not_the_apps(self):
        """The + beside Stock Entry on the sheet makes one that names it."""
        self.shop.came_back(("CUP", 3), ("LAMP", 1))
        self.run_pass()
        self.shop.t["Stock Entry"].append({"name": "STE-HAND", "owner": "mia@shop.example", "docstatus": 0, "creation": "2026", "stock_entry_type": rgc.TRANSFER, "pp_rgc_sheet": ONE,
                                           "items": [{"item_code": "LAMP", "transfer_qty": 1, "s_warehouse": BACK, "t_warehouse": MAIN}]})
        self.shop.person(ONE, ("CUP", SHELF))
        self.assertIn("1 stock entry drafted: 3 to Main store.", self.send(ONE))
        self.assertEqual([[i["item_code"] for i in e["items"]] for e in self.shop.drafts()], [["LAMP"], ["CUP"]])
        self.assertEqual(self.qty(TWO), 0)

    def test_a_second_sheet_while_the_first_ones_draft_is_late(self):
        self.shop.came_back(("CUP", 2))
        self.run_pass()
        self.shop.person(ONE, ("CUP", {**SHELF, "qty": 1}))

        def down(what):
            if what[:2] == ("insert", "Stock Entry"):
                raise app.TenantError("timeout")
        self.shop.fail = down
        self.send(ONE)
        self.clock.on(minutes=11)
        self.run_pass()
        self.shop.fail = None
        two = self.one_open()
        self.assertEqual(self.qty(two), 1)
        self.shop.person(two, ("CUP", {**SHELF, "qty": 2}))
        self.assertIn("you picked 2 and only 1 is free to send. Lower to 1", self.send(two))

    def test_the_store_picked_last_of_two(self):
        for n, to in enumerate((FIX, OUTBOUND, None), 1):
            self.shop.came_back(("FAN", 1))
            self.run_pass()
            self.refresh(f"{BACK} {n}")
            self.shop.person(f"{BACK} {n}", ("FAN", {"outcome": rgc.REPAIR, "finding": "Faulty", "goes_to": to}))
            said = self.send(f"{BACK} {n}")
        self.assertIn("1 to Supplier returns", said)

    def test_a_piece_with_no_return_goes_to_the_one_selling_store(self):
        self.shop.stock("OLD", 1)
        self.run_pass()
        self.shop.person(ONE, ("OLD", SHELF))
        self.assertIn("1 to Main store", self.send(ONE))


class RetailersSteps(Case):
    """Section 9, 8: a step of the retailer's own, before and after the app's."""

    def setUp(self):
        super().setUp()
        self.shop.flow = [{"state": rgc.OPEN, "next_state": CHECKED, "allowed": rgc.CHECKER}, {"state": CHECKED, "next_state": rgc.OPEN, "allowed": "Stock Manager"},
                          {**self.shop.flow[0], "state": CHECKED}, {"state": rgc.SENT, "next_state": "Filed", "allowed": "Stock Manager"}]
        self.shop.came_back(("CUP", 1), ("LAMP", 2))
        self.run_pass()
        self.shop.person(ONE, ("CUP", SHELF), ("LAMP", {**OFF, "qty": 1}))

    def test_through_the_step_and_to_the_end(self):
        self.assertEqual((self.send(ONE), self.shop.drafts(), self.shop.sheet(ONE).get("checked_move")), (app.OWN_STEP, [], None))
        self.shop.step(ONE, CHECKED, rgc.CHECKER)
        self.assertEqual(self.refresh(ONE), "This sheet is at Manager checked. Have it sent back to Open, under Actions, then press Refresh list. New returns are listed once it is sent on.")
        was = json.dumps(self.shop.sheet(ONE), sort_keys=True)
        self.shop.came_back(("FAN", 1))
        self.clock.on(days=1)
        self.assertEqual(self.run_pass(), {"drafted": 0, "made": 0, "refreshed": 0, "later": 0, "failed": 0})
        self.assertEqual(json.dumps(self.shop.sheet(ONE), sort_keys=True), was)
        self.assertEqual(self.send(ONE), "2 stock entries drafted: 1 to Main store and 1 written off. Submit them to move the stock. 2 pieces are on your new sheet, Returns - DR 2.")
        self.shop.step(ONE, "Filed", "Stock Manager")
        self.clock.on(minutes=20)
        self.assertEqual(self.run_pass()["made"], 0)
        self.assertEqual((self.send(ONE), self.refresh(ONE), len(self.shop.drafts()), self.one_open()), (app.ALREADY, app.ALREADY, 2, TWO))
        self.shop.delete(self.rows(ONE, "draft")[0][0])             # a draft deleted once the sheet is filed: the piece comes back
        self.refresh(TWO)
        self.assertEqual((self.qty(TWO), self.shop.sheet(ONE)["workflow_state"]), (3, "Filed"))

    def test_a_row_that_cannot_go_is_sent_back_to_open(self):
        self.shop.step(ONE, CHECKED, rgc.CHECKER)
        self.shop.by_hand("LAMP", 2)
        self.assertEqual(self.send(ONE), "Lamp (row 2): you picked 1 and none is free to send. Clear its outcome. Have the sheet sent back to Open to change it.")
        self.shop.step(ONE, rgc.OPEN, "Stock Manager")
        self.assertEqual(self.refresh(ONE), "The list is up to date: 2 pieces.")

    def test_drafts_a_press_left_are_made_whatever_the_state(self):
        self.shop.step(ONE, CHECKED, rgc.CHECKER)

        def down(what):
            if what[:2] == ("insert", "Stock Entry"):
                raise app.TenantError("timeout")
        self.shop.fail = down
        self.send(ONE)
        self.shop.fail = None
        self.shop.step(ONE, "Filed", "Stock Manager")
        self.clock.on(minutes=11)
        self.assertEqual((self.run_pass()["drafted"], len(self.shop.drafts())), (1, 2))

    def test_a_second_step_before_sent_on(self):
        self.shop.step(ONE, CHECKED, rgc.CHECKER)
        self.shop.flow.pop(2)
        self.assertEqual(self.send(ONE), app.OTHER_STEP.format(CHECKED))

    def test_nobody_but_the_apps_user_takes_the_step(self):
        self.shop.step(ONE, CHECKED, rgc.CHECKER)
        self.shop.sheet(ONE)["checked_move"] = rgc.MOVE
        with self.assertRaises(app.TenantError):                    # the Administrator holds every role, and was the last saver
            self.shop.step(ONE, rgc.SENT, rgc.INTEGRATION)


class Refusals(Case):
    """Section 9, 10: one case a sentence, and nothing written."""

    def setUp(self):
        super().setUp()
        self.shop.lot("A12", "2026-12-20")
        self.shop.lot("B7", disabled=1)
        self.shop.item("JACKET", "Blue jacket M")
        self.shop.came_back(("JACKET", 2), on="2026-12-22")
        self.shop.came_back(("JACKET", 1), {"item": "MILK", "qty": 1, "lot": "A12"}, {"item": "PILLS", "qty": 1, "lot": "B7"}, {"item": "PHONE", "qty": 1, "serial": "A1"})
        self.run_pass()             # 1 Blue jacket M ×2 (R-001), 2 ×1 (R-002), 3 Milk, 4 Phone, 5 Pills

    def no(self, words, *typed):
        self.shop.person(ONE, *typed)
        was, calls = json.dumps(self.shop.t, sort_keys=True), len(self.shop.calls)
        self.assertEqual(self.send(ONE), words)
        self.assertEqual((json.dumps(self.shop.t, sort_keys=True), [c for c in self.shop.calls[calls:] if c[0] in ("insert", "update")]), (was, []))

    def test_nothing_decided(self):
        self.no("Pick an outcome for at least one piece.", (3, {"finding": "Opened"}))

    def test_more_than_there_is(self):
        self.shop.by_hand("JACKET", 1)
        self.no("Blue jacket M (rows 1 and 2): you picked 3 and only 2 are free to send. Lower to 2, then press Send on again.", (1, SHELF), (2, SHELF))

    def test_none_left_and_some_in_drafts(self):
        self.shop.person(ONE, (1, SHELF))
        self.send(ONE)
        self.shop.person(TWO, ("JACKET", SHELF))
        self.shop.by_hand("JACKET", 1)
        self.assertEqual(self.send(TWO), "Blue jacket M (row 1): you picked 1 and none is free to send. Clear its outcome. 2 more wait in stock entries not submitted yet.")

    def test_no_finding(self):
        self.no("Row 3: say what you found.", (3, {"outcome": rgc.WRITE_OFF}))

    def test_no_store(self):
        self.no("Row 4: pick the store it goes to.", (4, {"outcome": rgc.SUPPLIER, "finding": "Faulty"}))

    def test_a_store_that_cannot_take_it(self):
        for to in ("Other - OC", BACK, "All - DR", "Closed - DR"):
            self.shop.sheet(ONE)["pieces"][3].pop("outcome", None)
            self.no(f"Row 4: pick a store of {CO}, other than this one.", (4, {**FIXED, "goes_to": to}))

    def test_a_row_added_by_hand(self):
        self.shop.sheet(ONE)["pieces"].append({"name": "x", "idx": 6, "qty": 1, "outcome": rgc.SHELF})
        self.no("Row 6 names no item. Remove it: the list follows the stock the store holds.")

    def test_nothing_of_it(self):
        self.no("Row 4: type how many, or clear its outcome.", (4, {**OFF, "qty": 0}))

    def test_an_expired_lot(self):
        words = "Row 3: lot A12 has expired. Write it off, or pick a store ticked Is Rejected Warehouse."
        self.no(words, (3, SHELF))
        self.shop.sheet(ONE)["pieces"][2].update(outcome=None)
        self.no(words, (3, FIXED))
        for typed, settings in ((SUP, {}), (OFF, {}), (FIXED, {"Stock Settings": {"custom_expired_batch_outward": "Warn"}}), (FIXED, {"Stock Settings": {"custom_expired_batch_outward": "Allow"}}),
                                (FIXED, {"Retail Setting": {"allow_selling_expired_batch": 1}})):
            with self.subTest(typed["outcome"], **settings):
                self.setUp()
                self.shop.settings.update(settings)
                self.shop.person(ONE, (3, typed))
                self.assertIn("1 stock entry drafted", self.send(ONE))
        self.setUp()
        self.shop.settings["Stock Settings"] = {"custom_expired_batch_outward": "Block"}
        self.no(words, (3, FIXED))

    def test_a_recalled_lot_not_even_written_off(self):
        self.no("Row 5: lot B7 is recalled and can't be sent on from here. Clear its outcome.", (5, OFF))

    def test_the_settings_are_read_for_an_expired_lot_only(self):
        self.shop.person(ONE, (1, SHELF))
        self.send(ONE)
        self.assertFalse([c for c in self.shop.calls if c[:2] in (("doc", "Stock Settings"), ("doc", "Retail Setting"))])


class Release26(Case):
    """Customers' release 26.12.0: no tick on the till or the item, and no sentence about one."""
    release = 26

    def test_a_field_the_release_lacks_is_asked_for_once(self):
        self.shop.stock("CUP", 1)
        for _ in range(3):
            self.run_pass()
            self.refresh(ONE)
        self.assertEqual(len([c for c in self.shop.calls if c[1] == "POS Profile" and "not_for_sale" in c[2]]), 1)
        self.clock.on(hours=2)                                      # an update may have come since
        self.run_pass()
        self.assertEqual(len([c for c in self.shop.calls if c[1] == "POS Profile" and "not_for_sale" in c[2]]), 2)

    def test_both_presses_and_the_pass_without_the_new_fields(self):
        self.shop.item("CRATE", container=1)
        self.shop.came_back(("CRATE", 2))
        self.run_pass()
        self.assertEqual((self.shop.sheet(ONE)["top_line"], self.rows(ONE, "return_no")), ("", [("R-001",)]))
        self.shop.person(ONE, ("CRATE", SHELF))
        self.assertIn("2 to Main store", self.send(ONE))


class Release27(Case):
    def test_the_sheet_says_which_returns_come(self):
        said = "Only returns the cashier marks Not for sale come here. To check every return, tick Every return starts as Not for sale on the till's POS Profile."
        self.shop.t["POS Profile"][0]["custom_mpos_returns_not_for_sale"] = 0
        self.run_pass()
        self.assertEqual(self.shop.sheet(ONE)["top_line"], said)
        self.shop.t["POS Profile"][0]["custom_mpos_returns_not_for_sale"] = 1
        self.refresh(ONE)
        self.assertEqual(self.shop.sheet(ONE)["top_line"], "")


class Arrives(Case):
    """Section 9, 11: every read names its fields, and none asks for a customer, a price or a cost."""

    def test_no_customer_no_cost_and_no_whole_record(self):
        self.shop.lot("L1")
        self.shop.came_back(("CUP", 1), {"item": "PHONE", "qty": 1, "serial": "A1"}, {"item": "MILK", "qty": 1, "lot": "L1"}, reason="SIZE")
        self.run_pass()
        self.shop.person(ONE, ("CUP", SHELF), ("A1", OFF))
        self.send(ONE)
        self.shop.submit()
        self.refresh(TWO)
        asked = " ".join(c[2] for c in self.shop.calls if c[0] == "rows").lower()
        self.assertEqual([w for w in ("customer", "rate", "amount", "cost", "valuation", "total", "comment", "supplier", '"*"') if w in asked.replace("supplier returns", "").replace("back to supplier", "")], [])
        self.assertEqual({c[1] for c in self.shop.calls if c[0] == "doc"}, {rgc.SHEET, "System Settings"})      # the stand-in refuses any other

    def test_the_press_over_http(self):
        import base64
        import hashlib
        import hmac
        self.shop.came_back(("CUP", 1))
        self.run_pass()
        body = json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": "mia@shop.example", "records": [{"doctype": rgc.SHEET, "name": ONE}]}}).encode()

        def call(path, secret, raw=body, **more):
            ts = str(int(__import__("time").time()))
            sig = base64.b64encode(hmac.new(secret, ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
            code, out, _ = self.svc.handle("POST", path, {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig, **more}, raw)
            return code, json.loads(out)
        self.assertEqual(call("/rgc/refresh", b"r")[1]["message"]["body"], "The list is up to date: 1 piece.")
        self.assertEqual(call("/rgc/send", b"x")[1]["message"]["body"], "Pick an outcome for at least one piece.")
        self.assertEqual((call("/rgc/send", b"r")[0], call("/rgc/refresh", b"x")[0]), (401, 401))               # a button's secret opens that button only
        self.assertEqual(call("/rgc/send", b"x", **{"X-iVendNext-Test": "1"}), (200, {"test": "ok", "point": "send"}))
        self.assertEqual((call("/rgc/send", b"x", b"{}")[0], call("/rgc/other", b"x")[0]), (400, 404))

        def refuse(what):
            raise app.TenantError("no", 403)
        self.shop.fail = refuse
        self.assertIn("app's user and its role", call("/rgc/send", b"x")[1]["message"]["body"])


class Wire(unittest.TestCase):
    """The calls themselves, as they leave for the site: the stand-in takes the service's place for them everywhere else."""

    def setUp(self):
        self.door, self.sent = app.Tenant("https://shop.example", "k", "s"), []

        def sent(method, url, what, body, ctype, timeout):
            self.sent.append((method, url, json.loads(body) if body else None))
            return {"data": [], "message": [{"batch_no": "L1", "qty": 1}]}
        self.door._open = sent

    def test_the_lot_read_asks_for_expired_and_recalled_lots_too(self):
        self.assertEqual(self.door.lots(BACK), [{"batch_no": "L1", "qty": 1}])
        self.assertEqual(self.sent, [("POST", "https://shop.example/api/method/ivendnext_mpos.api.v1.get_batch_qty", {"warehouse": BACK, "for_stock_levels": 1})])

    def test_a_tables_rows_are_read_through_their_record_and_all_of_them(self):
        self.door.rows("POS Invoice Item", ["name"], [["item_code", "in", ["CUP"]]], parent="POS Invoice")
        self.assertIn("parent=POS+Invoice", self.sent[0][1])
        self.assertIn("limit_page_length=0", self.sent[0][1])

    def test_the_sites_words_on_a_refusal(self):
        body = json.dumps({"exc_type": "ValidationError", "_server_messages": json.dumps([json.dumps({"message": "Set an <b>Expense Account</b>."})])}).encode()
        kind, words = app._said(body)
        self.assertEqual((kind, rgc.plain(words)), ("ValidationError", "Set an Expense Account."))
        self.assertEqual(app._said(b"<html>"), ("", ""))


class Connection(unittest.TestCase):
    """The calls over a real socket: one connection for a press's reads one after another, and nothing sent twice that may have been done."""

    def setUp(self):
        test = self
        self.opened, self.asked, self.drop, self.code = [], [], False, 200

        class Site(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                super().setup()
                test.opened.append(self.client_address)

            def _answer(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                test.asked.append(self.command)
                if test.drop:                               # it worked, and hung up before it answered
                    test.drop, self.close_connection = False, True
                    return
                body = b'{"data": [], "exc_type": "ValidationError"}'
                self.send_response(test.code)
                self.send_header("Location", "https://elsewhere.example/")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            do_GET = do_POST = do_PUT = _answer

            def log_message(self, *a):
                pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.door = app.Tenant(f"http://127.0.0.1:{self.server.server_port}", "k", "s", 5)

    def tearDown(self):
        for c in self.door._idle:
            c.close()
        self.server.shutdown()
        self.server.server_close()

    def test_reads_one_after_another_take_one_connection(self):
        for _ in range(5):
            self.door.rows("Bin", ["name"], [])
        self.assertEqual((len(self.opened), len(self.asked)), (1, 5))

    def test_a_read_the_site_hung_up_on_is_asked_again(self):
        self.door.rows("Bin", ["name"], [])
        self.drop = True
        self.assertEqual((self.door.rows("Bin", ["name"], []), len(self.asked)), ([], 3))

    def test_a_write_is_never_sent_twice(self):
        self.door.rows("Bin", ["name"], [])
        self.drop = True
        with self.assertRaises(app.TenantError) as e:
            self.door.insert("Stock Entry", {})
        self.assertEqual((self.asked, e.exception.said_no), (["GET", "POST"], False))

    def test_a_redirect_is_a_refusal(self):
        self.code = 302
        with self.assertRaises(app.TenantError) as e:
            self.door.rows("Bin", ["name"], [])
        self.assertEqual((e.exception.code, len(self.asked)), (302, 1))


class Pass(Case):
    def test_one_store_the_site_refuses_does_not_stop_the_others(self):
        self.shop.till("Two-1", MAIN, "Annex - DR")

        def no(what):
            if what[:2] == ("insert", rgc.SHEET) and "Annex" in what[2]:
                raise app.TenantError("refused", 417, "ValidationError")
        self.shop.fail = no
        self.assertEqual({k: v for k, v in self.run_pass().items() if v}, {"made": 1, "failed": 1})

    def test_a_pass_out_of_time_leaves_the_rest_for_the_next(self):
        self.assertEqual(self.svc.pass_site(self.shop, "shop.example", self.clock() - 1)["later"], 1)

    def test_a_sheet_made_by_another_job_first_is_left(self):
        self.shop.stock("CUP", 1)
        real = self.shop.insert

        def raced(doctype, body, timeout=None):
            self.shop.insert = real
            real(doctype, body)
            return real(doctype, body)
        self.shop.insert = raced
        self.assertEqual({k: v for k, v in self.run_pass().items() if v}, {})
        self.assertEqual(self.one_open(), ONE)

    def test_the_apps_user_is_the_last_saver(self):
        self.run_pass()
        self.assertEqual(self.shop.sheet(ONE)["modified_by"], APP_USER)


if __name__ == "__main__":
    unittest.main()
