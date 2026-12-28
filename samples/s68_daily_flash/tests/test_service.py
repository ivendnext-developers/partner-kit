"""S68's laptop tests: the real service, a stand-in for the retailer's record API and ``run_report``, and presses signed
exactly as the retailer signs them (base64 HMAC-SHA256 of ``<timestamp>.<body>``).

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'

The bench harness (the Partner Programme's ``appf_fls_bench.py``) presses the real Desk button on a real flash over real
till days and runs the real pass; these prove the service's own duties fast, and are what the mutation canary turns RED. The signing helpers
and the many-retailer shape are S54's (``samples/s54_sell_through/tests/test_service.py``): a defect there is a defect
here."""

import base64
import copy
import datetime
import hashlib
import hmac
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import fls  # noqa: E402
import shops  # noqa: E402
from test_core import A, B, C, CO, LY_TILL, OPENINGS, SALES, TARGETS, TENDERS, TILL_ROWS  # noqa: E402

SECRET = "s68-work-secret"
URL, SITE = "https://shop.example", "shop.example"
NOW = datetime.datetime(2026, 12, 10, 4, 0, tzinfo=datetime.timezone.utc).timestamp()   # 07:00 in Nairobi
CONF = {"IVN_SHOP_URL": URL, "IVN_SHOP_KEY": "k:s", "IVN_WORK_SECRET": SECRET}
DAY = "2026-12-09"
TENDER_COLS = [{"fieldname": f} for f in ("tender", "store", "pos", "cashier", "transaction_id", "sales", "refund", "net")]


def tender_rows():
    return [[r["tender"], r["store"], r["pos"], "", None, r["sales"], r["refund"], r["net"]] for r in TENDERS]


class FakeTenant:
    """The retailer's record API and its Tender Collection Report, and every call."""

    def __init__(self):
        self.reports = {"FLS-1": {"name": "FLS-1", "flash_date": DAY, "company": CO, "workflow_state": fls.DRAFT,
                                  "flash_version": 1, "reopened": 0}}
        self.calls, self.writes, self.inserts, self.refuse, self.refuse_report, self.slow = [], [], [], None, None, {}
        self.terminals = {}           # a till day's terminal fields, by its name; a read returns only the fields it names
        self.zone = "Africa/Nairobi"
        self.till = {DAY: TILL_ROWS[:4], "2025-12-10": LY_TILL}
        self.invoices = {DAY: [{"store": A, "net": 400.0, "count": 1}]}
        self.sold_by_company = {DAY: [{"company": CO, "count": 30}]}
        self.cash_field = True      # the stores carry the engine's cash customer field
        self.zones = {}             # a store's own time zone, where it has one

    def _check(self, kind, timeout=None):
        self.calls.append(kind)
        if self.refuse:
            raise app.TenantError("refused", self.refuse)
        if kind[1] in self.slow:
            self.slow[kind[1]]()

    def doc(self, doctype, name, timeout=None):
        self._check(("doc", doctype, name), timeout)
        if doctype == "System Settings":
            return {"time_zone": self.zone}
        if doctype == "Company":
            return {"name": name, "default_currency": "KES"}
        if doctype == fls.REPORT and name in self.reports:
            return copy.deepcopy(self.reports[name])
        raise app.TenantError("not found", 404)

    def rows(self, doctype, fields, filters, timeout=None, group_by=""):
        self._check(("rows", doctype, json.dumps(filters), group_by), timeout)
        f = {x[0]: x[2] for x in filters if x[1] == "="}
        if doctype == "POS Profile":
            return [{"name": t, "warehouse": s, "company": CO, "customer": "B default" if t == "B-1" else None}
                    for t, s in (("A-1", A), ("A-2", A), ("B-1", B), ("C-1", C))]
        if doctype == "Warehouse":
            if fields != ["*"]:
                raise app.TenantError("a field the stores lack", 417)
            cash = {A: "Walk-in A", B: "Walk-in B"} if self.cash_field else {}
            return [dict({"name": s, "is_group": 0, "custom_mpos_time_zone": self.zones.get(s)},
                         **({"custom_cash_customer": cash.get(s)} if self.cash_field else {})) for s in (A, B, C)]
        if doctype == "POS Invoice" and group_by == "company":
            return self.sold_by_company.get(f.get("posting_date"), [])
        if doctype == "Sales Invoice" and group_by == "company":
            return []
        if doctype == "POS Invoice" and not group_by:
            return copy.deepcopy(SALES) if f.get("posting_date") == DAY else []
        if doctype == "POS Invoice":
            return copy.deepcopy(self.till.get(f.get("posting_date"), []))
        if doctype == "Sales Invoice":
            return copy.deepcopy(self.invoices.get(f.get("posting_date"), []))
        if doctype == fls.TARGET:
            return TARGETS if f.get("target_date") == DAY else []
        if doctype == "POS Opening Entry":
            days = [dict(o, **self.terminals.get(o["name"], {})) for o in OPENINGS]
            if f.get("status") == "Open":
                days = [o for o in days if o["status"] == "Open" and o["period_start_date"][:10] < DAY]
            else:
                days = [o for o in days if o["period_start_date"][:10] == DAY]
            return [{k: o.get(k) for k in fields} for o in days]
        if doctype == "POS Closing Entry":
            return [{"name": "POS-CLO-3", "status": "Queued", "pos_opening_entry": "POS-OPE-3"}]
        if doctype == fls.REPORT:
            return [{k: r.get(k) for k in ("name", "flash_date", "company", "workflow_state")} for r in self.reports.values()]
        if doctype in (fls.VISITORS, fls.PERIOD):          # this stand-in's site is on a version before 0.4
            raise app.TenantError(f"GET {doctype} -> HTTP 403", 403)
        raise AssertionError(f"the stand-in does not know {doctype}")

    def me(self, timeout=None):
        return "app@x"

    def insert(self, doctype, body, timeout=None):
        self._check(("insert", doctype), timeout)
        name = f"FLS-{len(self.reports) + 1}"
        self.reports[name] = dict(body, name=name, workflow_state=fls.DRAFT, flash_version=1, reopened=0)
        self.inserts.append(name)
        return {"name": name}

    def update(self, doctype, name, body, timeout=None):
        self._check(("update", doctype, name), timeout)
        self.writes.append((name, body))
        self.reports[name].update(copy.deepcopy(body))
        return self.reports[name]

    def report(self, name, filters, timeout=None):
        self._check(("report", name, json.dumps(filters, sort_keys=True)), timeout)
        if self.refuse_report:
            raise app.ReportRefused(name, self.refuse_report)
        return {"message": {"columns": TENDER_COLS, "result": tender_rows() if filters["from_date"] == DAY else []}}


