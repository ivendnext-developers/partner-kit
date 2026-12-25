"""A stand-in retailer for S95's tests: the record types the service reads, the record API's list read with one child table joined and its
sums, and the plan's own record as ``manifest.json`` ships it. A save is refused when it names a field the plan has not, or changes one a
person typed."""

import copy
import datetime
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
FIELD = re.compile(r"^`tab(.+?)`\.(\w+)(?: as (\w+))?$")
SUM = re.compile(r"^sum\((?:`tab(.+?)`\.)?(\w+)\) as (\w+)$")
CHILD = {"Retail Service Mode": "modes", "Sales Taxes and Charges": "taxes", "Item Tax": "taxes", "Item Tax Template Detail": "taxes", "UOM Conversion Detail": "uoms", "POS Invoice Item": "items", "Packed Item": "packed_items"}
TODAY = datetime.date(2026, 12, 28)          # the Monday example A is read on
SYSTEM = {"time_zone": "UTC", "first_day_of_the_week": "Monday", "rounding_method": "Commercial Rounding", "number_format": "#,###.##", "currency_precision": "", "use_number_format_from_currency": 0}


def ago(days, today=TODAY):
    return (today - datetime.timedelta(days=days)).isoformat()


class Door:
    def __init__(self, mdp, app, today=TODAY):
        self.mdp, self.app, self.today = mdp, app, today
        self.t: dict = {}
        self.count, self.calls, self.fail = 0, [], None
        with open(os.path.join(os.path.dirname(HERE), "manifest.json"), encoding="utf-8") as f:
            shipped = json.load(f)["doctypes"]
        self.shape = {d["name"].replace("PP MDP", mdp.PREFIX): {x["fieldname"]: x for x in d["fields"]} for d in shipped}
        self.put("System Settings", "System Settings", **SYSTEM)
        self.put("Selling Settings", "Selling Settings", selling_price_list="Retail", fallback_to_default_price_list=0)
        self.put("Company", "Ace", default_currency="USD")
        self.put("Currency", "USD", symbol="$", symbol_on_right=0, number_format="#,###.##")
        self.price_list("Retail")
        self.put("Item Group", "All Item Groups", lft=1, rgt=10, parent_item_group="", taxes=[])
        self.put("Item Group", "Winter", lft=2, rgt=5, parent_item_group="All Item Groups", taxes=[])
        self.put("Item Group", "Coats", lft=3, rgt=4, parent_item_group="Winter", taxes=[])
        self.put("Item Group", "Garden", lft=6, rgt=7, parent_item_group="All Item Groups", taxes=[])

    # ---- what the retailer has ----
    def put(self, doctype, name, **row):
        self.count += 1
        self.t.setdefault(doctype, {})[name] = {"name": name, "modified": f"{self.count:06}", "creation": "2026-11-01 08:00:00", **row}
        return name

    def price_list(self, name, currency="USD"):
        return self.put("Price List", name, currency=currency, selling=1)

    def store(self, name, plist="Retail", till=True, company="Ace", tax="", category="", modes=(), **more):
        self.put("Warehouse", name, **{"company": company, "is_group": 0, "disabled": 0, "custom_is_retail_store": 1, "custom_selling_price_list": plist, "custom_item_tax_template": None, **more})
        if till:
            self.put("POS Profile", f"{name} till", warehouse=name, company=company, disabled=0, selling_price_list=plist, taxes_and_charges=tax, tax_category=category, modes=[{"tax_category": m} for m in modes])
        return name

    def item(self, code, name=None, of=None, group="Coats", price=None, plist="Retail", **more):
        self.put("Item", code, **{"item_name": name or code, "item_group": group, "brand": "", "variant_of": of, "has_variants": 0, "stock_uom": "Nos", "sales_uom": None, "disabled": 0, "is_stock_item": 1, "is_sales_item": 1,
                                  "last_purchase_rate": 0, "valuation_rate": 0, "custom_is_gift_card": 0, "custom_is_weighted_item": 0, "uoms": [{"uom": "Nos", "conversion_factor": 1}], "taxes": [], **more})
        if price is not None:
            self.price(code, price, plist)
        return code

    def price(self, item, rate, plist="Retail", since="2026-01-01", upto=None, uom="Nos", **more):
        return self.put("Item Price", f"P{self.count + 1:06}", **{"item_code": item, "price_list": plist, "uom": uom, "packing_unit": 0, "price_list_rate": rate, "valid_from": since, "valid_upto": upto, "selling": 1, "customer": None, "supplier": None, "batch_no": None, **more})

    def stock(self, item, store, units, cost=0, ordered=0):
        self.put("Bin", f"{item}@{store}", item_code=item, warehouse=store, actual_qty=units, ordered_qty=ordered, valuation_rate=cost)

    def moved(self, item, store, qty, on, kind="Sales Invoice", canceled=0):
        """A row of the stock ledger: a sale is below nought."""
        self.put("Stock Ledger Entry", f"L{self.count + 1:06}", item_code=item, warehouse=store, actual_qty=qty, posting_date=on, voucher_type=kind, is_cancelled=canceled)

    def rung(self, item, store, qty, mode="Sale", line_mode="Sale", invoice=None, docstatus=1, credit=None, parts=(), **line):
        self.put("POS Invoice", f"R{self.count + 1:06}", docstatus=docstatus, transaction_mode=mode, consolidated_invoice=invoice, custom_consolidated_credit_note=credit, packed_items=[{"item_code": i, "warehouse": store, "qty": n} for i, n in parts],
                 items=[{"item_code": item, "warehouse": store, "stock_qty": qty, "transaction_mode": line_mode, "custom_is_fulfillment_delivered": 0, "custom_is_fulfillment_returned": 0, **line}])

    def plan(self, title="Winter", stores=(), steps=(), lines=(), last=None, **more):
        """``steps`` as (first day, percent); ``lines`` as an item, or (item, {starts_at, own_1 …})."""
        rows = [x if isinstance(x, tuple) else (x, {}) for x in lines]
        return self.put(self.mdp.PLAN, f"MDP-{self.count + 1:05}", plan_title=title, stores=[{"name": f"s{i}", "store": s} for i, s in enumerate(stores)], last_day=last, asked=0, progress="", worked_out_at=None,
                        steps=[{"name": f"t{i}", "idx": i + 1, "from_date": d, "percent": p} for i, (d, p) in enumerate(steps)], lines=[{"name": f"l{i}", "idx": i + 1, "item": x, "starts_at": "", **own} for i, (x, own) in enumerate(rows)], **{"sold_from": None, **more})

    # ---- the record API ----
    def _call(self, what, *about):
        self.calls.append((what, *about))
        if self.fail and (e := self.fail(what, *about)):
            raise e

    def doc(self, doctype, name):
        self._call("doc", doctype, name)
        if name not in self.t.get(doctype, {}):
            raise self.app.TenantError(f"GET {doctype} -> HTTP 404", 404)
        return copy.deepcopy(self.t[doctype][name])

    def update(self, doctype, name, body):
        self._call("update", doctype, name, body)
        assert doctype == self.mdp.PLAN, f"the service saves its own plan alone, not a {doctype}"
        doc = self.t[doctype][name]
        if body["modified"] != doc["modified"]:
            raise self.app.TenantError("PUT -> HTTP 409", 409, "TimestampMismatchError")
        for k, v in body.items():
            if k == "modified":
                continue
            x = self.shape[doctype][k]
            if x["fieldtype"] != "Table":
                assert x.get("read_only"), f"{k} is a person's"
                assert not (x["fieldtype"] == "Data" and len(str(v or "")) > 140), f"{k} takes 140 characters"
                continue
            was = {r["name"]: r for r in doc[k]}
            for r in v:
                for f, new in r.items():
                    assert f in ("name", "idx") or f in self.shape[x["options"]], f"{f} is not on {x['options']}"
                    typed = f not in ("name", "idx") and not self.shape[x["options"]][f].get("read_only")
                    assert not (typed and r.get("name") and new != was[r["name"]].get(f)), f"{f} is a person's"
                    assert not (f not in ("name", "idx") and self.shape[x["options"]][f]["fieldtype"] == "Data" and len(str(new or "")) > 140), f"{f} takes 140 characters"
            assert {r["name"] for r in v if r.get("name")} == set(was), "a row a person typed was lost"
        doc.update(copy.deepcopy(body))
        for k in ("lines", "steps"):
            for i, r in enumerate(doc[k]):
                r.setdefault("name", f"{k}{self.count}-{i}")
                r.setdefault("idx", i + 1)
            doc[k].sort(key=lambda r: r["idx"])                      # a site keeps the number each row came with
        self.count += 1
        doc["modified"] = f"{self.count:06}"
        return copy.deepcopy(doc)

    @staticmethod
    def _passes(value, op, want):
        if op == "is":
            return (value not in (None, "")) == (want == "set")
        if op in ("in", "not in"):
            return (value in want) == (op == "in")
        if op == "between":
            return value is not None and want[0] <= value <= want[1]
        if op in ("=", "!="):
            return ((value or 0 if isinstance(want, int) else value or "") == want) == (op == "=")
        return value is not None and {"<": value < want, ">": value > want, ">=": value >= want, "<=": value <= want}[op]

    def rows(self, doctype, fields, filters, order_by="", limit=0, group_by=""):
        self._call("rows", doctype, filters)
        tables = {m[1] for f in fields if (m := FIELD.match(f) or SUM.match(f)) and m[1]} | {f[0] for f in filters if len(f) == 4}
        assert len(tables) <= 1, "one child table a read"
        out = []
        for doc in self.t.get(doctype, {}).values():
            if not all(self._passes(doc.get(f[0]), f[1], f[2]) for f in filters if len(f) == 3):
                continue
            for row in (doc.get(CHILD[next(iter(tables))]) or [{}]) if tables else [{}]:
                if not all(self._passes(row.get(f[1]), f[2], f[3]) for f in filters if len(f) == 4):
                    continue
                got = {}
                for f in fields:
                    if m := SUM.match(f):
                        got[m[3]] = (row if m[1] else doc).get(m[2]) or 0
                    elif m := FIELD.match(f):
                        got[m[3] or m[2]] = row.get(m[2])
                    else:
                        assert f in doc, f"{doctype} has no {f}: a site answers 417"
                        got[f] = doc[f]
                out.append(got)
        if group_by:
            sums, groups = [m[3] for f in fields if (m := SUM.match(f))], {}
            for r in out:
                k = tuple(v for a, v in r.items() if a not in sums)
                if k in groups:
                    for a in sums:
                        groups[k][a] += r[a]
                else:
                    groups[k] = r
            out = list(groups.values())
        return copy.deepcopy(out)
