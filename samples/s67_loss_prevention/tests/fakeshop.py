"""A stand-in for the retailer's iVendNext, for S67's service tests: the record API (filters, a sale's lines read through
the sale, a grouped count and sum, a stock document's lines summed by store, ``modified`` checks on a write, a unique key) over the records the service reads and
writes, and a press signed the way the retailer's Desk signs it (``press``)."""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "service"))
import app  # noqa: E402

SITE = "chain.example.com"
OPEN_SECRET = "open-secret-for-tests"
STORE, STORE2 = "Store 1 - QM", "Store 2 - QM"
TILL1, TILL2 = "Store 1-Till-1", "Store 2-Till-1"
ANA, BEN = "ana@chain.example.com", "ben@chain.example.com"
LP = "lp@chain.example.com"
APP_USER = "pp_lpc@integration.example"
CHILD = re.compile(r"^`tab(?P<dt>[^`]+)`\.(?P<f>\w+) as (?P<alias>\w+)$")
AGG = re.compile(r"^(?P<fn>count|sum)\((?P<f>[^)]+)\) as (?P<alias>\w+)$")
OWN = re.compile(r"^`tab[^`]+`\.name$")
ROWS_OF = {"POS Invoice Item": "items", "Stock Entry Detail": "items", "Stock Reconciliation Item": "items",
           "Item Reason Code": "custom_reasons"}


