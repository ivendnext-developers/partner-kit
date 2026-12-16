"""A stand-in retailer for S78's tests: its records answered as the record API answers a list read (fields, child-table
fields and filters, ``order_by``, ``limit``, ``group_by``), inserts and updates kept, each read and write recorded."""

from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import json  # noqa: E402

import app  # noqa: E402
import rpt  # noqa: E402

CHILD = "POS Invoice Item"
ALIAS = re.compile(r"`tab[^`]+`\.(\w+) as (\w+)")


def _ok(v, op, want):
    if op == "=":
        return v == want or str(v) == str(want)
    if op == "!=":
        return str(v) != str(want)
    if op == "in":
        return v in want
    if op == "not in":
        return v not in want
    if op == "is":
        return bool(v) == (want == "set")
    a, b = str(v or ""), str(want)
    return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[op] if not isinstance(v, (int, float)) else \
        {">": v > float(want), ">=": v >= float(want), "<": v < float(want), "<=": v <= float(want)}[op]


class Shop:
    def __init__(self, zone="UTC"):
        self.zone = zone
        self.items, self.profiles, self.invoices, self.customers = [], [{"name": "Till 1", "customer": "Walk-in"}], [], {}
        self.purposes = {rpt.PURPOSE: {"name": rpt.PURPOSE, "needs_no_consent": 0}}
        self.consents, self.records = [], {}
        self.calls, self.writes, self.refuse, self.n, self.consent_missing = [], [], set(), 0, False

    # --- the retailer's own records, as a test sets them up
    def item(self, name, days=0, template=None, has_variants=0):
        self.items.append({"name": name, rpt.field(): days, "variant_of": template, "has_variants": has_variants})

    def sale(self, name, customer, day, lines, time="10:00:00", store="Store A", mode="Sale", ret=None, docstatus=1):
        self.invoices.append({"name": name, "customer": customer, "posting_date": day, "posting_time": time,
                              "set_warehouse": store, "docstatus": docstatus, "is_return": 1 if ret else 0,
                              "return_against": ret, "transaction_mode": "Return" if ret else mode,
                              "lines": [{"item_code": i, "stock_qty": q, "warehouse": store} for i, q in lines]})

    def customer(self, name, phone="", mobile="", email="", disabled=0):
        self.customers[name] = {"name": name, "custom_phone_no": phone, "mobile_no": mobile, "custom_email": email,
                                "email_id": "", "disabled": disabled}

    def consent(self, customer, channel, status="Given", modified="2026-12-01 10:00:00", purpose=rpt.PURPOSE):
        self.consents.append({"customer": customer, "channel": channel, "status": status, "purpose": purpose,
                              "modified": modified})

    # --- the record API
    def doc(self, doctype, name):
        self.calls.append(("doc", doctype))
        if doctype == "System Settings":
            return {"time_zone": self.zone}
        raise app.TenantError(f"GET {doctype} -> HTTP 404", 404)

    def _source(self, doctype):
        if doctype == "Item":
            return [dict(i) for i in self.items]
        if doctype == "POS Profile":
            return [dict(p) for p in self.profiles]
        if doctype == "Customer":
            return [dict(c) for c in self.customers.values()]
        if doctype == rpt.DUE:
            return [r for r in self.records.values() if r["_dt"] == rpt.DUE]
        if doctype == rpt.REMINDER:
            return [r for r in self.records.values() if r["_dt"] == rpt.REMINDER]
        if doctype.endswith(" Purpose") or doctype.endswith(" Consent"):
            if self.consent_missing:
                raise app.TenantError(f"GET {doctype} -> HTTP 404", 404, "DoesNotExistError")
            return [dict(p) for p in self.purposes.values()] if doctype.endswith(" Purpose") else [dict(c) for c in self.consents]
        if doctype == "POS Invoice":
            return [dict({k: v for k, v in inv.items() if k != "lines"}, _line=ln) for inv in self.invoices
                    for ln in inv["lines"]]
        raise app.TenantError(f"GET {doctype} -> HTTP 403", 403)

    def rows(self, doctype, fields, filters, order_by="", limit=0, group_by=""):
        self.calls.append(("rows", doctype, [list(f) for f in filters], group_by))
        out, src = [], self._source(doctype)
        if order_by:                     # the site orders before it picks the fields
            key, _, way = order_by.partition(" ")
            src.sort(key=lambda x: str(x.get(key) or ""), reverse=way.strip() == "desc")
        for r in src:
            line = r.get("_line") or {}
            ok = True
            for f in filters:
                if len(f) == 4:
                    ok = ok and _ok(line.get(f[1]), f[2], f[3])
                else:
                    ok = ok and _ok(r.get(f[0]), f[1], f[2])
            if ok:
                row = {}
                for fl in fields:
                    m = ALIAS.fullmatch(fl)
                    row[m.group(2) if m else fl] = line.get(m.group(1)) if m else r.get(fl)
                out.append(row)
        if group_by:
            seen, uniq = set(), []
            for row in out:
                k = tuple(row.get(g.strip()) for g in group_by.split(","))
                if k not in seen:
                    seen.add(k)
                    uniq.append(row)
            out = uniq
        return out[:limit] if limit else out

    def insert(self, doctype, body):
        self.n += 1
        name = f"{'RPT-R' if doctype == rpt.REMINDER else 'RPT'}-{self.n:07d}"
        rec = dict(body, name=name, _dt=doctype)
        self.records[name] = rec
        self.writes.append(("insert", doctype, name, dict(body)))
        return dict(rec)

    def update(self, doctype, name, body):
        if name in self.refuse:
            raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "ValidationError")
        was, now = self.records[name].get("workflow_state"), body.get("workflow_state")
        if doctype == rpt.DUE and now and now != was and (was, now) not in service_moves():
            raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "WorkflowTransitionError")   # as the site refuses it
        self.records[name].update(body)
        self.writes.append(("update", doctype, name, dict(body)))
        return dict(self.records[name])

    def due(self):
        return {(r["customer"], r["item"]): r for r in self.records.values() if r["_dt"] == rpt.DUE}

    def reminders(self):
        return [r for r in self.records.values() if r["_dt"] == rpt.REMINDER]


def service_moves() -> set:
    """The moves the manifest's workflow gives the app's own role: the site refuses any other state change it writes."""
    m = json.load(open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8"))
    inte = f"{m['prefix']} Integration"
    pre = m["prefix"]
    return {(t["state"].replace(pre, rpt.PREFIX, 1), t["next_state"].replace(pre, rpt.PREFIX, 1))
            for w in m["workflows"] for t in w["transitions"] if t["allowed"] == inte}


def service(shop, now):
    """S78's service for one retailer, the stand-in as its door and ``now`` its clock (seconds since 1970)."""
    return app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s", "RPT_PREFIX": "PP RPT",
                        "RPT_CONSENT_PREFIX": "PP CNS"}, tenant=shop, now=lambda: now)