def signed(raw, secret=SECRET, ts=None, site=None):
    ts = str(int(ts if ts is not None else time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    h = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}
    if site:
        h[shops.SITE_HEADER] = site
    return h


def body_for(name="FLS-1", doctype=None, records=None):
    recs = records if records is not None else [{"doctype": doctype or fls.REPORT, "name": name, "fields": {"name": name}}]
    return json.dumps({"point": "desk_action/1", "context": {"v": 1, "action": "a", "label": "Work out again",
                                                             "user": "clerk@x", "lang": "en", "idempotency_key": "k",
                                                             "inputs": {}, "records": recs}}).encode()


BEFORE_04 = {"visits": app.NOT_UPDATED, "periods": app.NOT_UPDATED}       # a site not updated still gets its flash


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.shop, self.clock = FakeTenant(), Clock()
        self.svc = app.Service(CONF, tenant=self.shop, now=lambda: NOW, clock=self.clock)

    def press(self, raw=None, headers=None):
        raw = raw if raw is not None else body_for()
        code, body, _ = self.svc.handle("POST", "/fls/work", headers or signed(raw), raw)
        return code, json.loads(body)

    def test_s1_a_press_writes_the_flash_once_with_every_figure(self):
        code, ans = self.press()
        self.assertEqual(code, 200)
        self.assertEqual(ans["message"]["level"], "success")
        self.assertTrue(ans["message"]["body"].startswith("Worked out. Sales 4,200.00 KES"), ans)
        ((name, body),) = self.shop.writes
        self.assertEqual(name, "FLS-1")
        self.assertEqual((body["sales"], body["till_sales"], body["invoice_sales"]), (4200.0, 3800.0, 400.0))
        self.assertEqual(body["tills_not_closed"], 3)
        self.assertEqual(body["currency"], "KES")
        self.assertEqual(body["worked_out_at"], "2026-12-10 07:00:00")        # the site's own clock, Nairobi
        self.assertEqual(body["takings"], 3480.0)           # the report's own: it has the change off already (26.12.0)
        self.assertNotIn("flash_version", body)

    def test_s13_customers_named_and_till_use_are_written_as_counts_only(self):
        self.press()
        name, body = self.shop.writes[-1]
        self.assertEqual(body["capture"], 57.1)
        self.assertEqual([(r["cashier"], r["named"]) for r in body["cashier_lines"]],
                         [("al@x", 1), ("ann@x", 1), ("bo@x", 1), ("cy@x", 1)])
        self.assertEqual([(r["store"], r["hour"], r["sales"]) for r in body["hour_lines"]],
                         [(A, "09:00", 4), (A, "10:00", 1), (B, "12:00", 2)])
        self.assertNotIn("Mary", json.dumps(body))           # no customer is written on the flash
        self.assertIn("A customer was named on 57.1% of till sales.", body["summary"])

    def test_s14_stores_without_a_cash_customer_field_still_work_out(self):
        self.shop.cash_field = False         # every field is read, so a missing field is never named (no HTTP 417)
        self.press()
        _, body = self.shop.writes[-1]
        self.assertEqual([(r["cashier"], r["named"]) for r in body["cashier_lines"]],
                         [("al@x", 1), ("ann@x", 2), ("bo@x", 1), ("cy@x", 1)])   # only B-1's own default is a cash customer

    def test_s15_a_stores_hours_follow_its_own_time_zone(self):
        self.shop.zones = {A: "Africa/Lagos"}           # two hours behind the site's Nairobi
        self.press()
        _, body = self.shop.writes[-1]
        self.assertEqual([(r["store"], r["hour"]) for r in body["hour_lines"]][:2], [(A, "07:00"), (A, "08:00")])

    def test_s16_the_reads_name_each_tills_terminal(self):
        self.assertIn("custom_pos_terminal as terminal", app.TILL_FIELDS)          # By till

    def test_s17_tills_not_closed_are_named_by_the_terminal_the_till_day_read_names(self):
        self.shop.terminals = {"POS-OPE-2": {"custom_active_pos_terminal": "Till C", "custom_shift_start_on_terminal": "Till C"},
                               # closed at the till, its closing Queued: the closing cleared the active terminal, not this
                               "POS-OPE-3": {"custom_active_pos_terminal": None, "custom_shift_start_on_terminal": "Till B"}}
        self.press()
        _, body = self.shop.writes[-1]
        self.assertEqual([r["till"] for r in body["open_tills"]], ["A-2", "Till B", "Till C"])

    def test_s2_the_reads_name_the_day_the_company_last_year_and_the_report(self):
        self.press()
        calls = [c for c in self.shop.calls if c[0] in ("rows", "report")]
        till = [json.loads(c[2]) for c in calls if c[1] == "POS Invoice"]
        nothing_sold = ["base_net_total", "!=", 0]          # a payment on account at the till sold nothing
        no_order = ["transaction_mode", "not in", ["Order", "Delivery", "Quotation"]]     # what an order sold is on its invoice
        self.assertIn([["docstatus", "=", 1], ["company", "=", CO], ["posting_date", "=", DAY], no_order, nothing_sold], till)
        self.assertIn([["docstatus", "=", 1], ["company", "=", CO], ["posting_date", "=", "2025-12-10"], no_order, nothing_sold], till)
        self.assertEqual(sorted(c[3] for c in calls if c[1] == "POS Invoice"), ["", "pos_profile, custom_pos_terminal", "pos_profile, custom_pos_terminal"])
        (one,) = [c for c in calls if c[1] == "POS Invoice" and not c[3]]      # the day's sales one by one: the day's
        self.assertEqual(json.loads(one[2]), [["docstatus", "=", 1], ["company", "=", CO], ["posting_date", "=", DAY],
                                              no_order, nothing_sold])
        inv = [json.loads(c[2]) for c in calls if c[1] == "Sales Invoice"]
        self.assertTrue(inv and all(["is_consolidated", "=", 0] in f and ["is_opening", "!=", "Yes"] in f for f in inv))
        self.assertIn(("rows", fls.TARGET, json.dumps([["target_date", "=", DAY]]), ""), self.shop.calls)
        (rep,) = [json.loads(c[2]) for c in calls if c[0] == "report"]
        self.assertEqual((rep["report_by"], rep["from_date"], rep["to_date"]), ("POS", DAY, DAY))
        opened = [json.loads(c[2]) for c in calls if c[1] == "POS Opening Entry"]
        self.assertEqual(len(opened), 2)
        self.assertTrue(any(["period_start_date", ">=", DAY] in o for o in opened))       # the day's till days
        self.assertTrue(any(["status", "=", "Open"] in o and ["period_start_date", "<", DAY] in o for o in opened))
        (clo,) = [json.loads(c[2]) for c in calls if c[1] == "POS Closing Entry"]
        self.assertEqual(clo, [["company", "=", CO], ["status", "in", ["Queued", "Failed"]]])   # whatever its day

    def test_s3_a_second_press_with_nothing_changed_writes_nothing(self):
        self.press()
        code, ans = self.press()
        self.assertEqual(len(self.shop.writes), 1)
        self.assertTrue(ans["message"]["body"].startswith("No change since it was last worked out."))

    def test_s4_an_approved_flash_is_refused_in_words_and_reads_nothing_else(self):
        self.shop.reports["FLS-1"]["workflow_state"] = fls.APPROVED
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], app.APPROVED_ALREADY.format("FLS-1"))
        self.assertEqual([c[0] for c in self.shop.calls], ["doc"])
        self.assertEqual(self.shop.writes, [])

    def test_s5_the_apps_user_refused_is_said_in_words(self):
        self.shop.refuse = 403
        code, ans = self.press()
        self.assertEqual((code, ans["message"]["body"]), (200, app.REFUSED))

    def test_s5b_a_report_refusing_the_apps_user_is_named_in_words(self):
        self.shop.refuse_report = 417
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], app.REPORT_REFUSED.format(fls.TENDER_REPORT))
        self.assertEqual(self.shop.writes, [])

    def test_s6_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read(self):
        raw = body_for()
        for h in (signed(raw, "other"), signed(raw, ts=time.time() - 3600)):
            code, _ = self.press(raw, h)
            self.assertEqual(code, 401)
        self.assertEqual(self.shop.calls, [])

    def test_s7_a_press_on_anything_but_one_flash_is_refused_before_any_read(self):
        for raw in (body_for(doctype="Item"), body_for(records=[]),
                    body_for(records=[{"doctype": fls.REPORT, "name": "a"}, {"doctype": fls.REPORT, "name": "b"}])):
            code, _ = self.press(raw)
            self.assertEqual(code, 400)
        self.assertEqual(self.shop.calls, [])

    def test_s8_reads_that_take_the_press_time_write_nothing_and_say_so(self):
        def slow():
            self.clock.t += app.BUDGET_S
        self.shop.slow["POS Profile"] = slow
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], app.LATE)
        self.assertEqual(self.shop.writes, [])

    def test_s8c_the_clock_refuses_a_read_once_the_budget_is_spent(self):
        t = app.Clock(2.0, app.READ_S, self.clock)
        self.assertEqual(t.left(), 2.0)
        self.clock.t = 2.0
        with self.assertRaises(app.TenantError):
            t.left()

    def test_s8b_too_little_time_left_for_the_save_writes_nothing(self):
        def slow():
            self.clock.t = app.BUDGET_S - app.SAVE_FROM + 0.1
        self.shop.slow[fls.TARGET] = slow
        code, ans = self.press()
        self.assertEqual(ans["message"]["body"], app.LATE)
        self.assertEqual(self.shop.writes, [])

    def test_s9_a_reopened_flash_is_the_next_version_once(self):
        self.press()
        self.shop.reports["FLS-1"].update(workflow_state=fls.REOPENED, reopened=1)
        code, ans = self.press()
        self.assertTrue(ans["message"]["body"].startswith("Version 2 worked out."), ans)
        self.assertEqual(self.shop.writes[-1][1]["flash_version"], 2)
        self.assertEqual(self.shop.writes[-1][1]["reopened"], 0)
        self.press()
        self.assertEqual(self.shop.reports["FLS-1"]["flash_version"], 2)
        self.assertEqual(len(self.shop.writes), 2)

    def test_s10_the_pass_makes_yesterdays_flash_once_and_works_out_the_drafts(self):
        del self.shop.reports["FLS-1"]
        out = self.svc.pass_all()
        self.assertEqual(out[SITE] if SITE in out else list(out.values())[0], {"made": 1, "worked": 1, "unchanged": 0, "failed": 0, **BEFORE_04})
        (name,) = self.shop.inserts
        self.assertEqual((self.shop.reports[name]["flash_date"], self.shop.reports[name]["company"]), (DAY, CO))
        out = list(self.svc.pass_all().values())[0]
        self.assertEqual(out, {"made": 0, "worked": 0, "unchanged": 1, "failed": 0, **BEFORE_04})
        self.shop.reports[name]["workflow_state"] = fls.APPROVED
        out = list(self.svc.pass_all().values())[0]
        self.assertEqual(out, {"made": 0, "worked": 0, "unchanged": 0, "failed": 0, **BEFORE_04})

    def test_s10d_a_flash_the_pass_cannot_work_out_is_counted_failed_and_said(self):
        self.shop.reports["FLS-1"].update(flash_date=DAY, company="")
        self.shop.sold_by_company = {}
        out = list(self.svc.pass_all().values())[0]
        self.assertEqual(out["failed"], 1)
        self.assertEqual(self.shop.writes, [])

    def test_s10b_the_pass_makes_none_for_a_day_with_no_sales(self):
        del self.shop.reports["FLS-1"]
        self.shop.sold_by_company = {DAY: [{"company": CO, "count": 0}]}
        self.assertEqual(list(self.svc.pass_all().values())[0], {"made": 0, "worked": 0, "unchanged": 0, "failed": 0, **BEFORE_04})
        (inv,) = [json.loads(c[2]) for c in self.shop.calls if c[:2] == ("rows", "Sales Invoice")]
        self.assertEqual(inv[2:], [["is_consolidated", "=", 0], ["is_opening", "!=", "Yes"]])      # a day with opening invoices alone

    def test_s10c_the_pass_uses_the_sites_own_day(self):
        del self.shop.reports["FLS-1"]
        self.shop.zone = "America/Los_Angeles"         # 20:00 on the 9th there: yesterday is the 8th, which sold nothing
        self.assertEqual(list(self.svc.pass_all().values())[0]["made"], 0)

    def test_s11_a_flash_not_found_is_said_in_words(self):
        code, ans = self.press(body_for("FLS-9"))
        self.assertEqual(ans["message"]["body"], "FLS-9, its company or a report was not found.")

    def test_s12_a_flash_with_no_company_says_what_to_fix(self):
        self.shop.reports["FLS-1"]["company"] = ""
        code, ans = self.press()
        self.assertIn("fill the company", ans["message"]["body"])
        self.assertEqual(self.shop.writes, [])

    def test_s13_the_reads_go_side_by_side(self):
        seen, gate = [], threading.Event()

        def wait():
            seen.append(1)
            gate.wait(2)
        def release():
            if len(seen) >= 1:
                gate.set()
        self.shop.slow["POS Profile"] = wait
        self.shop.slow["Warehouse"] = release
        t0 = time.monotonic()
        self.press()
        self.assertLess(time.monotonic() - t0, 1.5)


