"""A stand-in for the retailer's iVendNext, for S66's service tests: the record API (filters, a grouped read,
``modified`` checks on a write, a unique field) over the records the service reads and writes, and the signed page
context the retailer's Desk makes (``context``)."""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "service"))
import app  # noqa: E402

SITE = "chain.example.com"
RUN_SECRET, CERTIFY_SECRET = "run-secret-for-tests", "certify-secret-for-tests"
HANDHELD_SECRET = "handheld-secret-for-tests"
STORE, STORE2 = "Store 1 - QC", "Store 2 - QC"
MANAGER, STAFF, SUPER = "manager1@chain.example.com", "ana@chain.example.com", "sup@chain.example.com"
HEAD_OFFICE = "ho@chain.example.com"
APP_USER = "pp_tsk@integration.example"          # the app's own user: whoever the service's writes are made by


def context(secret: str, user: str | None, now: float, life: int = 900, **more) -> str:
    """A page context as the retailer's Desk signs it (base64url payload . base64url HMAC-SHA256)."""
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
        self.seq = 0
        self.hooks: dict = {}            # op -> a function run once before that op (another write in between)
        self.retail_mark = True          # the site has the retail-store mark on Warehouse
        self.fail: dict = {}             # op -> "refuse" | "lose"
        self.flow = None                 # the site's workflows, when a test has them (test_retailer_steps.Flow)
        self.put("System Settings", "System Settings", time_zone=zone)
        self.put("Warehouse", STORE, custom_is_retail_store=1, is_group=0, disabled=0, pp_tsk_owner=MANAGER)
        self.put("Warehouse", STORE2, custom_is_retail_store=1, is_group=0, disabled=0)
        self.put("Warehouse", "Stores - QC", custom_is_retail_store=0, is_group=1, disabled=0)
        # 0.4.0: the people the page names, by their full name (every Desk user has Select on User; full_name is its
        # search field)
        for u, full in ((MANAGER, "Mary Mwangi"), (STAFF, "Ana Otieno"), (SUPER, "Sam Kariuki"), (HEAD_OFFICE, "Hana Odhiambo")):
            self.put("User", u, full_name=full)

    def stamp(self) -> str:
        self.seq += 1
        return datetime.datetime.fromtimestamp(self.clock()).isoformat(sep=" ") + f".{self.seq:06d}"

    def put(self, doctype, name, **values):
        rec = dict(values, name=name, doctype=doctype, modified=self.stamp())
        rec.setdefault("owner", APP_USER)
        self.db.setdefault(doctype, {})[name] = rec
        return rec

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
        self._hook(("doc", doctype))
        rec = self.db.get(doctype, {}).get(name)
        if rec is None:
            raise app.TenantError(f"GET {doctype} -> HTTP 404", 404, "DoesNotExistError")
        return json.loads(json.dumps(rec))

    def _match(self, rec, flt):
        field, op, value = flt
        got = rec.get(field)
        if op == "=":
            return got == value
        if op == ">=":
            return got is not None and got >= value
        if op == "in":
            return got in value
        if op == "!=":
            return got != value
        if op == "is":
            return bool(got) if value == "set" else not got
        raise AssertionError(op)

    def rows(self, doctype, fields, filters, limit=500, order_by="", group_by=""):
        self.calls.append(("rows", doctype, json.dumps(filters)))
        self._hook(("rows", doctype))
        if doctype == "Warehouse" and not self.retail_mark and any(f[0] == "custom_is_retail_store" for f in filters):
            raise app.TenantError("GET Warehouse -> HTTP 417", 417, "DataError")
        out = [r for r in self.db.get(doctype, {}).values() if all(self._match(r, f) for f in filters)]
        if group_by:
            seen, uniq = set(), []
            for r in out:
                if r.get(group_by) not in seen:
                    seen.add(r.get(group_by))
                    uniq.append(r)
            out = uniq
        return [{k: r.get(k) for k in fields} for r in out][:limit]

    def insert(self, doctype, body):
        self.calls.append(("insert", doctype))
        self._hook(("insert", doctype))
        if doctype == "PP TSK Run":
            key = body.get("run_key")
            if key and any(r.get("run_key") == key for r in self.db.get(doctype, {}).values()):
                raise app.TenantError("POST -> HTTP 409", 409, "UniqueValidationError")
        n = len(self.db.get(doctype, {})) + 1
        name = {"PP TSK Run": f"TSK-R-{n:05d}", "PP TSK Finding": f"TSK-F-{n:05d}", "ToDo": f"todo{n}"}.get(doctype)
        if doctype == "File":
            name = f"file{n}"
            body = dict(body, file_url=f"/private/files/{body['file_name']}")
            body.pop("content")
        body = dict(body)
        if doctype == "PP TSK Run":
            body.setdefault("answers", [])
        if doctype == "ToDo":
            body.setdefault("status", "Open")
            body.setdefault("modified_by", APP_USER)
            if APP_USER not in (body.get("allocated_to"), body.get("assigned_by")):
                raise app.TenantError("POST ToDo -> HTTP 403", 403, "PermissionError")
        if self.flow and doctype in self.flow.steps:
            body.setdefault("workflow_state", self.flow.states[doctype][0]["state"])      # every record starts at the first
        return json.loads(json.dumps(self.put(doctype, name, **dict({"modified_by": APP_USER}, **body))))

    def update(self, doctype, name, body):
        self.calls.append(("update", doctype, name))
        self._hook(("update", doctype))
        rec = self.db[doctype][name]
        if "modified" in body and body["modified"] != rec["modified"]:
            raise app.TenantError("PUT -> HTTP 417", 417, "TimestampMismatchError")
        body = {k: v for k, v in body.items() if k != "modified"}
        if self.flow and body.get("workflow_state") not in (None, rec.get("workflow_state")):
            body.update(self.flow.move(doctype, rec, body["workflow_state"]))
        if "answers" in body:
            rows = []
            for i, r in enumerate(body["answers"], 1):
                r = dict(r)
                r.setdefault("name", f"{name}-row{i}")
                r["idx"] = i
                rows.append(r)
            body["answers"] = rows
        rec.update(body)
        rec["modified"], rec["modified_by"] = self.stamp(), APP_USER
        return json.loads(json.dumps(rec))

    # ── the retailer's records, made as Desk would ──
    def template(self, title, items, every_day=1, opens_at="05:00:00", due_by="08:00:00", stores=()):
        return self.put("PP TSK Template", title, title=title, every_day=every_day, opens_at=opens_at, due_by=due_by,
                        disabled=0, items=list(items), stores=[{"store": s} for s in stores], modified_by=HEAD_OFFICE)


PRE = [{"question": "Fire exits clear", "kind": "Yes or no", "required": 1},
       {"question": "Chiller temperature", "kind": "Number", "required": 1, "low": "0", "high": "5", "unit": "°C"},
       {"question": "Fresh counter", "kind": "Photo", "required": 1},
       {"question": "Anything to report", "kind": "Text", "required": 0}]
