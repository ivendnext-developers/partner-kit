"""A stand-in retailer for S93's tests: the few record types the service reads, and the record API's list read as iVendNext answers it
(filters, one child table joined as a left join, ``sum``/``count``, ``group_by``, ``order_by``, a limit), and saves that refuse a stale copy."""

import re
import urllib.parse
import json

AGG = re.compile(r"^(sum|count)\((.+)\) as (\w+)$")


def norm(v):
    return v.strip().casefold() if isinstance(v, str) else v          # the database compares text without case or end spaces


class Door:
    def __init__(self, svl, app):
        self.svl, self.app = svl, app
        self.t = {"Warehouse": [], "POS Profile": [], "Company": [], "Item Group": [], "Item": [], "POS Invoice": [], "Sales Invoice": [], svl.OLD: [], svl.COMPARISON: []}
        self.calls, self.saves, self.fail, self.on_read, self.stamp = [], [], None, None, 0

    # ---- what the retailer has ----
    def put(self, doctype, **row):
        self.t[doctype].append(row)
        return row

    def sale(self, day, till, *lines, mode="Sale", company="Ace", doctype="POS Invoice", docstatus=1, name=None, **more):
        """A booked sale: each line (item, pieces, sales before tax)."""
        row = {"name": name or f"{doctype[:3]}-{len(self.t[doctype]) + 1}", "posting_date": day, "company": company, "docstatus": docstatus,
               "base_net_total": round(sum(x[2] for x in lines), 4), "items": [{"item_code": a, "stock_qty": q, "base_net_amount": n} for a, q, n in lines], **more}
        row.update({"pos_profile": till, "transaction_mode": mode} if doctype == "POS Invoice" else {"is_consolidated": 0, "set_warehouse": till, "return_against": None, **more})
        return self.put(doctype, **row)

    def invoice(self, day, store, *lines, **more):
        return self.sale(day, store, *lines, doctype="Sales Invoice", **more)

    def old(self, store, code, month, quantity, sales):
        return self.put(self.svl.OLD, store=store, item_code=code, month=month, quantity=quantity, net_sales=sales)

    def ask(self, **kw):
        n = f"SVL-{len(self.t[self.svl.COMPARISON]) + 1:05}"
        self.put(self.svl.COMPARISON, **{"name": n, "status": "Draft", "show_by": "Item", "modified": "0", "lines": [], **kw})
        return n

    def read(self, name):
        return next(r for r in self.t[self.svl.COMPARISON] if r["name"] == name)

    # ---- the record API ----
    def _call(self, what, **kw):
        self.calls.append((what, kw))
        if self.on_read:
            self.on_read(what, kw)
        if self.fail and (e := self.fail(what, kw)):
            raise e

    def doc(self, doctype, name, timeout=None):
        self._call("doc", doctype=doctype, name=name, timeout=timeout)
        for r in self.t[doctype]:
            if r["name"] == name:
                return dict(r)
        raise self.app.TenantError("GET -> HTTP 404", 404)

    def update(self, doctype, name, body, timeout=None):
        self._call("update", doctype=doctype, name=name, body=body, timeout=timeout)
        r = self.read(name)
        if body.get("modified", r["modified"]) != r["modified"]:
            raise self.app.TenantError("PUT -> HTTP 417", 417, "TimestampMismatchError")
        self.stamp += 1
        r.update({**body, "modified": str(self.stamp)})
        self.saves.append(body)
        return dict(r)

    def _value(self, doctype, row, line, field):
        m = re.match(r"^`tab(.+)`\.(\w+)$", field)
        if m and m[1].endswith(" Item"):
            return (line or {}).get(m[2])
        if "." in field and not m:                                   # a link followed one step
            link, f = field.split(".")
            return next((x.get(f) for x in self.t[doctype] if x["name"] == row.get(link)), None)
        return row.get(m[2] if m else field)

    def _passes(self, row, f):
        field, op, want = f
        v = row.get(field)
        return {"=": lambda: norm(v or 0 if isinstance(want, int) else v) == norm(want), "!=": lambda: (v or 0) != want, ">": lambda: norm(v) > norm(want),
                "in": lambda: norm(v) in [norm(x) for x in want], "not in": lambda: (v or "") not in want, "between": lambda: want[0] <= v <= want[1]}[op]()

    def rows(self, doctype, fields, filters, timeout=None, group_by="", order_by="", limit=0):
        query = {"fields": json.dumps(fields), "filters": json.dumps(filters), "limit_page_length": limit, "group_by": group_by, "order_by": order_by}
        size = len(f"GET /api/resource/{urllib.parse.quote(doctype)}?{urllib.parse.urlencode(query)} HTTP/1.1")
        self._call("rows", doctype=doctype, fields=fields, filters=filters, timeout=timeout, group_by=group_by, size=size)
        joined = any("Item`" in f and not AGG.match(f) for f in fields)      # a sum alone does not join the lines
        found = [(r, x) for r in self.t[doctype] if all(self._passes(r, f) for f in filters) for x in ((r.get("items") or [None]) if joined else [None])]
        if not any(AGG.match(f) for f in fields):
            out = [{f: r.get(f) for f in fields} for r, _ in found]
            if order_by:
                out.sort(key=lambda r: norm(r.get(order_by.split()[0])))
            return out[:limit] if limit else out
        by = [g.strip() for g in group_by.split(",") if g.strip()]
        groups: dict = {}
        for r, x in found:
            groups.setdefault(tuple(norm(self._value(doctype, r, x, g)) for g in by), []).append((r, x))
        out = []
        for members in groups.values():
            row = {}
            for f in fields:
                m = AGG.match(f)
                if m:
                    vals = [self._value(doctype, r, x, m[2]) for r, x in members]
                    row[m[3]] = sum(v or 0 for v in vals) if m[1] == "sum" else sum(v is not None for v in vals)
                else:
                    src, _, alias = f.partition(" as ")
                    row[alias or src] = self._value(doctype, *members[0], src)
            out.append(row)
        return out
