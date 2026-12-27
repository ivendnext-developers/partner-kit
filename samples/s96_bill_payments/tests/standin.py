"""A stand-in for the retailer's site, in memory: what the service's door meets there, with the site's own refusals.

``Site().door("service")`` answers as the app's own user, ``door("boss")`` as an administrator. It is S90's
(``samples/s90_digital_codes/tests/standin.py``), with this app's records and the parts of a booked sale it reads: an update that
carries another ``modified`` is refused, a second record of one name or of one unique value is refused, a field at a level the
writer may not write is put back in silence with a success answer, and an empty field is left out of a record read whole. The
scenarios of ``scenarios.py`` ran against this and against a real site.
"""

import datetime
import itertools
import json
import os
import re
import secrets
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402

bills = app.bills
with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as _f:
    MANIFEST = json.load(_f)
TYPES = {d["name"]: d for d in MANIFEST["doctypes"]}
SERVICE = "PP BIL Integration"
RIGHTS = {r["doctype"]: r["rights"] for r in MANIFEST["role_rights"] if r["role"] == SERVICE}
CHILD = {"tabPOS Invoice Sale Attribute": "details", "POS Invoice Sale Attribute": "details", "POS Invoice Item": "items"}
NUMBERS = ("Int", "Check", "Currency")
OPS = {"=": lambda a, b: a == b, "!=": lambda a, b: a != b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "<": lambda a, b: a < b,
       "<=": lambda a, b: a <= b}


class Site:
    def __init__(self, start="2026-12-24 10:00:00"):
        self.at = datetime.datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
        self.tick = itertools.count(1)
        self.kept = {t: {} for t in TYPES}
        self.kept.update({"System Settings": {"System Settings": {"name": "System Settings", "time_zone": "Asia/Dubai"}}, "POS Profile": {}, "POS Invoice": {}, "Item": {}, "Account": {}})
        self.asked, self.answers, self.says = [], [], 200          # every call: (who, method, record type) · the page's answers, and what the site says to one

    def now(self) -> str:
        return (self.at + datetime.timedelta(microseconds=next(self.tick))).strftime("%Y-%m-%d %H:%M:%S.%f")

    def door(self, who):
        return Door(self, who)