def press(body: dict, secret: str = OPEN_SECRET, now: float | None = None) -> tuple[dict, bytes]:
    raw = json.dumps(body).encode()
    ts = str(int(now if now is not None else datetime.datetime.now().timestamp()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}, raw


def press_body(sale: str, user: str = LP, why: str = "Customer swapped tags", clip: str = "", key: str = "k1") -> dict:
    return {"point": "desk_action/1", "context": {"v": 1, "user": user, "lang": "en", "idempotency_key": key,
                                                  "inputs": {"why": why, "clip": clip},
                                                  "records": [{"doctype": "POS Invoice", "name": sale}]}}


class Shop:
    def __init__(self, clock, zone="Africa/Nairobi"):
        self.clock, self.zone = clock, zone
        self.db: dict = {}
        self.calls: list = []
        self.seq = 0
        self.hooks: dict = {}
        self.fail: dict = {}
        self.unique = {"PP LPC Event": "event_key"}
        self.lacks: set = set()                 # (record type, field) this site does not have: a read naming one is HTTP 417
        self.put("System Settings", "System Settings", time_zone=zone)
        self.put("POS Profile", "Store 1 — R1", warehouse=STORE)
        self.put("POS Profile", "Store 2 — R1", warehouse=STORE2)
        self.put("Warehouse", STORE)
        self.put("Warehouse", STORE2)
        self.put("POS Terminal", TILL1, store=STORE)
        self.put("POS Terminal", TILL2, store=STORE2)

    def now(self) -> datetime.datetime:
        import zoneinfo
        return datetime.datetime.fromtimestamp(self.clock(), zoneinfo.ZoneInfo(self.zone)).replace(tzinfo=None,
                                                                                                    microsecond=0)

    def stamp(self) -> str:
        self.seq += 1
        return self.now().isoformat(sep=" ") + f".{self.seq:06d}"

    def put(self, doctype, name, **values):
        rec = dict(values, name=name, doctype=doctype, modified=self.stamp(), creation=self.stamp())
        rec.setdefault("owner", APP_USER)
        self.db.setdefault(doctype, {})[name] = rec
        return rec

    def _hook(self, op):
        f = self.hooks.pop(op, None)
        if f:
            f()
        how = self.fail.get(op)
        if how == "refuse":
            raise app.TenantError(f"{op} -> HTTP 403", 403, "PermissionError")
        if how == "missing":
            raise app.TenantError(f"{op} -> HTTP 404", 404, "DoesNotExistError")
        if how == "lose":
            raise app.TenantError(f"{op} -> TimeoutError")

    # ── the record API ──
    def doc(self, doctype, name):
        self.calls.append(("doc", doctype, name))
        assert doctype != "POS Invoice", "a sale is never opened whole"
        self._hook(("doc", doctype))
        rec = self.db.get(doctype, {}).get(name)
        if rec is None:
            raise app.TenantError(f"GET {doctype} -> HTTP 404", 404, "DoesNotExistError")
        return json.loads(json.dumps(rec))

    @staticmethod
    def _match(rec, flt):
        field, op, value = flt
        got = rec.get(field)
        if op == "=":
            return got == value
        if op == "!=":
            return got != value
        if op in (">=", ">", "<", "<="):
            if got is None or got == "":
                return False
            a, b = (float(got), float(value)) if isinstance(value, (int, float)) else (str(got), str(value))
            return {">=": a >= b, ">": a > b, "<": a < b, "<=": a <= b}[op]
        if op == "in":
            return got in value
        if op == "not in":
            return got not in value
        if op == "is":
            return bool(got) if value == "set" else not got
        if op == "like":
            pat = "^" + ".*".join(re.escape(p) for p in value.split("%")) + "$"
            return bool(re.search(pat, got or "", re.S))
        raise AssertionError(op)

    def rows(self, doctype, fields, filters, order_by="", group_by="", limit=0):
        self.calls.append(("rows", doctype, json.dumps(filters)))
        self._hook(("rows", doctype))
        if doctype not in self.db and doctype not in ("PP LPC Event", "PP LPC Case", "PP LPC Rule", "POS Invoice",
                                                      "Cash Drawer Log", "Retail Override Request",
                                                      "Manager Override Log", "Loyalty Journal", "POS Opening Entry",
                                                      "Reprint Transaction Log", "Stock Entry", "Stock Entry Type",
                                                      "Stock Reconciliation", "Comment"):
            raise app.TenantError(f"GET {doctype} -> HTTP 404", 404, "DoesNotExistError")
        own = [f for f in filters if len(f) == 3]
        child = [f[1:] for f in filters if len(f) == 4]
        for f in [*fields, *(x[0] for x in own)]:
            if (doctype, f.split(" as ")[0]) in self.lacks:
                raise app.TenantError(f"GET {doctype} -> HTTP 417", 417, "DataError")
        tables = {f[0] for f in filters if len(f) == 4} | {t for f in fields for t in re.findall(r"`tab([^`]+)`", f)} - {doctype}
        assert len(tables) <= 1, "one table a read"
        rows_in = ROWS_OF[tables.pop()] if tables else ""
        out = []
        for r in self.db.get(doctype, {}).values():
            if not all(self._match(r, f) for f in own):
                continue
            lines = [ln for ln in r.get(rows_in) or [] if all(self._match(ln, f) for f in child)]
            if child and not lines:
                continue
            for ln in (lines or [None]):
                row = {}
                for f in fields:
                    m = CHILD.match(f)
                    if m:
                        row[m.group("alias")] = (ln or {}).get(m.group("f"))
                    elif not AGG.match(f):
                        name, _, alias = f.partition(" as ")
                        row[alias or name] = r.get(name)
                out.append((row, r, ln))
        if group_by and "`" in group_by:         # a document's lines, summed by document and store
            keys = [k.strip() for k in group_by.split(",")]
            made: dict = {}
            for row, r, ln in out:
                key = tuple(r["name"] if OWN.match(k) else ln.get(k.split(".")[1]) for k in keys)
                at = made.setdefault(key, dict(row))
                for m in filter(None, map(AGG.match, fields)):
                    at[m.group("alias")] = at.get(m.group("alias"), 0) + float(ln.get(m.group("f").split(".")[1]) or 0)
            return list(made.values())
        if group_by:
            groups: dict = {}
            for row, r, _ in out:
                groups.setdefault(r.get(group_by), []).append(r)
            res = []
            for key, recs in groups.items():
                row = {group_by: key}
                for f in fields:
                    m = AGG.match(f)
                    if m and m.group("fn") == "count":
                        row[m.group("alias")] = len(recs)
                    elif m:
                        row[m.group("alias")] = sum(float(x.get(m.group("f")) or 0) for x in recs)
                res.append(row)
            return res
        rows = [row for row, _, _ in out]
        if order_by:
            f, _, way = order_by.partition(" ")
            rows.sort(key=lambda x: str(x.get(f) or ""), reverse=way.strip().lower() == "desc")
        return rows[:limit] if limit else rows

    def insert(self, doctype, body):
        self.calls.append(("insert", doctype))
        self._hook(("insert", doctype))
        uk = self.unique.get(doctype)
        if uk and any(r.get(uk) == body.get(uk) for r in self.db.get(doctype, {}).values()):
            raise app.TenantError("POST -> HTTP 409", 409, "UniqueValidationError")
        n = len(self.db.get(doctype, {})) + 1
        name = {"PP LPC Event": f"LPC-E-{n:05d}", "PP LPC Case": f"LPC-C-{n:05d}"}.get(doctype, f"{doctype}-{n}")
        body = json.loads(json.dumps(body))
        if "events" in body:
            body["events"] = self._rows(name, body["events"])
        return json.loads(json.dumps(self.put(doctype, name, **body)))

    def _rows(self, parent, rows):
        out = []
        for i, r in enumerate(rows, 1):
            r = dict(r)
            r.setdefault("name", f"{parent}-row-{self.stamp()[-6:]}")
            r["idx"] = i
            out.append(r)
        return out

    def update(self, doctype, name, body):
        self.calls.append(("update", doctype, name))
        self._hook(("update", doctype))
        rec = self.db[doctype][name]
        if "modified" in body and body["modified"] != rec["modified"]:
            raise app.TenantError("PUT -> HTTP 417", 417, "TimestampMismatchError")
        body = {k: v for k, v in json.loads(json.dumps(body)).items() if k != "modified"}
        if "events" in body:
            body["events"] = self._rows(name, body["events"])
        rec.update(body)
        rec["modified"] = self.stamp()
        return json.loads(json.dumps(rec))

    # ── the retailer's records, as the till makes them ──
    def sale(self, name, cashier=ANA, till=TILL1, store=STORE, at=None, total=100.0, **more):
        at = at or self.now()
        return self.put("POS Invoice", name, owner=cashier, docstatus=more.pop("docstatus", 1), is_return=more.pop("is_return", 0),
                        posting_date=at.date().isoformat(), posting_time=at.time().isoformat(),
                        pos_profile="Store 1 — R1" if store == STORE else "Store 2 — R1", set_warehouse=store,
                        custom_pos_terminal=till, customer=more.pop("customer", "Walk-in"),
                        grand_total=total, currency="KES", discount_amount=more.pop("discount_amount", 0),
                        remarks=more.pop("remarks", ""), items=more.pop("items", []), **more)

    def refund(self, name, cashier=ANA, till=TILL1, against=None, total=-50.0, **more):
        return self.sale(name, cashier, till, total=total, is_return=1, return_against=against, **more)

    def no_sale(self, name, cashier=ANA, till=TILL1, at=None):
        at = at or self.now()
        return self.put("Cash Drawer Log", name, cashier=cashier, pos_terminal=till, operation="Manual",
                        cash_drawer_opening_date=at.isoformat(sep=" "), reason_code="Change for customer")

    def voided(self, name, reasons=(), **more):
        """A sale voided whole, kept as a draft while *Save Voided Transaction* is on."""
        return self.sale(name, **dict(more, docstatus=0, custom_void_transaction=1, custom_reasons=list(reasons)))

    def approval(self, name, capability, amount=0.0, **more):
        at = self.stamp()
        return self.put("Retail Override Request", name, **{
            "request_type": "Action", "capability": capability, "verb": capability.replace("-", "_"), "status": "Consumed",
            "requested_by": ANA, "resolved_approver": BEN, "store": STORE, "line_amount": amount, "resolved_on": at, **more})

    def stock_entry(self, name, lines, day=None, kind="Material Issue", remarks="", **more):
        """A submitted stock issue: ``lines`` = [(store, value)]."""
        return self.put("Stock Entry", name, **{
            "docstatus": 1, "purpose": "Material Issue", "stock_entry_type": kind, "remarks": remarks, "owner": BEN,
            "posting_date": day or self.now().date().isoformat(), "posting_time": "9:05:00.123",
            "items": [{"s_warehouse": s, "amount": v} for s, v in lines], **more})

    def count(self, name, lines, day=None, **more):
        """A submitted stock count: ``lines`` = [(store, quantity moved, value moved)]."""
        return self.put("Stock Reconciliation", name, **{
            "docstatus": 1, "purpose": "Stock Reconciliation", "owner": BEN, "posting_time": "21:00:00",
            "posting_date": day or self.now().date().isoformat(),
            "items": [{"warehouse": s, "quantity_difference": str(float(q)), "amount_difference": v} for s, q, v in lines], **more})

    def rule(self, title, kind, per="Cashier", at_least=3, within_hours=8, score=1, **more):
        return self.put("PP LPC Rule", title, title=title, kind=kind, per=per, at_least=at_least,
                        within_hours=within_hours, score=score, enabled=more.pop("enabled", 1), **more)

    def events(self) -> list:
        return sorted(self.db.get("PP LPC Event", {}).values(), key=lambda e: e["name"])

    def cases(self) -> list:
        return sorted(self.db.get("PP LPC Case", {}).values(), key=lambda e: e["name"])
