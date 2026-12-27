#!/usr/bin/env python3
"""S96 — a stand-in for a partner's *Biller service*, so the whole flow runs on a laptop with no network (standard library
only). It is also the shape of the real one: it keeps the four promises of ``service/billers.py`` by writing a reference down
before it asks anybody.

    POST /lookup · /pay · /cancel          signed as every call of the kit's (X-iVendNext-Timestamp, X-iVendNext-Signature)
    POST /standin/mode {"mode": "up" | "down" | "lost" | "slow" | "in hand" | "keeps"}
         down: every call answers 503 · lost: it does the work, then no answer · slow: it answers after 12 seconds
         in hand: a pay is worked on and answers in hand · keeps: a paid bill is not given back
    GET  /standin/paid                     what was paid, by reference
    GET  /health

    python3 samples/s96_bill_payments/standin/biller_service.py       # on 127.0.0.1:8162 (BILLER_STANDIN_PORT, BILLER_STANDIN_KEY)
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ACCOUNTS = {"55501234": ("T*** Moyo", 25037), "55509999": ("K*** Dlamini", 0), "55500001": ("R*** Naidoo", 9900)}
CLOSED = {"55500001"}                   # found, and its payment is refused


class Biller:
    def __init__(self, key: str = "standin-key", now=time.time, sleep=time.sleep):
        self.key, self.now, self.sleep, self.lock = key, now, sleep, threading.Lock()
        self.mode, self.held, self.calls, self.seq = "up", {}, [], 0      # held: {reference: its state}

    def signed(self, headers, raw: bytes) -> bool:
        stamp = headers.get("X-iVendNext-Timestamp") or ""
        if not stamp.isdigit() or abs(self.now() - int(stamp)) > 300:
            return False
        want = base64.b64encode(hmac.new(self.key.encode(), stamp.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        return hmac.compare_digest(want, headers.get("X-iVendNext-Signature") or "")

    def answer(self, call: str, body: dict) -> tuple[int, dict]:
        if "reference" in body:                                             # a reference is one site's own: another retailer may have the same
            body = {**body, "reference": f"{body.get('site') or ''}/{body['reference']}"}
        self.calls.append((call, body.get("reference") or body.get("account")))
        if self.mode == "down":
            return 503, {}
        with self.lock:                                                     # one reference is worked on by one call at a time
            out = getattr(self, call)(body)
        if self.mode == "slow":
            self.sleep(12)
        return (0, {}) if self.mode == "lost" else (200, out)

    def lookup(self, b: dict) -> dict:
        got = ACCOUNTS.get(b["account"].replace(" ", ""))
        if not got:
            return {"found": False, "sentence": f"No account {b['account'][:30]}. Check the number."}
        name, owed = got
        return {"found": True, "account": b["account"].replace(" ", ""), "name": name, "owed_minor": owed, "least_minor": 500, "most_minor": owed or 100000}

    def pay(self, b: dict) -> dict:
        had = self.held.get(b["reference"])
        if had and had["state"] == "cancelled":                             # promise 3: a cancel wins over a later pay
            return {"state": "refused", "sentence": "this payment was cancelled"}
        if had and not (had["state"] == "in hand" and self.mode != "in hand"):
            return had["said"]                                              # promise 1: the first answer again
        if b["account"] in CLOSED:
            said = {"state": "refused", "sentence": "this account is closed"}
        elif self.mode == "in hand":
            said = {"state": "in hand"}
        else:
            self.seq += 1
            said = {"state": "paid", "reference": f"KP-{self.seq:06d}", "lines": ["Thank you for paying Kingsbury Power"]}
        self.held[b["reference"]] = {"state": said["state"], "said": said, "account": b["account"], "amount_minor": b["amount_minor"], "currency": b["currency"]}
        return said

    def cancel(self, b: dict) -> dict:
        had = self.held.get(b["reference"])
        if had and "back" in had:                                           # promise 4: the first answer again
            return had["back"]
        if had and had["state"] == "in hand":
            return {"state": "in hand"}
        if had and had["state"] == "paid" and self.mode == "keeps":
            return {"state": "refused", "reference": had["said"]["reference"]}
        said = {"state": "reversed" if had and had["state"] == "paid" else "cancelled"}
        self.held[b["reference"]] = {**(had or {"state": "none"}), "state": "cancelled", "back": said}
        return said

    def paid(self) -> dict:
        return {k.rpartition("/")[2]: v for k, v in self.held.items() if v["state"] == "paid"}


# /standin/mode and /standin/paid are for the tests: they are not signed. Leave both out of a service of your own.
def make_server(biller: Biller, port: int, host: str = "127.0.0.1"):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body):
            raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            self._send(200, biller.paid() if self.path == "/standin/paid" else {"ok": 1})

        def do_POST(self):
            raw, call = self.rfile.read(int(self.headers.get("Content-Length") or 0)), self.path.rsplit("/", 1)[1]
            if self.path == "/standin/mode":
                biller.mode = json.loads(raw)["mode"]
                return self._send(200, {"mode": biller.mode})
            if call not in ("lookup", "pay", "cancel"):
                return self._send(404, {})
            if not biller.signed(self.headers, raw):
                return self._send(401, {"error": "the signature does not match"})
            code, out = biller.answer(call, json.loads(raw))
            if not code:                                                    # the answer is lost on its way
                self.close_connection = True
                return None
            return self._send(code, out)

        def log_message(self, fmt, *args):
            pass

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    make_server(Biller(os.environ.get("BILLER_STANDIN_KEY") or "standin-key"), int(os.environ.get("BILLER_STANDIN_PORT") or 8162), os.environ.get("BILLER_STANDIN_HOST") or "127.0.0.1").serve_forever()
