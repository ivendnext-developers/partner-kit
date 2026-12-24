"""A stand-in retailer's site for S87's tests: the record API's list reads (filters, *or* filters, sums by item, pages) and the
till's own price of an item (``item_prices``: the unit a tap rings, the dates, the pack, the lot, the default list, and from
27.1.0 the walk-in customer's list). It enforces no rights: a test site does (the recipe's *Try it*)."""

import functools
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402
import msp  # noqa: E402


def alone(call):
    """One call at a time, as a database serves them: the service reads and writes several at once."""
    @functools.wraps(call)
    def run(self, *a, **k):
        with self.lock:
            return call(self, *a, **k)
    return run


class Shop:
    def __init__(self, today):
        self.lock = threading.RLock()
        self.today = today                   # the site's day: a function giving it
        self.docs, self.n = {}, 0
        self.zone, self.fallback, self.walk_in = "Asia/Kolkata", "", {}      # walk_in: {profile: a price list of its customer}
        self.broken, self.calls, self.asked, self.left_out = set(), [], [], set()

    # ---- what a test sets up ----
    def all(self, dt):
        return self.docs.setdefault(dt, {})

    def group(self, name, lft, rgt):
        self.all("Item Group")[name] = {"name": name, "lft": lft, "rgt": rgt}

    def till(self, name, store, price_list, *groups, disabled=0):
        self.all("POS Profile")[name] = {"name": name, "warehouse": store, "selling_price_list": price_list, "disabled": disabled}
        for g in groups:
            self.n += 1
            self.all("POS Item Group")[f"r{self.n}"] = {"parent": name, "parenttype": "POS Profile", "item_group": g}

    def item(self, code, group="Food", **kw):
        self.all("Item")[code] = {"name": code, "item_group": group, "stock_uom": "Nos", "sales_uom": None, "is_stock_item": 1,
                                  "disabled": 0, "is_sales_item": 1, "has_variants": 0, "is_fixed_asset": 0, "end_of_life": "2099-12-31",
                                  "custom_is_gift_card": 0, "custom_change_price": 0, "custom_mpos_option_only": 0, **kw}

    def stock(self, store, code, qty, projected=None, modified="2026-12-20 10:00:00"):
        self.all("Bin")[f"{store}|{code}"] = {"name": f"{store}|{code}", "warehouse": store, "item_code": code, "actual_qty": qty,
                                              "projected_qty": qty if projected is None else projected, "modified": modified}

    def price(self, code, price_list, rate, **kw):
        self.n += 1
        self.all("Item Price")[f"p{self.n:04}"] = {
            "name": f"p{self.n:04}", "item_code": code, "price_list": price_list, "price_list_rate": rate, "uom": "Nos", "packing_unit": 0,
            "customer": None, "supplier": None, "batch_no": None, "valid_from": "2026-01-01", "valid_upto": None, **kw}

    # ---- the record API ----
    def _call(self, what, doctype):
        self.calls.append((what, doctype))
        if (what, doctype) in self.broken:
            raise app.TenantError(f"{what} {doctype} -> HTTP 403", 403)

    @staticmethod
    def _is(row, field, op, v):
        have = row.get(field)
        if op == "is":
            return (have not in (None, "")) == (v == "set")
        if op == "in":
            return have in v
        if have in (None, "") and op in (">", ">="):
            return False                     # the site leaves a blank out of these, and counts one as nothing in the others
        if isinstance(v, (int, float)):
            have = float(have or 0)
        else:
            have = str(have or "")
        return {"=": have == v, "!=": have != v, ">": have > v, ">=": have >= v, "<=": have <= v}[op]

    @alone
    def rows(self, doctype, fields, filters, or_filters=None, order_by="", limit=0, group_by="", parent=""):
        self._call("GET", doctype)
        assert (doctype == "POS Item Group") == bool(parent)
        got = [d for d in self.all(doctype).values() if all(self._is(d, *f) for f in filters)
               and (not or_filters or any(self._is(d, *f) for f in or_filters))]
        if group_by:
            groups = {}
            for d in got:
                groups.setdefault(d[group_by], []).append(d)
            got = [{group_by: k, "stores": len(v), "qty": sum(d["actual_qty"] for d in v)} for k, v in groups.items()]
        if order_by:
            name, _, way = order_by.partition(" ")
            got.sort(key=lambda d: d[name], reverse=way == "desc")
        names = [f.rpartition(" as ")[2] for f in fields]
        assert limit is not None                  # a list read says how many: the site gives 20 unless told
        return [{n: d.get(n) for n in names} for d in (got[:limit] if limit else got)]

    @alone
    def doc(self, doctype, name):
        self._call("GET", doctype)
        if doctype == "System Settings":
            return {"time_zone": self.zone}
        if doctype == "Selling Settings":
            return {"fallback_to_default_price_list": int(bool(self.fallback)), "selling_price_list": self.fallback or "Default"}
        return dict(self.all(doctype)[name])

    @alone
    def insert(self, doctype, body):
        self._call("POST", doctype)
        self.n += 1
        name = f"{doctype[-5:]}-{self.n:04}"
        self.all(doctype)[name] = json.loads(json.dumps({**body, "name": name}))
        return dict(self.all(doctype)[name])

    @alone
    def save_many(self, doctype, changes):
        self._call("PUT", doctype)
        assert doctype == msp.LINE
        for name, body in changes.items():
            self.all(doctype)[name].update(body)
        return 0

    @alone
    def delete(self, doctype, name):
        self._call("DELETE", doctype)
        assert doctype == msp.LINE
        del self.all(doctype)[name]

    # ---- the till ----
    def _rate(self, item, price_list):
        """What a tap of one unit rings, None for no price: the pricer's own order (the rows of the tapped unit or with no unit, the first
        that one unit fits; only where there is none, the stock unit's), then the default list."""
        tap = item["sales_uom"] or item["stock_uom"]
        rows = [p for p in self.all("Item Price").values() if p["item_code"] == item["name"] and p["price_list"] == price_list
                and not (p["customer"] or p["supplier"] or p["batch_no"]) and (p["valid_from"] or "") <= self.today()
                and (p["valid_upto"] or "9999") >= self.today()]
        first = [p for p in rows if p["uom"] in (None, "", tap)]
        if first:
            fits = [p for p in first if p["packing_unit"] in (0, 1)]
            return fits[0]["price_list_rate"] if fits else None
        rest = [p for p in rows if p["uom"] == item["stock_uom"]]
        return rest[0]["price_list_rate"] if rest else None

    @alone
    def call(self, name, body):
        self._call("CALL", name)
        assert name == "item_prices" and 1 <= len(body["items"]) <= 500
        profile = self.all("POS Profile")[body["pos_profile"]]
        mine = self.walk_in.get(profile["name"]) or profile["selling_price_list"]
        self.asked += body["items"]
        out = []
        for code in body["items"]:
            if code in self.left_out:
                continue
            item = self.all("Item")[code]
            rate = next((r for r in (self._rate(item, x) for x in (mine, profile["selling_price_list"], self.fallback) if x) if r), 0)
            out.append({"item_code": code, "price_list_rate": rate})
        return {"pos_profile": profile["name"], "price_list": mine, "currency": "INR", "items": out}

    # ---- what a test reads ----
    def lines(self, price_list=None):
        return {(d["price_list"], d["item_code"]): d for d in self.all(msp.LINE).values() if price_list in (None, d["price_list"])}

    def checks(self):
        return sorted(self.all(msp.CHECK).values(), key=lambda d: d["checked_on"])
