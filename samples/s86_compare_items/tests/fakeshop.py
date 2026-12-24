"""A stand-in for the retailer's iVendNext, for S86's service tests: the record API's lists (filters, a table's rows by
named field), the names the service calls (``scan_barcode``, ``item_prices``, ``run_report``) and the signed page context
the till makes (``context``). S80's stand-in is its model. It answers only the fields it is asked for, and refuses a field
the site does not have (417) as the site does."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "service"))
import app  # noqa: E402
import cmp  # noqa: E402

SITE = "chain.example.com"
URL = f"https://{SITE}"
SECRET = "page-secret-for-tests"
STORE, STORE2 = "Store 1 - QC", "Store 2 - QC"
PROFILE = "Till 1"
ITEM_FIELDS = set(app.ITEM) | {"name"}


def context(secret: str, now: float, life: int = 900, **more) -> str:
    """A page context as the till signs it (base64url payload . base64url HMAC-SHA256): the store and the POS Profile."""
    payload = {"v": 1, "page": "sub-1", "nonce": "n" * 32, "iat": int(now), "exp": int(now) + life, "lang": "en",
               "theme": {}, "store": STORE, "pos_profile": PROFILE, **more}
    raw = json.dumps(payload).encode()
    b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()   # noqa: E731
    return b(raw) + "." + b(hmac.new(secret.encode(), raw, hashlib.sha256).digest())


class Shop:
    def __init__(self):
        self.items: dict = {}
        self.bins: list = []
        self.sold: dict = {}             # (item, store) -> units the tills sold and the site has not booked
        self.links: list = []
        self.codes: dict = {}            # barcode or serial number -> item
        self.rates: dict = {}
        self.calls: list = []
        self.fail: dict = {}             # record type, or report -> an HTTP status, or None for no answer
        self.reports = 0

    def item(self, code, name=None, stock=None, held=0, price=10, sold=0, **more):
        self.items[code] = {"name": code, "item_name": name or code, "image": None, "variant_of": None, "disabled": 0, "has_variants": 0,
                            "is_sales_item": 1, "is_stock_item": 1, "stock_uom": "Nos", "sales_uom": None, "has_serial_no": 0,
                            "custom_is_weighted_item": 0, "warranty_period": None, cmp.DETAILS: None, "attributes": [], "uoms": [], **more}
        if stock is not None:
            self.bins.append({"item_code": code, "warehouse": STORE, "actual_qty": stock, "reserved_stock": held})
        self.sold[(code, STORE)] = sold
        self.rates[code] = price
        return code

    def link(self, item, other, factor=0, two_way=0):
        self.links.append({"item_code": item, "alternative_item_code": other, "custom_match_factor": factor, "two_way": two_way})

    # ── the record API ──
    @staticmethod
    def _holds(row, field, op, want) -> bool:
        have = row.get(field)
        if op == "=":
            return have == want
        if op == "in":
            return have in want
        if op == "like":
            return want.strip("%").lower() in str(have or "").lower()
        raise AssertionError(f"the stand-in knows no {op}")

    def rows(self, doctype, fields, filters, limit=500, order_by=""):
        self.calls.append((doctype, list(fields), filters))
        if not fields or "*" in fields:
            raise AssertionError(f"{doctype} read whole: name the fields")
        if doctype in self.fail:
            raise app.TenantError(f"GET {doctype}", self.fail[doctype])
        table = {"Item": list(self.items.values()), "Bin": self.bins, "Item Alternative": self.links}[doctype]
        known = {"Item": ITEM_FIELDS | {cmp.DETAILS}, "Bin": {"item_code", "warehouse", "actual_qty", "reserved_stock"},
                 "Item Alternative": {"item_code", "alternative_item_code", "custom_match_factor", "two_way"}}[doctype]
        plain = [f for f in fields if " as " not in f]
        if set(plain) - known:
            raise app.TenantError(f"GET {doctype}: Field not permitted in query: {set(plain) - known}", 417, "DataError")
        out = [r for r in table if all(self._holds(r, *f) for f in filters)]
        for part in reversed([p.split() for p in order_by.split(",") if p]):
            out.sort(key=lambda r: r.get(part[0]) or 0, reverse=part[1] == "desc")
        joined = [f.split(" as ") for f in fields if " as " in f]
        answer = []
        for r in out:
            for line in (r.get(joined[0][0].split(".")[0]) or [None]) if joined else [None]:
                got = {f: r.get(f) for f in plain}
                got.update({name: (line or {}).get(src.split(".")[1]) for src, name in joined})
                answer.append(got)
        return answer[:limit] if limit else answer

    def method(self, name, body):
        self.calls.append((name, body))
        short = name.rsplit(".", 1)[-1]
        if short in self.fail:
            raise app.TenantError(short, self.fail[short])
        if name == app.SCAN:
            hit = self.codes.get(body["search_value"])
            return {"item_code": hit} if hit else {}
        if name == app.ITEM_PRICES:
            return {"pos_profile": body["pos_profile"], "currency": "USD",
                    "items": [{"item_code": i, "price_list_rate": self.rates.get(i) or 0} for i in body["items"] if i in self.items]}
        raise AssertionError(f"the stand-in does not answer {name}")

    def report(self, name, filters):
        self.reports += 1
        self.calls.append((name, filters))
        if name in self.fail:
            raise app.TenantError(name, self.fail[name])
        rows = [{"item_code": b["item_code"], "warehouse": b["warehouse"], "actual_qty": b["actual_qty"],
                 "reserved_qty_for_pos": self.sold.get((b["item_code"], b["warehouse"]), 0)}
                for b in self.bins if (b["item_code"], b["warehouse"]) == (filters["item_code"], filters["warehouse"])]
        total = {k: sum(r[k] for r in rows) for k in ("actual_qty", "reserved_qty_for_pos")} if rows else None
        return rows + ([dict(total, item_code="Total", warehouse=None)] if total else [])     # the engine's report adds a total row
