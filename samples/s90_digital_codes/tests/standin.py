"""A stand-in for the retailer's site, in memory: what the service's door meets there, with the site's own refusals.

``Site().door("service")`` answers as the app's own user, ``door("boss")`` as an administrator. Copied from what a bench site did
over HTTP (the scenarios of ``scenarios.py`` run against both): an update that carries another ``modified`` is refused, a second
record of one name or of one unique value is refused, a field at a level the writer may not write is put back in silence with a
success answer, a list read gives 20 rows unless it is asked for all, and an empty field is left out of a record read whole.
"""

import datetime
import itertools
import json
import os
import secrets
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402

with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as _f:
    MANIFEST = json.load(_f)
TYPES = {d["name"]: d for d in MANIFEST["doctypes"]}
SERVICE = "PP DGC Integration"
OPS = {"=": lambda a, b: a == b, "!=": lambda a, b: a != b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "<": lambda a, b: a < b,
       "<=": lambda a, b: a <= b}


def _set(v):
    return v not in (None, "", 0)


class Site:
    def __init__(self, start="2026-12-24 10:00:00"):
        self.at = datetime.datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
        self.tick = itertools.count(1)
        self.kept = {t: {} for t in TYPES}
        self.kept.update({"System Settings": {"System Settings": {"name": "System Settings", "time_zone": "Asia/Dubai"}}, "POS Profile": {}, "POS Invoice": {}})
        self.price = {}                 # (POS Profile, item) -> price
        self.asked = []                 # every call: (who, method, record type)

    def now(self) -> str:
        return (self.at + datetime.timedelta(microseconds=next(self.tick))).strftime("%Y-%m-%d %H:%M:%S.%f")

    def door(self, who):
        return Door(self, who)


class Door:
    def __init__(self, site, who):
        self.site, self.who, self.until = site, who, None

    # ── rights ──

    def _may(self, doctype, right, level=0):
        if self.who == "boss" or doctype not in TYPES:
            return right == "read" or self.who == "boss"
        return any(p.get(right) and p.get("permlevel", 0) == level for p in TYPES[doctype]["permissions"] if p["role"] == SERVICE)

    def _keep(self, doctype, new, old):
        """The site's silence: a field at a level the writer may not write goes back to what it was, or to its default."""
        for f in TYPES[doctype]["fields"]:
            if f.get("permlevel") and not self._may(doctype, "write", f["permlevel"]):
                new[f["fieldname"]] = (old or {}).get(f["fieldname"], f.get("default", 0 if f["fieldtype"] in ("Int", "Check") else None))

    def _need(self, doctype, right, method):
        self.site.asked.append((self.who, method, doctype))
        if not self._may(doctype, right):
            raise app.TenantError(f"{method} {doctype} -> HTTP 403", 403, "PermissionError")

    # ── the record API ──

    def doc(self, doctype, name):
        self._need(doctype, "read", "GET")
        if name not in self.site.kept[doctype]:
            raise app.TenantError(f"GET {doctype} -> HTTP 404", 404, "DoesNotExistError")
        return {k: v for k, v in self.site.kept[doctype][name].items() if v not in (None, "")}

    def insert(self, doctype, body):
        self._need(doctype, "create", "POST")
        kept, d = self.site.kept[doctype], TYPES[doctype]
        rec = {f["fieldname"]: f.get("default", 0 if f["fieldtype"] in ("Int", "Check", "Currency") else None) for f in d["fields"] if f["fieldtype"] not in ("Section Break", "Column Break")}
        rec = {k: (int(v) if isinstance(v, str) and v.isdigit() else v) for k, v in rec.items()}
        rec.update(body)
        self._keep(doctype, rec, None)
        if doctype == app.dc.CODE:
            rec["item"] = self.site.kept[app.dc.BATCH][rec["batch"]]["item"]
        for f in d["fields"]:
            if f.get("reqd") and rec.get(f["fieldname"]) in (None, ""):
                raise app.TenantError(f"POST {doctype} -> HTTP 417", 417, "MandatoryError")
            if f.get("unique") and any(r[f["fieldname"]] == rec[f["fieldname"]] for r in kept.values()):
                raise app.TenantError(f"POST {doctype} -> HTTP 409", 409, "UniqueValidationError")
        how = d["autoname"]
        name = (how[7:].format(**rec) if how.startswith("format:")
                else secrets.token_hex(5) if how == "hash" else str(100001 + len(kept)))
        if name in kept:
            raise app.TenantError(f"POST {doctype} -> HTTP 409", 409, "DuplicateEntryError")
        now = self.site.now()
        kept[name] = {**rec, "name": name, "creation": now, "modified": now}
        return dict(kept[name])

    def update(self, doctype, name, body):
        self._need(doctype, "write", "PUT")
        if name not in self.site.kept[doctype]:
            raise app.TenantError(f"PUT {doctype} -> HTTP 404", 404, "DoesNotExistError")
        old = self.site.kept[doctype][name]
        if "modified" in body and body["modified"] != old["modified"]:
            raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "TimestampMismatchError")
        new = {**old, **{k: (v if v != "" else None) if k in ("issued_on", "looked_until") else v for k, v in body.items()}}
        self._keep(doctype, new, old)
        new["modified"] = self.site.now()
        self.site.kept[doctype][name] = new
        return dict(new)

    def delete(self, doctype, name):
        self.site.kept[doctype].pop(name)

    # ── the list API ──

    def rows(self, doctype, fields, filters, order_by, limit=0, **more):
        self._need(doctype, "read", "LIST")
        got = [r for r in self._flat(doctype) if all(self._holds(r, doctype, f) for f in filters)]
        if more.get("group_by"):
            by, groups = [k.strip() for k in more["group_by"].split(",")], {}
            for r in got:
                groups.setdefault(tuple(r.get(k) for k in by), []).append(r)
            return [{**dict(zip(by, k)), "codes": len(rs), "newest": max(r["creation"] for r in rs)} for k, rs in sorted(groups.items(), key=str)]
        key, _, way = order_by.partition(" ")
        got.sort(key=lambda r: str(r.get(key) or ""), reverse=way == "desc")
        out = []
        for r in got[:limit or None]:
            row = {}
            for f in fields:
                src, _, to = f.partition(" as ")
                if src not in r:
                    raise app.TenantError(f"LIST {doctype} -> HTTP 417 {src}", 417, "DataError")
                row[to or src] = r[src]
            out.append(row)
        return out

    def _flat(self, doctype):
        if doctype != "POS Invoice":
            return list(self.site.kept[doctype].values())
        return [{**{k: v for k, v in inv.items() if k != "items"}, **{f"items.{k}": v for k, v in line.items()}}
                for inv in self.site.kept[doctype].values() for line in inv["items"]]

    @staticmethod
    def _holds(r, doctype, f):
        if len(f) == 4:
            f = [f"items.{f[1]}", *f[2:]]
        key, op, want = f
        got = r.get(key)
        if op == "is":
            return _set(got) == (want == "set")
        if op == "in":
            return got in want
        if op in ("=", "!="):
            return OPS[op](got or 0, want or 0) if isinstance(want, int) else OPS[op](got, want)
        return got not in (None, "") and OPS[op](*((float(got), float(want)) if isinstance(want, (int, float)) else (str(got), str(want))))

    def call(self, name, body):
        self.site.asked.append((self.who, "CALL", name))
        p = self.site.kept["POS Profile"][body["pos_profile"]]
        return {"pos_profile": p["name"], "price_list": p["selling_price_list"], "currency": p["currency"],
                "items": [{"item_code": i, "price_list_rate": self.site.price.get((p["name"], i), 0)} for i in body["items"]]}
