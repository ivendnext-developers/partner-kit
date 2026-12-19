"""S73's service against a stand-in retailer: a till order followed, a line that had stock never announced, goods in
announce the waiting line, a walk-in sale puts it back, the order delivered closes it, and the reads it makes.

    python3 -m unittest discover -s samples/s73_orders_waiting/tests -p 'test_*.py'
"""

import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402
import wfs  # noqa: E402

NOW = 1765880000.0          # 2025-12-16, a fixed clock

with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as _f:
    STEPS = {(t["state"], t["next_state"]): t for t in json.load(_f)["workflows"][0]["transitions"]}


class Doc(dict):
    """A record as a step's condition reads it: ``doc.field``, None for a field it lacks."""
    __getattr__ = dict.get


def step_allowed(rec: dict, state: str, listed: bool = False) -> bool:
    """The site's own check of a state move: a step from the state the line was in to the new one, its condition read
    on the line as it was before the save. The listed 0.1.0 has no conditions."""
    t = STEPS.get((rec["workflow_state"], state))
    if t is None:
        return False
    return listed or not t.get("condition") or bool(eval(t["condition"], {"__builtins__": {}}, {"doc": Doc(rec)}))


class Shop:
    """The retailer's records as the record API answers them, the app's user's rights aside."""

    def __init__(self):
        self.invoices, self.so, self.items, self.bins, self.unbooked = [], [], {"PHONE", "CASE"}, {}, {}
        self.reserved, self.later = {}, {}
        self.lines, self.n, self.tells, self.calls, self.refuse = {}, 0, {"Store A": "mgr@a"}, [], set()
        # who saves (the app's own user, as the site names it), the line writes made, a write to fail once, and a site
        # still on the listed 0.1.0 (no checked_move field, no conditions on the steps)
        self.user, self.writes, self.fail_write, self.listed, self.inserting = "pp_wfs@integration.example", [], None, \
            False, []

    def order(self, so, row, item, qty, store="Store A", day="2026-12-10", inv=None, delivered=0, status="To Deliver"):
        self.so.append({"name": so, "status": status, "docstatus": 1, "customer": "C1", "transaction_date": day,
                        "row": row, "item_code": item, "warehouse": store, "stock_qty": qty,
                        "delivered_qty": delivered, "conversion_factor": 1})
        if inv:
            self.invoices.append({"name": inv, "set_warehouse": "Store A", "custom_sale_order_reference_number": so,
                                  "posting_date": day})

    def rows(self, doctype, fields, filters, order_by="", limit=0, group_by=""):
        self.calls.append((doctype, [list(f) for f in filters], group_by))
        if doctype == wfs.LINE and fields == ["ordered_on"]:
            got = sorted(self.lines.values(), key=lambda x: x["ordered_on"], reverse=True)
            return [{"ordered_on": g["ordered_on"]} for g in got][:limit or None]
        if doctype == wfs.LINE and fields == ["order_line"]:
            names = [f for f in filters if f[0] == "sales_order"][0][2]
            return [{"order_line": ln["order_line"]} for ln in self.lines.values() if ln["sales_order"] in names]
        if doctype == wfs.LINE:
            if self.listed and wfs.MARK in fields:
                raise app.TenantError("GET -> HTTP 417", 417, "DataError")      # a field the site lacks
            states = [f for f in filters if f[0] == "workflow_state"][0][2]
            return [{k: ln.get(k) for k in fields} for ln in self.lines.values() if ln["workflow_state"] in states]
        if doctype == "Warehouse":
            return [{"name": k, wfs.field("tell"): v} for k, v in self.tells.items()]
        if doctype == "POS Invoice" and group_by:
            src = self.later if ["POS Invoice Item", "transaction_mode", "=", "FulFillment"] in filters else (
                {} if "Packed Item" in group_by else self.unbooked)
            return [{"item_code": i, "warehouse": w, "qty": q} for (i, w), q in src.items()]
        if doctype == "POS Invoice":
            self.since = [f for f in filters if f[0] == "posting_date"][0][2]
            return list(self.invoices)
        if doctype == "Sales Order":
            names = [f for f in filters if f[0] == "name"][0][2]
            return [r for r in self.so if r["name"] in names]
        if doctype == "Item":
            names = [f for f in filters if f[0] == "name"][0][2]
            return [{"name": n} for n in names if n in self.items]
        if doctype == "Bin":
            return [{"item_code": i, "warehouse": w, "actual_qty": q, "reserved_qty": self.reserved.get((i, w), 0)}
                    for (i, w), q in self.bins.items()]
        raise AssertionError(doctype)

    def insert(self, doctype, body):
        if body["order_line"] in self.refuse:
            raise app.TenantError("POST -> HTTP 417", 417)
        self.inserting.append(("start", body["order_line"]))
        if getattr(self, "slow", 0):
            time.sleep(self.slow)                                     # inserts side by side overlap
        self.n += 1
        name = f"WFS-{self.n:05d}"
        self.lines[name] = dict(body, name=name, creation=f"2026-12-16 10:00:{self.n:02d}", modified_by=self.user)
        self.inserting.append(("end", body["order_line"]))
        return self.lines[name]

    def update(self, doctype, name, body):
        """A line's save as the site makes it: a state move checked against the workflow's steps on the line before
        the save, a field the record type lacks dropped, the saver recorded."""
        self.writes.append((name, dict(body)))
        if self.fail_write and self.fail_write[0](body):
            err, self.fail_write = self.fail_write[1], None
            raise err
        rec, body = self.lines[name], dict(body)
        if self.listed:
            body.pop(wfs.MARK, None)
        if "workflow_state" in body and body["workflow_state"] != rec["workflow_state"] and \
                not step_allowed(rec, body["workflow_state"], self.listed):
            raise app.TenantError("PUT -> HTTP 417", 417, "WorkflowTransitionError")
        rec.update(body)
        rec["modified_by"] = self.user
        return dict(rec)

    def doc(self, doctype, name):
        raise AssertionError("no single reads")


