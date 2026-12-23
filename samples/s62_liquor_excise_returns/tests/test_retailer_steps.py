"""The change test (S62 1.3): the retailer changes the return's workflow as an administrator does in its form, and every
figure stays the unchanged workflow's.

(a) another role on a person's step (*Drop*); (b) *Area manager checked* before *Filed*, the app's own row to *Filed* moved to
start there; (c) *Accepted* after *Filed*. ``shop()`` is Store A's October (test_service.py), worked out by hand there in
``WANT``; a gin bottle is 0.700 litres, 0.280 of pure alcohol.

    python3 -m unittest discover -s samples/s62_liquor_excise_returns/tests -p 'test_*.py'
"""

import unittest

import test_service as T  # noqa: F401  (sets the paths)
import app
import exr

NAME, CHECKED, ACCEPTED, AREA = T.NAME, "Area manager checked", "Accepted by the authority", "Area Manager"
STOCK, BOSS = "stock@shop.example", "boss@shop.example"


class Steps(unittest.TestCase):
    def setUp(self):
        self.s = T.shop()
        self.svc = app.Service(T.CONF, self.s)

    # the guide's clicks
    def before(self, move=True):
        if move:
            next(t for t in self.s.flow if t["action"] == "File")["state"] = CHECKED
        self.s.flow += [{"state": exr.DRAFT, "action": "Approve", "next_state": CHECKED, "allowed": AREA,
                         "when": lambda r: r.get("worked_out_at")},
                        {"state": CHECKED, "action": "Reject", "next_state": exr.DRAFT, "allowed": AREA}]

    def after(self):
        self.s.flow.append({"state": exr.FILED, "action": "Review", "next_state": ACCEPTED, "allowed": AREA})

    def press(self, sub="file", name=NAME, user=BOSS):
        raw = T.body(name, user=user)
        code, out = self.svc.handle("POST", f"/exr/{sub}", T.signed(raw, T.CONF[f"PP_{sub.upper()}_SECRET"]), raw)
        self.assertEqual(code, 200, out)
        self.assertLessEqual(len(out["message"]["body"]), exr.MOST)
        return out["message"]["body"]

    def ret(self, name=NAME):
        return self.s.returns[name]

    def spirits(self, movement, name=NAME):
        return next((r["units"], r["volume"], r["pure_alcohol"]) for r in self.ret(name)["lines"]
                    if (r["duty_class"], r["movement"]) == ("Spirits", movement))

    def waits(self, name=NAME):
        """Worked out by the back office and checked by the area manager."""
        self.press("work", name, STOCK)
        self.s.person(name, "Approve", AREA)

    def as_ever(self):
        """The same October on the unchanged workflow: the lines and the summary that every filed return here must equal."""
        s = T.shop()
        svc = app.Service(T.CONF, s)
        for sub in ("work", "file"):
            raw = T.body(user=BOSS)
            svc.handle("POST", f"/exr/{sub}", T.signed(raw, T.CONF[f"PP_{sub.upper()}_SECRET"]), raw)
        self.assertEqual(s.returns[NAME]["workflow_state"], exr.FILED)
        return s.returns[NAME]["lines"], s.returns[NAME]["summary"]

    def test_a_another_role_on_drop_changes_nothing_else(self):
        next(t for t in self.s.flow if t["action"] == "Drop")["allowed"] = AREA
        self.press("work", user=STOCK)
        self.assertTrue(self.press().startswith("Checked: "))
        self.assertEqual((self.ret()["lines"], self.ret()["summary"]), self.as_ever())

    def test_b1_the_button_files_from_the_retailers_step_and_not_before_it(self):
        self.before()
        self.press("work", user=STOCK)
        self.assertEqual(self.press(), app.OWN_STEPS)
        self.assertEqual((self.ret()["workflow_state"], self.ret()["checked_move"], self.ret().get("finished_as")), (exr.DRAFT, None, None))
        self.s.person(NAME, "Approve", AREA)
        self.assertTrue(self.press().startswith(f"Checked: {NAME} still matches the stock records. It is now Filed and locked."))
        self.assertEqual((self.ret()["workflow_state"], self.ret()["checked_move"], self.ret()["finished_as"]), (exr.FILED, None, "Filed"))
        self.assertEqual((self.ret()["lines"], self.ret()["summary"]), self.as_ever())

    def test_b2_at_the_retailers_step_the_press_writes_no_figure_and_leaves_who_worked_it_out(self):
        self.before()
        self.waits()
        n = len(self.s.writes)
        self.press()
        self.assertEqual([sorted(b) for _, _, b in self.s.writes[n:]], [["checked_move"], ["checked_move", "finished_as", "workflow_state"]])
        self.assertEqual(self.ret()["worked_out_by"], STOCK)

    def test_b2b_an_authoritys_code_filled_in_while_it_waits_is_on_the_filed_return(self):
        self.before()
        self.waits()
        next(c for c in self.s.classes if c["name"] == "Beer")["return_code"] = "B1"
        self.assertTrue(self.press().startswith("Checked: "))
        lines, summary = self.as_ever()
        self.assertEqual({r["return_code"] for r in self.ret()["lines"] if r["duty_class"] == "Beer"}, {"B1"})
        self.assertEqual(([dict(r, return_code="") for r in self.ret()["lines"]], self.ret()["summary"], self.ret()["worked_out_by"]),
                         ([dict(r, return_code="") for r in lines], summary, STOCK))

    def test_b3_a_late_receipt_while_it_waits_holds_the_filing_until_it_is_checked_again(self):
        self.before()
        self.waits()
        self.s.move("GIN", "2026-10-30 10:00:00", "Purchase Receipt", "PR-LATE", 6)       # 12 bottles received become 18
        n = len(self.s.writes)
        for _ in (1, 2):
            said = self.press()
            self.assertTrue(said.startswith("Not filed: the figures changed since they were checked. Have the return sent back to Draft"), said)
            self.assertIn("Spirits, Received from suppliers: 12.600 litres, it was 8.400", said)
        self.assertEqual((len(self.s.writes), self.ret()["workflow_state"], self.spirits("Received from suppliers")), (n, CHECKED, (12.0, 8.4, 3.36)))
        self.assertIn(f"This return is at {CHECKED}. To work it out again, have it sent back to Draft first", self.press("work"))
        self.assertEqual(len(self.s.writes), n)
        self.s.person(NAME, "Reject", AREA)
        self.press("work", user=STOCK)
        self.assertEqual(self.spirits("Received from suppliers"), (18.0, 12.6, 5.04))
        self.assertEqual(self.press(), app.OWN_STEPS)                                       # nobody goes round the check
        self.s.person(NAME, "Approve", AREA)
        self.assertTrue(self.press().startswith("Checked: "))
        self.assertEqual((self.ret()["workflow_state"], self.spirits("Received from suppliers")), (exr.FILED, (18.0, 12.6, 5.04)))

    def test_b4_a_sale_rung_while_it_waits_counts_in_its_own_period_alone(self):
        self.before()
        self.waits()
        self.s.move("GIN", "2026-11-02 21:00:00", "Sales Invoice", "SINV-N", -3)           # November's
        self.assertTrue(self.press().startswith("Checked: "))
        self.assertEqual((self.ret()["lines"], self.ret()["summary"]), self.as_ever())

    def test_b5_filed_twice_from_the_retailers_step(self):
        self.before()
        self.waits()
        self.press()
        n = len(self.s.writes)
        self.assertEqual(self.press(), app.NOT_DRAFT_FILE)
        self.assertEqual(len(self.s.writes), n)

    def test_b6_a_double_click_at_the_retailers_step_files_once(self):
        self.before()
        self.waits()

        def second(name, body):
            self.s.before_write = None
            self.svc = app.Service(T.CONF, self.s)
            self.press()
        self.s.before_write = second
        self.assertEqual(self.press(), app.TWICE)
        self.assertEqual(sum(b.get("workflow_state") == exr.FILED for _, _, b in self.s.writes), 1)

    def test_b7_never_worked_out_it_is_not_filed_whatever_the_retailer_let_through(self):
        self.before()
        self.ret()["workflow_state"] = CHECKED                       # their row had no condition
        self.assertEqual(self.press(), app.WAITS_EMPTY.format(CHECKED))
        self.assertEqual((self.ret()["lines"], self.ret()["workflow_state"]), ([], CHECKED))

    def test_b8_the_next_period_and_another_store_while_one_waits(self):
        self.before()
        self.waits()
        self.s.ret("NOV", start="2026-11-01", end="2026-11-30")
        self.s.ret("OTHER", store="Store B")
        for name in ("NOV", "OTHER"):
            self.waits(name)
            self.assertTrue(self.press(name=name).startswith("Checked: "))
        self.assertEqual(self.spirits("Opening stock", "NOV"), self.spirits("Closing stock"))    # 37 units, 26.000 litres
        self.assertEqual(self.spirits("Closing stock"), (37.0, 26.0, 10.1))
        self.assertEqual(self.ret()["workflow_state"], CHECKED)
        self.press()
        self.assertEqual((self.ret()["lines"], self.ret()["summary"]), self.as_ever())

    def test_b9_a_closing_that_posts_with_nothing_of_the_app_leaves_no_not_final_on_the_filed_return(self):
        self.before()
        self.s.closing("CLO-1", "Failed")
        self.waits()
        self.assertTrue(self.press().startswith("Not filed: till closing CLO-1"))
        self.assertEqual(self.ret()["workflow_state"], CHECKED)
        self.s.closings[0]["status"] = "Submitted"
        self.assertTrue(self.press().startswith("Checked: "))
        self.assertEqual((self.ret()["lines"], self.ret()["summary"]), self.as_ever())

    def test_b10_the_apps_row_left_out_of_the_retailers_step_is_said(self):
        self.before(move=False)
        self.waits()
        self.assertEqual(self.press(), app.NO_WAY.format(CHECKED))
        self.assertEqual((self.ret()["workflow_state"], self.ret()["checked_move"]), (CHECKED, None))

    def test_b10b_two_checks_and_the_file_row_at_the_second(self):
        """A press one step early names no fault of the workflow: the second check is never talked away."""
        finance = "Checked by finance"
        self.before()
        next(t for t in self.s.flow if t["action"] == "File")["state"] = finance
        self.s.flow.append({"state": CHECKED, "action": "Approve", "next_state": finance, "allowed": "Finance"})
        self.waits()
        said = self.press()
        self.assertIn("If your workflow has another step before Filed, have it taken under Actions, then press Check and file again", said)
        self.assertEqual(self.ret()["workflow_state"], CHECKED)
        self.s.person(NAME, "Approve", "Finance")
        self.assertTrue(self.press().startswith("Checked: "))
        self.assertEqual((self.ret()["lines"], self.ret()["summary"]), self.as_ever())

    def test_b10c_long_figures_at_the_retailers_step_are_said_whole(self):
        """Nothing is written there, so the answer is the one place that shows them; an item with no strength takes no room."""
        self.before()
        next(i for i in self.s.items if i["name"] == "GIN")[T.ITEM + "ml"] = 700000
        self.waits()
        self.s.move("GIN", "2026-10-30 10:00:00", "Purchase Receipt", "PR-LATE", 100)
        self.assertIn("Spirits, Received from suppliers: 78,400.000 litres, it was 8,400.000; "
                      "Spirits, Closing stock: 84,012.000 litres, it was 14,012.000.", self.press())

    def test_b11_a_row_left_at_draft_still_files_a_draft(self):
        """The limit the guide states: the site allows a row that is there, and the service may not read the workflow."""
        self.before(move=False)
        self.press("work", user=STOCK)
        self.assertTrue(self.press().startswith("Checked: "))

    def test_c1_moved_on_after_filed_it_stays_filed(self):
        self.after()
        self.press("work", user=STOCK)
        self.press()
        self.s.person(NAME, "Review", AREA)
        self.s.move("GIN", "2026-10-30 10:00:00", "Purchase Receipt", "PR-LATE", 6)
        n = len(self.s.writes)
        self.assertEqual((self.press(), self.press("work")), (app.NOT_DRAFT_FILE, app.NOT_DRAFT))
        self.assertEqual((len(self.s.writes), self.ret()["workflow_state"], self.ret()["finished_as"]), (n, ACCEPTED, "Filed"))
        self.assertEqual((self.ret()["lines"], self.ret()["summary"]), self.as_ever())

    def test_c2_both_steps_and_the_next_return(self):
        self.before()
        self.after()
        self.waits()
        self.press()
        self.s.person(NAME, "Review", AREA)
        self.s.ret("NOV", start="2026-11-01", end="2026-11-30")
        self.waits("NOV")
        self.assertTrue(self.press(name="NOV").startswith("Checked: "))
        self.assertEqual(self.spirits("Opening stock", "NOV"), (37.0, 26.0, 10.1))

    def test_d_a_site_not_updated_files_as_before(self):
        self.s.updated = False
        self.press("work", user=STOCK)
        self.assertTrue(self.press().startswith("Checked: "))
        self.assertEqual(self.ret()["workflow_state"], exr.FILED)
        self.assertNotIn(exr.MARK, self.ret())
        self.assertEqual((self.ret()["lines"], self.ret()["summary"]), self.as_ever())


if __name__ == "__main__":
    unittest.main()