class Aliases(unittest.TestCase):
    def test_no_sum_is_named_with_one_of_the_databases_own_words(self):
        """The customers' release passes an alias to the database unquoted: ``sum(...) as change`` answered HTTP 500 on the
        demo site (CHANGE is one of the database's own words). Every alias the service names is checked against them."""
        reserved = {"change", "order", "group", "key", "select", "table", "index", "range", "rank", "condition", "desc",
                    "read", "release", "status_", "interval", "match", "option", "usage"}
        aliases = [f.rsplit(" as ", 1)[1] for f in app.TILL_FIELDS + app.INVOICE_FIELDS if " as " in f]
        self.assertTrue(aliases)
        self.assertFalse(set(aliases) & reserved, aliases)


class ManyRetailers(unittest.TestCase):
    def test_the_library_prefix_is_required(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_fls", "IVN_SHOPS_FILE": os.path.join(tempfile.mkdtemp(), "s.json")})

    def test_a_press_before_the_key_arrives_is_answered_in_words_and_reads_nothing(self):
        d = tempfile.mkdtemp()
        conf = {"IVN_LIBRARY_APP": "ivendnext_fls", "IVN_SHOPS_FILE": os.path.join(d, "s.json"), "FLS_PREFIX": "IVENDNEXT FLS"}
        svc = app.Service(conf)
        svc.store.put(SITE, {"url": URL, "secrets": {"ivendnext_fls:sub:work": SECRET}})
        raw = body_for(doctype="IVENDNEXT FLS Report")
        code, body, _ = svc.handle("POST", "/fls/work", signed(raw, site=SITE), raw)
        self.assertEqual((code, json.loads(body)["message"]["body"]), (200, app.NOT_SET_UP))
        fls.use_prefix("PP FLS")


class TestCall(unittest.TestCase):
    def setUp(self):
        self.shop = FakeTenant()
        self.svc = app.Service(CONF, tenant=self.shop)

    def test_a_signed_test_call_is_answered_ok_without_the_handler(self):
        raw = b"{}"
        h = dict(signed(raw), **{"X-iVendNext-Test": "1"})
        code, body, _ = self.svc.handle("POST", "/fls/work", h, raw)
        self.assertEqual(code, 200)
        self.assertEqual(self.shop.calls, [])

    def test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404(self):
        raw = b"{}"
        h = dict(signed(raw), **{"X-iVendNext-Test": "1"})
        code, _, _ = self.svc.handle("POST", "/fls/other", h, raw)
        self.assertEqual(code, 404)

    def test_health(self):
        code, body, _ = self.svc.handle("GET", "/health", {}, None)
        self.assertEqual((code, json.loads(body)), (200, {"ok": 1, "zones": True}))


class ShopApi(unittest.TestCase):
    def test_a_record_name_is_one_path_segment_and_a_redirect_is_not_followed_and_a_report_is_a_form_post(self):
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(("GET", self.path))
                if "redirect" in self.path:
                    self.send_response(302)
                    self.send_header("Location", "http://elsewhere.invalid/")
                    self.end_headers()
                    return
                self._ok({"data": {"name": "x"}})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                seen.append(("POST", self.path, self.headers.get("Content-Type"), self.rfile.read(n).decode()))
                self._ok({"message": {"columns": [], "result": []}})

            def _ok(self, d):
                b = json.dumps(d).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            t = app.Tenant(f"http://127.0.0.1:{srv.server_address[1]}", "k", "s")
            t.doc(fls.REPORT, "FLS-2026-12-09-A/B")
            self.assertEqual(seen[-1][1], "/api/resource/PP%20FLS%20Report/FLS-2026-12-09-A%2FB")
            with self.assertRaises(app.TenantError) as e:
                t.doc(fls.REPORT, "redirect")
            self.assertEqual(e.exception.code, 302)
            t.report(fls.TENDER_REPORT, {"report_by": "POS"})
            self.assertEqual(seen[-1][1], "/api/method/ivendnext_mpos.api.v1.run_report")
            self.assertEqual(seen[-1][2], "application/x-www-form-urlencoded")
        finally:
            srv.shutdown()

    def test_a_report_moved_to_the_background_is_run_now_and_one_too_slow_is_said_as_late(self):
        """iVendNext moves a report to the background after one run of over 15 seconds, anyone's: ``run_report`` then answers no
        rows, unless the call asks for them now. A report that does not answer in time wrote nothing; a save may have."""
        slow = threading.Event()

        class H(http.server.BaseHTTPRequestHandler):
            def _r(self):
                sent = urllib.parse.parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode())
                if slow.is_set():
                    time.sleep(0.6)
                now = sent.get("ignore_prepared_report") == ["1"]
                b = json.dumps({"message": {"columns": [], "result": [{"a": 1}]} if now else {"prepared_report": True, "doc": None}}).encode()
                try:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(b)))
                    self.end_headers()
                    self.wfile.write(b)
                except OSError:             # the caller has gone
                    pass
            do_POST = do_PUT = _r

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            t = app.Tenant(f"http://127.0.0.1:{srv.server_port}", "k", "s")
            self.assertEqual(fls.table(t.report(fls.TENDER_REPORT, {}), fls.TENDER_REPORT), [{"a": 1}])
            slow.set()
            with self.assertRaises(app.TenantError) as e:
                t.report("Tender Collection Report", {}, timeout=0.2)
            self.assertTrue(str(e.exception).endswith("ran out of time"), str(e.exception))
            with self.assertRaises(app.TenantError) as e:
                t.update("PP FLS Report", "A", {}, timeout=0.2)
            self.assertFalse(str(e.exception).endswith("ran out of time"), str(e.exception))
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
