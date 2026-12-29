"""A stand-in for the retailer's iVendNext, for S80's service tests: the record API (filters, ``or_filters``, a grouped
read with sums, ``modified`` checks on a write, a unique field), the two POS names the service calls (``scan_barcode``
and ``item_prices``, as the till answers them) and the signed page context iVendNext Handheld and Desk make
(``context``). S66's stand-in is its model."""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import sys
import zoneinfo

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "service"))
import app  # noqa: E402
import cpc  # noqa: E402

SITE = "chain.example.com"
HANDHELD_SECRET, DESK_SECRET = "handheld-secret-for-tests", "desk-secret-for-tests"
STORE, STORE2, STORE3 = "Store 1 - QC", "Store 2 - QC", "Store 3 - QC"
CLERK, CLERK2 = "ana@chain.example.com", "ben@chain.example.com"
APP_USER = "pp_cpc@integration.example"
COMPANY = "QC Stores"
TILL = {"company": COMPANY, "taxes_and_charges": "Added on top - QC"}       # a store whose prices hold no tax
SUM = re.compile(r"^sum\((\w+)\) as (\w+)$")


def context(secret: str, user: str | None, now: float, life: int = 900, **more) -> str:
    """A page context as the retailer's site signs it (base64url payload . base64url HMAC-SHA256)."""
    payload = {"v": 1, "page": "sub-1", "nonce": "n" * 32, "iat": int(now), "exp": int(now) + life, "lang": "en",
               "theme": {}, **more}
    if user:
        payload["user"] = user
    raw = json.dumps(payload).encode()
    b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()   # noqa: E731
    return b(raw) + "." + b(hmac.new(secret.encode(), raw, hashlib.sha256).digest())


