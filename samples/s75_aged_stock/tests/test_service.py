"""S75's service against a stand-in retailer: the daily review made once with its to-do, refreshed with the store's
decisions kept, left alone while proposed; an approved review's actions, to-dos and drafts made once; a submitted draft
and a closed to-do finish an action; a refused draft says so; a store whose report fails does not stop the others.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import datetime
import io
import json
import os
import sys
import threading
import types
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import ags  # noqa: E402
import app  # noqa: E402

NOW = 1765880000.0          # 2025-12-16, a fixed clock


MANIFEST = json.load(open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8"))
NEW = {ags.REVIEW: {"finished_as", "quantity_rule"}, ags.ACTION: {"finished_as", "checked_move"}, ags.LINE: set(ags.SUGGESTED)}
NEWEST = {ags.REVIEW: {"company", "currency", "value"}, ags.LINE: set(ags.FIGURES)}      # 0.3.0's
FOLLOWED = {ags.REVIEW: {"open_actions"}, ags.ACTION: {"late", "approved_by"}, "Stock Entry": {"pp_ags_note"}, ags.LINE: set()}      # 0.4.0's
RESULTS = {ags.ACTION: {"company", *ags.SINCE}, ags.LINE: set()}                                   # 0.5.0's
FIELDS = ((2, NEW), (3, NEWEST), (4, FOLLOWED), (5, RESULTS))
SERVICE, BOSS = "app@integration", "boss@hq"                                             # the app's own user; who takes a person's step


class Shop:
    """A stand-in retailer. ``new``: the app's version there: 5 (True), 4 (0.4.0), 3 (0.3.0), 2 (0.2.0) or 0 (0.1.0). A read that names a field that
    version does not have answers 417, a read it has no right to 403 (the sales, the stock and the tills before 0.2.0, the
    prices before 0.3.0), and a write's new fields are dropped, as the site does. A record read alone leaves its empty fields out. A step is taken only as the workflow allows the app's user,
    its condition read on the record as it was last saved, as the site does."""

    def __init__(self, new=True):
        self.new, self.lock = 5 if new is True else int(new), threading.RLock()
        self.docs = {}                       # doctype -> {name: doc}
        self.n = 0
        self.stores = {"Store A": {"company": "Co", "pp_ags_reviewer": "mgr@a"}, "Store B": {"company": "Co", "pp_ags_reviewer": "mgr@b"}}
        self.groups = [{"name": "All", "lft": 1, "rgt": 10, "pp_ags_days": None}, {"name": "Tools", "lft": 2, "rgt": 3, "pp_ags_days": 180}]
        self.ageing = {"Store A": [{"item_code": "SAW", "item_group": "Tools", "qty": 4, "range2": 3, "earliest": 400}],
                       "Store B": []}
        self.tills = []                      # POS Profile rows
        self.ledger, self.bins, self.maxima = [], {}, {}
        self.prices, self.money = [], {"Co": "USD"}      # Item Price rows; {company: its currency}
        self.reports, self.refuse, self.broken, self.reads, self.silent = [], set(), set(), [], set()
        self.zone = "America/Los_Angeles"                                   # 02:13 there at NOW: the review's hour
        self.steps, self.gone = {}, set()                                   # ``gone``: states the workflow lost, a save there is refused
        for w in MANIFEST["workflows"]:
            for t in w["transitions"]:
                if t["allowed"] == ags.INTEGRATION:
                    self.steps[(w["document_type"], t["state"], t["next_state"])] = t.get("condition") if new else None

    def all(self, dt):
        return self.docs.setdefault(dt, {})

    def sell(self, item, store, qty, on="2025-12-01", kind="Sales Invoice", **more):
        self.ledger.append(dict({"item_code": item, "warehouse": store, "actual_qty": -qty, "posting_date": on[:10], "posting_datetime": on if len(on) > 10 else f"{on} 12:00:00", "voucher_type": kind,
                                 "is_cancelled": 0}, **more))

    def _records(self, doctype):
        if doctype == "Warehouse":
            return [dict({"is_group": 0, "disabled": 0}, **v, name=k) for k, v in self.stores.items()]
        if doctype == "Item Group":
            return self.groups
        if doctype == "POS Profile":
            return [dict({"disabled": 0}, **t) for t in self.tills]
        if doctype == "Stock Ledger Entry":
            return self.ledger
        if doctype == "Bin":
            return [dict({"item_code": i, "warehouse": w}, **(b if isinstance(b, dict) else {"actual_qty": b})) for (i, w), b in self.bins.items()]
        if doctype == "Item":
            return ([{"name": i, "warehouse": w, "custom_mpos_max_stock_level": m} for (i, w), m in self.maxima.items()]
                    + [{"name": i, "stock_uom": "Nos", "custom_mpos_max_stock_level": 0} for i in sorted(
                        {a["item_code"] for rows in self.ageing.values() for a in rows})])
        if doctype == "Item Price":
            return self.prices
        if doctype == "Company":
            return [{"name": c, "default_currency": m} for c, m in self.money.items()]
        return list(self.all(doctype).values())

    CHILD = {ags.REVIEW: (ags.LINE, "lines"), "Stock Entry": ("Stock Entry Detail", "items"), "Item": ("Item Reorder", None)}

    def rows(self, doctype, fields, filters, order_by="", limit=0, group_by=""):
        with self.lock:
            self.reads.append((doctype, fields, filters))
            if doctype in self.silent:
                raise app.TenantError(f"GET {doctype} -> TimeoutError")
            named = {f.split(".")[-1].split(" as ")[0] for f in fields} | {f[-3] for f in filters}
            if not self.new:
                if doctype in ("Stock Ledger Entry", "Bin", "POS Profile"):
                    raise app.TenantError(f"GET {doctype} -> HTTP 403", 403, "PermissionError")
            for level, there in FIELDS:
                if self.new < level and named & (there.get(doctype, set()) | (there[ags.LINE] if doctype == ags.REVIEW else set())):
                    raise app.TenantError(f"GET {doctype} -> HTTP 417", 417, "DataError")
            if self.new < 3 and doctype in ("Item Price", ags.VALUE):
                raise app.TenantError(f"GET {doctype} -> HTTP 403", 403, "PermissionError")
            child, table = self.CHILD.get(doctype, (None, None))
            joined = table and (any("`" in f for f in fields) or any(len(f) == 4 for f in filters))
            out = []
            for r in self._records(doctype):
                for c in (r.get(table) or [] if joined else [r]):
                    if all(self._holds(c if len(f) == 4 or child is None or not joined else r, f[-3:]) for f in filters):
                        out.append({f.split(" as ")[-1].split(".")[-1]: (c if "`" in f else r).get(f.split(" as ")[0].split(".")[-1].rstrip(")").split("(")[-1])
                                    for f in fields})
            if group_by:                                            # the site's own sums: one row for each group
                worked, by = {f.split(" as ")[-1]: {"sum": sum, "min": min}.get(f.split("(")[0], max) for f in fields if "(" in f}, {}
                for r in out:
                    by.setdefault(tuple(r[k.split(".")[-1].strip()] or "" for k in group_by.split(",")), []).append(r)
                out = [dict(rs[0], **{k: how(r[k] or (0 if how is sum else "") for r in rs) for k, how in worked.items()}) for rs in by.values()]
            if joined and not any("`" in f for f in fields):        # the site answers a parent once
                out = [dict(t) for t in {tuple(sorted(r.items())) for r in out}]
            return out[:limit] if limit else out

    @staticmethod
    def _holds(r, f):
        k, op, v = f
        have = r.get(k)
        if op == "=":
            return (have or (0 if isinstance(v, (int, float)) else "")) == v
        if op == "is":
            return bool(have) == (v == "set")
        return {"in": lambda: have in v, "not in": lambda: have not in v, "!=": lambda: have != v, ">=": lambda: (have or "") >= v, ">": lambda: (have or 0) > v,
                "<": lambda: (have or (0 if isinstance(v, (int, float)) else "")) < v}[op]()

    def report(self, name, filters):
        with self.lock:
            self.reports.append(filters)
            if filters["warehouse"] in self.broken:
                raise app.TenantError("POST Stock Ageing -> TimeoutError")
            return [dict(r) for r in self.ageing.get(filters["warehouse"], [])]

    def doc(self, doctype, name):
        if doctype == "System Settings":
            return {"time_zone": self.zone}
        with self.lock:
            return json.loads(json.dumps({k: v for k, v in self.all(doctype)[name].items() if v not in (None, "")}))

    def _kept(self, doctype, body):
        """What the site keeps of a write: a field it does not have is dropped without a word."""
        def lacks(dt):
            return set().union(*(there.get(dt, set()) for level, there in FIELDS if self.new < level))
        out = {k: v for k, v in body.items() if k not in lacks(doctype)}
        if "lines" in out:
            out["lines"] = [{k: v for k, v in ln.items() if k not in lacks(ags.LINE)} for ln in out["lines"]]
        return out

    def insert(self, doctype, body):
        with self.lock:
            if doctype in self.refuse:
                raise app.TenantError(f"POST {doctype} -> HTTP 417", 417, "ValidationError")
            self.n += 1
            name = f"{doctype[:3].upper()}-{self.n}"
            rec = dict(self._kept(doctype, json.loads(json.dumps(body))), name=name, docstatus=body.get("docstatus", 0), owner=SERVICE, modified_by=SERVICE, modified=f"2025-12-01 09:00:00.{self.n:06d}")
            if doctype == ags.REVIEW:
                rec.setdefault("workflow_state", ags.R_DRAFT)
                rec["actions_made"] = 0
                rec["lines"] = [dict(ln, name=ln.get("name") or f"n{self.n}-{i}") for i, ln in enumerate(rec.get("lines", []))]
            if doctype == "ToDo":
                rec["status"] = "Open"
            self.all(doctype)[name] = rec
            return dict(rec)

    def update(self, doctype, name, body):
        with self.lock:
            rec = self.all(doctype)[name]
            new = dict(rec, **self._kept(doctype, json.loads(json.dumps(body))))
            if "modified" in body and body["modified"] != rec.get("modified"):
                raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "TimestampMismatchError")
            if rec.get("workflow_state") in self.gone:
                raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "ValidationError")
            if new.get("workflow_state") != rec.get("workflow_state"):
                key = (doctype, rec.get("workflow_state"), new["workflow_state"])
                if key not in self.steps or not (self.steps[key] is None or eval(self.steps[key], {}, {"doc": types.SimpleNamespace(**dict({"checked_move": "", "draft": ""}, **rec))})):
                    raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "WorkflowPermissionError")
            if self.new >= 4 and doctype == ags.REVIEW and new.get("workflow_state") == ags.R_SENT_BACK and not (new.get("head_office_note") or "").strip():
                raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "ValidationError")          # the package's own save rule
            self.n += 1
            for i, ln in enumerate(new.get("lines") or []):
                ln.setdefault("name", f"r{self.n}-{i}")                                  # a new row gets its name from the site
            rec.update(new, modified_by=SERVICE, modified=f"2025-12-01 09:00:00.{self.n:06d}")
            return dict(rec)

    def person(self, doctype, name, state, who=BOSS):
        """A person's step under Actions: the state's mark is written, as the workflow says."""
        rec = self.all(doctype)[name]
        rec["modified_by"] = who
        states = {st["state"]: st for w in MANIFEST["workflows"] if w["document_type"] == doctype for st in w["states"]}
        rec["workflow_state"] = state
        if state in states and self.new:
            rec["finished_as"] = states[state].get("update_value") or ""


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.shop = Shop(new=False)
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
        shop = Shop(new=False)
        shop.all(ags.ACTION)["A1"] = {"name": "A1", "store": "Store A", "item": "SAW", "workflow_state": ags.A_DONE,
                                      "act_by": "2025-12-01"}
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=shop, now=lambda: NOW)
        self.assertEqual(svc.review_site(shop)["made"], 0)
        shop.all(ags.ACTION)["A1"]["act_by"] = "2025-10-01"                 # done over 30 days ago: listed again
        self.assertEqual(svc.review_site(shop)["made"], 1)


class KeepTest(unittest.TestCase):
    def test_a_kept_item_stays_off_until_its_date_then_comes_back(self):
        shop = Shop(new=False)
        shop.all(ags.REVIEW)["AGS-0"] = {"name": "AGS-0", "store": "Store A", "workflow_state": ags.R_APPROVED, "actions_made": 1,
                                         "lines": [{"item": "SAW", "treatment": "Keep", "act_by": "2025-12-30"}]}
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=shop, now=lambda: NOW)
        self.assertEqual(svc.review_site(shop)["made"], 0)
        shop.all(ags.REVIEW)["AGS-0"]["lines"][0]["act_by"] = "2025-12-01"
        self.assertEqual(svc.review_site(shop)["made"], 1)


class SentBackTest(unittest.TestCase):
    def test_a_review_sent_back_gives_its_reviewer_a_new_todo_once(self):
        shop = Shop(new=False)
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
        self.shop = Shop(new=False)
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

    def test_a_review_is_dated_the_day_it_was_approved_however_long_its_store_sat_on_it(self):
        r = self.shop.all(ags.REVIEW)["AGS-1"]
        r.update(review_date="2025-11-25", workflow_state=ags.R_PROPOSED, currency="USD")
        self.svc.pass_site(self.shop)
        self.assertEqual(r["review_date"], "2025-11-25")
        r["workflow_state"] = ags.R_APPROVED
        self.svc.pass_site(self.shop)
        self.assertEqual((r["review_date"], r["actions_made"]), ("2025-12-16", 1))

    def test_a_retry_after_the_draft_was_submitted_makes_no_second_one(self):
        self.svc.pass_site(self.shop)
        for d in self.shop.all("Stock Entry").values():
            d["docstatus"] = 1
        self.shop.all(ags.REVIEW)["AGS-1"]["actions_made"] = 0
        self.svc.pass_site(self.shop)
        self.assertEqual(len(self.shop.all("Stock Entry")), 2)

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

    def test_a_right_the_app_has_lost_is_a_refusal_never_an_empty_field(self):
        """Without *Read* on Item the site answers 200, the items' names and nothing else: no unit, so no shelf price fits."""
        door = app.Tenant("https://shop.example", "k", "s")
        door._open = lambda *a: {"data": [{"name": "SAW", "item_name": "Saw"}]}
        with self.assertRaises(app.TenantError) as e:
            door.rows("Item", ["name", "stock_uom"], [["name", "in", ["SAW"]]])
        self.assertEqual((e.exception.code, "stock_uom" in str(e.exception)), (403, True))
        door._open = lambda *a: {"data": [{"name": "SAW", "stock_uom": None}]}
        self.assertEqual(door.rows("Item", ["name", "stock_uom"], []), [{"name": "SAW", "stock_uom": None}])

    def test_a_report_moved_to_the_background_is_run_now(self):
        """iVendNext moves a report to the background after one run of over 15 seconds, anyone's: ``run_report`` then answers no
        rows, unless the call asks for them now."""
        test = self

        class Opener:
            def open(self, req, timeout):
                test.assertEqual(timeout, 55)               # a large store's report is waited for, inside a hosted site's 60 seconds
                now = urllib.parse.parse_qs(req.data.decode()).get("ignore_prepared_report") == ["1"]
                return io.BytesIO(json.dumps({"message": {"columns": [], "result": [{"Item Code": "A"}]} if now else {"prepared_report": True, "doc": None}}).encode())
        with mock.patch.object(app.urllib.request, "build_opener", return_value=Opener()):
            self.assertEqual(app.Tenant("https://shop.example", "k", "s").report("Stock Ageing", {}), [{"item_code": "A"}])


if __name__ == "__main__":
    unittest.main()
