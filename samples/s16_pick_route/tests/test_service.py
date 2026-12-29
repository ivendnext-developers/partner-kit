"""S16's laptop tests: the real service on a local port, a stand-in for the shop's record API, presses signed exactly
as the shop signs them (``outbound.sign``: base64 HMAC-SHA256 of ``<timestamp>.<body>``, sorted-key compact JSON).

    python3 -m unittest discover -s samples/s16_pick_route/tests -p 'test_*.py'

On our test bench the real Desk button was pressed; these prove the service's
own duties fast, and are what the mutation canary turns RED."""

import base64
import hashlib
import hmac
import json
import os
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import route  # noqa: E402

SECRET = "s16-test-secret"


class FakeTenant:
    def __init__(self):
        self.tasks = {}

    def find_tasks(self, sos, key):
        mine = {n: t for n, t in self.tasks.items() if t["sales_order"] in sos}
        return ({t["sales_order"]: {"name": n, "sales_order": t["sales_order"], "picker": t["picker"], "priority": t["priority"]}
                 for n, t in mine.items() if t["press_key"] == key},
                {t["sales_order"]: n for n, t in mine.items() if t["press_key"] != key and t.get("status", "Open") == "Open"})

    def create_task(self, doc):
        name = f"PCK-{len(self.tasks) + 1:05d}"
        self.tasks[name] = doc
        return name


def body(names=("SO-0001",), key="key-0001-abcdef", picker="pick@shop.example", items=None, **extra):
    recs = [{"doctype": "Sales Order", "name": n, "fields": {
        "name": n, "customer": "C1", "set_warehouse": "Main - S", "delivery_date": "2026-10-09",
        "items": (items or {}).get(n) or [{"item_code": "B", "item_name": "Bottled water", "qty": 2000, "uom": "Case", "warehouse": "Back - S"},
                  {"item_code": "A", "item_name": "Apple juice", "qty": 2500, "uom": "Nos", "warehouse": "Main - S"}]}}
        for n in names]
    ctx = {"v": 1, "action": "x", "label": "Assign pick route", "user": "u@shop.example", "lang": "en", "records": recs,
           "inputs": {"picker": picker, "priority": "Urgent"}, "idempotency_key": key, **extra}
    return json.dumps({"point": "desk_action/1", "context": ctx}, sort_keys=True, separators=(",", ":")).encode()


