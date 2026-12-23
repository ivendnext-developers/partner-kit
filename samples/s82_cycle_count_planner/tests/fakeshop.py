"""A stand-in retailer's site for S82's tests: the record API's list reads (filters, a child table's rows, a link's fields,
sums), the workflow's mark, and the stock count's own rules the app leans on. It leaves empty fields out of a record read on
its own, as the site does. It enforces no rights and no steps: a test site does (the recipe's *Try it*)."""

import datetime
import functools
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402
import ccp  # noqa: E402

SR, ROW = "Stock Reconciliation", "Stock Reconciliation Item"


def alone(call):
    """One call at a time, as a database serves them: the service works on several stores at once."""
    @functools.wraps(call)
    def run(self, *a, **k):
        with self.lock:
            return call(self, *a, **k)
    return run


class Shop:
    def __init__(self, now):
        self.lock = threading.RLock()
        self.now = now                       # the service's clock: a function giving the time
        self.docs, self.n = {}, 0
        self.zone, self.first_day = "Asia/Kolkata", "Monday"
        self.broken, self.refused, self.calls = set(), {}, []
        self.tables = {ccp.LIST: {ccp.LINE: "items"}, SR: {ROW: "items"}, "Warehouse": {ccp.COUNTER: ccp.field("counters")}}

    # ---- what a test sets up ----
    def all(self, dt):
        return self.docs.setdefault(dt, {})

    def store(self, name, *counters, many=None, **kw):
        self.all("Warehouse")[name] = {"name": name, "company": "Co", "is_group": 0, "disabled": 0, ccp.field("items"): many,
                                       ccp.field("counters"): [{"user": u} for u in counters], **kw}

    def item(self, code, **kw):
        self.all("Item")[code] = {"name": code, "item_name": code.title(), "item_group": "All", "is_stock_item": 1, "has_variants": 0,
                                  "has_serial_no": 0, "has_batch_no": 0, "disabled": 0, "end_of_life": "2099-12-31",
                                  "is_customer_provided_item": 0, **kw}

    def stock(self, store, code, qty, value, **kw):
        if code not in self.all("Item"):
            self.item(code, **kw)
        self.all("Bin")[f"{store}|{code}"] = {"name": f"{store}|{code}", "warehouse": store, "item_code": code, "actual_qty": qty,
                                              "stock_value": value}

    def local(self):
        return datetime.datetime.fromtimestamp(self.now(), datetime.timezone(datetime.timedelta(hours=5, minutes=30))).replace(tzinfo=None)

    def count(self, store, on, **qty):
        """A count posted at the store: {item: the quantity found}. A line that matches is dropped at the save, as the site does."""
        rows = []
        for code, q in qty.items():
            b = self.all("Bin")[f"{store}|{code}"]
            if b["actual_qty"] == q:
                continue
            rows.append({"item_code": code, "warehouse": store, "qty": q, "current_qty": b["actual_qty"]})
            b["actual_qty"] = q
        self.n += 1
        self.all(SR)[f"C{self.n}"] = {"name": f"C{self.n}", "docstatus": 1, "purpose": SR, "posting_date": on, "items": rows}

    def release(self, name, state=None, mark=True):
        self.all(ccp.LIST)[name].update({"workflow_state": state or ccp.RELEASED}, **({"released": "Released"} if mark else {}))

    # ---- the record API ----
    def _call(self, what, doctype):
        self.calls.append((what, doctype))
        if (what, doctype) in self.broken or doctype in self.broken:
            raise app.TenantError(f"{what} {doctype} -> URLError")
        if (what, doctype) in self.refused:
            raise app.TenantError(f"{what} {doctype} -> HTTP 417", 417, "ValidationError", self.refused[(what, doctype)])

    @staticmethod
    def _is(row, field, op, v):
        have = row.get(field)
        if op == "is":
            return (have not in (None, "", 0)) == (v == "set")
        if op == "in":
            return have in v
        if op == "between":
            return v[0] <= str(have or "")[:10] <= v[1]
        if isinstance(v, (int, float)):
            have = float(have or 0)
        else:
            have = str(have or "")
        return {"=": have == v, "!=": have != v, ">": have > v, "<": have < v, ">=": have >= v, "<=": have <= v}[op]

    @alone
    def rows(self, doctype, fields, filters, order_by="", limit=0, group_by="", start=0):
        self._call("GET", doctype)
        kids = self.tables.get(doctype, {})
        by_field = {f: t for t, f in kids.items()}

        def where(f):
            """(child field or "", the row's field) of a name as the list read spells it."""
            if f.startswith("`tab"):
                t, _, x = f[4:].partition("`.")
                return kids[t], x
            head, dot, x = f.partition(".")
            return (head, x) if dot and head in by_field else ("", f)
        wanted = []
        for f in fields:
            src, _, alias = f.partition(" as ")
            top = src.startswith("max(")
            wanted.append((top, *where(src[4:-1] if top else src), alias or src))
        child = next((c for _, c, _, _ in wanted if c), "") or next((kids[f[0]] for f in filters if len(f) == 4), "")
        out = []
        for d in self.all(doctype).values():
            for k in (d.get(child) or [{}]) if child else [{}]:
                if all(self._is(k if len(f) == 4 else d, *f[-3:]) for f in filters):
                    out.append((d, k))
        for part in reversed([p for p in (order_by or "").split(", ") if p]):
            name, _, way = part.partition(" ")
            out.sort(key=lambda r: (r[0].get(name) is not None, r[0].get(name) if r[0].get(name) is not None else 0), reverse=way == "desc")

        def value(d, k, c, x):
            if "." in x:                     # a link's field
                link, _, x = x.partition(".")
                return self.all("Item").get(d.get(link), {}).get(x)
            return (k if c else d).get(x)
        got = [{a: value(d, k, c, x) for _, c, x, a in wanted} for d, k in out]
        if group_by:
            tops = [a for top, _, _, a in wanted if top]
            groups = {}
            for r in got:
                key = tuple(v for a, v in r.items() if a not in tops)
                g = groups.setdefault(key, r)
                for a in tops:
                    g[a] = max(g[a], r[a])
            got = list(groups.values())
        return got[start:start + limit] if limit else got[start:]

    @alone
    def doc(self, doctype, name):
        self._call("GET", doctype)
        if doctype == "System Settings":
            return {"time_zone": self.zone, "first_day_of_the_week": self.first_day}
        d = self.all(doctype)[name]
        return {k: [{a: b for a, b in row.items() if b not in (None, "")} for row in v] if isinstance(v, list) else v
                for k, v in d.items() if v not in (None, "")}

    @alone
    def insert(self, doctype, body):
        self._call("POST", doctype)
        self.n += 1
        d = {**body, "name": f"{''.join(w[0] for w in doctype.split())}-{self.n}", "creation": self.local().isoformat(" ")}
        if doctype == SR:
            d["docstatus"], d["posting_date"] = 0, self.local().date().isoformat()       # a draft has a date too
            rows = []
            for ln in body["items"]:
                it = self.all("Item")[ln["item_code"]]
                qty = self.all("Bin").get(f"{ln['warehouse']}|{ln['item_code']}", {}).get("actual_qty", 0)
                if ccp.not_countable(it, self.local().date()) or ln["item_code"] in [r["item_code"] for r in rows]:
                    raise app.TenantError("POST -> HTTP 417", 417, "ValidationError", f"Item {ln['item_code']} is refused")
                if ln["qty"] == qty and ln.get("valuation_rate") is None:
                    continue                 # a line with no change is dropped
                rows.append({**ln, "current_qty": qty})
            d["items"] = rows
        elif doctype == ccp.LIST:
            d["workflow_state"] = ccp.PROPOSED
            d["items"] = [dict(r) for r in body["items"]]
        elif doctype == "ToDo":
            d["status"] = "Open"
        self.all(doctype)[d["name"]] = d
        return dict(d)

    @alone
    def update(self, doctype, name, body):
        self._call("PUT", doctype)
        self.all(doctype)[name].update(body)
        return dict(self.all(doctype)[name])

    @alone
    def delete(self, doctype, name):
        self._call("DELETE", doctype)
        assert doctype == SR and self.all(SR)[name]["docstatus"] == 0 and self.all(SR)[name].get(ccp.field("list"))
        del self.all(SR)[name]
        for t in [t for t, d in self.all("ToDo").items() if d["reference_name"] == name]:
            del self.all("ToDo")[t]

    # ---- what a test reads ----
    def lists(self, store=None):
        return [d for d in self.all(ccp.LIST).values() if store in (None, d["store"])]

    def requests(self):
        return [d for d in self.all(SR).values() if d["docstatus"] == 0]

    def on_handheld(self, user):
        """The requests the Handheld lists for ``user``: the open to-dos'."""
        return sorted(t["reference_name"] for t in self.all("ToDo").values() if t["allocated_to"] == user and t["status"] == "Open")