class Door:
    def __init__(self, site, who):
        self.site, self.who, self.until = site, who, None

    # ── rights ──

    def _may(self, doctype, right, level=0):
        if self.who == "boss":
            return True
        if doctype not in TYPES:
            return right in RIGHTS.get(doctype, ())
        return any(p.get(right) and p.get("permlevel", 0) == level for p in TYPES[doctype]["permissions"] if p["role"] == SERVICE)

    def _keep(self, doctype, new, old):
        """The site's silence: a field at a level the writer may not write goes back to what it was, or to its default."""
        for f in TYPES[doctype]["fields"]:
            if f.get("permlevel") and not self._may(doctype, "write", f["permlevel"]):
                new[f["fieldname"]] = (old or {}).get(f["fieldname"], f.get("default", 0 if f["fieldtype"] in NUMBERS else None))

    def _need(self, doctype, right, method):
        self.site.asked.append((self.who, method, doctype))
        if not self._may(doctype, right):
            raise app.TenantError(f"{method} {doctype} -> HTTP 403", 403, "PermissionError")

    def _unique(self, doctype, rec, name=None):
        for f in TYPES[doctype]["fields"]:
            if f.get("unique") and rec.get(f["fieldname"]) and any(n != name and r.get(f["fieldname"]) == rec[f["fieldname"]] for n, r in self.site.kept[doctype].items()):
                raise app.TenantError(f"{doctype} -> HTTP 409", 409, "UniqueValidationError")

    # ── the record API ──

    def doc(self, doctype, name):
        self._need(doctype, "read", "GET")
        if name not in self.site.kept[doctype]:
            raise app.TenantError(f"GET {doctype} -> HTTP 404", 404, "DoesNotExistError")
        return {k: v for k, v in self.site.kept[doctype][name].items() if v not in (None, "")}

    def insert(self, doctype, body):
        self._need(doctype, "create", "POST")
        kept, d = self.site.kept[doctype], TYPES[doctype]
        rec = {f["fieldname"]: f.get("default", 0 if f["fieldtype"] in NUMBERS else None) for f in d["fields"] if f["fieldtype"] not in ("Section Break", "Column Break")}
        rec.update(body)
        self._keep(doctype, rec, None)
        if any(f.get("reqd") and rec.get(f["fieldname"]) in (None, "") for f in d["fields"]):
            raise app.TenantError(f"POST {doctype} -> HTTP 417", 417, "MandatoryError")
        self._unique(doctype, rec)
        how = d["autoname"]
        name = how[7:].format(**rec) if how.startswith("format:") else rec[how[6:]] if how.startswith("field:") else secrets.token_hex(5)
        if name in kept:
            raise app.TenantError(f"POST {doctype} -> HTTP 409", 409, "DuplicateEntryError")
        now = self.site.now()
        kept[name] = {**rec, "name": name, "creation": now, "modified": now}
        return dict(kept[name])

    def update(self, doctype, name, body):
        self._need(doctype, "write", "PUT")
        old = self.site.kept[doctype].get(name)
        if old is None:
            raise app.TenantError(f"PUT {doctype} -> HTTP 404", 404, "DoesNotExistError")
        if "modified" in body and body["modified"] != old["modified"]:
            raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "TimestampMismatchError")
        new = {**old, **body}
        if doctype in TYPES:
            self._keep(doctype, new, old)
            self._unique(doctype, new, name)
        new["modified"] = self.site.now()
        self.site.kept[doctype][name] = new
        return dict(new)

    def delete(self, doctype, name):
        self._need(doctype, "delete", "DELETE")
        self.site.kept[doctype].pop(name)

    def answer(self, nonce, result, secret, now):
        self.site.answers.append((nonce, result))
        return self.site.says

    # ── the list API ──

    def rows(self, doctype, fields, filters, order_by, limit=0, **more):
        self._need(doctype, "read", "LIST")
        fields = [re.sub(r"^`([^`]+)`\.", lambda m: CHILD[m[1]] + ".", f) for f in fields]
        table = next((f.split(".")[0] for f in fields if "." in f), "")
        got = [r for r in self._flat(doctype, table) if all(self._holds(r, f) for f in filters)]
        known = {k for r in self._flat(doctype, table) for k in r}
        if more.get("group_by"):
            by, groups = [k.strip() for k in more["group_by"].split(",")], {}
            for r in got:
                groups.setdefault(tuple(r.get(k) for k in by), []).append(r)
            return [{**{f.partition(" as ")[2] or f: dict(zip(by, k, strict=True))[f.partition(" as ")[0]] for f in fields if "(" not in f}, "n": len(rs), "total": sum(bills.num(r["amount"]) for r in rs)}
                    for k, rs in sorted(groups.items(), key=str)]
        key, _, way = order_by.partition(" ")
        got.sort(key=lambda r: str(r.get(key) or ""), reverse=way == "desc")
        out = []
        for r in got[:limit or None]:
            row = {}
            for f in fields:
                src, _, to = f.partition(" as ")
                if src not in r and known and src not in known and "." not in src:
                    raise app.TenantError(f"LIST {doctype} -> HTTP 417 {src}", 417, "DataError")
                row[to or src] = r.get(src)
            out.append(row)
        return out

    def _flat(self, doctype, table):
        """A record, or one row for each line of the one table a read names (a record with no line gives one blank row)."""
        out = []
        for r in self.site.kept[doctype].values():
            flat = {k: v for k, v in r.items() if not isinstance(v, list)}
            for line in (r.get(table) or [{}]) if table else [{}]:
                out.append({**flat, **{f"{table}.{k}": v for k, v in line.items()}})
        return out

    @staticmethod
    def _holds(r, f):
        if len(f) == 4:
            f = [f"{CHILD[f[0]]}.{f[1]}", *f[2:]]
        key, op, want = f
        got = r.get(key)
        if op == "is":
            return (got not in (None, "")) == (want == "set")
        if op == "in":
            return got in want
        if op in ("=", "!="):
            return OPS[op](got or 0, want or 0) if isinstance(want, int) else OPS[op](got, want)
        return got not in (None, "") and OPS[op](str(got), str(want))
