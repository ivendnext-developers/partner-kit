"""A stand-in for one retailer's site: its orders, receipts and items, the app's own two record types, and the refusals a real site gives. It answers the very calls
``app.Site`` makes, their addresses and bodies included. ``site.before`` holds {(method, record type): act}: an act runs once before the call, and may raise."""

from __future__ import annotations

import copy
import datetime
import json
import os
import sys
import urllib.parse

TESTS = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(TESTS)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path[:0] = [os.path.join(SAMPLE, "service"), SAMPLE, os.path.join(KIT, "tools", "app_template", "service")]
import app  # noqa: E402
import slt  # noqa: E402

with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
    MANIFEST = json.load(f)
slt.use_prefix(MANIFEST["prefix"])
NOW = datetime.datetime(2027, 2, 10, 3, 0, 0)
BUYER = "maya@chain.example"
BULK = "/api/method/ivendnext_mpos.api.v1.bulk_update"


def on(ago: int, plus: int = 0) -> str:
    return (NOW.date() - datetime.timedelta(days=ago) + datetime.timedelta(days=plus)).isoformat()


class Standin:
    def __init__(self):
        self.now, self.seq = NOW, 0
        self.t = {k: {} for k in (app.ORDER, app.RECEIPT, app.ITEM, slt.SUPPLIER, slt.CHANGE)}
        self.settings = {"System Settings": {"time_zone": "UTC"}, "Item Variant Settings": {"do_not_update_variants": 0, "fields": []}}
        self.refuse: dict = {}               # {an item: the words its save is refused with}
        self.before, self.calls, self.saves, self.took_s = {}, [], [], 0.0
        self.logged = []
        self.until = None

    # ── a chain's own doings ──

    def number(self, kind) -> str:
        self.seq += 1
        return f"{kind}-{self.seq:05d}"

    def item(self, code, lead=7, name=None, **more):
        self.t[app.ITEM][code] = {"name": code, "item_name": name or code.title(), "lead_time_days": lead, "variant_of": None, "disabled": 0, "is_stock_item": 1, "modified": "2027-01-01 00:00:00.000001",
                                  "reorder_levels": [{"warehouse": "Keene", "warehouse_reorder_level": 20}], **more}

    def order(self, who, ago, wanted, asked=7, status="To Receive and Bill", internal=0, direct=0, docstatus=1) -> str:
        n = self.number("PO")
        self.t[app.ORDER][n] = {"name": n, "docstatus": docstatus, "supplier": who, "supplier_name": f"{who} Ltd", "transaction_date": on(ago), "schedule_date": on(ago, asked), "status": status, "is_internal_supplier": internal,
                                "items": [{"name": f"{n}-{i}", "idx": i, "item_code": c, "qty": q, "received_qty": 0, "returned_qty": 0, "schedule_date": on(ago, asked), "warehouse": "Keene", "delivered_by_supplier": direct}
                                          for i, (c, q) in enumerate(wanted.items(), 1)]}
        return n

    def receive(self, order, days, brought=None, store="Keene", is_return=0, docstatus=1) -> str:
        o, n = self.t[app.ORDER][order], self.number("GR")
        came = (datetime.date.fromisoformat(o["transaction_date"]) + datetime.timedelta(days=days)).isoformat()
        rows = [x for x in o["items"] if brought is None or x["item_code"] in brought]
        self.t[app.RECEIPT][n] = {"name": n, "docstatus": docstatus, "is_return": is_return, "is_internal_supplier": o["is_internal_supplier"], "posting_date": came,
                                  "items": [{"name": f"{n}-{i}", "idx": i, "item_code": x["item_code"], "warehouse": store, "purchase_order": order, "purchase_order_item": x["name"]} for i, x in enumerate(rows, 1)]}
        if docstatus == 1 and not is_return:
            for x in rows:
                x["received_qty"] += (brought or {}).get(x["item_code"], x["qty"])
        return n

    def bought(self, who, took, items, asked=7, first=85, step=5):
        """One whole order for each number of days in ``took``."""
        return [self.receive(self.order(who, first - step * i, {c: 4 for c in items}, asked), d) for i, d in enumerate(took)]

    def lead(self, code) -> int:
        return self.t[app.ITEM][code]["lead_time_days"]

    def change(self, code) -> dict | None:
        return next((r for r in self.t[slt.CHANGE].values() if r["item"] == code), None)

    def line(self, who) -> dict | None:
        return self.t[slt.SUPPLIER].get(who)

    # ── the site ──

    def stamp(self) -> str:
        self.seq += 1
        return f"{self.now:%Y-%m-%d %H:%M:%S}.{self.seq:06d}"

    def answer(self, method, path, body):
        at = urllib.parse.urlsplit(path)
        assert len(path) < 4000, "a site refuses an address this long"
        if at.path == BULK:
            return self.bulk(json.loads(body["docs"]))
        doctype, _, name = (urllib.parse.unquote(p) for p in at.path.removeprefix("/api/resource/").partition("/"))
        self.calls.append((method, doctype))
        act = self.before.pop((method, doctype), None)
        if act:
            act()
        if doctype == app.AGENTS and "fields" in at.query:
            raise app.SiteError(f"{method} {doctype} -> HTTP 417", 417) if doctype in self.settings else app.SiteError(f"{method} {doctype} -> HTTP 404", 404)
        if doctype in self.settings:
            return {"data": copy.deepcopy(self.settings[doctype])}
        if doctype not in self.t:
            self.logged.append(doctype)              # a site writes this one in its Error Log
            raise app.SiteError(f"{method} {doctype} -> HTTP 500", 500)
        if method == "DELETE":
            del self.t[doctype][name]
            return {"data": "ok"}
        if method == "POST":
            key = body["supplier"] if doctype == slt.SUPPLIER else body["item"]
            if key in self.t[doctype]:
                raise app.SiteError(f"POST {doctype} -> HTTP 409", 409)
            self.t[doctype][key] = {**{f["fieldname"]: None for d in MANIFEST["doctypes"] if d["name"] == doctype for f in d["fields"] if "Break" not in f["fieldtype"]}, **copy.deepcopy(body), "name": key, "modified": self.stamp()}
            return {"data": copy.deepcopy(self.t[doctype][key])}
        asked = body or {k: v[0] for k, v in urllib.parse.parse_qs(at.query).items()}
        return {"data": self.list(doctype, json.loads(asked["fields"]), json.loads(asked["filters"]), asked["order_by"], int(asked["limit_page_length"]), int(asked["limit_start"]))}

    def bulk(self, docs):
        failed, words = [], []
        for d in docs:
            doctype, name = d["doctype"], d["docname"]
            put = {k: v for k, v in d.items() if k not in ("doctype", "docname")}
            self.calls.append(("SAVE", doctype))
            act = self.before.pop(("SAVE", doctype), None)
            if act:
                act()
            rec, kind, why = self.t[doctype].get(name), "", ""
            if rec is None:
                kind, why = "DoesNotExistError", f"{doctype} {name} not found"
            elif "modified" in put and put["modified"] != rec["modified"]:
                kind, why = "TimestampMismatchError", "Document has been modified after you have opened it"
            elif doctype == app.ITEM and name in self.refuse:
                kind, why = "ValidationError", self.refuse[name]
            if kind:
                failed.append({"doc": d, "exc": f"Traceback …\nsite.exceptions.{kind}: {why}\n"})
                words.append(json.dumps({"message": f"<b>{why}</b>"}))
                continue
            rec.update(copy.deepcopy(put), modified=self.stamp())
            self.saves.append((doctype, name, put))
        return {"message": {"failed_docs": failed}, "_server_messages": json.dumps(words)}

    def list(self, doctype, fields, filters, order_by, limit, start):
        out = []
        for rec in self.t[doctype].values():
            lines = [None]
            if any(f.startswith("items.") for f in fields):
                lines = rec.get("items") or [None]
            for ln in lines:
                if all(self.fits(rec, ln, f) for f in filters):
                    out.append((rec, ln))
        for part in reversed(order_by.split(", ")):
            key, way = part.split(" ")
            out.sort(key=lambda x: ((x[1] or {}).get(key[6:]) if key.startswith("items.") else x[0].get(key)) or "", reverse=way == "desc")
        out = out[start:start + limit] if limit else out[start:]
        answer = []
        for rec, ln in out:
            row = {}
            for f in fields:
                field, _, name = f.partition(" as ")
                known = {**{x["fieldname"]: 1 for d in MANIFEST["doctypes"] if d["name"] == doctype for x in d["fields"]}, "name": 1, "modified": 1} if doctype.startswith(slt.PREFIX) else rec
                src, field = (ln or {}, field[6:]) if field.startswith("items.") else (rec, field)
                assert ln is src or src is not rec or field in known, f"{doctype} has no field {field}"      # a site answers 417
                row[name or field] = copy.deepcopy(src.get(field))
            answer.append(row)
        return answer

    @staticmethod
    def fits(rec, ln, f) -> bool:
        if len(f) == 4:
            rec, f = ln or {}, f[1:]
        field, op, want = f
        v = rec.get(field)
        if op == "is":
            return bool(v) == (want == "set")
        if op == "in":
            return v in want
        if op == "between":
            return want[0] <= str(v) <= want[1]
        if op == "=":
            return (v or 0) == want if isinstance(want, int) else v == want
        if field == "per_received":
            v = 100.0 * sum(min(x["received_qty"], x["qty"]) for x in rec["items"]) / sum(x["qty"] for x in rec["items"])
        return v is not None and {"<": v < want, ">": v > want, "<=": v <= want, ">=": v >= want}[op]


def door(site: Standin):
    """What the service makes for this site: the real ``Site``, with the stand-in at the end of its line."""
    class Door(app.Site):
        def _open(self, method, path, what, body=None):
            if self.left() < 0.2:
                raise app.SiteError(f"{method} {what} -> out of time")
            return json.loads(json.dumps(site.answer(method, path, copy.deepcopy(body))))
    return lambda url="https://keene.example", key="k:s": Door(url, key)


def look(site: Standin) -> app.Look:
    return app.Look(door(site)(), site.now)