class PassTest(unittest.TestCase):
    def setUp(self):
        self.shop = Shop()
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop,
                               now=lambda: NOW)

    def state(self, row="r1"):
        return [ln for ln in self.shop.lines.values() if ln["order_line"] == row][0]

    def test_a_line_waits_then_comes_in_then_is_told_and_closes_when_delivered(self):
        self.shop.order("SO1", "r1", "PHONE", 1, inv="PI1")
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["made"], self.state()["workflow_state"]), (1, wfs.WAITING))
        self.shop.bins[("PHONE", "Store A")] = 1                 # a receipt books one in
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["in_stock"], self.state()["workflow_state"]), (1, wfs.IN_STOCK))
        self.assertEqual(self.svc.pass_site(self.shop)["in_stock"], 0)      # announced once
        self.state()["workflow_state"] = wfs.TOLD                          # the staff's step
        self.shop.so[0]["delivered_qty"] = 1                                 # collected at the till
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["closed"], self.state()["workflow_state"], self.state()["closed_why"]),
                         (1, wfs.CLOSED, wfs.DELIVERED))

    def test_stock_there_when_first_seen_is_never_announced(self):
        self.shop.bins[("PHONE", "Store A")] = 3
        self.shop.order("SO1", "r1", "PHONE", 1, inv="PI1")
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["in_stock"], self.state()["workflow_state"]), (0, wfs.HAD))

    def test_a_walk_in_sale_not_yet_booked_puts_it_back_to_waiting(self):
        self.shop.order("SO1", "r1", "PHONE", 1, inv="PI1")
        self.svc.pass_site(self.shop)
        self.shop.bins[("PHONE", "Store A")] = 1
        self.svc.pass_site(self.shop)
        self.shop.unbooked[("PHONE", "Store A")] = 1                       # sold over the counter, day not closed
        self.svc.pass_site(self.shop)
        self.assertEqual(self.state()["workflow_state"], wfs.WAITING)

    def test_the_first_pass_reads_ninety_days_and_later_ones_from_the_newest_order(self):
        self.svc.pass_site(self.shop)
        self.assertEqual(self.shop.since, "2025-09-17")
        self.shop.order("SO1", "r1", "PHONE", 1, inv="PI1", day="2026-12-10")
        self.svc.pass_site(self.shop)
        self.svc.pass_site(self.shop)
        self.assertEqual(self.shop.since, "2026-12-09")

    def test_a_closed_line_is_never_made_again(self):
        self.shop.order("SO1", "r1", "PHONE", 1, inv="PI1")
        self.svc.pass_site(self.shop)
        self.state()["workflow_state"] = wfs.CLOSED                    # closed, then the order re-opened
        self.assertEqual(self.svc.pass_site(self.shop)["made"] + self.svc.pass_site(self.shop)["failed"], 0)

    def test_a_sale_for_later_delivery_and_a_web_orders_hold_keep_it_waiting(self):
        self.shop.order("SO1", "r1", "PHONE", 1, inv="PI1")
        self.svc.pass_site(self.shop)
        self.shop.bins[("PHONE", "Store A")] = 2
        self.shop.later[("PHONE", "Store A")] = 1                       # sold for delivery next week, merged tonight
        self.shop.reserved[("PHONE", "Store A")] = 2                    # our order and a web order
        self.svc.pass_site(self.shop)
        self.assertEqual(self.state()["workflow_state"], wfs.WAITING)
        self.shop.later.clear()
        self.svc.pass_site(self.shop)
        self.assertEqual(self.state()["workflow_state"], wfs.IN_STOCK)

    def test_a_refused_line_is_counted_and_the_pass_goes_on(self):
        self.shop.order("SO1", "r1", "PHONE", 1, inv="PI1")
        self.shop.order("SO2", "r2", "CASE", 1, inv="PI2")
        self.shop.refuse.add("r1")
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["made"], out["failed"]), (1, 1))

    def test_the_stock_read_leaves_out_the_order_rows_and_merged_sales(self):
        self.shop.order("SO1", "r1", "PHONE", 1, inv="PI1")
        self.svc.pass_site(self.shop)
        unbooked = [c for c in self.shop.calls if c[0] == "POS Invoice" and c[2]]
        self.assertTrue(unbooked)
        for f in (["docstatus", "=", 1], ["consolidated_invoice", "is", "not set"],
                  ["custom_consolidated_credit_note", "is", "not set"], ["transaction_mode", "!=", "Delivery"],
                  ["POS Invoice Item", "transaction_mode", "!=", "Order"]):
            self.assertIn(f, unbooked[0][1])
        self.assertIn(["POS Invoice Item", "custom_is_fulfillment_delivered", "=", 0], unbooked[1][1])
        self.assertIn(["transaction_mode", "not in", ["Delivery", "Order"]], unbooked[2][1])


