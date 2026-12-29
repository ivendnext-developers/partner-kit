"""A stand-in for one retailer's site: till sales with their lines, returns, exchanges, items, serial numbers and the app's own record, answering
what ``app.Site`` answers, and a chain's own doings (sell, take back, exchange, cancel, close the day). A field the site does not have fails the test."""

from __future__ import annotations

import copy
import datetime
import json
import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(TESTS)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path[:0] = [os.path.join(SAMPLE, "service"), SAMPLE, os.path.join(KIT, "tools", "app_template", "service")]
import app  # noqa: E402
import exw  # noqa: E402

with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
    MANIFEST = json.load(f)
exw.use_prefix(MANIFEST["prefix"])
NOW = datetime.datetime(2027, 2, 10, 12, 0, 0)
LAPTOP, RED, PHONE, TV, PLAN, PLAN3, CASE = "LAPTOP", "LAPTOP-RED", "PHONE", "TV", "PLAN-2Y", "PLAN-3Y", "CASE"


class Mem:
    """The shops store's two calls that ``Marks`` uses."""

    def __init__(self):
        self.d = {}

    def get(self, k):
        return copy.deepcopy(self.d.get(k))

    def put(self, k, v):
        self.d[k] = copy.deepcopy(v)


class Standin:
    def __init__(self):
        self.now, self.seq, self.calls, self.fail, self.until = NOW, 0, [], {}, None
        self.marks = app.Marks(Mem(), "a.example")
        item = lambda n, **k: {"name": n, "item_name": n.title(), "variant_of": None, "is_stock_item": int(not n.startswith("PLAN")), "has_serial_no": 0, "warranty_period": None, exw.MONTHS: 0, exw.FROM: "Sale day", **k}  # noqa: E731
        self.t = {app.ITEM: {i["name"]: i for i in (
            item(LAPTOP, has_serial_no=1, warranty_period="365", variant_of="LAPTOPS"), item(RED, has_serial_no=1, warranty_period="365", variant_of="LAPTOPS"), item(PHONE, has_serial_no=1), item(TV),
            item(CASE), item(PLAN, **{exw.MONTHS: 24}), item(PLAN3, **{exw.MONTHS: 36, exw.FROM: "End of maker's warranty"}))}, app.SALE: {}, app.SERIAL: {}, exw.RECORD: {}}
        self.started = False
        self.before = False          # True: a site still on the version before, with no box for the sale's number and one status less

    # ── a chain's own doings ──

    def stamp(self):
        self.seq += 1
        return f"{self.now:%Y-%m-%d %H:%M:%S}.{self.seq:06d}"

    def sale(self, *lines, customer="CUST-1", mode="Sale", key=None, store="Keene", name=None, **head):
        """A till sale. Each line: (item, qty, serials) or (item, qty, serials, the place of the line it was offered with)."""
        name = name or f"S{self.seq + 1:04d}"
        rows = []
        for i, ln in enumerate(lines):
            rows.append({"name": f"{name}/{i + 1}", "idx": i + 1, "item_code": ln[0], "item_name": ln[0].title(), "qty": ln[1], "serial_no": "\n".join(ln[2]) if len(ln) > 2 and ln[2] else None, "warehouse": store,
                         "pos_invoice_item": None, exw.LINK: f"{name}/{ln[3] + 1}" if len(ln) > 3 else None})
            for s in ln[2] if len(ln) > 2 and ln[2] else []:
                self.t[app.SERIAL][s] = {"name": s, "item_code": ln[0], "customer": None, "warranty_expiry_date": None}
        at = self.stamp()
        self.t[app.SALE][name] = {"name": name, "docstatus": 1, "is_return": 0, "return_against": None, "transaction_mode": mode, "posting_date": f"{self.now:%Y-%m-%d}", "creation": at, "modified": at,
                                  "customer": customer, "set_warehouse": None, exw.KEY: key or f"k-{name}", exw.REF: None, exw.EXCHANGE: None, "items": rows, **head}
        return name

    def back(self, sale, *places, key=None, name=None, against=None):
        """A return of these lines of a sale: a place, or (a place, how many, which serial numbers)."""
        name = name or f"R{self.seq + 1:04d}"
        rows = []
        for i, p in enumerate(places):
            at, qty, held = p if isinstance(p, tuple) else (p, None, None)
            ln = self.t[app.SALE][sale]["items"][at]
            rows.append({**ln, "name": f"{name}/{i + 1}", "idx": i + 1, "qty": -(qty or ln["qty"]), "serial_no": "\n".join(held) if held else ln["serial_no"], "pos_invoice_item": ln["name"]})
        at, src = self.stamp(), self.t[app.SALE][sale]
        self.t[app.SALE][name] = {**src, "name": name, "is_return": 1, "return_against": sale, "transaction_mode": "Sale Return", "creation": at, "modified": at, "posting_date": f"{self.now:%Y-%m-%d}",
                                  exw.KEY: f"k-{name}", exw.EXCHANGE: key, "items": rows}
        return name

    def refund(self, *lines, customer="CUST-1"):
        """A refund with no receipt: a till books it as a sale whose lines are below 0."""
        n = self.sale(*lines, customer=customer)
        for ln in self.t[app.SALE][n]["items"]:
            ln["qty"] = -ln["qty"]
        return n

    def cancel(self, name):
        self.t[app.SALE][name].update(docstatus=2, modified=self.stamp())

    def touch(self, name):
        self.t[app.SALE][name]["modified"] = self.stamp()

    def posted(self, serial, customer="CUST-1", expiry=None):
        """The day's close books the stock: the serial number says who has the unit, and nobody once it came back. (Its *Posting Date* stays the day it was bought in.)"""
        self.t[app.SERIAL][serial].update(customer=customer, warranty_expiry_date=expiry)

    def type_in(self, rec, number):
        self.t[exw.RECORD][rec["name"]].update(pick=number)

    # ── what ``app.Site`` answers ──

    def left(self):
        return 1000 if self.until is None else self.until

    def close(self):
        pass

    def _said(self, method, doctype):
        self.calls.append((method, doctype))
        assert len(self.calls) < 3000, "a pass that never ends"
        if (method, doctype) in self.fail:
            raise self.fail.pop((method, doctype))

    def rows(self, doctype, fields, filters, order_by="name asc", limit=0, start=0):
        self._said("GET", doctype)
        if self.before and any(app.NUMBER in (x, *(f[-3] for f in filters)) for x in fields):
            raise app.SiteError("GET -> HTTP 417", 417, "DataError")
        flat = [(d, c) for d in self.t[doctype].values() for c in (d["items"] if any("items." in x for x in fields) or any(len(f) == 4 for f in filters) else [{}])]
        kept = [(d, c) for d, c in flat if all(self._holds((c if len(f) == 4 else d), f[-3], f[-2], f[-1]) for f in filters)]
        key, way = order_by.split(" ")
        kept.sort(key=lambda x: str(x[0][key]), reverse=way == "desc")
        out = []
        for d, c in kept:
            row = {}
            for x in fields:
                name, _, as_ = x.partition(" as ")
                src, k = (c, name[6:]) if name.startswith("items.") else (d, name)
                row[as_ or k] = src[k]
            out.append(row)
        return copy.deepcopy(out[start:start + limit] if limit else out[start:])

    @staticmethod
    def _holds(row, field, op, want):
        v = row[field]
        if op == "in":
            return v in want
        if op == "is":
            return bool(v) == (want == "set")
        if op == "like":
            return want.strip("%").lower() in (v or "").lower()
        if op == "=":
            return (v or 0) == want if isinstance(want, int) else (v or "").casefold() == want.casefold()    # the database does not mind capitals
        if v is None and not isinstance(want, int):
            v = "0001-01-01"                                         # how a site compares an empty day
        a, b = (float(v or 0), want) if isinstance(want, int) else (str(v or ""), want)
        return {">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]

    def insert(self, doctype, body):
        self._said("POST", doctype)
        self._known(doctype, body)
        if any(r["source"] == body["source"] for r in self.t[doctype].values()):
            raise app.SiteError("POST -> HTTP 417", 417, "UniqueValidationError")
        self.seq += 1
        n = f"EXW-{self.seq:05d}"
        self.t[doctype][n] = {"name": n, "pick": None, **dict.fromkeys(app.KEPT), **({} if self.before else {app.NUMBER: None}), **body}
        return {"name": n}

    def update(self, doctype, name, body):
        self._said("PUT", doctype)
        self._known(doctype, body)
        assert "pick" not in body, "the service never writes the person's own field"
        self.t[doctype][name].update(body)
        return {"name": name}

    def _known(self, doctype, body):
        assert doctype == exw.RECORD, f"the service writes {doctype}"
        fields = {f["fieldname"]: f for f in MANIFEST["doctypes"][0]["fields"]}
        if self.before:
            assert app.NUMBER not in body
            if body.get("status") == exw.UNDATED:
                raise app.SiteError("-> HTTP 417", 417, "ValidationError")
        for k, v in body.items():
            f = fields[k]
            assert f["fieldtype"] != "Select" or v in f["options"].split("\n"), (k, v)
            assert f["fieldtype"] != "Data" or len(str(v or "")) <= 140, (k, v)
            if v and f["fieldtype"] == "Link" and f["options"] in self.t:
                assert v in self.t[f["options"]], f"no {f['options']} {v}"

    # ── a pass ──

    def work(self, today=None):
        return app.Pass(self, self.marks, (today or self.now.date())).work()

    def later(self, today=None, **k):
        self.now += datetime.timedelta(**(k or {"minutes": 5}))
        return self.work(today)

    def begin(self):
        """The app is installed on a site that has sold before."""
        self.sale((CASE, 1))
        self.now += datetime.timedelta(minutes=1)
        self.work()
        self.now += datetime.timedelta(minutes=1)
        return self

    def update_site(self):
        """The retailer updates the app: the new box is there, empty, on every record."""
        self.before = False
        for r in self.t[exw.RECORD].values():
            r.setdefault(app.NUMBER, None)

    def recs(self, *fields):
        """The records in the order of their sold lines, as these fields (or whole)."""
        got = sorted(self.t[exw.RECORD].values(), key=lambda r: r["source"])
        return [tuple(r[f] or "" for f in fields) for r in got] if fields else got

    def said(self):
        return self.recs("status", "serial_no")
