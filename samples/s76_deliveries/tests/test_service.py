"""S76's service against a stand-in retailer: the page opens only for a signed context and a user who is a driver;
the driver sees only their own submitted trips of today; a proof is kept once per stop with its signature and photo as
private files and its workflow step; another driver's stop, a forged session and a stop the store is dealing with, at a
step of the retailer's own too, are refused before anything is written.

    python3 -m unittest discover -s samples/s76_deliveries/tests -p 'test_*.py'
"""

import base64
import hashlib
import hmac
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402
import dlv  # noqa: E402

SECRET = "today-secret-for-tests"
NOW = 1765880000.0                     # 2025-12-16 10:13 UTC
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 50).decode()
JPG = base64.b64encode(b"\xff\xd8" + b"y" * 50).decode()


def context(user, now=NOW, life=900, secret=SECRET):
    payload = {"v": 1, "nonce": "n" * 32, "iat": int(now), "exp": int(now) + life, "lang": "en", "theme": {}}
    if user:
        payload["user"] = user
    raw = json.dumps(payload).encode()
    b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()   # noqa: E731
    return b(raw) + "." + b(hmac.new(secret.encode(), raw, hashlib.sha256).digest())


class Retailer:
    def __init__(self):
        self.zone = "UTC"
        self.db = {"Driver": {"D1": {"name": "D1", "full_name": "Ravi", "user": "ravi@x", "status": "Active"},
                              "D2": {"name": "D2", "full_name": "Sam", "user": "sam@x", "status": "Active"}},
                   dlv.PROOF: {}, "File": {}}
        self.trips = [{"name": "T1", "departure_time": "2025-12-16 08:00:00", "driver": "D1", "docstatus": 1,
                       "stops": [("s1", 1, "DN1", "C1"), ("s2", 2, "DN2", "C2")]},
                      {"name": "T2", "departure_time": "2025-12-16 09:00:00", "driver": "D2", "docstatus": 1,
                       "stops": [("s3", 1, "DN3", "C3")]},
                      {"name": "T0", "departure_time": "2025-12-15 08:00:00", "driver": "D1", "docstatus": 1,
                       "stops": [("s0", 1, "DN0", "C0")]},
                      {"name": "T3", "departure_time": "2025-12-17 00:30:00", "driver": "D1", "docstatus": 1,
                       "stops": [("s4", 1, "DN4", "C4")]}]
        self.notes = {"DN1": [("r1", "TABLE", 1)], "DN2": [("r2", "CHAIR", 4)], "DN3": [("r3", "SOFA", 1)],
                      "DN0": [("r0", "LAMP", 1)], "DN4": [("r4", "RUG", 1)]}
        self.n, self.booked, self.writes = 0, None, 0
        self.refs = {"DN1": ("SINV-1", None), "DN2": (None, "SO-2")}

    def doc(self, doctype, name):
        if doctype == "System Settings":
            return {"time_zone": self.zone}
        return dict(self.db[doctype][name])

    def rows(self, doctype, fields, filters, limit=500, order_by="", group_by=""):
        if doctype == "Driver":
            user = [f for f in filters if f[0] == "user"][0][2]
            return [d for d in self.db["Driver"].values() if d["user"] == user]
        if doctype == "Delivery Trip":
            drivers = [f for f in filters if f[0] == "driver"][0][2]
            lo = [f for f in filters if f[0] == "departure_time" and f[1] == ">="][0][2]
            hi = [f for f in filters if f[0] == "departure_time" and f[1] == "<"][0][2]
            return [{"name": t["name"], "departure_time": t["departure_time"], "driver": t["driver"], "stop": s, "idx": i,
                     "delivery_note": dn, "customer": c, "customer_address": "1 Main St", "customer_contact": ""}
                    for t in self.trips if t["driver"] in drivers and t["docstatus"] == 1 and lo <= t["departure_time"] < hi
                    for s, i, dn, c in t["stops"]]
        if doctype == "Delivery Note":
            names = [f for f in filters if f[0] == "name"][0][2]
            return [{"name": dn, "customer_name": dn + " customer", "contact_mobile": "+1", "set_warehouse": "Store 1",
                     "warehouse": "Store 1", "row": r, "item_code": it, "item_name": it.title(), "qty": q, "uom": "Nos",
                     "till_sale": self.refs.get(dn, (None, None))[0], "sales_order": self.refs.get(dn, (None, None))[1]}
                    for dn in names for r, it, q in self.notes.get(dn, [])]
        if doctype == dlv.PROOF:
            k, op, v = filters[0]
            vals = v if op == "in" else [v]
            got = [dict(p) for p in self.db[dlv.PROOF].values() if p["stop"] in vals]
            if not any("back_item" in f for f in fields):
                return got
            return [dict(p, back_item=(x or {}).get("item"), back_qty=(x or {}).get("qty")) for p in got for x in p.get("refused") or [None]]
        if doctype == dlv.slots.SLOT:
            if self.booked is None:                       # a site not updated yet
                raise app.TenantError("GET Slot -> HTTP 404", 404, "DoesNotExistError")
            fits = lambda b: all(b.get(f, {"status": "Booked"}.get(f, 0)) in v if op == "in" else b.get(f, {"status": "Booked"}.get(f, 0)) == v for f, op, v in filters)      # noqa: E731
            return [dict(b) for b in self.booked if fits(b)]
        raise AssertionError(doctype)

    def insert(self, doctype, body):
        self.n += 1
        self.writes += 1
        name = f"{doctype[:3]}-{self.n}"
        rec = dict(body, name=name)
        if doctype == dlv.PROOF:
            rec.setdefault("workflow_state", dlv.S_RECORDED)
        if doctype == "File":
            rec["file_url"] = f"/private/files/{body['file_name']}"
        self.db[doctype][name] = rec
        return dict(rec)

    def update(self, doctype, name, body):
        self.writes += 1
        rec = self.db[doctype][name]
        state = body.get("workflow_state")
        if doctype == dlv.PROOF and state and state != rec["workflow_state"]:      # the site's own check of a step, on the record as it was
            if rec["workflow_state"] not in dlv.OWN or rec.get("checked_move") != dlv.step_of(state):
                raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "WorkflowPermissionError")
        rec.update(body)
        return dict(self.db[doctype][name])


