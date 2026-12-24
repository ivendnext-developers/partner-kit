"""S59's *Kitchen day*: the figures by hand, the store's own clock and its 05:00 cut, which days are made, and the hourly
pass over a stand-in shop that answers the list reads as a site does (filters on a record's lines, a refused right, a name
taken).

    python3 -m unittest discover -s samples/s59_kitchen_screen/tests -p 'test_*.py'
"""

import calendar
import datetime
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import kitchen_day as kd  # noqa: E402

DAY = datetime.date(2026, 12, 18)       # a Friday
STORE, FAR = "Bistro - BC", "Harbour - BC"
ORDER, LINE, TICKET = app.ORDER, app.LINE, app.TICKET


def send(order, ticket, station, at, dish="Burger", qty=1, **kw):
    return dict({"name": order, "kind": "Send", "ticket": ticket, "station": station, "item_code": dish.upper(), "item_name": dish,
                 "uom": "Nos", "qty": qty, "option_of": "", "signature": dish.upper(), "state": "handed", "sent_at": at,
                 "check_line": None}, **kw)


def tap(order, ticket, at):
    return {"kitchen_order": order, "ticket": ticket, "ready_at": at}


def day(rows, taps=(), free=(), reasons=None, late=10, shift=0):
    return kd.figures(rows, list(taps), list(free), reasons or {}, late, shift)