class Shop:
    def __init__(self, clock, zone="Africa/Nairobi"):
        self.clock, self.zone = clock, zone
        self.db: dict = {}
        self.calls: list = []
        self.asked: dict = {}            # record type -> the fields a list read has named
        self.seq = 0
        self.fail: dict = {}             # op -> "refuse" | "lose"
        self.hooks: dict = {}            # op -> a function run once before that op
        self.barcodes: dict = {}         # code -> item code (scan_barcode's lookup)
        self.barcode_units: dict = {}    # code -> the barcode's own unit (a multipack's code on the item)
        self.prices: dict = {}           # (price list, item) -> the till's list price for a tap
        self.put("System Settings", "System Settings", time_zone=zone)
        self.put("POS Profile", "Till 1", warehouse=STORE, disabled=0, selling_price_list="Standard Selling",
                 currency="KES", **TILL)
        self.put("POS Profile", "Till 1b", warehouse=STORE, disabled=0, selling_price_list="Standard Selling",
                 currency="KES", **TILL)
        self.put("POS Profile", "Till 2", warehouse=STORE2, disabled=0, selling_price_list="Store 2 Prices",
                 currency="KES", **TILL)
        self.put("POS Profile", "Old till", warehouse=STORE3, disabled=1, selling_price_list="Standard Selling",
                 currency="KES", **TILL)
        self.refused: set = set()        # record types the app's user may not read (a site not updated yet)
        self.silent: set = set()         # record types whose tables it leaves out of a list read without a word
        self.company_currency = "KES"    # what the site fills in on each check it saves; None: a site not updated yet
        self.lacks: set = set()          # fields of a later version, which a site not updated yet refuses to filter by
        for w in (STORE, STORE2, STORE3):
            self.put("Warehouse", w)
        self.put("Item Group", "All Item Groups")
        self.put("Item Group", "Food", parent_item_group="All Item Groups")
        self.head("Added on top - QC", ("Sales tax", 8, 0))
        for c in ("FreshMart", "ValueStore"):
            self.put(cpc.COMPETITOR, c, competitor_name=c)
        self.item("MILK-1L", "Milk 1 l", "Nos", barcode="5012345678900", price=120, cost=95)
        self.item("TEA-100", "Tea 100 bags", "Nos", sales_uom="Pack", uoms=[("Nos", 1), ("Pack", 4)], barcode="6001",
                  price=480, cost=100)
        self.item("SALT-1K", "Salt 1 kg", "Nos", barcode="6002", price=0, cost=20)
        self.item("BREAD", "Bread", "Nos", barcode="6003", price=60)
        self.prices[("Store 2 Prices", "MILK-1L")] = 125
        self.barcodes["6001-NOS"], self.barcode_units["6001-NOS"] = "TEA-100", "Nos"   # one tea bag's code

    def stamp(self) -> str:
        self.seq += 1
        at = datetime.datetime.fromtimestamp(self.clock(), zoneinfo.ZoneInfo(self.zone)).replace(tzinfo=None)
        return at.isoformat(sep=" ") + f".{self.seq:06d}"        # the site's own clock, as it keeps ``modified``

    def put(self, doctype, name, **values):
        rec = dict(values, name=name, doctype=doctype, modified=self.stamp(), creation=self.stamp())
        rec.setdefault("owner", APP_USER)
        self.db.setdefault(doctype, {})[name] = rec
        return rec

    def item(self, code, name, stock_uom, sales_uom="", uoms=(), barcode="", price=None, cost=None):
        self.put("Item", code, item_name=name, stock_uom=stock_uom, sales_uom=sales_uom, disabled=0, is_sales_item=1,
                 has_variants=0, has_serial_no=0, valuation_rate=0, item_group="Food",
                 uoms=[{"uom": u, "conversion_factor": f} for u, f in (uoms or [(stock_uom, 1)])])
        if barcode:
            self.barcodes[barcode] = code
        if price is not None:
            self.prices[("Standard Selling", code)] = price
        if cost is not None:
            self.put("Bin", f"bin-{code}-{STORE}", item_code=code, warehouse=STORE, valuation_rate=cost)

    # ── the retailer's tax set-up ──
    def head(self, name, *rows, charge_type="On Net Total"):
        """A Sales Taxes and Charges Template: (account, percent, whether it is in the price) a row."""
        self.put("Sales Taxes and Charges Template", name, company=COMPANY, disabled=0, taxes=[{"account_head": a, "rate": pc, "charge_type": charge_type,
                                                                   "included_in_print_rate": i} for a, pc, i in rows])

    def item_tax(self, name, disabled=0, company=COMPANY, **accounts):
        self.put("Item Tax Template", name, company=company, disabled=disabled,
                 taxes=[{"tax_type": a, "tax_rate": pc or 0, "not_applicable": int(pc is None)} for a, pc in accounts.items()])

    # ── the record API ──
    def _hook(self, op):
        f = self.hooks.pop(op, None)
        if f:
            f()
        how = self.fail.pop(op, None)
        if how == "refuse":
            raise app.TenantError(f"{op} -> HTTP 403", 403, "PermissionError")
        if how == "lose":
            raise app.TenantError(f"{op} -> TimeoutError")

    def doc(self, doctype, name):
        self.calls.append(("doc", doctype, name))
        if doctype != "System Settings":
            raise AssertionError(f"{doctype} read whole: name the fields")
        self._hook(("doc", doctype))
        rec = self.db.get(doctype, {}).get(name)
        if rec is None:
            raise app.TenantError(f"GET {doctype} -> HTTP 404", 404, "DoesNotExistError")
        return {k: v for k, v in json.loads(json.dumps(rec)).items() if v not in (None, "")}   # a record leaves its empty fields out

    def _match(self, rec, flt):
        field, op, value = flt
        got = rec.get(field)
        if op == "=":
            return (got or 0) == value if isinstance(value, int) and not isinstance(value, bool) else got == value
        if op == ">":
            return float(got or 0) > value
        if op == ">=":
            return got is not None and str(got) >= str(value)
        if op == "in":
            return got in value
        if op == "!=":
            return (got or 0) != value if isinstance(value, int) else got != value
        if op == "like":
            return value.strip("%").lower() in str(got or "").lower()
        raise AssertionError(op)

    def rows(self, doctype, fields, filters, limit=500, order_by="", group_by="", or_filters=None):
        self.calls.append(("rows", doctype, json.dumps(filters)))
        self.asked.setdefault(doctype, set()).update(f.split(" as ")[0] for f in fields)
        self._hook(("rows", doctype))
        if doctype in self.refused:
            raise app.TenantError(f"GET {doctype} -> HTTP 403", 403, "PermissionError")
        child = [f for f in filters if len(f) == 4]          # a filter on a table's row: [its type, field, op, value]
        filters = [f for f in filters if len(f) == 3]
        if self.lacks & {f[0] for f in filters}:
            raise app.TenantError(f"GET {doctype} -> HTTP 417", 417, "DataError")
        out = [r for r in self.db.get(doctype, {}).values() if all(self._match(r, f) for f in filters)]
        out = [r for r in out if all(any(self._match(t, f[1:]) for t in r.get("taxes") or []) for f in child)]
        if or_filters:
            out = [r for r in out if any(self._match(r, f) for f in or_filters)]
        if group_by:
            keys = [k.strip() for k in group_by.split(",")]
            groups: dict = {}
            for r in out:
                groups.setdefault(tuple(r.get(k) for k in keys), []).append(r)
            res = []
            for key, rs in groups.items():
                row = dict(zip(keys, key))
                for f in fields:
                    m = SUM.match(f)
                    if m:
                        row[m.group(2)] = sum(float(r.get(m.group(1)) or 0) for r in rs)
                    elif f not in row:
                        row[f] = rs[0].get(f)
                res.append(row)
            return res[:limit]
        if order_by:
            k, _, way = order_by.partition(" ")
            out.sort(key=lambda r: str(r.get(k) or ""), reverse=way.strip() == "desc")
        lines = {f: re.match(r"^(\w+)\.(\w+) as (\w+)$", f) for f in fields}      # a table's rows: the record once for each
        tables = {m[1] for m in lines.values() if m}
        assert len(tables) < 2, "two tables in one read: each row of one comes once for each of the other"
        joined = [(r, dict(l, idx=n)) for r in out for t in (tables or {""}) for n, l in enumerate(r.get(t) or [], 1)] if tables else []
        joined += [(r, {}) for r in out if not any(r.get(t) for t in tables)]
        joined.sort(key=lambda x: -x[1].get("idx", 0))                               # in no order a caller may count on
        return [{(m[3] if m else k): (l.get(m[2]) if m else r.get(k)) for k, m in lines.items() if not (m and doctype in self.silent)} for r, l in joined][:limit]

    def insert(self, doctype, body):
        self.calls.append(("insert", doctype))
        self._hook(("insert", doctype))
        body = dict(body)
        if doctype == cpc.CHECK:
            key = body.get("client_key")
            if key and any(r.get("client_key") == key for r in self.db.get(doctype, {}).values()):
                raise app.TenantError("POST -> HTTP 409", 409, "UniqueValidationError")
            if body.get("competitor") not in self.db.get(cpc.COMPETITOR, {}):
                raise app.TenantError("POST -> HTTP 417", 417, "LinkValidationError")
            name = f"CPC-{len(self.db.get(doctype, {})) + 1:07d}"
        elif doctype == cpc.INDEX:
            name = body["index_key"]
            if name in self.db.get(doctype, {}):
                raise app.TenantError("POST -> HTTP 409", 409, "DuplicateEntryError")
        else:
            raise AssertionError(f"the service may not write {doctype}")
        return json.loads(json.dumps(self.put(doctype, name, **body, **self.filled(doctype))))

    def filled(self, doctype):
        return {"company_currency": self.company_currency} if doctype == cpc.CHECK and self.company_currency else {}

    def update(self, doctype, name, body):
        self.calls.append(("update", doctype, name))
        self._hook(("update", doctype))
        if doctype not in (cpc.CHECK, cpc.INDEX):
            raise AssertionError(f"the service may not write {doctype}")
        rec = self.db[doctype][name]
        if "modified" in body and body["modified"] != rec["modified"]:
            raise app.TenantError("PUT -> HTTP 417", 417, "TimestampMismatchError")
        rec.update({k: v for k, v in body.items() if k != "modified"}, **self.filled(doctype))
        rec["modified"] = self.stamp()
        return json.loads(json.dumps(rec))

    def method(self, name, body):
        self.calls.append(("method", name.rsplit(".", 1)[-1], json.dumps(body, sort_keys=True)))
        self._hook(("method", name.rsplit(".", 1)[-1]))
        if name == app.SCAN:
            code = self.barcodes.get(body["search_value"])     # as the site's lookup: barcodes, never an item code
            if not code:
                return {}
            return {"item_code": code, "uom": self.barcode_units.get(body["search_value"])}   # blank on most barcodes
        if name == app.ITEM_PRICES:
            if "rate" in body:
                raise AssertionError("never a rate")
            prof = self.db["POS Profile"][body["pos_profile"]]
            codes = body["items"] if isinstance(body["items"], list) else json.loads(body["items"])
            return {"pos_profile": prof["name"], "price_list": prof["selling_price_list"], "currency": prof["currency"],
                    "items": [{"item_code": c, "price_list_rate": self.prices.get((prof["selling_price_list"], c), 0)}
                              for c in codes if c in self.db.get("Item", {})]}
        raise AssertionError(name)

    # ── what the retailer sees ──
    def checks(self):
        return sorted(self.db.get(cpc.CHECK, {}).values(), key=lambda r: r["name"])

    def index(self, key):
        return self.db.get(cpc.INDEX, {}).get(key)