class Base(unittest.TestCase):
    def setUp(self):
        self.site = Retailer()
        self.svc = app.Service({"IVN_SHOP_URL": "https://chain.example.com", "IVN_SHOP_KEY": "k:s",
                                "IVN_TODAY_SECRET": SECRET}, tenant=self.site, now=lambda: self.now)
        self.now = NOW

    def call(self, verb, **body):
        code, raw, _ = self.svc.handle("POST", f"/dlv/api/{verb}", {}, json.dumps(body).encode())
        self.assertEqual(code, 200, raw)
        return json.loads(raw)

    def open(self, user="ravi@x"):
        return self.call("open", ctx=context(user))

    def proof(self, stop):
        return [p for p in self.site.db[dlv.PROOF].values() if p["stop"] == stop][0]


class OpeningTest(Base):
    def test_a_driver_opens_the_page_as_themselves(self):
        a = self.open()
        self.assertEqual((a["state"], a["user"], a["driver"], a["today"]), ("open", "ravi@x", "Ravi", "2025-12-16"))

    def test_a_forged_run_out_userless_or_non_driver_context_is_refused(self):
        self.assertEqual(self.call("open", ctx=context("ravi@x", secret="nope"))["state"], "unknown")
        self.assertEqual(self.call("open", ctx=context("ravi@x", now=NOW - 2000))["state"], "late")
        self.assertEqual(self.open(user=None)["state"], "no_user")
        self.assertEqual(self.open(user="clerk@x")["state"], "no_driver")

    def test_a_session_lasts_a_shift_then_runs_out(self):
        t = self.open()["t"]
        self.now = NOW + 11 * 3600
        self.assertEqual(self.call("stops", t=t)["state"], "ok")
        self.now = NOW + app.SESSION_S + 1
        self.assertEqual(self.call("stops", t=t)["state"], "late")

    def test_a_forged_session_is_refused(self):
        t = self.open()["t"]
        body, sig = t.split(".")
        self.assertEqual(self.call("stops", t=body + "." + sig[:-2] + "AA")["state"], "late")


class StopsTest(Base):
    def test_a_driver_sees_only_their_own_trips_of_today_in_order(self):
        t = self.open()["t"]
        got = self.call("stops", t=t)["stops"]
        self.assertEqual([s["stop"] for s in got], ["s1", "s2"])          # not Sam's s3, not yesterday's s0
        self.assertEqual(got[0]["items"][0]["item"], "TABLE")             # and not tomorrow's s4 (leaves 00:30)

    def test_today_is_the_sites_own_date(self):
        self.site.zone = "Pacific/Kiritimati"                               # 10:13 UTC is already the 17th there
        got = self.call("stops", t=self.open()["t"])["stops"]
        self.assertEqual([s["stop"] for s in got], ["s4"])