class Figures(unittest.TestCase):
    def test_k1_time_to_ready_is_from_send_to_the_tap_by_station_and_hour(self):
        f = day([send("a", 1, "Grill", "2026-12-18 19:00:00"), send("a", 2, "Fryer", "2026-12-18 19:00:00"),
                 send("b", 1, "Grill", "2026-12-18 19:59:59"), send("c", 1, "Grill", "2026-12-18 21:00:00")],
                [tap("a", 1, "2026-12-18 19:08:00"), tap("a", 2, "2026-12-18 19:04:30"), tap("b", 1, "2026-12-18 20:12:29"),
                 tap("c", 1, "2026-12-18 21:03:00")])
        self.assertEqual((f["tickets"], f["timed"], f["late"], f["average"]), (4, 4, 1, "7.0"))      # 8 + 4.5 + 12.5 + 3 = 28
        self.assertEqual(f["stations"], [
            {"station": "Fryer", "hour": "19:00", "tickets": 1, "timed": 1, "average": "4.5", "slowest": "4.5", "late": 0},
            {"station": "Grill", "hour": "19:00", "tickets": 2, "timed": 2, "average": "10.3", "slowest": "12.5", "late": 1},
            {"station": "Grill", "hour": "21:00", "tickets": 1, "timed": 1, "average": "3.0", "slowest": "3.0", "late": 0}])

    def test_k2_a_ticket_nobody_tapped_is_counted_and_not_timed(self):
        f = day([send("a", 1, "Printer", "2026-12-18 19:00:00"), send("b", 1, "Printer", "2026-12-18 19:05:00")])
        self.assertEqual((f["tickets"], f["timed"], f["late"], f["average"]), (2, 0, 0, ""))      # blank, never a fast 0.0
        self.assertEqual((f["stations"][0]["average"], f["stations"][0]["slowest"]), ("", ""))

    def test_k3_late_is_the_screens_own_late(self):
        rows = [send("a", 1, "Grill", "2026-12-18 19:00:00"), send("b", 1, "Grill", "2026-12-18 19:00:00")]
        taps = [tap("a", 1, "2026-12-18 19:09:59"), tap("b", 1, "2026-12-18 19:10:00")]
        self.assertEqual(day(rows, taps)["late"], 1)

    def test_k4_a_slip_that_takes_a_dish_off_is_no_ticket_even_when_it_is_tapped(self):
        f = day([send("a", 1, "Grill", "2026-12-18 19:00:00", check_line="l1"),
                 send("a", 2, "Grill", "2026-12-18 19:05:00", kind="Void", check_line="l1")],
                [tap("a", 2, "2026-12-18 19:50:00")], reasons={("a", "l1"): "Dropped"})
        self.assertEqual((f["tickets"], f["timed"], f["stations"][0]["tickets"]), (1, 0, 1))
        self.assertEqual(f["dishes"], [{"at": "19:05", "station": "Grill", "dish": "Burger", "item_code": "BURGER", "qty": 1.0,
                                        "uom": "Nos", "what": "Taken off", "reason": "Dropped"}])

    def test_k5_offline_dishes_are_dishes_never_a_ticket(self):
        f = day([send("a", 0, "Grill", "2026-12-18 19:00:00", qty=3, state="window"),
                 send("a", 0, "Grill", "2026-12-18 19:00:00", dish="Cheese", option_of="BURGER", state="window")])
        self.assertEqual((f["tickets"], f["offline_dishes"], f["stations"]), (0, 3.0, []))

    def test_k6_a_ticket_the_printer_never_printed_is_no_ticket(self):
        f = day([send("a", 1, "Grill", "2026-12-18 19:00:00", state="failed"), send("a", 2, "Grill", "2026-12-18 19:01:00")])
        self.assertEqual(f["tickets"], 1)

    def test_k7_a_void_slip_that_did_not_print_still_took_the_dish_off(self):
        self.assertEqual(len(day([send("a", 0, "Grill", "2026-12-18 19:00:00", kind="Void", state="failed")])["dishes"]), 1)

    def test_k8_a_choice_leaves_with_its_dish_and_is_listed_when_it_leaves_alone(self):
        off = lambda dish, **kw: send("a", kw.pop("t", 2), "Grill", "2026-12-18 19:05:00", dish=dish, kind="Void", **kw)   # noqa: E731
        f = day([off("Burger"), off("Cheese", option_of="BURGER"), off("Bacon", option_of="BURGER", t=3)])
        self.assertEqual([d["dish"] for d in f["dishes"]], ["Burger", "Bacon"])

    def test_k9_a_free_dish_has_its_station_and_reason_and_stays_in_time_order(self):
        free = [{"at": kd.when("2026-12-18 19:02:00"), "station": "Bar", "item_code": "CAKE", "item_name": "Cake", "qty": 1, "uom": "Nos",
                 "reason": "Birthday"}]
        f = day([send("a", 1, "Grill", "2026-12-18 19:05:00", kind="Void")], free=free)
        self.assertEqual([(d["at"], d["what"], d["reason"]) for d in f["dishes"]], [("19:02", "Given free", "Birthday"), ("19:05", "Taken off", "")])

    def test_k10_the_tills_own_word_for_no_reason_is_no_reason(self):
        e = kd.event_of({"verb": "check_void_line", "check": "c", "detail": '{"reason": "voided", "line": "l", "kitchen_order": "o"}'})
        self.assertEqual((e["reason"], e["free"]), ("", False))
        self.assertEqual(kd.event_of({"verb": "check_comp_line", "detail": "not json"})["sent"], False)

    def test_k11_the_record_names_no_one(self):
        e = kd.event_of({"verb": "check_comp_line", "check": "c", "detail": '{"approver": "chef@bistro.example", "line": "l", "sent": true}'})
        self.assertNotIn("chef", json.dumps(e, default=str))


