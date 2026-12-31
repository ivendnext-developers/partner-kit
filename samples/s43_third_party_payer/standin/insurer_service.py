#!/usr/bin/env python3
"""S43 — a pretend insurer's *Service*, so the whole flow runs on a laptop with no network (standard library only). It is also the
shape of a real one: copy it, and put your insurer's own calls in ``decide`` and ``close``. It keeps the four promises of
``service/insurers.py`` by writing a question down before it asks anybody, and by working on one sale at a time.

    POST /ask · /cancel · /return          signed as every call of the kit's (X-iVendNext-Timestamp, X-iVendNext-Signature)
    POST /standin/mode {"mode": "up" | "down" | "lost" | "slow"}
         down: every call answers 503 · lost: it does the work, then no answer · slow: it answers after 12 seconds
    GET  /standin/open                     the approvals that stand, by sale
    GET  /health

    python3 samples/s43_third_party_payer/standin/insurer_service.py      # on 127.0.0.1:8163 (INSURER_STANDIN_PORT, INSURER_STANDIN_KEY)

The member number's last two digits decide: 00 refuses · 01 pays for part · 02 takes 20 seconds · any other approves what was asked.
"""

from __future__ import annotations

import base64
import collections
import hashlib
import hmac
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Insurer:
    def __init__(self, key: str = "standin-key", now=time.time, sleep=time.sleep):
        self.key, self.now, self.sleep = key, now, sleep
        self.mode, self.calls, self.seq = "up", [], 0
        self.sales, self.locks, self.lock = {}, collections.defaultdict(threading.Lock), threading.Lock()    # keep ``sales`` in a database

    def signed(self, headers, raw: bytes) -> bool:
        stamp = headers.get("X-iVendNext-Timestamp") or ""
        if not stamp.isdigit() or abs(self.now() - int(stamp)) > 300:
            return False
        want = base64.b64encode(hmac.new(self.key.encode(), stamp.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        return hmac.compare_digest(want, headers.get("X-iVendNext-Signature") or "")

    def answer(self, call: str, body: dict) -> tuple[int, dict]:
        self.calls.append((call, body))
        if self.mode == "down":
            return 503, {}
        key = f"{body.get('site') or ''}/{body['sale']}"                    # a sale is one site's own: another retailer may have the same
        with self.lock:
            turn = self.locks[key]
        with turn:                                                          # one sale is worked on by one call at a time
            out = getattr(self, {"return": "returned"}.get(call, call))(self.sales.setdefault(key, {"ask": 0, "closed": 0, "said": {}, "returns": {}}), body)
        if self.mode == "slow":
            self.sleep(12)
        return (0, {}) if self.mode == "lost" else (200, out)

    def ask(self, sale: dict, b: dict) -> dict:
        n = b["ask"]
        if n <= sale["closed"] or n < sale["ask"]:                          # promise 3: closed before, or an older question that came late
            return {"state": "refused", "sentence": "this request was withdrawn"}
        if n == sale["ask"] and sale["said"].get("state") in ("approved", "refused"):
            return sale["said"]                                             # promise 1: the first answer again
        if n > sale["ask"]:
            self.close(sale)                                                # promise 2: a new question replaces the last
            sale.update(ask=n, said={}, returns={}, at=self.now())          # noted before the insurer is asked
        sale["said"] = self.decide(sale, b)
        return sale["said"]

    def decide(self, sale: dict, b: dict) -> dict:
        """YOURS: ask the insurer in its own format, with a number of your own for this sale and ask, and turn its answer into this."""
        end = str(b["member"]["number"] or "")[-2:]
        if end == "00":
            return {"state": "refused", "sentence": "the cover of this member has ended"}
        if end == "02" and self.now() - sale["at"] < 20:
            return {"state": "waiting", "request": f"RQ-{b['ask']}"}
        lines = [{"line": l["line"], "share_minor": l["payer_share_minor"]} for l in b["lines"]]
        if end == "01":
            lines[-1].update(share_minor=0, sentence="it needs a letter from the doctor")
        with self.lock:
            self.seq += 1
            return {"state": "approved", "approval": f"KM-{self.seq:06d}", "lines": lines}

    def close(self, sale: dict) -> None:
        """YOURS: close with the insurer whatever was opened for this sale: the approval ``sale["said"].get("approval")``, a request it is
        still deciding, and one whose answer never came. Raise when the insurer does not answer: the app then sends the cancel again."""
        sale["said"] = {}

    def cancel(self, sale: dict, b: dict) -> dict:
        if b["ask"] >= sale["ask"]:                                         # promise 3: never a later question's approval
            self.close(sale)
        sale["closed"] = max(sale["closed"], b["ask"])
        return {"state": "cancelled"}                                       # promise 4: and the same again

    def returned(self, sale: dict, b: dict) -> dict:
        """YOURS: tell the insurer, the first time a return comes; ``left_minor`` 0 means that all of it came back."""
        sale["returns"][b["return"]] = b["back_minor"]                      # promise 4: a return counts once, by its number
        return {"state": "noted"}

    def open(self) -> dict:
        return {k.partition("/")[2]: s["said"]["approval"] for k, s in self.sales.items() if s["said"].get("state") == "approved"}


# /standin/mode and /standin/open are for the tests: they are not signed. Leave both out of a service of your own.
def make_server(insurer: Insurer, port: int, host: str = "127.0.0.1"):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body):
            raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            self._send(200, insurer.open() if self.path == "/standin/open" else {"ok": 1})

        def do_POST(self):
            raw, call = self.rfile.read(int(self.headers.get("Content-Length") or 0)), self.path.rsplit("/", 1)[1]
            if self.path == "/standin/mode":
                insurer.mode = json.loads(raw)["mode"]
                return self._send(200, {"mode": insurer.mode})
            if call not in ("ask", "cancel", "return"):
                return self._send(404, {})
            if not insurer.signed(self.headers, raw):
                return self._send(401, {"error": "the signature does not match"})
            code, out = insurer.answer(call, json.loads(raw))
            if not code:                                                    # the answer is lost on its way
                self.close_connection = True
                return None
            return self._send(code, out)

        def log_message(self, fmt, *args):
            pass

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    make_server(Insurer(os.environ.get("INSURER_STANDIN_KEY") or "standin-key"), int(os.environ.get("INSURER_STANDIN_PORT") or 8163), os.environ.get("INSURER_STANDIN_HOST") or "127.0.0.1").serve_forever()
