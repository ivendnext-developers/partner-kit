"""S90's service on the stand-in site: the pass, the hour, the night, and the till's signed call.

    python3 -m unittest discover -s samples/s90_digital_codes/tests -p 'test_*.py'
"""

import base64
import contextlib
import datetime
import hashlib
import hmac
import io
import json
import os
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import scenarios
import standin

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools", "contracts"))
from reading_point import ReadingPoint  # noqa: E402

app, dc = standin.app, scenarios.dc
SECRET = "standin-secret"


class Quiet(unittest.TestCase):
    def setUp(self):
        self.out = io.StringIO()
        held = contextlib.redirect_stdout(self.out)
        held.__enter__()
        self.addCleanup(held.__exit__, None, None, None)
        dc.use_prefix("PP DGC")


class PassTest(Quiet):
    def setUp(self):
        super().setUp()
        self.w = scenarios.stand_in(0)
        self.boss, self.site = self.w.boss, self.w.site

    def batch(self, name):
        return self.site.kept[dc.BATCH][name]

    def raw(self, n, length=12, codes=None, **more):
        b = self.boss.insert(dc.BATCH, {"item": self.w.item, "face_value": 50, "currency": "AED", "code_length": length, **more})["name"]
        for i in range(n):
            self.boss.insert(dc.CODE, {"batch": b, "code": codes[i] if codes else f"{self.site.now()[-6:]}{i:06d}"})
        return b

    def test_a_load_sells_only_once_it_was_looked_at(self):
        b = self.raw(3)
        self.assertEqual(self.w.ask(self.w.line()), ("refuse", dc.NONE_LEFT))
        self.w.quarter()
        self.assertEqual(self.batch(b)["left_now"], 3)
        self.assertEqual(self.w.ask(self.w.line())[0], "issued")
        self.boss.insert(dc.CODE, {"batch": b, "code": "NEWER0000001"})         # a second file in the same batch waits too
        for _ in range(2):
            self.w.ask(self.w.line())
        self.assertEqual(self.w.ask(self.w.line()), ("refuse", dc.NONE_LEFT))
        self.w.quarter()
        self.assertEqual(self.w.ask(self.w.line())[0], "issued")

    def test_a_damaged_load_is_stopped_before_a_sale_and_sells_once_it_is_right(self):
        b = self.raw(5, length=11)
        self.w.quarter()
        self.assertTrue(self.batch(b)["stop_selling"] and "correct Code length" in self.batch(b)["note"])
        self.assertEqual(self.w.ask(self.w.line()), ("refuse", dc.NONE_LEFT))
        self.boss.update(dc.BATCH, b, {"code_length": 12, "stop_selling": 0})
        self.w.quarter()
        self.assertEqual([self.w.ask(self.w.line())[0] for _ in range(5)], ["issued"] * 5)

    def test_only_the_newest_codes_of_a_load_are_read(self):
        b, read = self.raw(80), []
        door = self.w.service()
        rows = door.rows
        door.rows = lambda dt, fields, *a, **k: [read.append(r) or r for r in rows(dt, fields, *a, **k)] if fields == ["code"] else rows(dt, fields, *a, **k)
        self.w.quarter(door)
        self.assertEqual((len(read), self.batch(b)["left_now"]), (dc.LOOK, 80))

    def test_a_short_code_among_good_ones_is_set_aside_when_drawn_and_goes_back_when_the_length_is_right(self):
        b = self.raw(60)
        self.w.quarter()
        first = sorted(self.site.kept[dc.CODE])[0]
        self.site.kept[dc.CODE][first]["code"] = "SHORT"
        line = self.w.line()
        self.assertEqual(self.w.ask(line)[0], "issued")
        self.assertEqual((self.site.kept[dc.CODE][first]["status"], self.batch(b)["note"]), (dc.SET_ASIDE, dc.ODD_CODE))
        self.w.quarter()
        self.assertEqual(self.site.kept[dc.CODE][first]["status"], dc.SET_ASIDE)
        self.boss.update(dc.BATCH, b, {"code_length": 5})
        self.w.quarter()
        self.assertEqual(self.site.kept[dc.CODE][first]["status"], dc.AVAILABLE)

    def test_the_counts_and_running_low(self):
        self.w.load(25)
        for _ in range(3):
            self.w.ask(self.w.line())
        self.w.quarter()
        s = self.site.kept[dc.STOCK][self.w.item]
        self.assertEqual((s["left_now"], s["given"], s["running_low"], s["warn_below"]), (22, 3, 0, 20))
        for _ in range(3):
            self.w.ask(self.w.line())
        self.w.quarter()
        s = self.site.kept[dc.STOCK][self.w.item]
        self.assertEqual((s["left_now"], s["running_low"]), (19, 1))
        stamp = s["modified"]
        self.w.quarter()
        self.assertEqual(self.site.kept[dc.STOCK][self.w.item]["modified"], stamp)      # nothing changed: nothing is saved

    def test_the_earliest_date_sells_first_and_a_stopped_or_past_batch_never(self):
        late, soon = self.w.load(2, use_by="2027-06-01"), self.w.load(2, use_by="2026-12-24")
        past, stopped = self.w.load(2, use_by="2026-12-23"), self.w.load(2, use_by="2026-12-24")
        self.boss.update(dc.BATCH, stopped, {"stop_selling": 1})
        got = [self.w.ask(self.w.line()) for _ in range(5)]
        self.assertEqual([self.site.kept[dc.CODE][g[1]]["batch"] for g in got[:4]], [soon, soon, late, late])
        self.assertEqual(got[4], ("refuse", dc.NONE_LEFT))
        self.assertEqual({c["status"] for c in self.w.codes(batch=past)}, {dc.AVAILABLE})

    def test_the_price_that_is_not_the_face_value_is_refused_and_no_code_moves(self):
        self.w.load(3)
        for more in ({"face_minor": 4500}, {"currency": "USD"}):
            line = self.w.line(**more)
            self.assertEqual(self.w.ask(line), ("refuse", dc.NOT_FACE))
            self.assertEqual(self.w.ask({**line, "face_minor": 5000, "currency": "AED"}), ("refuse", dc.NOT_FACE))      # one outcome a line
        self.assertEqual(len(self.w.codes(status=dc.AVAILABLE)), 3)
        self.assertEqual(self.w.ask(self.w.line(amount=30.0))[0], "issued")             # discounted: the list price is the face

    def test_a_used_up_batch_at_another_price_refuses_nobody(self):
        self.w.load(1, use_by="2027-01-01", face_value=60)
        self.w.load(3)
        self.w.ask(self.w.line(face_minor=6000))                                        # the pass has not counted it yet
        self.assertEqual(self.w.ask(self.w.line())[0], "issued")

    def test_a_batch_past_its_date_does_not_sell_and_sells_again_once_the_date_is_right(self):
        b = self.w.load(4, use_by="2026-01-31")
        for _ in range(2):
            p = self.w.quarter()
            p.hour()
        s = self.site.kept[dc.STOCK][self.w.item]
        self.assertEqual((s["left_now"], s["expired"], s["running_low"]), (0, 4, 1))
        self.assertEqual(self.w.ask(self.w.line()), ("refuse", dc.NONE_LEFT))
        self.boss.update(dc.BATCH, b, {"use_by": "2027-01-31"})
        self.assertEqual(self.w.ask(self.w.line())[0], "issued")

    def test_a_code_that_was_named_is_not_claimed_from_a_batch_stopped_since(self):
        soon = self.w.load(3, use_by="2026-12-31")
        late = self.w.load(3)
        line = self.w.line()
        named = scenarios.Tap(self.w.service(), 3, "cut")               # cut right after the code sale named its code
        self.w.ask(line, named)
        self.assertEqual((named.log, self.w.sale(line)["state"]), (["insert", "rows", "rows", "update"], dc.CLAIMING))
        self.boss.update(dc.BATCH, soon, {"stop_selling": 1})
        self.assertEqual(self.site.kept[dc.CODE][self.w.ask(line)[1]]["batch"], late)

    def test_running_low_goes_by_the_items_own_number_and_by_what_may_sell(self):
        b = self.w.load(30)
        self.assertEqual(self.site.kept[dc.STOCK][self.w.item]["running_low"], 0)
        self.boss.update(dc.STOCK, self.w.item, {"warn_below": 31})
        self.w.quarter()
        self.assertEqual(self.site.kept[dc.STOCK][self.w.item]["running_low"], 1)
        self.boss.update(dc.STOCK, self.w.item, {"warn_below": 5})
        self.boss.update(dc.BATCH, b, {"stop_selling": 1})
        self.w.quarter()
        s = self.site.kept[dc.STOCK][self.w.item]
        self.assertEqual((s["left_now"], s["running_low"]), (30, 1))

    def test_a_note_goes_once_the_batch_is_right_so_that_the_next_trouble_tells_again(self):
        b = self.raw(5, length=11)
        self.w.quarter()
        self.w.quarter()
        self.assertTrue(self.batch(b)["note"])                                          # still stopped: it still says why
        self.boss.update(dc.BATCH, b, {"code_length": 12, "stop_selling": 0})
        self.w.quarter()
        self.assertEqual(self.batch(b)["note"], "")

    def test_none_left_is_believed_on_a_second_read_only(self):
        self.w.load(3)
        door, empty = self.w.service(), []
        rows = door.rows
        door.rows = lambda dt, *a, **k: [] if dt == dc.BATCH and not empty and not empty.append(1) else rows(dt, *a, **k)
        self.assertEqual(self.w.ask(self.w.line(), door)[0], "issued")

    def test_head_office_hears_of_a_price_before_a_customer_does(self):
        self.w.load(3)
        for name, pl, store in (("T1", "Shop", "Mall"), ("T2", "Shop", "Mall"), ("T3", "Airport", "Gate")):
            self.site.kept["POS Profile"][name] = {"name": name, "selling_price_list": pl, "warehouse": store, "disabled": 0, "currency": "AED"}
        self.site.price.update({("T1", self.w.item): 50, ("T3", self.w.item): 55})
        self.site.kept["POS Profile"]["Old"] = {"name": "Old", "selling_price_list": "Closed", "warehouse": "Shut", "disabled": 1, "currency": "AED"}
        p = app.Pass(self.w.service(), self.w.now())
        self.site.asked.clear()
        p.hour()
        self.assertEqual(sum(a[1] == "CALL" for a in self.site.asked), 2)               # once for each price list and store
        s = self.site.kept[dc.STOCK][self.w.item]
        self.assertEqual((s["price_differs"], s["price_where"]), (1, "The codes' face value is 50.00 AED.\nAirport, Gate: 55.00 AED"))
        self.site.price[("T3", self.w.item)] = 50
        p.hour()
        self.assertEqual((self.site.kept[dc.STOCK][self.w.item]["price_differs"], self.site.kept[dc.STOCK][self.w.item]["price_where"]), (0, ""))

    def test_a_record_somebody_is_saving_waits_for_the_next_pass(self):
        b = self.raw(3)
        door = self.w.service()
        update = door.update

        def busy(dt, name, body):
            if dt == dc.BATCH:
                self.boss.update(dc.BATCH, name, {"batch_reference": "V-1"})
            return update(dt, name, body)
        door.update = busy
        self.w.quarter(door)
        self.assertEqual((self.batch(b)["batch_reference"], self.batch(b)["left_now"]), ("V-1", 0))
        self.w.quarter()
        self.assertEqual(self.batch(b)["left_now"], 3)

    # ── the night ──

    def invoice(self, line, **more):
        self.site.kept["POS Invoice"][line["sale"]] = {"name": line["sale"], "posting_date": "2026-12-24", "docstatus": 1, "is_return": 0, "creation": "2026-12-24 11:00:00", "items": [
            {"name": line["line"], "item_code": self.w.item, "amount": line["amount"], "net_amount": line["amount"], "distributed_discount_amount": 0, "pos_invoice_item": None}], **more}

    def night(self, day=25):
        app.Pass(self.w.service(), datetime.datetime(2026, 12, day, 2, 5)).night()
        return self.site.kept[dc.CHECK].get(f"{self.w.item} 2026-12-24")

    def test_the_night_names_what_differs_and_a_mended_day_clears(self):
        self.w.load(9)
        good, late, below, gone = self.w.line(), self.w.line(), self.w.line(amount=45.0), self.w.line()
        for x in (good, below):
            self.w.ask(x)
            self.invoice(x)
        self.invoice(late)
        self.w.ask(gone)                                                                # its sale was never booked
        d = self.night(26)
        self.assertEqual((d["sold_lines"], d["codes_given"], d["lines_waiting"], d["below_lines"], d["below_total"], d["needs_look"]), (3, 2, 1, 1, 5.0, 1))
        self.assertIn(f"{late['key']}: paid more than a day ago", d["what_differs"])
        self.assertIn(f"{gone['key']}: given or asked for", d["what_differs"])
        self.w.ask(late)
        self.invoice(gone)
        d = self.night(27)
        self.assertEqual((d["what_differs"], d["codes_given"], d["lines_waiting"], d["below_lines"]), ("", 4, 0, 1))

    def test_a_day_with_nothing_to_show_has_no_record_and_a_needs_look_comes_with_a_save_after_it_is_made(self):
        self.w.load(5)
        line = self.w.line()
        self.w.ask(line)
        self.invoice(line)
        self.assertIsNone(self.night())
        self.invoice(line, docstatus=2)
        seen = []
        real = standin.Door.insert
        self.addCleanup(setattr, standin.Door, "insert", real)
        standin.Door.insert = lambda door, dt, body: seen.append((dt, body)) or real(door, dt, body)
        self.assertEqual(self.night()["needs_look"], 1)
        self.assertEqual(seen, [(dc.CHECK, {"item": self.w.item, "day": "2026-12-24"})])        # a notification fires on a change only

    def test_a_day_that_was_flagged_clears_on_a_night_with_nothing_at_all(self):
        self.w.load(5)
        name = self.w.codes()[0]["name"]
        self.site.kept[dc.CODE][name].update(status=dc.ISSUED, line_key="POS-9:r9", issued_on="2026-12-24 11:00:00")
        self.assertEqual(self.night()["needs_look"], 1)
        self.site.kept[dc.CODE][name].update(status=dc.AVAILABLE, line_key="", issued_on=None)
        d = self.night(26)
        self.assertEqual((d["needs_look"], d["what_differs"]), (0, ""))

    def test_a_sale_of_another_date_is_no_sale_without_its_line(self):
        self.w.load(5)
        line = self.w.line()
        self.w.ask(line)
        self.invoice(line, posting_date="2026-12-20")
        self.assertIsNone(self.night())

    def test_todays_sales_wait_for_their_own_night(self):
        self.w.load(5)
        line = self.w.line(amount=45.0)
        self.w.ask(line)
        self.invoice(line)
        self.assertIsNone(self.night(24))
        self.assertEqual(self.night(25)["below_lines"], 1)

    def test_a_code_claimed_for_a_line_settled_without_it_goes_back_at_night(self):
        self.w.load(5)
        line = self.w.line()
        self.w.ask(line)
        self.invoice(line)
        name = self.w.codes(status=dc.AVAILABLE)[0]["name"]
        self.site.kept[dc.CODE][name].update(status=dc.ISSUED, line_key=line["key"], issued_on="2026-12-24 11:00:00")
        self.assertIsNone(self.night())
        self.assertEqual((self.site.kept[dc.CODE][name]["status"], len(self.w.codes(status=dc.ISSUED))), (dc.AVAILABLE, 1))

    def test_the_pass_leaves_a_line_cancelled_a_minute_ago_to_its_own_call(self):
        self.w.load(5)
        line = self.w.line()
        self.w.ask(line, scenarios.Tap(self.w.service(), 5, "cut"))                     # claimed, and cut off
        self.site.kept[dc.SALE][line["key"]]["state"] = dc.CANCELLED
        self.w.quarter()
        self.assertEqual(len(self.w.codes(status=dc.ISSUED)), 1)
        app.Pass(self.w.service(), self.w.now() + datetime.timedelta(seconds=app.LEFT_S + 60)).quarter()
        self.assertEqual(len(self.w.codes(status=dc.ISSUED)), 0)

    def test_a_code_nobody_holds_is_named(self):
        self.w.load(5)
        name = self.w.codes()[0]["name"]
        self.site.kept[dc.CODE][name].update(status=dc.ISSUED, line_key="POS-9:r9", issued_on="2026-12-24 11:00:00")
        self.assertIn(f"POS-9:r9: digital code {name}", self.night()["what_differs"])

    def test_the_night_asks_for_named_fields_and_never_the_customer(self):
        self.w.load(5)
        line = self.w.line()
        self.w.ask(line)
        self.invoice(line, customer="CUST-1")
        asked = []
        door = self.w.service()
        rows = door.rows
        door.rows = lambda dt, fields, *a, **k: asked.append((dt, fields)) or rows(dt, fields, *a, **k)
        app.Pass(door, datetime.datetime(2026, 12, 25, 2, 5)).night()
        fields = {f for dt, fs in asked if dt == "POS Invoice" for f in fs}
        self.assertTrue(fields and not any("customer" in f or f == "*" or "cashier" in f for f in fields))