class ServiceStepsTest(unittest.TestCase):
    """0.2.0: every step but Customer told is the service's alone (the walk of 19 Dec on a 26.12.0 site)."""

    ADMIN = "admin@shop.example"

    def setUp(self):
        self.shop = Shop()
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop,
                               now=lambda: NOW)

    def line(self, row="r1"):
        return [ln for ln in self.shop.lines.values() if ln["order_line"] == row][0]

    def waiting(self):
        self.shop.order("SO1", "r1", "PHONE", 1, inv="PI1")
        self.svc.pass_site(self.shop)
        return self.line()

    def test_a_step_is_two_writes_the_mark_then_the_step(self):
        ln = self.waiting()
        self.shop.writes.clear()
        self.shop.bins[("PHONE", "Store A")] = 1
        self.assertEqual(self.svc.pass_site(self.shop)["in_stock"], 1)
        self.assertEqual([b for _, b in self.shop.writes],
                         [{wfs.MARK: "Came in"}, {"workflow_state": wfs.IN_STOCK, wfs.MARK: None}])
        self.assertEqual((ln["workflow_state"], ln[wfs.MARK]), (wfs.IN_STOCK, None))

    def test_a_new_person_to_tell_goes_first_into_in_stock_and_with_the_step_out_of_it(self):
        ln = self.waiting()
        self.shop.tells["Store A"] = "new@a"
        self.shop.bins[("PHONE", "Store A")] = 1
        self.shop.writes.clear()
        self.svc.pass_site(self.shop)                              # into In stock: one e-mail, to the new person
        self.assertEqual([b for _, b in self.shop.writes],
                         [{"tell": "new@a", wfs.MARK: "Came in"}, {"workflow_state": wfs.IN_STOCK, wfs.MARK: None}])
        self.shop.tells["Store A"] = "newer@a"
        self.shop.bins[("PHONE", "Store A")] = 0                   # sold to a walk-in in the same pass
        self.shop.writes.clear()
        self.svc.pass_site(self.shop)                              # out of In stock: never "newly named" on the way
        self.assertEqual([b for _, b in self.shop.writes],
                         [{wfs.MARK: "Gone again"}, {"tell": "newer@a", "workflow_state": wfs.WAITING, wfs.MARK: None}])
        self.assertEqual((ln["workflow_state"], ln["tell"]), (wfs.WAITING, "newer@a"))

    def test_close_writes_its_reason_with_the_step_never_before(self):
        ln = self.waiting()
        self.shop.writes.clear()
        self.shop.so[0]["status"] = "Closed"
        self.svc.pass_site(self.shop)
        first, second = [b for _, b in self.shop.writes]
        self.assertEqual(first, {wfs.MARK: "Close"})
        self.assertEqual(second, {"workflow_state": wfs.CLOSED, "closed_why": wfs.ORDER_CLOSED, wfs.MARK: None})
        self.assertEqual(ln["workflow_state"], wfs.CLOSED)

    def test_every_service_step_has_its_condition_and_customer_told_none(self):
        for (frm, to), t in STEPS.items():
            if t["allowed"].endswith("Integration"):
                self.assertTrue(t.get("condition"), t["action"])
                self.assertIn(f'doc.checked_move == "{wfs.STEPS[to]}"', t["condition"])
            else:
                self.assertEqual((t["action"], t.get("condition")), ("PP WFS Customer told", None))

    def test_no_person_takes_a_service_step(self):
        """The Administrator holds every role: offered no service step, with a mark of their own or without."""
        ln = self.waiting()
        moves = [(s, n) for (s, n), t in STEPS.items() if t["allowed"].endswith("Integration")]
        self.shop.user = self.ADMIN
        for frm, to in moves:
            for mark in (None, wfs.STEPS[to]):
                rec = dict(ln, workflow_state=frm, **{wfs.MARK: mark})
                rec["modified_by"] = self.ADMIN                          # a person's own save of the mark
                self.assertFalse(step_allowed(rec, to), (frm, to, mark))
        for to in (wfs.IN_STOCK, wfs.HAD, wfs.CLOSED):                     # by the record API, as Desk's Actions save
            with self.assertRaises(app.TenantError):
                self.shop.update(wfs.LINE, ln["name"], {"workflow_state": to})
        self.shop.update(wfs.LINE, ln["name"], {wfs.MARK: "Close"})
        with self.assertRaises(app.TenantError):
            self.shop.update(wfs.LINE, ln["name"], {"workflow_state": wfs.CLOSED})
        self.assertEqual(ln["workflow_state"], wfs.WAITING)

    def test_the_staff_still_take_customer_told(self):
        ln = self.waiting()
        self.shop.bins[("PHONE", "Store A")] = 1
        self.svc.pass_site(self.shop)
        self.shop.user = "staff@shop.example"
        self.shop.update(wfs.LINE, ln["name"], {"workflow_state": wfs.TOLD})
        self.assertEqual(ln["workflow_state"], wfs.TOLD)

    def test_the_older_app_user_address_meets_the_condition(self):
        self.shop.user = "pp_wfs@integration.invalid"
        ln = self.waiting()
        self.shop.bins[("PHONE", "Store A")] = 1
        self.svc.pass_site(self.shop)
        self.assertEqual(ln["workflow_state"], wfs.IN_STOCK)

    def test_a_step_lost_after_its_mark_is_taken_by_the_next_pass(self):
        ln = self.waiting()
        self.shop.bins[("PHONE", "Store A")] = 1
        self.shop.fail_write = (lambda b: "workflow_state" in b, app.TenantError("PUT -> HTTP 502", 502))
        self.assertEqual(self.svc.pass_site(self.shop)["failed"], 1)
        self.assertEqual((ln["workflow_state"], ln[wfs.MARK]), (wfs.WAITING, "Came in"))
        self.assertEqual(self.svc.pass_site(self.shop)["in_stock"], 1)
        self.assertEqual((ln["workflow_state"], ln[wfs.MARK]), (wfs.IN_STOCK, None))

    def test_a_mark_left_whose_step_is_no_longer_due_is_cleared(self):
        ln = self.waiting()
        self.shop.bins[("PHONE", "Store A")] = 1
        self.shop.fail_write = (lambda b: "workflow_state" in b, app.TenantError("PUT -> HTTP 502", 502))
        self.svc.pass_site(self.shop)
        self.shop.bins[("PHONE", "Store A")] = 0                 # sold to a walk-in before the next pass
        self.svc.pass_site(self.shop)
        self.assertEqual((ln["workflow_state"], ln[wfs.MARK]), (wfs.WAITING, None))
        self.shop.user = self.ADMIN
        self.assertFalse(step_allowed(ln, wfs.IN_STOCK))

    def test_a_site_still_on_the_listed_version_is_moved_in_one_write(self):
        self.shop.listed = True
        ln = self.waiting()
        self.shop.writes.clear()
        self.shop.bins[("PHONE", "Store A")] = 1
        self.assertEqual(self.svc.pass_site(self.shop)["in_stock"], 1)
        self.assertEqual([b for _, b in self.shop.writes], [{"workflow_state": wfs.IN_STOCK}])
        self.assertNotIn(wfs.MARK, ln)

    def test_the_first_new_line_is_made_alone(self):
        self.shop.slow = 0.02
        for i in range(4):
            self.shop.order(f"SO{i}", f"r{i}", "PHONE", 1, inv=f"PI{i}")
        self.assertEqual(self.svc.pass_site(self.shop)["made"], 4)
        self.assertEqual(self.shop.inserting[:2], [("start", self.shop.inserting[0][1]), ("end", self.shop.inserting[0][1])])


class SettingsTest(unittest.TestCase):
    def test_the_library_copy_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_wfs", "IVN_SHOPS_FILE": "/nonexistent"})

    def test_health_answers_and_nothing_else_does(self):
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=Shop())
        self.assertEqual(svc.handle("GET", "/health", {}, b"")[0], 200)
        self.assertEqual(svc.handle("GET", "/", {}, b"")[0], 404)
        self.assertEqual(svc.handle("POST", "/ivendnext/connect", {}, b"{}")[0], 404)      # one retailer: no handshake


if __name__ == "__main__":
    unittest.main()