class TheStoresClock(unittest.TestCase):
    def test_c1_the_shift_is_the_stores_zone_against_the_sites_clock(self):
        utc = datetime.datetime(2026, 12, 18, 15, 0, 7)
        self.assertEqual(kd.shift_of("America/Los_Angeles", "2026-12-18 10:00:09.12", utc), -180)       # a New York site
        self.assertEqual(kd.shift_of("Asia/Kolkata", "2026-12-18 17:00:00", utc), 210)                  # a Johannesburg site
        for zone in ("", None, "Mars/Base"):
            self.assertEqual(kd.shift_of(zone, "2026-12-18 10:00:00", utc), 0)

    def test_c2_a_day_is_five_to_five_on_the_stores_clock(self):
        self.assertEqual(kd.window(DAY, 0), ("2026-12-18 05:00:00", "2026-12-19 05:00:00"))
        self.assertEqual(kd.window(DAY, -180), ("2026-12-18 08:00:00", "2026-12-19 08:00:00"))
        f = day([send("a", 1, "Grill", "2026-12-18 22:10:00")], shift=-180)
        self.assertEqual(f["stations"][0]["hour"], "19:00")

    def test_c3_one_in_the_morning_is_still_fridays_and_sorts_last(self):
        f = day([send("a", 1, "Grill", "2026-12-19 01:00:00"), send("b", 1, "Grill", "2026-12-18 23:00:00")])
        self.assertEqual([s["hour"] for s in f["stations"]], ["23:00", "01:00"])

    def test_c4_a_day_is_made_from_six_and_a_missed_one_after(self):
        at = lambda h, m=0: datetime.datetime(2026, 12, 19, h, m)        # noqa: E731
        thursday = DAY - datetime.timedelta(days=1)
        self.assertEqual(kd.due(thursday, at(5, 59)), [])
        self.assertEqual(kd.due(thursday, at(6)), [DAY])
        self.assertEqual(kd.due(DAY, at(23)), [])
        self.assertEqual(len(kd.due(DAY - datetime.timedelta(days=3), at(6))), 3)
        self.assertEqual((len(kd.due(None, at(6))), kd.due(None, at(6))[-1]), (7, DAY))

    def test_c5_the_week_counts_each_ticket_once(self):
        self.assertEqual(kd.week_average([{"timed": 1, "average": 20}, {"timed": 3, "average": "8.0"}]), "11.0")
        self.assertEqual(kd.week_average([{"timed": 0, "average": ""}]), "")
        self.assertEqual(kd.one(8.25), 8.3)


class Site:
    """The retailer's site as the pass reads it: list reads with filters on a record and on its lines."""

    def __init__(self):
        self.data = {
            "PP KSC Kitchen Day": [], "PP KSC Store": [{"store": STORE, "warn_min": 5, "late_min": 10, "parent": "Bistro Co"}],
            "POS Profile": [{"name": "Till 1", "warehouse": STORE}, {"name": "Till 9", "warehouse": FAR}],
            "Warehouse": [{"name": STORE, "custom_mpos_time_zone": None}, {"name": FAR, "custom_mpos_time_zone": "America/Los_Angeles"}],
            ORDER: [], TICKET: [], app.CHECK: [], app.HISTORY: []}
        self.now, self.refuse, self.asked, self.inserted, self.timeout = "2026-12-19 06:10:00", {}, [], [], 4

    def order(self, name, till, rows, created=None, modified=None):
        at = sorted(r["sent_at"] for r in rows)
        self.data[ORDER].append({"name": name, "pos_profile": till, "creation": created or at[0], "modified": modified or at[-1], "lines": rows})

    @staticmethod
    def _hit(v, op, want):
        if op == "in":
            return v in want
        if op == "is":
            return bool(v) == (want == "set")
        v = v if v is not None else ""
        return {"=": v == want, ">=": v >= want, "<": v < want}[op]

    def rows(self, doctype, fields, filters, parent=None, limit=500):
        self.asked.append((doctype, fields, filters))
        assert len(urllib.parse.urlencode({"f": json.dumps(fields), "g": json.dumps(filters)})) < 3600, "the address is too long for a site"
        if doctype in self.refuse:
            raise app.TenantError(f"GET {doctype}", self.refuse[doctype])
        out = []
        for r in self.data[doctype]:
            if not all(self._hit(r.get(f[0]), f[1], f[2]) for f in filters if len(f) == 3):
                continue
            mine = [f[1:] for f in filters if len(f) == 4]
            for ln in r.get("lines") or [{}]:
                if all(self._hit(ln.get(f[0]), f[1], f[2]) for f in mine):
                    out.append({f.split(".")[-1]: ln.get(f[6:]) if f.startswith("lines.") else r.get(f) for f in fields})
        return out[:limit] if limit else out

    def call(self, verb, body=None, query=None):
        assert verb == "station_tickets" and body is None
        self.asked.append((verb, query))
        if (verb, query["store"]) in self.refuse:
            raise app.TenantError(verb, self.refuse[verb, query["store"]])
        return {"as_of": self.now, "tickets": []}

    def insert(self, doctype, body):
        if any((r["store"], r["day"]) == (body["store"], body["day"]) for r in self.data[doctype]):
            raise app.TenantError("POST", 409)
        self.data[doctype].append(body)
        self.inserted.append(body)
        return body


