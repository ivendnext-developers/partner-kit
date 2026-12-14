# Source: ivendnext/iVendNext_PWA apps/ivendnext_mpos/ivendnext_mpos/tests/extension_contracts/standins/earn_service.py @ f2892014a744, copied unchanged: its one home is there; a defect here is a defect there: report it through the feedback forms (feedback/README.md in this repository), and we take it to the product's board.
# Copyright (c) 2026, CitiXsys Technologies and contributors
# For license information, please see license.txt
"""Two stand-in services for extension point ``earn`` (``docs/extending/earn.md``), in the
fewest lines: a gift card for a sale over a threshold, and a monthly draw's entries (none
for a walk-in, ``walk_in`` in the sale, with the line that says why).

``GiftCardService(secret, threshold_minor, card).answer(raw_body, headers)`` and
``DrawService(secret, per_minor).answer(...)`` take the POST iVendNext sends and return
``(status, JSON answer bytes)``. Each checks the signature (``X-iVendNext-Signature``: base64
HMAC-SHA256 of ``<timestamp>.<body>`` with the shared secret) and refuses a call more than five
minutes old. ``serve(port, secret, kind)`` puts one behind a plain HTTP server for a local
try-out (put HTTPS in front of it for a shop). A real service keeps what it gave per
``invoice`` in its own store, to take it back when the event feed says ``return.booked`` or
``sale.cancelled``. Its conformance test: ``tests/test_partner_earn.py``."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

SIGNATURE_HEADER = "X-iVendNext-Signature"
TIMESTAMP_HEADER = "X-iVendNext-Timestamp"
SKEW_S = 300


def _signed(secret: str, raw: bytes, headers: dict) -> bool:
    stamp = headers.get(TIMESTAMP_HEADER, "")
    given = headers.get(SIGNATURE_HEADER, "")
    if not stamp.isdigit() or abs(time.time() - int(stamp)) > SKEW_S:
        return False
    mac = hmac.new(secret.encode(), stamp.encode() + b"." + raw, hashlib.sha256)
    return hmac.compare_digest(base64.b64encode(mac.digest()).decode(), given)


def _money(minor: int, exponent: int) -> str:
    return f"{minor / 10**exponent:.{exponent}f}"


class GiftCardService:
    """One gift card for a sale whose total reaches ``threshold_minor``; otherwise how far off."""

    def __init__(self, secret: str, threshold_minor: int = 100000, card: str = "R100"):
        self.secret, self.threshold, self.card = secret, threshold_minor, card
        self.given: dict[str, str] = {}  # invoice -> the card handed over

    def answer(self, raw: bytes, headers: dict) -> tuple[int, bytes]:
        if not _signed(self.secret, raw, headers):
            return 401, b'{"error":"bad signature"}'
        sale = json.loads(raw)["context"]
        total = sale["totals"]["grand_minor"]
        if total >= self.threshold:
            self.given[sale["invoice"]] = self.card
            # the lines print on the customer's paper: the customer's words, never the cashier's
            lines = [f"You earned 1 gift card, {self.card}."]
            return 200, json.dumps({"verdict": "earned", "lines": lines}).encode()
        short = _money(self.threshold - total, sale["currency_exponent"])
        lines = [f"Spend {sale['currency']} {short} more for one."]
        return 200, json.dumps({"verdict": "none", "lines": lines}).encode()


class DrawService:
    """One draw entry for each ``per_minor`` spent, for a named customer; none for a walk-in."""

    def __init__(self, secret: str, per_minor: int = 50000):
        self.secret, self.per = secret, per_minor

    def answer(self, raw: bytes, headers: dict) -> tuple[int, bytes]:
        if not _signed(self.secret, raw, headers):
            return 401, b'{"error":"bad signature"}'
        sale = json.loads(raw)["context"]
        if sale["walk_in"] or not sale["customer"]:
            lines = ["No entries: no customer on this sale."]
            return 200, json.dumps({"verdict": "none", "lines": lines}).encode()
        entries = sale["totals"]["grand_minor"] // self.per
        if not entries:
            return 200, json.dumps({"verdict": "none"}).encode()
        lines = [f"{entries} entries in this month's draw."]
        return 200, json.dumps({"verdict": "earned", "lines": lines}).encode()


def serve(port: int, secret: str, kind: str = "gift") -> None:  # pragma: no cover - a try-out
    from http.server import BaseHTTPRequestHandler, HTTPServer

    service = GiftCardService(secret) if kind == "gift" else DrawService(secret)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            status, body = service.answer(raw, dict(self.headers))
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
