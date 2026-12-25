"""S75 0.4.0: what was decided gets done. A cancelled step's item comes off its draft; a transfer is owned by whoever approved
it; a note reaches the step; a step is late the day after its date; a review counts its open steps; a line that is no transfer
any more names no store; a site not updated yet gets what it has a place for.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_service import BOSS, NOW, Shop, ags, app  # noqa: E402

DUE = "2026-12-30"


def line(name, item, treatment, qty, to=None, **more):
    return dict({"name": name, "item": item, "treatment": treatment, "qty": qty, "to_store": to, "act_by": DUE}, **more)


class Followed(unittest.TestCase):
    version = True

    def setUp(self):
        self.shop = Shop(new=self.version)
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop, now=lambda: NOW)
        self.shop.bins.update({(i, "Store A"): 50 for i in ("SAW", "BOX", "NUT", "TAPE", "PEN")})
        self.shop.all(ags.REVIEW)["AGS-1"] = {
            "name": "AGS-1", "store": "Store A", "owner": "app@integration", "modified_by": BOSS, "modified": "2025-12-01", "workflow_state": ags.R_APPROVED, "finished_as": ags.APPROVED,
            "actions_made": 0, "currency": "USD", "lines": [
                line("l1", "SAW", ags.TRANSFER, 2, "Store B"), line("l2", "BOX", ags.TRANSFER, 3, "Store B"), line("l3", "NUT", ags.TRANSFER, 4, "Store B"),
                line("l4", "TAPE", ags.MARK_DOWN, 5, note="40 percent off, to <$3>"), line("l5", "PEN", ags.WRITE_OFF, 6)]}
        self.svc.pass_site(self.shop)

    def act(self, item):
        return next(a for a in self.shop.all(ags.ACTION).values() if a["item"] == item)

    def draft(self, name):
        return self.shop.all("Stock Entry")[name]

    def rows(self, name):
        return [(r["item_code"], r["qty"]) for r in self.draft(name)["items"]]

    def cancel(self, *items):
        for i in items:
            self.shop.person(ags.ACTION, self.act(i)["name"], ags.A_CANCELLED)
        return self.svc.pass_site(self.shop)

    def todo(self, item):
        return next(t for t in self.shop.all("ToDo").values() if t["reference_name"] == self.act(item)["name"])

    def review(self):
        return self.shop.all(ags.REVIEW)["AGS-1"]


class CancelTest(Followed):
    def test_one_of_three_items_comes_off_the_draft_and_the_rest_stay(self):
        name = self.act("BOX")["draft"]
        self.assertEqual(self.cancel("BOX")["dropped"], 1)
        self.assertEqual(self.rows(name), [("SAW", 2), ("NUT", 4)])
        self.assertEqual((self.act("BOX")["draft"], self.act("BOX")["done_note"]), (None, f"Cancelled. Its item was taken off the draft {name}."))
        self.assertEqual((self.act("SAW")["draft"], self.act("NUT")["draft"]), (name, name))
        self.assertFalse(self.draft(name).get("pp_ags_note"))
        was = dict(self.draft(name))
        self.assertEqual(self.svc.pass_site(self.shop)["dropped"], 0)
        self.assertEqual(self.draft(name), was)

    def test_the_last_item_leaves_the_draft_marked_to_be_deleted(self):
        name = self.act("BOX")["draft"]
        self.cancel("BOX", "SAW")
        self.cancel("NUT")
        d = self.draft(name)
        self.assertEqual((self.rows(name), d["pp_ags_note"]), ([("NUT", 4)], ags.DELETE_IT))       # an empty stock entry cannot be saved
        self.assertTrue(d["remarks"].startswith(f"{ags.DELETE_IT}. Aged stock sent from"))
        self.assertEqual((self.act("NUT")["draft"], self.act("NUT")["done_note"]), (None, f"Cancelled. Nothing else is on the draft {name}: delete that draft."))

    def test_all_of_a_drafts_items_cancelled_at_once(self):
        name = self.act("BOX")["draft"]
        self.assertEqual(self.cancel("BOX", "SAW", "NUT")["dropped"], 3)
        self.assertEqual((len(self.rows(name)), self.draft(name)["pp_ags_note"]), (3, ags.DELETE_IT))

    def test_an_item_the_store_added_by_hand_stays(self):
        name = self.act("PEN")["draft"]
        self.draft(name)["items"].append({"item_code": "SOAP", "s_warehouse": "Store A", "qty": 1})
        self.cancel("PEN")
        self.assertEqual((self.rows(name), self.draft(name).get("pp_ags_note")), ([("SOAP", 1)], None))

    def test_a_step_cancelled_after_its_draft_was_submitted_says_the_stock_has_moved(self):
        name = self.act("BOX")["draft"]
        self.draft(name)["docstatus"] = 1
        self.shop.person(ags.ACTION, self.act("BOX")["name"], ags.A_CANCELLED)
        self.svc.pass_site(self.shop)
        a = self.act("BOX")
        self.assertEqual((a["draft"], a["done_note"], len(self.rows(name))), (name, f"Cancelled, but {name} was submitted with this item: the stock has moved. To undo it, move the item back.", 3))
        self.assertLessEqual(len(a["done_note"]) - len(name) + 20, 140)

    def test_a_draft_submitted_without_the_cancelled_item_moved_nothing(self):
        name = self.act("BOX")["draft"]
        self.draft(name).update(docstatus=1, items=[r for r in self.draft(name)["items"] if r["item_code"] != "BOX"])
        self.cancel("BOX")
        self.assertFalse(self.act("BOX").get("done_note"))

    def test_a_draft_somebody_saves_at_that_moment_is_taken_up_on_the_next_pass(self):
        name, real = self.act("BOX")["draft"], self.shop.doc

        def doc(doctype, what):
            got = real(doctype, what)
            if doctype == "Stock Entry":
                self.draft(name)["modified"] = "2025-12-02"
            return got
        self.shop.doc = doc
        self.assertEqual((self.cancel("BOX")["dropped"], self.act("BOX")["draft"], len(self.rows(name))), (0, name, 3))
        self.shop.doc = real
        self.assertEqual((self.svc.pass_site(self.shop)["dropped"], len(self.rows(name))), (1, 2))

    def test_a_draft_the_site_will_not_save_is_left_to_a_person_and_the_step_says_so(self):
        name, real = self.act("BOX")["draft"], self.shop.update

        def update(doctype, what, body):
            if doctype == "Stock Entry":
                raise app.TenantError("PUT Stock Entry -> HTTP 417", 417, "ValidationError")
            return real(doctype, what, body)
        self.shop.update = update
        self.assertEqual(self.cancel("BOX")["dropped"], 1)
        self.assertEqual((self.act("BOX")["draft"], self.act("BOX")["done_note"]), (None, f"Cancelled. Take this item off the draft {name} before anyone submits it."))

    def test_a_step_moved_on_after_cancelled_to_a_state_of_the_retailers_own_comes_off_too(self):
        name = self.act("BOX")["draft"]
        self.shop.person(ags.ACTION, self.act("BOX")["name"], ags.A_CANCELLED)
        self.shop.person(ags.ACTION, self.act("BOX")["name"], "Filed")
        self.shop.gone.discard("Filed")
        self.svc.pass_site(self.shop)
        self.assertEqual(len(self.rows(name)), 2)

    def test_an_item_the_clerk_split_over_two_rows_goes_whole(self):
        rows = [{"item_code": i, "s_warehouse": "Store A", "qty": q} for i, q in (("BOX", 3), ("SAW", 1), ("BOX", 9))]
        gone = [{"item": "BOX", "store": "Store A"}]
        self.assertEqual([r["item_code"] for r in ags.taken_off(rows, gone)], ["SAW"])
        self.assertEqual(ags.taken_off(rows, [dict(gone[0], store="Store C")]), rows)


class OwnerTest(Followed):
    def test_a_transfer_is_owned_by_whoever_approved_it_and_the_rest_by_the_store(self):
        self.assertEqual({i: (self.act(i)["action_owner"], self.todo(i)["allocated_to"], self.act(i)["approved_by"]) for i in ("SAW", "TAPE", "PEN")},
                         {"SAW": (BOSS, BOSS, BOSS), "TAPE": ("mgr@a", "mgr@a", BOSS), "PEN": ("mgr@a", "mgr@a", BOSS)})

    def test_the_apps_own_user_is_never_an_owner(self):
        self.shop.docs[ags.ACTION], self.shop.docs["Stock Entry"] = {}, {}
        self.review().update(actions_made=0, modified_by="app@integration")          # head office's save cannot be told from the app's own
        self.svc.pass_site(self.shop)
        self.assertEqual((self.act("SAW")["action_owner"], self.act("SAW").get("approved_by")), ("mgr@a", None))

    def test_a_pass_that_stopped_half_way_still_knows_who_approved(self):
        for stops in (ags.ACTION, "Stock Entry", "ToDo"):
            with self.subTest(stops):
                self.shop.docs[ags.ACTION], self.shop.docs["Stock Entry"], self.shop.docs["ToDo"] = {}, {}, {}
                self.review().update(actions_made=0, open_actions=0, modified_by=BOSS)
                real, seen = self.shop.insert, []

                def insert(doctype, body):
                    seen.append(doctype)
                    if seen.count(stops) == 2 and doctype == stops:
                        raise app.TenantError(f"POST {doctype} -> TimeoutError")
                    return real(doctype, body)
                self.shop.insert = insert
                self.svc.pass_site(self.shop)
                self.shop.insert = real
                self.assertEqual(self.review()["actions_made"], 0)
                self.svc.pass_site(self.shop)
                self.assertEqual([(self.act(i)["action_owner"], self.todo(i)["allocated_to"]) for i in ("SAW", "BOX", "NUT")], [(BOSS, BOSS)] * 3)

    def test_a_new_reviewer_takes_the_stores_steps_and_leaves_the_transfers(self):
        self.shop.stores["Store A"]["pp_ags_reviewer"] = "new@a"
        self.assertEqual(self.svc.pass_site(self.shop)["moved"], 2)
        self.assertEqual({i: (self.act(i)["action_owner"], self.todo(i)["allocated_to"]) for i in ("SAW", "TAPE", "PEN")},
                         {"SAW": (BOSS, BOSS), "TAPE": ("new@a", "new@a"), "PEN": ("new@a", "new@a")})

    def test_a_transfer_made_before_the_update_still_follows_the_store(self):
        self.act("SAW").update(approved_by=None, action_owner="mgr@a")
        self.shop.stores["Store A"]["pp_ags_reviewer"] = "new@a"
        self.svc.pass_site(self.shop)
        self.assertEqual(self.act("SAW")["action_owner"], "new@a")

    def test_the_drafts_heading_names_its_stores(self):
        t, w = (self.draft(self.act(i)["draft"]) for i in ("SAW", "PEN"))
        self.assertEqual((t["from_warehouse"], t["to_warehouse"], w["from_warehouse"], w.get("to_warehouse")), ("Store A", "Store B", "Store A", None))

    def test_the_lines_note_reaches_the_step_and_its_todo(self):
        self.assertEqual(self.act("TAPE")["note"], "40 percent off, to <$3>")
        self.assertTrue(self.todo("TAPE")["description"].endswith("Mark down: 5 of TAPE at Store A. Note: 40 percent off, to &lt;$3&gt;"))


class LateTest(Followed):
    def test_late_the_day_after_not_on_the_day_and_never_with_no_date(self):
        self.act("TAPE")["act_by"], self.act("PEN")["act_by"], self.act("SAW")["act_by"] = "2025-12-15", "2025-12-16", ""       # today is the 16th
        self.assertEqual(self.svc.pass_site(self.shop)["late"], 1)
        self.assertEqual({i: bool(self.act(i).get("late")) for i in ("TAPE", "PEN", "SAW", "BOX")}, {"TAPE": True, "PEN": False, "SAW": False, "BOX": False})
        self.assertEqual(self.svc.pass_site(self.shop)["late"], 0)

    def test_a_finished_step_is_not_late(self):
        for item, state in (("TAPE", ags.A_DONE), ("BOX", ags.A_CANCELLED), ("NUT", "Filed")):
            with self.subTest(state):
                self.act(item)["act_by"] = "2025-12-01"
                self.svc.pass_site(self.shop)
                self.assertEqual(self.act(item)["late"], 1)
                self.shop.person(ags.ACTION, self.act(item)["name"], ags.A_DONE if state == "Filed" else state)
                if state == "Filed":
                    self.shop.person(ags.ACTION, self.act(item)["name"], state)
                for _pass in range(2):
                    self.assertEqual((self.svc.pass_site(self.shop)["late"], self.act(item)["late"]), (0, 0))


class OpenTest(Followed):
    def test_the_review_counts_its_open_steps_down_to_none(self):
        self.assertEqual(self.review()["open_actions"], 5)
        self.cancel("BOX")
        self.assertEqual(self.review()["open_actions"], 4)
        self.shop.person(ags.ACTION, self.act("TAPE")["name"], "Area manager checked")            # the retailer's own step: still open
        self.svc.pass_site(self.shop)
        self.assertEqual(self.review()["open_actions"], 4)
        self.cancel("SAW", "NUT", "TAPE", "PEN")
        self.assertEqual(self.review()["open_actions"], 0)


class StrayTest(Followed):
    def propose(self, **more):
        self.shop.all(ags.REVIEW)["AGS-2"] = {"name": "AGS-2", "store": "Store B", "workflow_state": ags.R_PROPOSED, "modified": "2025-12-01 01:00:00", "currency": "USD", "actions_made": 0, "lines": [
            line("m1", "SAW", ags.MARK_DOWN, 5, "Store A", **more), line("m2", "BOX", ags.TRANSFER, 5, "Store A"), line("m3", "NUT", ags.KEEP, 0, "Store A"), line("m4", "PEN", "", 0, "Store A")]}

    def stores(self):
        return [ln["to_store"] for ln in self.shop.all(ags.REVIEW)["AGS-2"]["lines"]]

    def test_a_move_changed_to_a_markdown_names_no_store_any_more(self):
        self.propose()
        self.svc.pass_site(self.shop)
        self.assertEqual(self.stores(), [None, "Store A", None, "Store A"])                      # an undecided line's store is the manager's

    def test_a_review_saved_a_moment_ago_is_left_alone(self):
        self.propose()
        self.shop.all(ags.REVIEW)["AGS-2"]["modified"] = "9999"
        self.svc.pass_site(self.shop)
        self.assertEqual(self.stores()[0], "Store A")

    def test_the_night_empties_it_on_a_draft_too(self):
        out = ags.refresh([line("m1", "SAW", ags.MARK_DOWN, 1, "Store B"), line("m2", "BOX", "", 0, "Store B")],
                          [{"item": i, "stock": 4, "aged_qty": 3, "oldest_days": 200} for i in ("SAW", "BOX")], ags.datetime.date(2025, 12, 16), True)
        self.assertEqual([ln["to_store"] for ln in out], ["", "Store B"])


class NoReasonTest(Followed):
    def test_a_review_sent_back_before_a_reason_was_asked_says_so_or_its_store_could_not_save_it(self):
        self.shop.all(ags.REVIEW)["AGS-2"] = {"name": "AGS-2", "store": "Store B", "workflow_state": ags.R_SENT_BACK, "modified": "2025-12-01", "actions_made": 0, "lines": []}
        self.assertEqual(self.svc.pass_site(self.shop)["sent_back"], 1)
        self.assertEqual(self.shop.all(ags.REVIEW)["AGS-2"]["head_office_note"], ags.NO_REASON)

    def test_head_offices_own_reason_is_kept(self):
        self.shop.all(ags.REVIEW)["AGS-2"] = {"name": "AGS-2", "store": "Store B", "workflow_state": ags.R_SENT_BACK, "modified": "2025-12-01", "actions_made": 0, "lines": [], "head_office_note": "Too few"}
        self.svc.pass_site(self.shop)
        self.assertEqual(self.shop.all(ags.REVIEW)["AGS-2"]["head_office_note"], "Too few")


class NotUpdatedTest(Followed):
    version = 3

    def test_a_site_on_the_version_before_gets_the_draft_mended_and_its_owners_as_they_were(self):
        self.assertEqual((self.act("SAW")["action_owner"], self.act("SAW").get("approved_by")), ("mgr@a", None))
        name = self.act("BOX")["draft"]
        out = self.cancel("BOX")
        self.assertEqual((len(self.rows(name)), "late" in out, self.review().get("open_actions")), (2, False, None))
        self.cancel("SAW", "NUT")
        self.assertTrue(self.draft(name)["remarks"].startswith(ags.DELETE_IT))
        self.assertNotIn("pp_ags_note", self.draft(name))

    def test_no_words_are_written_on_a_sent_back_review_where_no_reason_is_asked(self):
        self.shop.all(ags.REVIEW)["AGS-2"] = {"name": "AGS-2", "store": "Store B", "workflow_state": ags.R_SENT_BACK, "modified": "2025-12-01", "actions_made": 0, "lines": []}
        self.svc.pass_site(self.shop)
        self.assertFalse(self.shop.all(ags.REVIEW)["AGS-2"].get("head_office_note"))


if __name__ == "__main__":
    unittest.main()
