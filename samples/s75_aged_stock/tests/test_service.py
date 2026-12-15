"""S75's service against a stand-in retailer: the daily review made once with its to-do, refreshed with the store's
decisions kept, left alone while proposed; an approved review's actions, to-dos and drafts made once; a submitted draft
and a closed to-do finish an action; a refused draft says so; a store whose report fails does not stop the others.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import ags  # noqa: E402
import app  # noqa: E402

NOW = 1765880000.0          # 2025-12-16, a fixed clock


class Shop:
    def __init__(self):
        self.docs = {}                       # doctype -> {name: doc}
        self.n = 0
        self.stores = {"Store A": {"company": "Co", "pp_ags_reviewer": "mgr@a"}, "Store B": {"company": "Co", "pp_ags_reviewer": "mgr@b"}}
        self.groups = [{"name": "All", "lft": 1, "rgt": 10, "pp_ags_days": None}, {"name": "Tools", "lft": 2, "rgt": 3, "pp_ags_days": 180}]
        self.ageing = {"Store A": [{"item_code": "SAW", "item_group": "Tools", "qty": 4, "range2": 3, "earliest": 400}],
                       "Store B": []}
        self.reports, self.refuse, self.broken = [], set(), set()
        self.zone = "America/Los_Angeles"                                   # 02:13 there at NOW: the review's hour

    def all(self, dt):
        return self.docs.setdefault(dt, {})

    def rows(self, doctype, fields, filters, order_by="", limit=0, group_by=""):
        if doctype == "Warehouse":
            return [dict(v, name=k) for k, v in self.stores.items()]
        if doctype == "Item Group":
            return self.groups
        if doctype == ags.ACTION and any(f[0] == "act_by" for f in filters):    # done lately
            return [dict(a) for a in self.all(ags.ACTION).values() if a["workflow_state"] == ags.A_DONE
                    and a["act_by"] >= [f for f in filters if f[0] == "act_by"][0][2]]
        if doctype == ags.REVIEW and any(len(f) == 4 for f in filters):      # approved reviews' Keep lines
            since = [f for f in filters if len(f) == 4 and f[1] == "act_by"][0][3]
            return [{"store": r["store"], "item": ln["item"]} for r in self.all(ags.REVIEW).values()
                    if r["workflow_state"] == ags.R_APPROVED for ln in r.get("lines", [])
                    if ln.get("treatment") == ags.KEEP and ln.get("act_by", "") >= since]
        out = list(self.all(doctype).values())
        for f in filters:
            k, op, v = f
            if op == "=":
                out = [r for r in out if (r.get(k) or (0 if isinstance(v, int) else "")) == v]
            elif op == "in":
                out = [r for r in out if r.get(k) in v]
            elif op == "is":
                out = [r for r in out if bool(r.get(k)) == (v == "set")]
        return [dict(r) for r in out]

    def report(self, name, filters):
        self.reports.append(filters)
        if filters["warehouse"] in self.broken:
            raise app.TenantError("Stock Ageing was made a prepared report")
        return [dict(r) for r in self.ageing.get(filters["warehouse"], [])]

    def doc(self, doctype, name):
        if doctype == "System Settings":
            return {"time_zone": self.zone}
        return dict(self.all(doctype)[name])

    def insert(self, doctype, body):
        if doctype in self.refuse:
            raise app.TenantError(f"POST {doctype} -> HTTP 417", 417, "ValidationError")
        self.n += 1
        name = f"{doctype[:3].upper()}-{self.n}"
        rec = dict(body, name=name, docstatus=body.get("docstatus", 0))
        if doctype == ags.REVIEW:
            rec.setdefault("workflow_state", ags.R_DRAFT)
            rec["actions_made"] = 0
            rec["lines"] = [dict(ln, name=ln.get("name") or f"l{i}") for i, ln in enumerate(body.get("lines", []))]
        if doctype == "ToDo":
            rec["status"] = "Open"
        self.all(doctype)[name] = rec
        return dict(rec)

    def update(self, doctype, name, body):
        self.all(doctype)[name].update(body)
        return dict(self.all(doctype)[name])


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.shop = Shop()
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop, now=lambda: NOW)

    def review(self):
        return list(self.shop.all(ags.REVIEW).values())[0]

    def test_a_store_with_aged_stock_gets_one_review_and_its_reviewer_a_todo(self):
        out = self.svc.review_site(self.shop)
        self.assertEqual(out["made"], 1)                    # Store B has nothing aged: no review
        r = self.review()
        self.assertEqual((r["store"], [(ln["item"], ln["qty"]) for ln in r["lines"]]), ("Store A", [("SAW", 3)]))
        todos = list(self.shop.all("ToDo").values())
        self.assertEqual([(t["allocated_to"], t["reference_name"]) for t in todos], [("mgr@a", r["name"])])
        self.assertEqual(self.shop.reports[0]["range"], "180")
        self.svc.review_site(self.shop)
        self.assertEqual((len(self.shop.all(ags.REVIEW)), len(self.shop.all("ToDo"))), (1, 1))

    def test_an_undecided_line_is_due_a_fortnight_from_today_never_already_past(self):
        self.svc.review_site(self.shop)
        self.review()["lines"][0]["act_by"] = "2025-01-01"                   # listed long ago, still not decided
        self.shop.ageing["Store A"][0]["qty"] = 5
        self.svc.review_site(self.shop)
        self.assertEqual(self.review()["lines"][0]["act_by"], "2025-12-30")

    def test_the_store_reviewed_longest_ago_is_reviewed_first(self):
        self.assertEqual(ags.order_of(["A", "B", "C"], {"A": "2025-12-15", "C": "2025-12-01"}), ["B", "C", "A"])

    def test_the_next_days_refresh_keeps_the_stores_decision(self):
        self.svc.review_site(self.shop)
        self.review()["lines"][0].update(treatment="Write off", qty=2)
        self.shop.ageing["Store A"][0]["qty"] = 5
        self.svc.review_site(self.shop)
        ln = self.review()["lines"][0]
        self.assertEqual((ln["treatment"], ln["qty"], ln["stock"]), ("Write off", 2, 5))

    def test_a_proposed_review_is_left_as_the_store_proposed_it(self):
        self.svc.review_site(self.shop)
        self.review()["workflow_state"] = ags.R_PROPOSED
        self.shop.ageing["Store A"][0]["qty"] = 9
        self.assertEqual(self.svc.review_site(self.shop)["busy"], 1)
        self.assertEqual(self.review()["lines"][0]["stock"], 4)

    def test_the_report_runs_on_the_sites_own_date(self):
        self.shop.zone = "Asia/Dhaka"                                       # UTC+6: 02:13 there is already the next day
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop,
                          now=lambda: NOW - 14 * 3600)
        svc.review_site(self.shop)
        self.assertEqual(self.shop.reports[0]["to_date"], "2025-12-16")

    def test_the_schedule_reviews_at_two_on_the_sites_clock_and_a_run_by_hand_at_once(self):
        self.shop.zone = "UTC"                                              # 10:13 there
        self.assertEqual(self.svc.review_site(self.shop), {"state": "not_the_hour"})
        self.assertEqual(self.svc.review_site(self.shop, now=True)["made"], 1)

    def test_a_store_whose_report_fails_does_not_stop_the_others(self):
        self.shop.broken.add("Store A")
        self.shop.ageing["Store B"] = [{"item_code": "BOX", "item_group": "Tools", "qty": 1, "range2": 1, "earliest": 200}]
        out = self.svc.review_site(self.shop)
        self.assertEqual((out["failed"], out["made"]), (1, 1))


class SkipTest(unittest.TestCase):
    def test_an_item_whose_step_was_done_lately_is_left_off(self):
        shop = Shop()
        shop.all(ags.ACTION)["A1"] = {"name": "A1", "store": "Store A", "item": "SAW", "workflow_state": ags.A_DONE,
                                      "act_by": "2025-12-01"}
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=shop, now=lambda: NOW)
        self.assertEqual(svc.review_site(shop)["made"], 0)
        shop.all(ags.ACTION)["A1"]["act_by"] = "2025-10-01"                 # done over 30 days ago: listed again
        self.assertEqual(svc.review_site(shop)["made"], 1)


class KeepTest(unittest.TestCase):
    def test_a_kept_item_stays_off_until_its_date_then_comes_back(self):
        shop = Shop()
        shop.all(ags.REVIEW)["AGS-0"] = {"name": "AGS-0", "store": "Store A", "workflow_state": ags.R_APPROVED, "actions_made": 1,
                                         "lines": [{"item": "SAW", "treatment": "Keep", "act_by": "2025-12-30"}]}
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=shop, now=lambda: NOW)
        self.assertEqual(svc.review_site(shop)["made"], 0)
        shop.all(ags.REVIEW)["AGS-0"]["lines"][0]["act_by"] = "2025-12-01"
        self.assertEqual(svc.review_site(shop)["made"], 1)


class SentBackTest(unittest.TestCase):
    def test_a_review_sent_back_gives_its_reviewer_a_new_todo_once(self):
        shop = Shop()
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=shop, now=lambda: NOW)
        svc.review_site(shop)
        r = list(shop.all(ags.REVIEW).values())[0]
        r["workflow_state"] = ags.R_PROPOSED
        svc.pass_site(shop)                                                  # proposed: the store's to-do closes
        self.assertEqual([t["status"] for t in shop.all("ToDo").values()], ["Closed"])
        r["workflow_state"] = ags.R_SENT_BACK
        self.assertEqual(svc.pass_site(shop)["sent_back"], 1)
        self.assertEqual(svc.pass_site(shop)["sent_back"], 0)
        self.assertEqual(sorted(t["status"] for t in shop.all("ToDo").values()), ["Closed", "Open"])


class PassTest(unittest.TestCase):
    def setUp(self):
        self.shop = Shop()
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop, now=lambda: NOW)
        self.shop.all(ags.REVIEW)["AGS-1"] = {"name": "AGS-1", "store": "Store A", "workflow_state": ags.R_APPROVED,
                                              "actions_made": 0, "lines": [
            {"name": "l1", "item": "SAW", "treatment": "Transfer", "qty": 2, "to_store": "Store B", "act_by": "2026-12-30"},
            {"name": "l2", "item": "BOX", "treatment": "Write off", "qty": 1, "act_by": "2026-12-30"},
            {"name": "l3", "item": "NUT", "treatment": "Keep", "qty": 1},
            {"name": "l4", "item": "TAPE", "treatment": "Mark down", "qty": 2, "act_by": "2026-12-30"}]}

    def acts(self):
        return sorted(self.shop.all(ags.ACTION).values(), key=lambda a: a["item"])

    def test_an_approved_review_gets_its_actions_todos_and_drafts_once(self):
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["actions"], out["drafts"]), (3, 2))
        self.assertEqual([(a["item"], a["action_owner"], bool(a.get("draft"))) for a in self.acts()],
                         [("BOX", "mgr@a", True), ("SAW", "mgr@a", True), ("TAPE", "mgr@a", False)])
        self.assertEqual(len([t for t in self.shop.all("ToDo").values() if t["reference_type"] == ags.ACTION]), 3)
        self.assertTrue(all(d["docstatus"] == 0 for d in self.shop.all("Stock Entry").values()))
        self.assertEqual(self.shop.all(ags.REVIEW)["AGS-1"]["actions_made"], 1)
        self.shop.all(ags.REVIEW)["AGS-1"]["actions_made"] = 0               # a retry: nothing made twice
        self.assertEqual(self.svc.pass_site(self.shop)["actions"] + self.svc.pass_site(self.shop)["drafts"], 0)
        self.assertEqual(len(self.shop.all("Stock Entry")), 2)
        self.assertEqual(len([t for t in self.shop.all("ToDo").values() if t["reference_type"] == ags.ACTION]), 3)

    def test_a_submitted_draft_finishes_its_action_and_its_todo_closes(self):
        self.svc.pass_site(self.shop)
        saw_draft = [a for a in self.shop.all(ags.ACTION).values() if a["item"] == "SAW"][0]["draft"]
        self.shop.all("Stock Entry")[saw_draft]["docstatus"] = 1
        self.svc.pass_site(self.shop)
        saw, box = self.acts()[1], self.acts()[0]
        self.assertEqual((saw["workflow_state"], box["workflow_state"]), (ags.A_DONE, ags.A_OPEN))
        todo = [t for t in self.shop.all("ToDo").values() if t["reference_name"] == saw["name"]][0]
        self.assertEqual(todo["status"], "Closed")

    def test_a_todo_its_owner_closed_finishes_an_action_with_no_draft_only(self):
        self.svc.pass_site(self.shop)
        box, tape = self.acts()[0], self.acts()[2]
        for a in (box, tape):
            [t for t in self.shop.all("ToDo").values() if t["reference_name"] == a["name"]][0]["status"] = "Closed"
        self.svc.pass_site(self.shop)
        self.assertEqual((self.acts()[0]["workflow_state"], self.acts()[2]["workflow_state"]), (ags.A_OPEN, ags.A_DONE))

    def test_a_new_reviewer_on_the_store_takes_its_open_actions_and_todos(self):
        self.svc.pass_site(self.shop)
        self.shop.stores["Store A"]["pp_ags_reviewer"] = "new@a"
        self.assertEqual(self.svc.pass_site(self.shop)["moved"], 3)
        self.assertEqual({a["action_owner"] for a in self.acts()}, {"new@a"})
        self.assertEqual({t["allocated_to"] for t in self.shop.all("ToDo").values() if t["status"] == "Open"}, {"new@a"})

    def test_a_review_the_site_refuses_never_stops_the_pass(self):
        self.shop.refuse.add(ags.ACTION)
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["failed"], out["actions"]), (1, 0))
        self.assertIn("sent_back", out)                                   # the rest of the pass ran
        self.assertEqual(self.shop.all(ags.REVIEW)["AGS-1"]["actions_made"], 0)   # tried again next pass

    def test_a_refused_draft_says_to_do_it_the_usual_way(self):
        self.shop.refuse.add("Stock Entry")
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["drafts"], out["failed"]), (0, 2))
        self.assertIn("do it the usual way", self.acts()[0]["note"])


class SettingsTest(unittest.TestCase):
    def test_the_library_copy_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_ags", "IVN_SHOPS_FILE": "/nonexistent"})

    def test_health_answers_and_nothing_else_does(self):
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=Shop())
        self.assertEqual(svc.handle("GET", "/health", {}, b"")[0], 200)
        self.assertEqual(svc.handle("GET", "/", {}, b"")[0], 404)


if __name__ == "__main__":
    unittest.main()
