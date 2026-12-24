"""The stand-in shop with customers' orders, for ``test_orders.py``: Sales Orders and the till's own orders, changes and paid sales,
kept as a site keeps them, and read through the record API as a site answers it: a filter on a table's field joins that table, so a
read that names two tables answers a row a pair; a read naming a field that is not there is refused; a grouped read answers a name once.
What the till and Desk do to the two records is written as the bench measured it on iVendNext (``place``, ``change``, ``head_office``)."""

from __future__ import annotations

import datetime
import itertools
import re

import app
import fakeshop as F
import test_fresh as FR

BAKERY = FR.BAKERY
TABLES = {"items": {"Sales Order": "Sales Order Item", "POS Invoice": "POS Invoice Item"},
          "custom_fulfillment_plan_details": {"POS Invoice": "Fulfillment Plan Details"},
          "custom_pos_invoice_sale_attribute": {"POS Invoice": "POS Invoice Sale Attribute"}}
OWN = "<div><p>Cake, ten inch</p></div>"


class OrderShop(FR.FreshShop):
    """A bakery whose counter shows its orders. ``self.orders``: {record type: {name: record}}, each with its tables."""

    def __init__(self, clock, v16=True):
        self.records: dict = {"Sales Order": {}, "POS Invoice": {}}
        self.n = itertools.count(1)
        self.order_right = True
        self.reads: list = []
        super().__init__(clock, v16)

    def seed(self):
        super().seed()
        row = self.db["PP PST Settings"][F.COMPANY]["counters"][0]
        row["shows_orders"] = 1
        for code in ("CAKE", "PLATTER"):
            self.put("Item", code, item_name=code.title(), item_group="Bakery", stock_uom="Nos", is_stock_item=1, default_bom="", disabled=0, description=OWN)
        for r in self.db["Item"].values():
            r.setdefault("description", OWN)
            r.setdefault("item_name", r["name"])

    # ── what the till and Desk write ──
    def day(self, n: int) -> str:
        return (datetime.date.fromisoformat(F.stamp(self.clock(), self.zone)[:10]) + datetime.timedelta(days=n)).isoformat()

    def _made(self) -> str:
        self.clock.t += 1
        return F.stamp(self.clock(), self.zone)

    def _till(self, *a):            # the plan's reads: fakeshop's own lines
        return super()._till(*a)

    def _copy(self, so, lines, days, recall=None, time="", mode="Order", **more):
        name = f"SALE-{next(self.n):05d}"
        self.records["POS Invoice"][name] = dict({
            "name": name, "docstatus": 1, "is_return": 0, "transaction_mode": mode, "custom_sale_order_reference_number": so, "creation": self._made(),
            "custom_pos_recall_reference": recall, "customer": "Ada Lovelace", "grand_total": 99.0,
            "items": [dict({"name": f"{name}-{i}", "idx": i, "warehouse": BAKERY, "target_warehouse": None, "uom": "Nos", "so_detail": None, "transaction_mode": mode,
                            "stock_qty": ln["qty"] * ln.get("each", 1), "custom_is_fulfillment_delivered": 0, "custom_is_fulfillment_returned": 0, "rate": 33.0},
                           **{"description": OWN, **ln}) for i, ln in enumerate(lines, 1)],
            "custom_fulfillment_plan_details": [{"row_no": i, "item": ln["item_code"], "delivery_date": d} for i, (ln, d) in enumerate(zip(lines, days), 1)],
            "custom_pos_invoice_sale_attribute": [{"sale_attribute": "PP PST Collection time", "attribute_value": time}] if time else []}, **more)
        return name

    def _so_row(self, ln, day):
        return {"name": f"row-{next(self.n):05d}", "item_code": ln["item_code"], "qty": ln["qty"], "delivered_qty": 0, "returned_qty": 0, "stock_qty": ln["qty"] * ln.get("each", 1),
                "uom": ln.get("uom", "Nos"), "delivery_date": day, "description": ln.get("description", OWN), "warehouse": ln.get("target_warehouse") or ln.get("warehouse") or BAKERY,
                "creation": self._made(), "rate": 33.0, "amount": 99.0}

    def sales_order(self, lines, days, **more):
        name = f"SO-{next(self.n):05d}"
        self.records["Sales Order"][name] = dict({"name": name, "docstatus": 1, "status": "To Deliver and Bill", "customer": "Ada Lovelace", "grand_total": 99.0, "first_day": max(days)},
                                                 **more, items=[self._so_row(ln, d) for ln, d in zip(lines, days)])
        return name

    def place(self, *lines, time="", recall=None):
        """An order at the till: (item, quantity, words, day from today) a line. Answers its number."""
        rows = [{"item_code": i, "qty": q, **({"description": w} if w else {}), **(more[0] if more else {})} for i, q, w, _d, *more in lines]
        days = [self.day(d) for _i, _q, _w, d, *_ in lines]
        name = self._copy(None, rows, days, time=time, recall=recall)
        so = self.sales_order(rows, days)
        self.records["POS Invoice"][name]["custom_sale_order_reference_number"] = so
        for ln, r in zip(self.records["POS Invoice"][name]["items"], self.so(name)["items"]):
            ln["so_detail"] = r["name"]
        return name

    def so(self, sale):
        return self.records["Sales Order"][self.records["POS Invoice"][sale]["custom_sale_order_reference_number"]]

    def change(self, sale, qtys=None, day=None, add=()):
        """The till's change: a new till order with the lines kept, their words and days (or one day for all). The Sales Order's lines are
        matched by item, first come first served; each loses its words and keeps its day; a line added there takes the order's first day."""
        old, so = self.records["POS Invoice"][sale], self.so(sale)
        plan = {p["row_no"]: p["delivery_date"] for p in old["custom_fulfillment_plan_details"]}
        kept = [(dict(ln, qty=(qtys or {}).get(ln["idx"], ln["qty"])), plan[ln["idx"]]) for ln in old["items"] if (qtys or {}).get(ln["idx"], ln["qty"]) > 0]
        rows = [{k: ln[k] for k in ("item_code", "qty", "description", "warehouse", "target_warehouse", "uom")} for ln, _ in kept] + [{"item_code": i, "qty": q} for i, q in add]
        days = [self.day(day) if day is not None else d for _, d in kept] + [self.day(day) if day is not None else kept[0][1]] * len(add)
        time = next((a["attribute_value"] for a in old["custom_pos_invoice_sale_attribute"]), "")
        name = self._copy(so["name"], rows, days, recall=sale, time=time)
        free, out = [r for r in so["items"] if not r["delivered_qty"]], [r for r in so["items"] if r["delivered_qty"]]
        for ln in self.records["POS Invoice"][name]["items"]:
            r = next((r for r in free if r["item_code"] == ln["item_code"]), None)
            if r:
                free.remove(r)
                r.update(qty=ln["qty"], stock_qty=ln["qty"], description=None)
            else:
                r = self._so_row({"item_code": ln["item_code"], "qty": ln["qty"]}, so["first_day"])
            ln["so_detail"] = r["name"]
            out.append(r)
        so["items"] = out
        return name

    def head_office(self, sale, row=0, add=None, **change):
        so = self.so(sale)
        if add:
            so["items"].append(self._so_row({"item_code": add[0], "qty": add[1]}, self.day(add[2])))
        else:
            so["items"][row].update(change)

    def paid(self, *lines, time=""):
        """A sale paid now and collected later: no Sales Order."""
        rows = [{"item_code": i, "qty": q, "transaction_mode": "FulFillment", **({"description": w} if w else {})} for i, q, w, _d in lines]
        name = self._copy(None, rows, [self.day(d) for *_, d in lines], time=time, mode="Sale")
        return name

    def insert(self, doctype, body, timeout=None):
        self._one_a_line(doctype, body)
        return super().insert(doctype, body, timeout)

    def update(self, doctype, name, body, timeout=None):
        self._one_a_line(doctype, body, name)
        return super().update(doctype, name, body, timeout)

    def _one_a_line(self, doctype, body, name=None):
        """*Order line* is unique: a site refuses a second note of one."""
        if doctype == "PP PST Order Note" and any(r["name"] != name and r.get("line") == body.get("line") for r in self.db.get(doctype, {}).values()):
            raise app.TenantError(f"{doctype} -> HTTP 417", 417, "UniqueValidationError")

    # ── the record API over them ──
    def rows(self, doctype, fields, filters, limit=500, start=0, order_by="", group_by="", or_filters=()):
        mine = doctype == "Sales Order" or doctype == app.TILL and (or_filters or any(
            w in f for f in fields for w in ("custom_fulfillment", "sale_attribute", "recall", ".idx", " as so")))
        if not mine:
            return super().rows(doctype, fields, filters, limit, start, order_by, group_by)
        self.calls.append(("rows", doctype, filters, group_by))
        self.asked.append((doctype, tuple(fields)))
        self._address(doctype, fields, [*filters, *or_filters], limit, group_by)
        self._before("rows:" + doctype)
        if doctype == "Sales Order" and not self.order_right:
            raise app.TenantError("GET Sales Order -> HTTP 403", 403, "PermissionError")
        table = {t: by[doctype] for t, by in TABLES.items() if doctype in by}
        name = {v: k for k, v in table.items()}
        used = {f.split(".")[0] for f in fields if "." in f and not f.startswith("`")} | {name[f[0]] for f in [*filters, *or_filters] if len(f) == 4}
        out, seen = [], set()

        def ok(row, f):
            have, (op, want) = (row[name[f[0]]] if len(f) == 4 else row[""]), f[-2:]
            if have is not None and f[-3] not in have:
                raise app.TenantError(f"GET {doctype} -> HTTP 417", 417, "DataError")
            v = None if have is None else have[f[-3]]
            if op == "like":
                return bool(v) and re.fullmatch(re.escape(want.replace("%", "\0").replace("\\_", "_")).replace("\0", ".*"), v, re.I) is not None
            return v is not None and v > want if op == ">" else self._match({"x": v}, [["x", op, want]])
        for rec in self.records[doctype].values():
            for parts in itertools.product(*([(t, r) for r in rec[t]] or [(t, None)] for t in sorted(used))):
                row = {"": rec, **dict(parts)}
                if not all(ok(row, f) for f in filters) or or_filters and not any(ok(row, f) for f in or_filters):
                    continue
                got = {}
                for f in fields:
                    f, _, alias = f.partition(" as ")
                    t, _, col = f.rpartition(".")
                    if row[t] is not None and col not in row[t]:
                        raise app.TenantError(f"GET {doctype} -> HTTP 417", 417, "DataError")
                    got[alias or f] = None if row[t] is None else row[t][col]
                key = tuple(got.values()) if group_by else len(out)
                if key not in seen:
                    seen.add(key)
                    out.append(got)
        self.reads.append((doctype, tuple(fields), len(out)))
        return out[::-1][start:start + limit]