class BookedTest(Base):
    HOURS = {"day": "2025-12-16", "window_words": "09:00 to 13:00", "phone": "+254711"}

    def test_a_stop_shows_the_hours_booked_for_a_sale_and_for_an_order(self):
        self.site.booked = [dict(self.HOURS, till_sale="SINV-1"), dict(self.HOURS, sales_order="SO-2", window_words="13:00 to 18:00")]
        got = self.call("stops", t=self.open()["t"])["stops"]
        self.assertEqual([(s["hours"], s["phone"]) for s in got], [("09:00 to 13:00", "+1"), ("13:00 to 18:00", "+1")])      # the note's own phone first

    def test_a_freed_slot_or_one_not_needed_any_more_shows_no_hours(self):
        self.site.booked = [dict(self.HOURS, till_sale="SINV-1", status="Freed"), dict(self.HOURS, sales_order="SO-2", not_needed=1)]
        self.assertEqual([s["hours"] for s in self.call("stops", t=self.open()["t"])["stops"]], ["", ""])

    def test_a_slot_moved_to_another_day_shows_no_hours_but_its_phone_helps(self):
        self.site.booked = [dict(self.HOURS, till_sale="SINV-1", day="2025-12-17")]
        real = self.site.rows
        self.site.rows = lambda dt, *a, **k: [dict(r, contact_mobile="") if dt == "Delivery Note" else r for r in real(dt, *a, **k)]
        got = self.call("stops", t=self.open()["t"])["stops"][0]
        self.assertEqual((got["hours"], got["phone"]), ("", "+254711"))

    def test_a_site_with_no_slots_shows_what_it_showed_before(self):
        got = self.call("stops", t=self.open()["t"])["stops"]
        self.assertEqual([(s["stop"], s["hours"], s["phone"]) for s in got], [("s1", "", "+1"), ("s2", "", "+1")])