class CallTest(Quiet):
    def setUp(self):
        super().setUp()
        self.w = scenarios.stand_in(6)
        self.at = datetime.datetime(2026, 12, 24, 6, 0, tzinfo=datetime.timezone.utc).timestamp()
        self.svc = app.Service({"IVN_SHOP_URL": "https://erp.example", "IVN_SHOP_KEY": "k:s", "IVN_FULFIL_SECRET": SECRET}, tenant=self.w.service, now=lambda: self.at)

    def post(self, ctx, secret=SECRET, stamp=None, **headers):
        raw = json.dumps({"point": "fulfil/1", "context": ctx}).encode()
        stamp = stamp or str(int(self.at))
        sig = base64.b64encode(hmac.new(secret.encode(), stamp.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        return self.svc.handle("POST", app.ROUTE, {"X-iVendNext-Timestamp": stamp, "X-iVendNext-Signature": sig, **headers}, raw)

    def ctx(self, line, call="issue", ref=""):
        base = {"v": 1, "point": "fulfil", "call": call, "idempotency_key": line["key"], "invoice": line["sale"], "store": line["store"], "pos_profile": "T", "company": "C", "lang": "en"}
        return {**base, "ref": ref} if call == "void" else {**base, "currency": "AED", "currency_exponent": 2, "customer": "CUST-0007", "line": {
            "item_code": line["item"], "item_group": "G", "uom": "Nos", "face_minor": 5000, "amount_minor": 5000}}

    def test_the_tills_call_from_end_to_end_and_what_the_log_keeps(self):
        line = self.w.line()
        code, got = self.post(self.ctx(line))
        value = self.w.site.kept[dc.CODE][got["ref"]]["code"]
        self.assertEqual((code, got["verdict"], got["lines"][0]), (200, "issued", value))
        self.assertEqual(self.post(self.ctx(line))[1], got)
        self.assertEqual(self.post(self.ctx(line, "void", got["ref"]))[1], {"verdict": "refuse", "reason": dc.BLOCK_FIRST})
        self.assertEqual(self.post(self.ctx(self.w.line(), "void"))[1], {"verdict": "voided"})
        said = self.out.getvalue()
        self.assertTrue('"verdict": "issued"' in said and value not in said and "CUST-0007" not in said and line["key"] not in said)
        self.assertNotIn("CUST-0007", str(self.w.site.kept))

    def test_a_wrong_or_old_signature_is_refused_and_nothing_is_read(self):
        self.w.site.asked.clear()
        line = self.w.line()
        self.assertEqual(self.post(self.ctx(line), secret="other")[0], 401)
        self.assertEqual(self.post(self.ctx(line), stamp=str(int(self.at) - 301))[0], 401)
        self.assertEqual(self.svc.handle("POST", app.ROUTE, {}, b"{}")[0], 401)
        self.assertEqual(self.w.site.asked, [])

    def test_a_test_call_gives_no_code(self):
        self.assertEqual(self.post(self.ctx(self.w.line()), **{"X-iVendNext-Test": "1"}), (200, {"test": "ok", "point": "fulfil"}))     # with the manifest's rights
        self.assertEqual(len(self.w.codes(status=dc.AVAILABLE)), 6)

    def test_a_site_that_does_not_answer_gets_no_answer_never_a_refusal(self):
        def down(*a, **k):
            raise app.TenantError("LIST -> TimeoutError")
        for name in ("rows", "doc", "insert", "update"):
            line = self.w.line()
            door = self.w.site.door("service")
            setattr(door, name, down)
            self.svc.tenant = lambda door=door: door
            self.assertEqual(self.post(self.ctx(line)), (503, {"error": "ask again"}), name)
            self.svc.tenant = self.w.service
            self.assertEqual(self.post(self.ctx(line))[1]["verdict"], "issued", name)

    def test_a_call_ends_before_the_till_stops_waiting(self):
        door = self.w.service()
        self.svc.tenant = lambda: door
        self.post(self.ctx(self.w.line()))
        self.assertAlmostEqual(door.until - time.monotonic(), app.CALL_S, delta=1)
        t = app.Tenant("http://127.0.0.1:9", "k", "s")
        t.until = time.monotonic() - 1
        with self.assertRaises(app.TenantError):
            t.doc(dc.CODE, "x")
        self.assertLess(app.CALL_S, 10)

    def test_a_reply_that_does_not_show_what_was_sent_is_read_again(self):
        """The site puts back a field its writer may not write, and answers with success: that is no code given."""
        site = self.w.site

        def put_back(dt, name, body):
            if dt == dc.CODE and body.get("status") == dc.ISSUED:
                body = {"modified": body["modified"]}
            return standin.Door.update(door, dt, name, body)
        door = site.door("service")
        door.update = put_back
        self.svc.tenant = lambda: door
        line = self.w.line()
        self.assertEqual(self.post(self.ctx(line))[0], 503)
        self.assertEqual((self.w.sale(line)["state"], len(self.w.codes(status=dc.AVAILABLE))), (dc.CLAIMING, 6))

    def test_a_claimed_code_goes_back_in_one_case(self):
        """Issued, holding the line's key, and the line settled without it: each of the three is needed."""
        door, kept = self.w.service(), self.w.site.kept
        line = self.w.line()
        name = self.w.ask(line)[1]
        for state, held, status, key, goes in (
                (dc.CLAIMING, name, dc.ISSUED, line["key"], False), (dc.CLAIMING, "other", dc.ISSUED, line["key"], False),
                (dc.ISSUED, name, dc.ISSUED, line["key"], False), (dc.CANCEL_ASKED, name, dc.ISSUED, line["key"], False),
                (dc.CANCELLED, name, dc.CANCELLED, line["key"], False), (dc.CANCELLED, name, dc.REFUND_ASKED, line["key"], False),
                (dc.CANCELLED, name, dc.ISSUED, "POS-9:other", False), (dc.CANCELLED, name, dc.ISSUED, line["key"], True),
                (dc.REFUSED, "other", dc.ISSUED, line["key"], True), (dc.ISSUED, "other", dc.ISSUED, line["key"], True), (dc.CANCEL_ASKED, "other", dc.ISSUED, line["key"], True)):
            kept[dc.CODE][name].update(status=status, line_key=key)
            self.assertEqual(app.release(door, {"name": line["key"], "state": state, "digital_code": held}, name), goes, (state, held, status))
        got = kept[dc.CODE][name]
        self.assertEqual((got["status"], got["line_key"], got["sale"], got["store"], got["issued_on"]), (dc.AVAILABLE, "", "", "", None))

    def test_a_reply_and_what_was_sent(self):
        """The site puts back a field its writer may not write, and answers with success."""
        self.assertFalse(app.shows({"status": "Available", "modified": "x"}, {"status": "Issued"}))
        self.assertTrue(app.shows({"left_now": 3, "issued_on": None}, {"left_now": 3.0, "issued_on": ""}))


class Site(BaseHTTPRequestHandler):
    """A site's web server, for the door alone: it keeps connections open, as a site does."""
    protocol_version = "HTTP/1.1"
    timeout = 5
    seen: list = []

    def answer(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.seen.append((self.client_address[1], self.command, self.path, self.headers.get("Authorization"), body))
        code, out = (302, {}) if "Moved" in self.path else (417, {"exc_type": "TimestampMismatchError", "exception": "said to a person"}) if "Stale" in self.path else (200, {"data": [] if "?" in self.path else {}})
        raw = json.dumps(out).encode()
        self.send_response(code)
        if code == 302:
            self.send_header("Location", "http://127.0.0.1:1/elsewhere")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    do_GET = do_PUT = do_POST = answer

    def log_message(self, *a):
        pass


class DoorTest(Quiet):
    def setUp(self):
        super().setUp()
        Site.seen = []
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.door = app.Tenant(f"http://127.0.0.1:{self.srv.server_port}", "k", "s")
        self.addCleanup(self.door.close)

    def test_every_row_is_asked_for_unless_a_number_is_and_names_are_made_safe(self):
        self.door.rows("PP DGC Code Sale", ["name"], [["name", "=", "A/1:x"]], "name asc")
        self.door.rows("PP DGC Digital Code", ["name"], [], "name asc", limit=20)
        self.door.doc("PP DGC Code Stock", "A/1 b")
        got = [p for _, _, p, _, _ in Site.seen]
        self.assertTrue("limit_page_length=0" in got[0] and "limit_page_length=20" in got[1], got)
        self.assertEqual(got[2], "/api/resource/PP%20DGC%20Code%20Stock/A%2F1%20b")

    def test_one_connection_serves_the_calls_of_one_ask(self):
        for _ in range(4):
            self.door.doc("T", "a")
        self.door.update("T", "a", {"x": 1})
        self.assertEqual((len(Site.seen), len({port for port, *_ in Site.seen}), {a for _, _, _, a, _ in Site.seen}), (5, 1, {"token k:s"}))

    def test_a_refusal_gives_its_kind_and_none_of_the_sites_words_and_the_line_goes_on(self):
        with self.assertRaises(app.TenantError) as e:
            self.door.update("T", "Stale", {})
        self.assertEqual((e.exception.code, e.exception.kind, str(e.exception)), (417, "TimestampMismatchError", "PUT T -> HTTP 417"))
        self.door.doc("T", "a")
        self.assertEqual(len({port for port, *_ in Site.seen}), 1)

    def test_the_key_follows_no_redirect(self):
        with self.assertRaises(app.TenantError) as e:
            self.door.doc("T", "Moved")
        self.assertEqual(e.exception.code, 302)

    def test_a_line_that_broke_is_an_unclear_answer_and_the_next_call_opens_another(self):
        self.door.doc("T", "a")
        self.door._line.sock.shutdown(2)
        with self.assertRaises(app.TenantError):
            self.door.doc("T", "a")
        self.door.doc("T", "a")
        self.assertEqual(len({port for port, *_ in Site.seen}), 2)


class Table:
    def __init__(self, sites):
        self.kept, self.claims = sites, {}

    def get(self, s):
        return self.kept.get(s)

    def sites(self):
        return sorted(self.kept)

    def claim(self, name, now, stale):
        if name in self.claims:
            return False
        self.claims[name] = now
        return True

    def delete(self, name):
        self.claims.pop(name, None)


class ManyTest(Quiet):
    def test_each_retailer_by_its_own_key_and_ones_trouble_stops_no_other(self):
        a, b = standin.Site(), standin.Site()
        for s in (a, b):
            boss = s.door("boss")
            batch = boss.insert(dc.BATCH, {"item": "T", "face_value": 5, "currency": "AED", "code_length": 6})["name"]
            boss.insert(dc.CODE, {"batch": batch, "code": "123456"})
        doors = {"https://a.example": a, "https://b.example": b}
        rec = {n: {"url": f"https://{n}", "secrets": {"user:x@y": "k:s", "app_x:sub:fulfil": n}} for n in ("a.example", "b.example", "c.example")}
        rec["c.example"]["secrets"].pop("user:x@y")
        store = Table(rec)

        def tenant(url, key):
            if url == "https://a.example":
                raise RuntimeError("no")
            return doors[url].door("service")
        svc = app.Service({"IVN_LIBRARY_APP": "app_x", "DGC_PREFIX": "PP DGC"}, store=store, tenants=tenant)
        out = svc.run(app.PASS)
        self.assertEqual((out["a.example"], out["c.example"]), ({"error": "RuntimeError"}, {"state": "not_set_up"}))
        self.assertEqual(out["b.example"]["loads"], 1)
        self.assertEqual(store.claims, {})
        store.claims["pass|b.example"] = 1
        self.assertNotIn("b.example", svc.run(app.PASS))

    def many(self, doors: dict):
        """The hosted service over ``{site: what gives its door}``."""
        rec = {n: {"url": n, "secrets": {"user:x@y": "k:s", "app_x:sub:fulfil": n}} for n in doors}
        return app.Service({"IVN_LIBRARY_APP": "app_x", "DGC_PREFIX": "PP DGC"}, store=Table(rec), tenants=lambda url, key: doors[url](),
                           now=lambda: datetime.datetime.fromisoformat("2026-12-24T06:30:00+00:00").timestamp())       # half past ten on the sites' clock: no hour's part, no night's

    def test_sites_that_do_not_answer_hold_up_no_other(self):
        """Two sites take the first call and say nothing until the third retailer's pass is over."""
        over, waited, doors = threading.Event(), [], []

        class Silent:
            def __init__(self):
                doors.append(self)

            def doc(self, *a):
                waited.append(over.wait(10))
                raise app.TenantError("GET System Settings -> TimeoutError")
        svc = self.many({"a.example": Silent, "b.example": Silent, "c.example": lambda: standin.Site().door("service")})
        delete = svc.store.delete

        def released(name):
            delete(name)
            if name == "pass|c.example":
                over.set()
        svc.store.delete = released
        began = time.monotonic()
        out = svc.run(app.PASS, 100)
        self.assertEqual((waited, out["c.example"], out["a.example"]), ([True, True], {}, {"error": "GET System Settings -> TimeoutError"}))
        self.assertEqual(svc.store.claims, {})
        self.assertTrue(all(80 < d.until - began < 90 for d in doors), "a site's turn ends before the pass's own time is up")

    def test_a_site_that_answers_too_late_puts_a_code_back_once(self):
        """A canceled line's claimed code goes back on sale, and the site takes too long over it: whether that save landed or not,
        the code is on sale once, and the next two lines get a code each."""
        w, late = scenarios.stand_in(2), [None]

        def door():
            d = w.service()
            if late[0] is None:
                return d
            update, landed = d.update, late[0]

            def gone(*a, **k):
                raise app.TenantError("GET -> out of time")

            def slow(doctype, *a):
                if landed or doctype != dc.CODE:
                    got = update(doctype, *a)
                if doctype != dc.CODE:
                    return got
                d.rows = d.doc = d.update = d.insert = gone
                raise app.TenantError("PUT -> TimeoutError")
            d.update = slow
            return d
        svc = self.many({"a.example": door})
        svc.now = lambda: datetime.datetime.fromisoformat("2026-12-24T06:30:00+00:00").timestamp()       # half an hour after the calls, on the site's clock
        for landed in (True, False):
            line, code = w.line(), w.codes(status=dc.AVAILABLE)[0]
            w.boss.insert(dc.SALE, {"line_key": line["key"], "state": dc.CANCELLED, "sale": line["sale"], "digital_code": code["name"]})
            w.boss.update(dc.CODE, code["name"], {"status": dc.ISSUED, "line_key": line["key"], "sale": line["sale"]})
            late[0] = landed
            svc.run(app.PASS)
            self.assertEqual(len(w.codes(status=dc.AVAILABLE)), 2 if landed else 1)
            late[0] = None
            svc.run(app.PASS)
            self.assertEqual(len(w.codes(status=dc.AVAILABLE)), 2)
        a, b = (w.ask(w.line()) for _ in "ab")
        self.assertEqual((a[0], b[0], len(w.codes(status=dc.ISSUED))), ("issued", "issued", 2))
        self.assertNotEqual(a[1], b[1])

    def test_a_call_is_answered_with_its_own_retailers_codes_and_only_under_its_own_secret(self):
        worlds, rec = {}, {}
        for n in ("a.example", "b.example"):
            worlds[f"https://{n}"] = w = scenarios.stand_in(3)
            rec[n] = {"url": f"https://{n}", "secrets": {f"user:x@{n}": f"key-{n}:s", "app_x:sub:fulfil": f"secret-{n}"}}
        keys = []
        svc = app.Service({"IVN_LIBRARY_APP": "app_x", "DGC_PREFIX": "PP DGC"}, store=Table(rec), now=lambda: 1000.0,
                          tenants=lambda url, key: keys.append((url, key)) or worlds[url].service())
        line = w.line()
        raw = json.dumps({"context": {"call": "issue", "idempotency_key": line["key"], "invoice": line["sale"], "store": line["store"], "currency": "AED", "currency_exponent": 2,
                                      "line": {"item_code": line["item"], "face_minor": 5000, "amount_minor": 5000}}}).encode()

        def post(site, secret):
            sig = base64.b64encode(hmac.new(secret.encode(), b"1000." + raw, hashlib.sha256).digest()).decode()
            return svc.handle("POST", app.ROUTE, {"X-iVendNext-Site": site, "X-iVendNext-Timestamp": "1000", "X-iVendNext-Signature": sig}, raw)
        for site, secret in (("b.example", "secret-a.example"), ("a.example", "secret-b.example"), ("c.example", "secret-a.example"), ("", "secret-a.example")):
            self.assertEqual(post(site, secret)[0], 401)
        self.assertEqual(keys, [])
        for n in ("a.example", "b.example"):                                            # one key at two retailers: each its own code
            self.assertEqual(post(n, f"secret-{n}")[1]["verdict"], "issued")
            self.assertEqual(keys.pop(), (f"https://{n}", f"key-{n}:s"))
            self.assertEqual(len(worlds[f"https://{n}"].codes(status=dc.ISSUED)), 1)

    def test_one_part_of_a_pass_that_fails_stops_no_other(self):
        w = scenarios.stand_in(3)
        w.site.kept["POS Profile"]["T"] = {"name": "T", "selling_price_list": "S", "warehouse": "M", "disabled": 0, "currency": "AED"}
        door = w.service()

        def no(*a):
            raise app.TenantError("POST item_prices -> HTTP 417")
        door.call = no
        ran = []
        real = app.Pass.night
        self.addCleanup(setattr, app.Pass, "night", real)
        app.Pass.night = lambda self: ran.append(1)
        svc = app.Service({"IVN_SHOP_URL": "https://a.example", "IVN_SHOP_KEY": "k:s", "IVN_FULFIL_SECRET": "x"}, tenant=lambda: door,
                          now=lambda: datetime.datetime.fromisoformat("2026-12-23T22:05:00+00:00").timestamp())
        out = svc.run(app.PASS)["a.example"]
        self.assertEqual((ran, out["hour_error"]), ([1], "POST item_prices -> HTTP 417"))

    def test_the_hour_and_the_night_run_by_the_sites_own_clock(self):
        site = standin.Site()
        ran = []
        svc = app.Service({"IVN_SHOP_URL": "https://a.example", "IVN_SHOP_KEY": "k:s", "IVN_FULFIL_SECRET": "x"}, tenant=lambda: site.door("service"))
        for name in ("quarter", "hour", "night"):
            real = getattr(app.Pass, name)
            self.addCleanup(setattr, app.Pass, name, real)
            setattr(app.Pass, name, lambda self, name=name: ran.append(name))
        for utc, want in (("22:05", ["quarter", "hour", "night"]), ("22:20", ["quarter"]), ("02:05", ["quarter", "hour"])):       # Dubai is four hours ahead
            ran.clear()
            svc.now = lambda utc=utc: datetime.datetime.fromisoformat(f"2026-12-23T{utc}:00+00:00").timestamp()
            svc.run(app.PASS)
            self.assertEqual(ran, want)
        ran.clear()
        svc.now = lambda: datetime.datetime.fromisoformat("2026-12-23T10:20:00+00:00").timestamp()
        app.scheduled(svc, "night")
        self.assertEqual(ran, ["quarter", "night"])

    def test_the_library_copy_must_name_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_dgc"}, store=Table({}))


class TestCall(ReadingPoint, unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py), with the tests every point that reads the site shares."""
    ROUTES = {app.ROUTE: (app.KEY, SECRET)}
    READS = {app.ROUTE: {"PP DGC Code Sale", "PP DGC Code Batch", "PP DGC Digital Code", "PP DGC Code Refund Request", "System Settings"}}

    def make(self, url):
        return app.Service({"IVN_SHOP_URL": url, "IVN_SHOP_KEY": "k:s", "IVN_FULFIL_SECRET": SECRET})

    def forget_key(self):
        self.svc.door = lambda *_: None


if __name__ == "__main__":
    unittest.main()
