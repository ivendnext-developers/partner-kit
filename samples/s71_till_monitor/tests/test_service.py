"""S71's service against a stand-in for the retailer's iVendNext: a pass writes one row per enrolled device and only the
rows that changed, a device with unsent sales and no contact turns at risk once (the site's notification fires on that
change), a device no longer enrolled loses its row, closed days and closings are left out, the reads are the app's rights and nothing else, and the handshake and health answer.

    python3 -m unittest discover -s samples/s71_till_monitor/tests -p 'test_*.py'
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import unittest
import zoneinfo

SAMPLE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SAMPLE, "service"))
import app  # noqa: E402
import tem  # noqa: E402

ZONE = "Africa/Nairobi"
T0 = datetime.datetime(2026, 12, 14, 11, 0, 0, tzinfo=zoneinfo.ZoneInfo(ZONE)).timestamp()
READS = {"Retail Device Trust", "POS Terminal", "POS Profile", "Warehouse", "POS Opening Entry", "POS Closing Entry",
         "System Settings", "PP TEM Till status", "Handheld Device Trust"}


class Shop:
    """The record API over the records a pass reads and writes; a write to ``at_risk`` from 0 to 1 is the site's
    Value Change notification (``notices``)."""

    def __init__(self, clock):
        self.clock = clock
        self.db: dict = {}
        self.calls: list = []
        self.notices: list = []
        self.fail: dict = {}
        self.put("System Settings", "System Settings", time_zone=ZONE)
        for t, s in (("S1-T1", "Store 1"), ("S1-T2", "Store 1"), ("S2-T1", "Store 2")):
            self.put("POS Terminal", t, store=s, hardware_id="")
        self.put("POS Profile", "Store 1 POS", warehouse="Store 1")
        self.put("POS Profile", "Store 2 POS", warehouse="Store 2")
        self.put("Warehouse", "Store 1", pp_tem_alerts_to="mgr1@chain.example.com")
        self.put("Warehouse", "Store 2")
        # what a chain's site keeps beside: a day closed and its closing done, a closing merged (none of it is read)
        self.put("POS Opening Entry", "OPE-OLD", docstatus=1, status="Closed", custom_active_pos_terminal="S1-T1",
                 period_start_date="2026-12-01 08:00:00", user="bo@chain.example.com")
        self.put("POS Opening Entry", "OPE-DRAFT", docstatus=0, status="Open", custom_active_pos_terminal="S1-T2",
                 period_start_date="2026-12-01 08:00:00", user="bo@chain.example.com")
        self.put("POS Closing Entry", "CLO-OLD", status="Submitted", pos_opening_entry="OPE-OLD")

    def local(self, minutes_ago=0) -> str:
        t = datetime.datetime.fromtimestamp(self.clock(), zoneinfo.ZoneInfo(ZONE)) - datetime.timedelta(minutes=minutes_ago)
        return t.replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S.%f")

    def put(self, doctype, name, **values):
        self.db.setdefault(doctype, {})[name] = dict(values, name=name)

    def device(self, name, till, minutes_ago=1, held=0, status="Enrolled"):
        if till:
            self.db["POS Terminal"][till]["hardware_id"] = name      # the till names the device that claimed it
        self.put("Retail Device Trust", name, device_label=name.title(), status=status, claimed_terminal=till,
                 outlet_profile="Store 1 POS", last_contact=self.local(minutes_ago), last_held_count=held,
                 last_held_at=self.local(minutes_ago) if held else None,
                 last_held_by="ana@chain.example.com" if held else None)

    def _fail(self, op, doctype):
        how = self.fail.pop((op, doctype), None)
        if how:
            raise app.TenantError(f"{op} {doctype} -> HTTP {how}", how, "PermissionError")

    def doc(self, doctype, name):
        self.calls.append(("doc", doctype))
        self._fail("doc", doctype)
        return json.loads(json.dumps(self.db[doctype][name]))

    def rows(self, doctype, fields, filters):
        self.calls.append(("rows", doctype))
        self._fail("rows", doctype)
        out = []
        for r in self.db.get(doctype, {}).values():
            ok = True
            for f, op, v in filters:
                got = r.get(f)
                ok &= (got == v) if op == "=" else (got in v) if op == "in" else bool(got)
            if ok:
                out.append(dict(r) if fields == ["*"] else {k: r.get(k) for k in fields})   # "*": every field
        return out

    def insert(self, doctype, body):
        self.calls.append(("insert", doctype))
        self._fail("insert", doctype)
        assert doctype == "PP TEM Till status", doctype
        if body.get("store") and body["store"] not in self.db.get("Warehouse", {}):   # the Store link names no store
            raise app.TenantError(f"POST {doctype} -> HTTP 417", 417, "LinkValidationError")
        self.put(doctype, body["device"], **body)       # named by its device (autoname field:device)
        return self.db[doctype][body["device"]]

    def update(self, doctype, name, body):
        self.calls.append(("update", doctype, name, tuple(sorted(body))))
        self._fail("update", doctype)
        rec = self.db[doctype][name]
        if body.get("at_risk") == 1 and not rec.get("at_risk"):
            self.notices.append(name)
        rec.update(body)
        return rec

    def delete(self, doctype, name):
        self.calls.append(("delete", doctype, name))
        del self.db[doctype][name]

    def writes(self):
        return [c for c in self.calls if c[0] in ("insert", "update", "delete")]


class Clock:
    def __init__(self):
        self.t = T0

    def __call__(self):
        return self.t


def service(shop, clock):
    return app.Service({"IVN_SHOP_URL": "https://chain.example.com", "IVN_SHOP_KEY": "k:s"}, tenant=shop, now=clock)


class PassTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.shop = Shop(self.clock)
        self.shop.device("phone-a", "S1-T1")
        self.shop.device("phone-b", "S1-T2")
        self.shop.device("old", "S2-T1", status="Revoked")
        self.svc = service(self.shop, self.clock)

    def rows(self):
        return self.shop.db.get("PP TEM Till status", {})

    def test_the_first_pass_makes_one_row_per_enrolled_device_and_the_next_writes_nothing(self):
        out = self.svc.pass_all()["chain.example.com"]
        self.assertEqual((out["made"], out["written"], out["deleted"], out["failed"]), (2, 0, 0, 0))
        self.assertEqual(set(self.rows()), {"phone-a", "phone-b"})
        self.assertEqual(self.rows()["phone-a"]["alerts_to"], "mgr1@chain.example.com")
        self.shop.calls.clear()
        out = self.svc.pass_all()["chain.example.com"]
        self.assertEqual((out["made"], out["written"]), (0, 0))
        self.assertEqual(self.shop.writes(), [])

    def test_unsent_sales_with_no_contact_turn_the_row_at_risk_once(self):
        self.shop.device("phone-b", "S1-T2", held=2)
        self.svc.pass_all()
        self.assertEqual(self.rows()["phone-b"]["attention"], tem.UNSENT)
        self.clock.t += 2 * 3600                                     # two hours on: phone-a kept polling, phone-b did not
        self.shop.device("phone-a", "S1-T1", minutes_ago=1)
        self.shop.calls.clear()
        self.svc.pass_all()
        self.assertEqual((self.rows()["phone-b"]["attention"], self.rows()["phone-b"]["at_risk"]), (tem.AT_RISK, 1))
        self.assertEqual(self.shop.notices, ["phone-b"])
        self.assertEqual([c[2] for c in self.shop.writes()], ["phone-b"])     # phone-a polled on: nothing to write
        self.clock.t += 900
        self.shop.device("phone-a", "S1-T1", minutes_ago=1)
        self.shop.calls.clear()
        self.svc.pass_all()
        self.assertEqual(self.shop.notices, ["phone-b"])             # still at risk: no second mail
        self.assertEqual(self.shop.writes(), [])

    def test_a_till_quiet_with_nothing_unsent_mails_nobody(self):
        self.svc.pass_all()
        self.clock.t += 2 * 3600
        self.shop.device("phone-a", "S1-T1", minutes_ago=1)
        self.svc.pass_all()
        self.assertEqual((self.rows()["phone-b"]["attention"], self.shop.notices), (tem.NO_CONTACT, []))

    def test_unsent_sales_sent_clear_the_row(self):
        self.shop.device("phone-b", "S1-T2", minutes_ago=90, held=2)
        self.svc.pass_all()
        self.shop.device("phone-b", "S1-T2", minutes_ago=1, held=0)   # the cashier signed in; the till sent them
        self.svc.pass_all()
        b = self.rows()["phone-b"]
        self.assertEqual((b["attention"], b["at_risk"], b["held_sales"], b["held_by"], b["quiet_since"]),
                         (tem.OK, 0, 0, None, None))

    def test_the_site_clock_decides_not_the_hostings(self):
        self.shop.device("phone-a", "S1-T1", minutes_ago=30, held=1)    # 30 and 90 minutes ago on the site's own clock
        self.shop.device("phone-b", "S1-T2", minutes_ago=90, held=1)    # (three hours ahead of the hosting's)
        self.svc.pass_all()
        self.assertEqual((self.rows()["phone-a"]["attention"], self.rows()["phone-b"]["attention"]), (tem.UNSENT, tem.AT_RISK))

    def test_a_device_revoked_since_loses_its_row(self):
        self.svc.pass_all()
        self.shop.db["Retail Device Trust"]["phone-b"]["status"] = "Revoked"
        out = self.svc.pass_all()["chain.example.com"]
        self.assertEqual(out["deleted"], 1)
        self.assertNotIn("phone-b", self.rows())

    def test_unsent_sales_and_an_open_day_reach_the_row_and_closed_days_do_not(self):
        self.shop.device("phone-a", "S1-T1", minutes_ago=1, held=3)
        yesterday = datetime.datetime.fromtimestamp(self.clock(), zoneinfo.ZoneInfo(ZONE)) - datetime.timedelta(days=1)
        self.shop.put("POS Opening Entry", "OPE-1", docstatus=1, status="Open", custom_active_pos_terminal="S1-T2",
                      period_start_date=yesterday.strftime("%Y-%m-%d %H:%M:%S"), user="bo@chain.example.com")
        self.shop.put("POS Closing Entry", "CLO-1", status="Queued", pos_opening_entry="OPE-1")
        self.svc.pass_all()
        a, b = self.rows()["phone-a"], self.rows()["phone-b"]
        self.assertEqual((a["attention"], a["held_sales"], a["held_by"], a["day"]), (tem.UNSENT, 3, "ana@chain.example.com", None))
        self.assertEqual((b["attention"], b["day"], b["why_not_closed"]), (tem.DAY_OPEN, "OPE-1", "Closing queued: CLO-1"))

    def test_a_store_with_no_one_named_sends_to_it_alone(self):
        self.shop.device("phone-c", "S2-T1")
        self.svc.pass_all()
        self.assertEqual((self.rows()["phone-c"]["store"], self.rows()["phone-c"]["alerts_to"]), ("Store 2", None))

    def test_the_pass_reads_only_what_the_apps_role_may_read(self):
        self.svc.pass_all()
        read = {c[1] for c in self.shop.calls if c[0] in ("rows", "doc")}
        self.assertEqual(read, READS)
        self.assertEqual({c[1] for c in self.shop.writes()}, {"PP TEM Till status"})

    def test_a_refused_read_writes_nothing_and_says_so(self):
        self.shop.fail[("rows", "Retail Device Trust")] = 403
        out = self.svc.pass_all()["chain.example.com"]
        self.assertIn("HTTP 403", out["error"])
        self.assertEqual(self.shop.writes(), [])

    def test_one_refused_write_does_not_stop_the_others(self):
        self.shop.fail[("insert", "PP TEM Till status")] = 417
        out = self.svc.pass_all()["chain.example.com"]
        self.assertEqual((out["made"], out["failed"]), (1, 1))
        out = self.svc.pass_all()["chain.example.com"]          # the next pass makes the one that failed
        self.assertEqual((out["made"], out["failed"]), (1, 0))


class HandheldPassTest(unittest.TestCase):
    """0.2: the pass lists iVendNext Handheld's enrolled devices beside the tills; a refused read is no Handheld; a site
    still on 0.1 (rows with no kind) is neither given Handheld rows nor written again for a kind."""

    def setUp(self):
        self.clock = Clock()
        self.shop = Shop(self.clock)
        self.shop.device("phone-a", "S1-T1")
        self.shop.put("Handheld Device Trust", "scan-1", device_label="Scanner 1", warehouse="Store 1", status="Enrolled",
                      last_contact=self.shop.local(60 * 24 * 20), held_count=4, held_count_at=self.shop.local(60 * 24 * 20))
        self.shop.put("Handheld Device Trust", "scan-2", device_label="Scanner 2", warehouse="Store 2", status="Enrolled",
                      last_contact=self.shop.local(60 * 24 * 2), held_count=0, held_count_at=None)
        self.shop.put("Handheld Device Trust", "scan-old", device_label="Old", warehouse="Store 2", status="Revoked",
                      last_contact=self.shop.local(5), held_count=0, held_count_at=None)
        self.svc = service(self.shop, self.clock)

    def rows(self):
        return self.shop.db.get("PP TEM Till status", {})

    def test_handhelds_are_rows_of_their_own_kind_and_an_unsent_silent_one_alerts(self):
        self.svc.pass_all()
        r = self.rows()
        self.assertEqual(set(r), {"phone-a", "HH-scan-1", "HH-scan-2"})
        self.assertEqual((r["HH-scan-1"]["kind"], r["HH-scan-1"]["attention"], r["HH-scan-1"]["at_risk"],
                          r["HH-scan-1"]["held_sales"], r["HH-scan-1"]["alerts_to"]),
                         ("Handheld", "Unsent sales, no contact", 1, 4, "mgr1@chain.example.com"))
        self.assertEqual((r["HH-scan-2"]["attention"], r["phone-a"]["kind"]), ("OK", "Till"))
        self.shop.calls.clear()
        out = self.svc.pass_all()["chain.example.com"]
        self.assertEqual((out["made"], out["written"], out["deleted"]), (0, 0, 0))      # nothing moved: nothing written

    def test_a_handheld_at_a_store_the_site_no_longer_has_is_listed_with_store_blank(self):
        """0.3: the site refuses a row whose Store names no store (417), on every pass; the row is written with Store
        and Alerts to blank instead, and a later pass writes nothing more."""
        self.shop.put("Handheld Device Trust", "scan-gone", device_label="Scanner gone", warehouse="Closed store",
                      status="Enrolled", last_contact=self.shop.local(5), held_count=0, held_count_at=None)
        out = self.svc.pass_all()["chain.example.com"]
        self.assertEqual(out["failed"], 0)
        r = self.rows()["HH-scan-gone"]
        self.assertEqual((r["store"], r["alerts_to"], r["kind"], r["attention"]), (None, None, "Handheld", "OK"))
        self.assertEqual(self.rows()["HH-scan-1"]["store"], "Store 1")      # a store the site has stays,
        self.assertEqual(self.rows()["HH-scan-2"]["store"], "Store 2")      # with no one named for it too
        out = self.svc.pass_all()["chain.example.com"]
        self.assertEqual((out["made"], out["written"], out["failed"]), (0, 0, 0))

    def test_a_kept_row_whose_store_goes_is_written_blank(self):
        """0.3: a Handheld already listed whose store the site no longer has: its row is written with Store and Alerts
        to blank, never refused."""
        self.svc.pass_all()
        self.assertEqual(self.rows()["HH-scan-1"]["store"], "Store 1")
        self.shop.db["Handheld Device Trust"]["scan-1"]["warehouse"] = "Store gone"
        out = self.svc.pass_all()["chain.example.com"]
        self.assertEqual((out["written"], out["failed"]), (1, 0))
        self.assertEqual((self.rows()["HH-scan-1"]["store"], self.rows()["HH-scan-1"]["alerts_to"]), (None, None))

    def test_a_refused_handheld_read_is_no_handheld_and_the_tills_go_on(self):
        for code in (403, 404, 417):                 # no grant; no Handheld on the site; a refused field
            self.shop.db.pop("PP TEM Till status", None)
            self.shop.fail[("rows", "Handheld Device Trust")] = code
            out = self.svc.pass_all()["chain.example.com"]
            self.assertNotIn("error", out, code)
            self.assertEqual(set(self.rows()), {"phone-a"}, code)

    def test_a_0_1_site_gets_no_handheld_and_no_kind(self):
        self.shop.put("PP TEM Till status", "phone-a", device="phone-a", device_label="Phone-A", attention="OK",
                      severity=6, at_risk=0)               # a 0.1 row: no kind field on the site
        self.svc.pass_all()
        self.svc.pass_all()
        self.assertEqual(set(self.rows()), {"phone-a"})
        writes = [c for c in self.shop.calls if c[0] == "update"]
        self.assertFalse([c for c in writes if "kind" in c[3]])


class RoutesTest(unittest.TestCase):
    def test_health_and_nothing_else_answers_unsigned(self):
        clock = Clock()
        svc = service(Shop(clock), clock)
        code, body, _ = svc.handle("GET", "/health", {}, b"")
        self.assertEqual((code, json.loads(body)["ok"]), (200, 1))
        self.assertEqual(svc.handle("GET", "/", {}, b"")[0], 404)
        self.assertEqual(svc.handle("POST", "/tem/anything", {}, b"{}")[0], 404)

    def test_a_connect_with_no_library_key_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            svc = app.Service({"IVN_LIBRARY_APP": "pp_tem", "TEM_PREFIX": "PP TEM",
                               "IVN_SHOPS_FILE": os.path.join(d, "shops.json")})
            code, body, _ = svc.handle("POST", "/ivendnext/connect", {"X-iVendNext-Site": "chain.example.com"},
                                       json.dumps({"site": "chain.example.com"}).encode())
            self.assertIn(code, (400, 401, 403))
            self.assertIn("refused", json.loads(body))
            self.assertEqual(svc.pass_all(), {})                  # nobody connected: nothing to pass over

    def test_the_library_copy_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_tem", "IVN_SHOPS_FILE": "/nonexistent/x.json"})


if __name__ == "__main__":
    unittest.main()