class RecordTest(Base):
    def test_delivered_keeps_one_proof_with_its_signature_and_photo_as_private_files(self):
        t = self.open()["t"]
        a = self.call("record", t=t, stop="s1", outcome="Delivered", received_by="Asha", signature=PNG, photo=JPG)
        self.assertEqual(a["state"], "saved")
        p = self.proof("s1")
        self.assertEqual((p["workflow_state"], p["received_by"], p["recorded_by"], p["driver"], p["store"]),
                         (dlv.S_DELIVERED, "Asha", "ravi@x", "D1", "Store 1"))
        self.assertTrue(p["signature"].endswith(".png") and p["photo"].endswith(".jpg"))
        self.assertTrue(all(f["is_private"] == 1 and f["attached_to_doctype"] == dlv.PROOF for f in self.site.db["File"].values()))
        self.assertEqual(sorted(f["attached_to_field"] for f in self.site.db["File"].values()), ["photo", "signature"])
        self.call("record", t=t, stop="s1", outcome="Delivered", received_by="Asha", signature=PNG, photo=JPG)
        self.assertEqual((len(self.site.db[dlv.PROOF]), len(self.site.db["File"])), (1, 2))   # sent twice: one of each

    def test_a_second_visit_after_nobody_home_needs_its_own_signature_or_photo(self):
        t = self.open()["t"]
        self.call("record", t=t, stop="s1", outcome="Not delivered", reason="Nobody home")
        self.assertIn("signature", self.call("record", t=t, stop="s1", outcome="Delivered", received_by="Asha")["why"])
        self.assertEqual(self.call("record", t=t, stop="s1", outcome="Delivered", received_by="Asha", photo=JPG)["state"], "saved")
        a = self.call("record", t=t, stop="s1", outcome="Delivered", received_by="Asha Rao")      # a correction keeps the photo
        self.assertEqual((a["state"], self.proof("s1")["received_by"]), ("saved", "Asha Rao"))

    def test_delivered_needs_a_signature_or_a_photo(self):
        t = self.open()["t"]
        a = self.call("record", t=t, stop="s1", outcome="Delivered", received_by="Asha")
        self.assertEqual(a["state"], "refused")
        self.assertIn("signature", a["why"])

    def test_a_refusal_goes_to_book_back_and_a_later_delivery_moves_it_back(self):
        t = self.open()["t"]
        part = dict(stop="s2", outcome="Refused in part", reason="Damaged", received_by="Ben", lines=[{"row": "r2", "qty": 1}])
        self.assertIn("signature", self.call("record", t=t, **part)["why"])       # the rest was taken: proof of who took it
        self.call("record", t=t, photo=JPG, **part)
        self.assertEqual((self.proof("s2")["workflow_state"], self.proof("s2")["refused"][0]["qty"], self.proof("s2")["received_by"]),
                         (dlv.S_BACK, 1, "Ben"))
        self.call("record", t=t, stop="s2", outcome="Delivered", received_by="Ben", photo=JPG)
        self.assertEqual(self.proof("s2")["workflow_state"], dlv.S_DELIVERED)

    def test_another_drivers_stop_and_a_booked_back_stop_are_refused(self):
        t = self.open()["t"]
        self.assertIn("not on one of your runs", self.call("record", t=t, stop="s3", outcome="Not delivered",
                                                          reason="Nobody home")["why"])
        self.call("record", t=t, stop="s1", outcome="Not delivered", reason="Nobody home")
        self.proof("s1")["workflow_state"] = dlv.S_BOOKED
        self.assertIn("booked", self.call("record", t=t, stop="s1", outcome="Delivered", received_by="A", photo=JPG)["why"])

    def test_a_correction_at_a_step_of_the_retailers_own_is_refused_before_anything_is_written(self):
        t = self.open()["t"]
        self.call("record", t=t, stop="s1", outcome="Not delivered", reason="Nobody home")
        for state in ("Stockroom checked", "PP DLV Filed", dlv.S_BOOKED):
            self.proof("s1")["workflow_state"] = state
            was, writes = json.dumps(self.proof("s1"), sort_keys=True), self.site.writes
            a = self.call("record", t=t, stop="s1", outcome="Delivered", received_by="A", photo=JPG)
            self.assertEqual((a["state"], json.dumps(self.proof("s1"), sort_keys=True), self.site.writes), ("refused", was, writes), state)
        self.proof("s1")["workflow_state"] = "PP DLV Filed"
        a = self.call("record", t=t, stop="s1", outcome="Delivered", received_by="A", photo=JPG)
        self.assertEqual(a["why"], "The store is already dealing with this stop (Filed). Tell your planner what changed.")
        s = self.call("stops", t=t)["stops"][0]["proof"]                                       # what the page shows of it: kept, with no Save
        self.assertEqual((s["closed"], s["outcome"], s["reason"], s["back"]), (a["why"], "Not delivered", "Nobody home", [{"item_name": "TABLE", "qty": 1.0}]))

    def test_the_finished_mark_follows_the_apps_own_steps(self):
        t = self.open()["t"]
        self.call("record", t=t, stop="s1", outcome="Delivered", received_by="A", photo=JPG)
        self.assertEqual((self.proof("s1")["finished_as"], self.proof("s1")["checked_move"]), ("Delivered", None))
        self.call("record", t=t, stop="s1", outcome="Not delivered", reason="Wrong address")
        self.assertEqual((self.proof("s1")["workflow_state"], self.proof("s1")["finished_as"], self.proof("s1")["checked_move"]), (dlv.S_BACK, None, None))
        self.call("record", t=t, stop="s1", outcome="Not delivered", reason="Damaged")          # the same state: no step, no mark left behind
        self.assertEqual((self.proof("s1")["reason"], self.proof("s1")["checked_move"]), ("Damaged", None))

    def test_a_picture_that_is_not_one_is_refused(self):
        t = self.open()["t"]
        a = self.call("record", t=t, stop="s1", outcome="Delivered", received_by="A", photo=PNG)
        self.assertIn("did not arrive whole", a["why"])


class PageTest(Base):
    def test_the_page_and_its_files_are_served_and_nothing_else(self):
        for path in ("/dlv/today/", "/dlv/today/page.js", "/dlv/today/page.css", "/dlv/today/ivn-kit.js"):
            self.assertEqual(self.svc.handle("GET", path, {}, b"")[0], 200, path)
        self.assertEqual(self.svc.handle("GET", "/dlv/today/app.py", {}, b"")[0], 404)
        self.assertEqual(self.svc.handle("GET", "/health", {}, b"")[0], 200)

    def test_the_library_copy_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_dlv", "IVN_SHOPS_FILE": "/nonexistent"})


if __name__ == "__main__":
    unittest.main()