def service(site, utc):
    conf = {"IVN_SHOP_URL": "https://bistro.example.com", "IVN_SHOP_KEY": "k:s", "IVN_LINK_SECRET": "x", "KSC_PAGE_URL": "https://k.example.app"}
    return app.Service(conf, tenant=site, now=lambda: calendar.timegm(utc.timetuple()))


def run(site, utc=datetime.datetime(2026, 12, 19, 4, 10)):       # 06:10 at a site two hours ahead
    return service(site, utc).pass_all()["bistro.example.com"]


class ThePass(unittest.TestCase):
    def friday(self):
        s = Site()
        s.order("a", "Till 1", [send("a", 1, "Grill", "2026-12-18 19:00:00", check_line="l1"),
                                send("a", 2, "Grill", "2026-12-18 19:05:00", kind="Void", check_line="l1")])
        s.order("b", "Till 9", [send("b", 1, "Grill", "2026-12-18 19:00:00")])                # another store's kitchen
        s.order("old", "Till 1", [send("old", 1, "Bar", "2026-12-17 23:00:00", check_line="p1"), send("old", 2, "Bar", "2026-12-18 12:00:00", dish="Tea")],
                created="2026-12-17 23:00:00")                                                   # a tab opened the day before
        s.order("next", "Till 1", [send("next", 1, "Grill", "2026-12-19 05:00:00")])
        s.data[TICKET] = [dict(tap("a", 1, "2026-12-18 19:12:00"), store=STORE, creation="2026-12-18 19:01:00"),
                          dict(tap("a", 2, "2026-12-18 19:59:00"), store=STORE, creation="2026-12-18 19:06:00")]
        ev = lambda verb, check, at, **d: {"verb": verb, "check": check, "creation": at, "detail": json.dumps(d)}       # noqa: E731
        s.data[app.HISTORY] = [ev("check_void_line", "c1", "2026-12-18 19:05:00", line="l1", kitchen_order="a", reason="voided"),      # the till's own
                               ev("check_comp_line", "c1", "2026-12-18 20:00:00", line="l9", sent=True, reason="Birthday"),
                               ev("check_comp_line", "c1", "2026-12-18 20:01:00", line="l8", sent=False, reason="Not cooked"),
                               ev("check_comp_line", "c2", "2026-12-18 20:02:00", line="l7", sent=True, reason="Theirs"),
                               ev("check_open", "c1", "2026-12-18 18:00:00")]
        cl = lambda i, dish, order="old", first=None: {"line_id": i, "item_code": dish.upper(), "item_name": dish, "qty": 1, "uom": "Nos",      # noqa: E731
                                                       "kitchen_order": order, "kitchen_line": first}
        s.data[app.CHECK] = [{"name": "c1", "store": STORE, "lines": [cl("l9", "Cake", first="p1"), cl("l8", "Soup")]},
                             {"name": "c2", "store": FAR, "lines": [cl("l7", "Pie")]}]
        return s

    def test_p1_one_record_a_store_and_day_once(self):
        s = self.friday()
        self.assertEqual(run(s)["made"], 2)                        # Thursday had a tab, Friday a night; the five days before nothing
        self.assertEqual([d["day"] for d in s.inserted], ["2026-12-17", "2026-12-18"])
        f = s.inserted[1]
        self.assertEqual((f["store"], f["tickets"], f["timed"], f["average"], f["late"], f["late_after"]), (STORE, 2, 1, "12.0", 1, 10))
        self.assertEqual([(d["dish"], d["what"], d["station"], d["reason"]) for d in f["dishes"]],
                         [("Burger", "Taken off", "Grill", ""), ("Cake", "Given free", "Bar", "Birthday")])
        self.assertEqual(run(s), {"made": 0, "failed": 0})

    def test_p2_a_day_with_nothing_is_written_only_for_yesterday(self):
        s = Site()
        self.assertEqual(run(s)["made"], 1)
        self.assertEqual((s.inserted[0]["day"], s.inserted[0]["tickets"]), ("2026-12-18", 0))

    def test_p3_an_outage_is_made_good_day_by_day_a_closed_day_too(self):
        s = Site()
        s.data["PP KSC Kitchen Day"] = [{"store": STORE, "day": "2026-12-15", "timed": 2, "average": "9.0"},
                                           {"store": STORE, "day": "2026-12-08", "timed": 50, "average": "40.0"},     # over a week before the first
                                           {"store": FAR, "day": "2026-12-15", "timed": 50, "average": "1.0"}]       # another store's
        run(s)
        self.assertEqual([d["day"] for d in s.inserted], ["2026-12-16", "2026-12-17", "2026-12-18"])
        self.assertEqual([d["average_7"] for d in s.inserted], ["9.0"] * 3)

    def test_p4_a_store_in_another_zone_has_its_own_five_oclock(self):
        s = Site()
        s.data["PP KSC Store"] = [{"store": FAR}]
        s.now = "2026-12-19 06:10:00"                              # a New York site: 03:10 at the store, Friday is not over there
        utc = datetime.datetime(2026, 12, 19, 11, 10)
        s.order("b", "Till 9", [send("b", 1, "Grill", "2026-12-18 07:30:00"), send("b", 2, "Grill", "2026-12-18 08:30:00")])
        run(s, utc)
        self.assertEqual([(d["day"], d["tickets"]) for d in s.inserted], [("2026-12-17", 1)])
        s.now = "2026-12-19 09:10:00"
        run(s, utc + datetime.timedelta(hours=3))
        self.assertEqual((s.inserted[-1]["day"], s.inserted[-1]["tickets"], s.inserted[-1]["stations"][0]["hour"]), ("2026-12-18", 1, "05:00"))

    def test_p5_without_the_right_to_the_zone_the_sites_clock_stands(self):
        s = self.friday()
        s.refuse["Warehouse"] = 403
        self.assertEqual(run(s)["made"], 2)

    def test_p6_a_site_not_updated_yet_costs_one_read_and_nothing_else(self):
        for code in (403, 404):
            s = Site()
            s.refuse["PP KSC Kitchen Day"] = code
            self.assertEqual(run(s), {"state": "not updated yet"})
            self.assertEqual(len(s.asked), 1)

    def test_p7_one_stores_trouble_never_costs_the_next_its_morning(self):
        s = self.friday()
        s.data["PP KSC Store"].insert(0, {"store": "Alpha - BC"})
        s.data["POS Profile"].append({"name": "Till A", "warehouse": "Alpha - BC"})
        s.refuse["station_tickets", "Alpha - BC"] = 403            # no register of the app's user there: the next store gives the time
        real = s.insert

        def insert(doctype, body):
            if body["store"] == "Alpha - BC":
                raise app.TenantError("POST", 417)
            return real(doctype, body)
        s.insert = insert
        self.assertEqual(run(s), {"made": 2, "failed": 1})

    def test_p8_another_pass_that_made_the_day_first_is_no_failure(self):
        s = self.friday()
        real, seen = s.insert, []

        def insert(doctype, body):
            seen.append(body["day"])
            raise app.TenantError("POST", 409)
        s.insert = insert
        self.assertEqual((run(s), seen), ({"made": 0, "failed": 0}, ["2026-12-17", "2026-12-18"]))
        self.assertTrue(real)

    def test_p8b_a_reason_an_app_gave_with_its_void_is_kept(self):
        s = self.friday()
        s.data[app.HISTORY][0]["detail"] = json.dumps({"line": "l1", "kitchen_order": "a", "reason": "Dropped"})
        run(s)
        self.assertEqual(s.inserted[1]["dishes"][0]["reason"], "Dropped")

    def test_p9_the_function_runs_the_pass_on_the_hostings_clock(self):
        s = self.friday()
        app._KEPT["svc"] = service(s, datetime.datetime(2026, 12, 19, 4, 10))
        try:
            self.assertEqual(app.lambda_handler({"ivn_schedule": "pass"}), {"schedule": "pass", "shops": 1})
        finally:
            app._KEPT.clear()
        self.assertEqual(len(s.inserted), 2)

    def many(self, sites, seconds=900):
        """The hosted app's pass over ``sites`` ({name: a stand-in site}), the stores table a file: (what it says, the table)."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        self.addCleanup(app.ksc.use_prefix, "PP KSC")
        store = app.shops.FileStore(os.path.join(tmp, "shops.json"))
        for name, s in sites.items():
            store.put(name, {"site": name, "url": f"https://{name}", "secrets": {"user:ksc@x": "k:s"} if s else {}})
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_ksc", "KSC_PREFIX": "IVENDNEXT KSC", "KSC_PAGE_URL": "https://k.example.app"}, store=store,
                          tenants=lambda url, key: sites[url[8:]], now=lambda: calendar.timegm((2026, 12, 19, 4, 10, 0)), clock=lambda: self.t)
        self.t = 0
        for s in filter(None, sites.values()):
            s.data["IVENDNEXT KSC Kitchen Day"], s.data["IVENDNEXT KSC Store"] = s.data["PP KSC Kitchen Day"], s.data["PP KSC Store"]
        out = svc.pass_all(seconds)
        with open(os.path.join(tmp, "shops.json")) as f:
            self.assertNotIn("pass|", f.read())                 # every claim given back
        return out

    def test_p11_many_retailers_each_with_its_own_morning(self):
        odd = Site()
        odd.data["PP KSC Kitchen Day"] = [{"store": STORE, "day": None}]
        odd.call = lambda *a, **k: {"as_of": 7}.nothing
        good, old = self.friday(), Site()
        old.refuse["IVENDNEXT KSC Kitchen Day"] = 403
        out = self.many({"a.ivendnext.com": odd, "b.ivendnext.com": None, "c.ivendnext.com": old, "d.ivendnext.com": good})
        self.assertEqual(out, {"a.ivendnext.com": {"error": "AttributeError"}, "b.ivendnext.com": {"state": "not_set_up"},
                               "c.ivendnext.com": {"state": "not updated yet"}, "d.ivendnext.com": {"made": 2, "failed": 0}})

    def test_p12_a_slow_chain_stops_in_time_and_goes_on_the_next_hour(self):
        slow, next_ = self.friday(), self.friday()
        slow.data["PP KSC Store"].insert(0, {"store": "Alpha - BC"})
        real = slow.insert

        def insert(doctype, body):
            self.t = 850                                        # less than a minute left of 900 seconds
            return real(doctype, body)
        slow.insert = insert
        self.assertEqual(self.many({"a.ivendnext.com": slow, "b.ivendnext.com": next_}),
                         {"a.ivendnext.com": {"made": 1, "failed": 0, "state": "next hour"}, "b.ivendnext.com": {"state": "next hour"}})
        self.assertEqual({d["store"] for d in slow.inserted}, {"Alpha - BC"})
        slow.insert = real
        self.assertEqual(self.many({"a.ivendnext.com": slow, "b.ivendnext.com": next_}),
                         {"a.ivendnext.com": {"made": 2, "failed": 0}, "b.ivendnext.com": {"made": 2, "failed": 0}})

    def test_p10_every_right_the_pass_uses_is_in_the_manifest(self):
        s = self.friday()
        run(s)
        with open(os.path.join(os.path.dirname(HERE), "manifest.json")) as f:
            m = json.load(f)
        have = {r["doctype"] for r in m["role_rights"] if r["role"] == "PP KSC Integration"} | {d["name"] for d in m["doctypes"]}
        self.assertEqual({a[0] for a in s.asked if a[0] != "station_tickets"} - have, set())
        (kitchen,) = [d for d in m["doctypes"] if d["name"] == "PP KSC Kitchen Day"]
        names = {f["fieldname"] for f in kitchen["fields"]}
        self.assertEqual(set(s.inserted[0]) - names, set())
        for table in ("stations", "dishes"):
            (opt,) = [f["options"] for f in kitchen["fields"] if f["fieldname"] == table]
            (child,) = [d for d in m["doctypes"] if d["name"] == opt]
            self.assertEqual(set(s.inserted[1][table][0]), {f["fieldname"] for f in child["fields"]}, table)


if __name__ == "__main__":
    unittest.main()