def signed(raw, secret=SECRET, ts=None):
    ts = str(int(ts if ts is not None else time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig, "Content-Type": "application/json"}


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tenant = FakeTenant()
        self.svc = app.Service({"PP_POINT_SECRET": SECRET}, self.tenant)
        self.srv = app.ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(self.svc))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/press/route"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def post(self, raw, headers):
        req = urllib.request.Request(self.url, data=raw, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_s1_one_order_makes_one_task_and_opens_it(self):
        raw = body()
        code, out = self.post(raw, signed(raw))
        self.assertEqual(code, 200)
        self.assertEqual(out["open_record"], {"doctype": route.TASK, "name": "PCK-00001"})
        self.assertEqual(out["message"]["title"], "Route assigned")
        self.assertEqual(out["message"]["body"], "2 lines across 2 warehouses.")   # names no one, never an e-mail
        task = self.tenant.tasks["PCK-00001"]
        self.assertEqual([(ln["item_code"], ln["qty"], ln["stop"]) for ln in task["lines"]], [("B", 2.0, 1), ("A", 2.5, 2)])
        # each line says what to pick in the order line's own words: the item's name and its unit (2 Case, not 2)
        self.assertEqual([(ln["item_name"], ln["uom"]) for ln in task["lines"]], [("Bottled water", "Case"), ("Apple juice", "Nos")])
        self.assertEqual((task["picker"], task["priority"], task["press_key"]), ("pick@shop.example", "Urgent", "key-0001-abcdef"))

    def test_s4_three_orders_one_message(self):
        raw = body(names=("SO-1", "SO-2", "SO-3"))
        code, out = self.post(raw, signed(raw))
        self.assertEqual((code, out["message"]["title"], len(self.tenant.tasks)), (200, "3 routes assigned", 3))
        self.assertEqual(out["message"]["body"], "6 lines across 2 warehouses.")
        self.assertNotIn("open_record", out)

    def test_retry_with_the_same_key_makes_no_second_task(self):
        raw = body()
        first = self.post(raw, signed(raw))
        again = self.post(raw, signed(raw))
        self.assertEqual(first, again)
        self.assertEqual(len(self.tenant.tasks), 1)

    def order(self, *lines):
        """An order's lines as a site on 0.3 sends them: (item, ordered, delivered, whether the supplier delivers it)."""
        return [{"item_code": i, "item_name": i, "qty": q, "delivered_qty": d, "uom": "Nos", "warehouse": "Main - S", "delivered_by_supplier": s}
                for i, q, d, s in lines]

    def test_a_part_delivered_order_lists_what_is_left_to_deliver(self):
        # 10 ordered and 4 delivered; one line delivered whole; one the supplier sends itself; one not started
        raw = body(items={"SO-0001": self.order(("A", 10000, 4000, 0), ("B", 2000, 2000, 0), ("C", 5000, 0, 1), ("D", 1500, 0, 0))})
        code, out = self.post(raw, signed(raw))
        self.assertEqual((code, out["message"]["body"]), (200, "2 lines across 1 warehouse."))
        self.assertEqual([(ln["item_code"], ln["qty"], ln["stop"]) for ln in self.tenant.tasks["PCK-00001"]["lines"]], [("A", 6.0, 1), ("D", 1.5, 2)])

    def test_an_order_with_nothing_left_to_pick_makes_no_task_and_says_so(self):
        sent = self.order(("C", 5000, 0, 1))
        raw = body(items={"SO-0001": sent})
        code, out = self.post(raw, signed(raw))
        self.assertEqual((code, self.tenant.tasks, out["message"]), (200, {}, {
            "title": "Nothing to pick", "level": "warning", "body": "Nothing to pick on SO-0001 (delivered, or the supplier's): no task."}))
        raw = body(names=("SO-1", "SO-2"), items={"SO-1": sent})        # from the list: the other order's task is made
        code, out = self.post(raw, signed(raw))
        self.assertEqual((code, [t["sales_order"] for t in self.tenant.tasks.values()], out["message"]["body"]),
                         (200, ["SO-2"], "2 lines across 2 warehouses. Nothing to pick on SO-1 (delivered, or the supplier's): no task."))
        self.assertNotIn("open_record", out)
        raw = body(names=("SO-1", "SO-2"), items={"SO-1": sent}, key="key-0002-abcdef")
        self.assertIn("SO-2 has another open task, PCK-00001.", self.post(raw, signed(raw))[1]["message"]["body"])     # which of the two it means

    def test_a_new_press_on_an_order_with_an_open_task_names_it(self):
        raw = body()
        self.post(raw, signed(raw))
        raw = body(key="key-0002-abcdef")
        code, out = self.post(raw, signed(raw))
        self.assertEqual((code, len(self.tenant.tasks), out["open_record"]["name"], out["message"]["level"]), (200, 2, "PCK-00002", "warning"))
        self.assertIn("SO-0001 has another open task, PCK-00001.", out["message"]["body"])
        for t in self.tenant.tasks.values():
            t["status"] = "Picked"
        raw = body(key="key-0003-abcdef")                               # both picked: nothing to say
        self.assertEqual(self.post(raw, signed(raw))[1]["message"]["body"], "2 lines across 2 warehouses.")

    def test_a_list_press_names_the_orders_that_have_an_open_task_and_fits_desks_message(self):
        names = tuple(f"SAL-ORD-2026-{i:05d}" for i in range(20))
        raw = body(names=names)
        self.post(raw, signed(raw))
        raw = body(names=names, key="key-0002-abcdef")
        code, out = self.post(raw, signed(raw))
        self.assertEqual((code, len(self.tenant.tasks)), (200, 40))
        self.assertIn("Already had an open task: SAL-ORD-2026-00000, SAL-ORD-2026-00001 and 18 more.", out["message"]["body"])
        self.assertLessEqual(len(out["message"]["body"]), route.BODY_MAX)

    def test_a_retry_with_changed_inputs_answers_about_the_task_that_exists(self):
        raw = body()
        self.post(raw, signed(raw))
        raw = body(picker="someone@else.example")      # the same key: the dialog kept it, the user changed the picker
        code, out = self.post(raw, signed(raw))
        self.assertEqual((code, len(self.tenant.tasks)), (200, 1))
        self.assertEqual(out["open_record"]["name"], "PCK-00001")
        self.assertNotIn("@", out["message"]["body"])

    def test_a_forged_press_is_refused_and_writes_nothing(self):
        raw = body()
        code, out = self.post(raw, signed(raw, secret="not-the-shops-secret"))
        self.assertEqual((code, out["error"]), (401, "the signature does not match"))
        self.assertEqual(self.tenant.tasks, {})

    def test_a_body_changed_after_signing_is_refused(self):
        raw = body()
        code, _ = self.post(body(picker="someone@else.example"), signed(raw))
        self.assertEqual((code, self.tenant.tasks), (401, {}))

    def test_an_old_press_is_refused(self):
        raw = body()
        code, out = self.post(raw, signed(raw, ts=time.time() - 3600))
        self.assertEqual((code, self.tenant.tasks), (401, {}))
        self.assertEqual(out["error"], "the signature does not match")    # one sentence for every refusal


class TestCall(unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py) at each signed point route: checked
    exactly as a real call to that route, then answered 200 {"test": "ok", "point": <key>} without the point's handler;
    a route the service does not have is 404."""
    BAD = b"not a call"          # a body the point's handler refuses: a real call with it is never answered 200

    def setUp(self):
        self.svc = app.Service({"PP_POINT_SECRET": SECRET}, object())
        # route -> (the point's key as the site knows it, its secret)
        self.routes = {"/press/route": (app.SUB, SECRET)}

    def call(self, path, raw, secret, test=True):
        import base64, hashlib, hmac, time
        ts = str(int(time.time()))
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        h = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}
        if test:
            h["X-iVendNext-Test"] = "1"
        return self.svc.handle("POST", path, h, raw)

    def test_a_signed_test_call_is_answered_ok_without_the_handler(self):
        for path, (key, secret) in self.routes.items():
            with self.subTest(path):
                self.assertNotEqual(self.call(path, self.BAD, secret, test=False)[0], 200)   # the handler ran, and refused
                self.assertEqual(self.call(path, self.BAD, secret), (200, {"test": "ok", "point": key}))   # it did not run

    def test_a_mis_signed_test_call_gets_the_real_refusal(self):
        for path in self.routes:
            with self.subTest(path):
                real = self.call(path, self.BAD, "not-the-secret", test=False)
                self.assertEqual(real[0], 401)
                self.assertEqual(self.call(path, self.BAD, "not-the-secret"), real)

    def test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404(self):
        path, (_, secret) = next(iter(self.routes.items()))
        for wrong in ("/point/nothing", path + "/extra", path.rsplit("/", 1)[0] + "/nothing"):
            with self.subTest(wrong):
                self.assertEqual(self.call(wrong, self.BAD, secret)[0], 404)


if __name__ == "__main__":
    unittest.main()
