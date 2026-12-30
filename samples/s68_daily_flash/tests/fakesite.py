"""A small site for 0.4's tests: it keeps documents, answers a list read by its own filters, joins and sums, refuses a second
record of one name, and stamps who saved last and when, as iVendNext does."""

import datetime
import json
import re

import app
import periods

ME = "app@integration.example"
OPS = {"=": lambda a, b: a == b, "!=": lambda a, b: ("" if a is None else a) != b, ">": lambda a, b: (a or 0) > b, ">=": lambda a, b: a is not None and a >= b,
       "<": lambda a, b: a is not None and a < b, "<=": lambda a, b: a is not None and a <= b, "in": lambda a, b: a in b,
       "not in": lambda a, b: (a or "") not in b, "between": lambda a, b: a is not None and b[0] <= a <= b[1], "is": lambda a, b: bool(a) == (b == "set"), "like": lambda a, b: b.strip("%") in (a or "")}
TABLE_OF = {"Store Line": "store_lines"}


class Site:
    base = "https://shop.example"

    def __init__(self, named_by):
        self.t, self.named_by, self.n, self.saves, self.reads = {}, named_by, 0, [], []
        self.numbers = {}                   # {record type: {number field: 0}}: a site holds a number as 0 from the first save, a text field it leaves out
        self.absent = set()                 # record types a site on an earlier version does not have: it refuses them (403)
        self.pattern = None                 # the trading calendar's: None on a release without one, "" where the retailer set none, or 4-5-4
        self.unknown = set()                # fields a site on an earlier version of the app does not have: it drops them on a save

    def _stamp(self, d, who):
        self.n += 1
        d.update(modified_by=who, modified=f"2026-12-10 07:00:{self.n:06d}")
        d.setdefault("creation", d["modified"])

    def add(self, doctype, who="someone@x", **d):
        d.setdefault("name", self.named_by[doctype].format(**d) if doctype in self.named_by else f"{doctype}-{self.n}")
        if d["name"] in self.t.setdefault(doctype, {}):
            raise app.TenantError(f"POST {doctype} -> HTTP 409", 409, "DuplicateEntryError")
        self.t[doctype][d["name"]] = d
        for k, v in {**self.numbers.get(doctype, {}), "owner": who}.items():
            d.setdefault(k, v)
        self._rows_named(d)
        self._stamp(d, who)
        return d

    @staticmethod
    def _rows_named(d):
        for v in d.values():
            if isinstance(v, list):
                for i, r in enumerate(v):
                    r.setdefault("name", f"{d['name']}-r{i}")
                    r["idx"] = i + 1

    def put(self, doctype, name, body, who="someone@x"):
        d = self.t[doctype][name]
        if "modified" in body and body["modified"] != d["modified"]:
            raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, app.STALE)
        def kept(b):
            return {k: [kept(r) for r in v] if isinstance(v, list) else v for k, v in b.items() if k not in self.unknown}
        d.update(kept(json.loads(json.dumps(body))))
        self._rows_named(d)
        self._stamp(d, who)
        self.saves.append((doctype, name, body))
        return dict(d)

    # what the service calls
    def me(self, timeout=None):
        return ME

    def trading_day(self, day, timeout=None):
        """As the site answers it: with nothing set calendar months, on 4-5-4 the year that starts on 1 February 2026. Weeks from the site's own first day."""
        if self.pattern is None:
            raise app.TenantError(f"GET {app.TRADING_DAY} -> HTTP 417", 417)
        d, one = datetime.date, datetime.timedelta(days=1)
        starts = self.t["System Settings"]["System Settings"].get("first_day_of_the_week") or "Sunday"
        week = day - (day.weekday() - periods.DAYS.index(starts)) % 7 * one
        if self.pattern:
            n, start = 1, d(2026, 2, 1)
            for n, weeks in enumerate([int(x) for x in self.pattern.split("-")] * 4, 1):
                end = start + weeks * 7 * one - one
                if day <= end:
                    break
                start = end + one
            period = {"number": n, "label": f"Period {n} 2026-2027", "start": start, "end": end}
        else:
            _, start, end = periods.month_of(day)
            period = {"number": day.month, "label": "Dezember 2026", "start": start, "end": end}          # in the language of whoever calls
        return json.loads(json.dumps({"pattern": self.pattern or "Calendar months", "week": {"start": week, "end": week + 6 * one}, "period": period,
                                      "same_day_last_year": day - 364 * one}, default=str))

    def doc(self, doctype, name, timeout=None):
        if name not in self.t.get(doctype, {}):
            raise app.TenantError("not found", 404)
        return {k: v for k, v in json.loads(json.dumps(self.t[doctype][name])).items() if v not in (None, "")}

    def insert(self, doctype, body, timeout=None):
        return dict(self.add(doctype, ME, **body))

    def update(self, doctype, name, body, timeout=None):
        return self.put(doctype, name, body, ME)

    def rows(self, doctype, fields, filters, timeout=None, group_by="", order_by="", limit=0):
        self.reads.append((doctype, filters))
        if doctype in self.absent:
            raise app.TenantError(f"GET {doctype} -> HTTP 403", 403, "PermissionError")
        if doctype not in self.t:
            return []
        if self.unknown & {re.split(r"[.`]", f.split(" as ")[0])[-1] for f in [*fields, *(x[-3] for x in filters)]}:
            raise app.TenantError(f"GET {doctype} -> HTTP 417", 417, "DataError")          # named by a read or a filter
        table = next((f.split(".")[0] for f in fields if re.match(r"\w+\.\w+ as", f)), "")
        for f in [*fields, *(x[0] for x in filters if len(x) == 4)]:
            table = next((v for k, v in TABLE_OF.items() if k in f), table)
        out = []
        for d in self.t[doctype].values():
            for r in (d.get(table) or [{}]) if table else [{}]:
                if all(OPS[f[-2]]((r if len(f) == 4 else d).get(f[-3]), f[-1]) for f in filters):
                    out.append((d, r))

        def value(f, pair):
            d, r = pair
            return r.get(f.split(".")[-1]) if "." in f else d.get(f)
        if order_by and not group_by:
            out.sort(key=lambda p: p[0][order_by.split()[0]])
        if not group_by:
            got = [{**(dict(p[0]) if "*" in fields else {}), **{f.split(" as ")[-1]: value(f.split(" as ")[0], p) for f in fields if f != "*"}} for p in out]
            return got[:limit] if limit else got
        groups = {}
        for p in out:
            groups.setdefault(tuple(value(g, p) for g in group_by.split(", ")), []).append(p)
        got = [{f.split(" as ")[-1]: len(ps) if f.startswith("count(") else (sum(value(re.sub(r"^sum\((.*)\)$", r"\1", f.split(" as ")[0]), p) or 0 for p in ps) if f.startswith("sum(")
                                       else value(f.split(" as ")[0], ps[0])) for f in fields} for ps in groups.values()]
        if order_by:
            got.sort(key=lambda r: r[order_by.split()[0]], reverse=order_by.endswith(" desc"))
        return got[:limit] if limit else got
