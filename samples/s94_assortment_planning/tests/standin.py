"""A stand-in retailer for S94's tests: the record types the service reads, the record API's list read with one child table
joined, the wrapper names it calls, and the report *Reorder Levels by Store* and its writer as release 27.1.0 answers them
(read in the POS app at ``24dc0eecd``, ``business_logic/reorder_levels.py``). It keeps the workflow and the save rule on a
change's lines as ``manifest.json`` ships them, or as a retailer changed them."""

import copy
import datetime
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
FIELD = re.compile(r"^`tab(.+?)`\.(\w+)(?: as (\w+))?$")
SUM = re.compile(r"^(min|count|sum)\(`tab(.+?)`\.(\w+)\) as (\w+)$")
PLAIN = re.compile(r"^(sum|count)\((\w+)\) as (\w+)$")
TODAY = datetime.date(2027, 2, 12)
NOW = [TODAY]                        # the day it is at the site: a test moves it


def ago(days):
    return (TODAY - datetime.timedelta(days=days)).isoformat()


def ahead(days):
    return (TODAY + datetime.timedelta(days=days)).isoformat()


class Row(dict):
    __getattr__ = dict.get


class Door:
    def __init__(self, rng, app, workflow=None):
        self.rng, self.app, self.base = rng, app, "https://ace.example"
        self.tables = {"Item Reorder": "reorder_levels", "Item Variant Attribute": "attributes", "Item Default": "item_defaults", rng.CLUSTER_STORE: "stores", rng.NOTICE_LINE: "lines", "Purchase Order Item": "items", "Material Request Item": "items", "UOM Conversion Detail": "uoms", "Item Attribute Value": "values", rng.CURVE_SIZE: "sizes", rng.ALLOCATION_STORE: "stores", rng.ALLOCATION_TRANSFER: "transfers", "Stock Entry Detail": "items", "Purchase Receipt Item": "items", "Purchase Invoice Item": "items", "POS Invoice Item": "items", "Sales Invoice Item": "items"}
        self.t: dict = {}
        self.sales: dict = {}                      # {(store, item): (sold, days since it was first there or None, in stock)}
        self.count, self.calls, self.fail, self.mail, self.drafts, self.ran_out, self.note = 0, [], None, [], [], set(), None
        self.over: set = set()                     # {(store, item)}: from release 27.1.0 the report says no more will sell of it, its season being over
        self.had = None                            # {(store, item): on how many of the days it was in stock}; None: a release whose report does not say
        with open(os.path.join(os.path.dirname(HERE), "manifest.json"), encoding="utf-8") as f:
            shipped = json.load(f)
        self.flow, self.out_flow, self.notes = workflow or shipped["workflows"][0], shipped["workflows"][1], shipped["notifications"]
        self.short = {(d["name"], f["fieldname"]) for d in shipped["doctypes"] for f in d["fields"] if f["fieldtype"] in ("Data", "Link", "Select")}
        self.put("Retail AI Agents", "Retail AI Agents", usual_lead_time=7, days_each_order_lasts=28, agents=[{"agent": "Replenishment", "enabled": 1}])
        self.put("Stock Settings", "Stock Settings", auto_indent=0)
        self.put("System Settings", "System Settings", time_zone="UTC")
        self.put("Buying Settings", "Buying Settings", buying_price_list="Buying")
        self.put("Company", "Ace", default_currency="USD", lft=1, rgt=2)
        self.put("Item Group", "All Item Groups", lft=1, rgt=10)
        self.put("Item Group", "Shoes", lft=2, rgt=3)
        self.put("Item Group", "Boots", lft=4, rgt=5)
        self.put("Item Attribute", "Size", values=[{"attribute_value": str(v), "idx": i} for i, v in enumerate(("XS", "S", "M", "L", *range(6, 14)), start=1)])
        self.put("Item Attribute", "Color", values=[])

    def saved_at(self) -> str:
        """As the site writes a save's moment: its own day and hour, each save after the last."""
        return f"{NOW[0]} 06:00:00.{self.count:06}"

    # ---- what the retailer has ----
    def put(self, doctype, name, **row):
        self.count += 1
        self.t.setdefault(doctype, {})[name] = {"name": name, "doctype": doctype, "creation": f"{self.count:06}", "modified": self.saved_at(), **row}
        return name

    def store(self, name, email="", **more):
        return self.put("Warehouse", name, **{"company": "Ace", "is_group": 0, "disabled": 0, "custom_is_retail_store": 1, "email_id": email or f"{name.lower().replace(' ', '.')}@ace.example", **more})

    def item(self, code, group="Shoes", of=None, warehouse=None, **more):
        attrs, supplier = more.pop("attrs", {}), more.pop("supplier", None)
        return self.put("Item", code, **{"item_name": code, "item_group": group, "variant_of": of, "has_variants": 0, "stock_uom": "Nos", "disabled": 0, "end_of_life": None, "is_stock_item": 1, "is_purchase_item": 1, "lead_time_days": 0, "brand": "", "image": "", "creation": "2026-01-05 09:00:00",
                                         "min_order_qty": 0, "reorder_levels": [], "attributes": [{"attribute": a, "attribute_value": v, "idx": i} for i, (a, v) in enumerate(attrs.items(), start=1)], "uoms": [], "purchase_uom": None, "default_material_request_type": "Purchase",
                                         "item_defaults": [{"company": "Ace", "default_warehouse": warehouse, "default_supplier": supplier}] if warehouse or supplier else [], **more})

    def style(self, code, sizes, colors=("Black",), **more):
        self.item(code, has_variants=1, **more)
        return {(c, z): self.item(f"{code}-{c}-{z}", of=code, attrs={"Color": c, "Size": z}, **more) for c in colors for z in sizes}

    def cluster(self, name, *stores, **more):
        return self.put(self.rng.CLUSTER, name, stores=[{"name": f"{name}{i}", "store": s} for i, s in enumerate(stores)], known_stores=json.dumps(sorted(stores)), **more)

    def level(self, item, store, level, qty, most=0, stop=None, kind="Purchase", kept=None):
        self.t["Item"][item]["reorder_levels"].append({"warehouse": store, "warehouse_reorder_level": level, "warehouse_reorder_qty": qty, "custom_mpos_max_stock_level": most,
                                                       "custom_mpos_not_ordered_from": stop, "custom_mpos_kept_until": kept, "material_request_type": kind})

    def row(self, item, store):
        got = [(r["warehouse_reorder_level"], r["warehouse_reorder_qty"], r["custom_mpos_max_stock_level"], r["custom_mpos_not_ordered_from"]) for r in self.t["Item"][item]["reorder_levels"] if r["warehouse"] == store]
        return got[0] if len(got) == 1 else got or None

    def sold(self, item, store, units, new=None, stock=10):
        self.sales[(store, item)] = (units, new, stock)
        self.put("Bin", f"{item}@{store}", item_code=item, warehouse=store, actual_qty=stock, ordered_qty=0, indented_qty=0)

    def change(self, title, *lines, **more):
        """``lines`` as (what, item, where, {more}); an item as TR2/Slate is one color of it."""
        name = self.insert(self.rng.CHANGE, {"change_title": title, **more})["name"]
        for does, item, where, *x in lines:
            item, _, color = item.partition("/")
            self.insert(self.rng.LINE, {"range_change": name, "does": does, "item": item, "color": color, ("cluster" if where in self.t.get(self.rng.CLUSTER, {}) else "store"): where, **(x[0] if x else {})})
        return name

    def all(self, doctype, **where):
        return [d for d in self.t.get(doctype, {}).values() if all(d.get(k) == v for k, v in where.items())]

    def step(self, name, action, as_app=False):
        """A person's step, under Actions; or the app's own."""
        out = name in self.t.get(self.rng.ALLOCATION, {})
        doc, flow = self.t[self.rng.ALLOCATION if out else self.rng.CHANGE][name], self.out_flow if out else self.flow
        for x in flow["transitions"]:
            if x["state"] == doc["workflow_state"] and x["action"] in (action, f"{self.rng.PREFIX} {action}"):
                cond = x.get("condition") or ""
                if cond.startswith("by_the_app") and not as_app or "not doc.begun" in cond and doc.get("begun"):
                    continue
                if out and ((x["allowed"] == f"{self.rng.PREFIX} Integration") != as_app or cond and not eval(cond, {}, {"doc": Row(doc)})):      # noqa: S307
                    continue
                state = next(s for s in flow["states"] if s["state"] == x["next_state"])
                doc["workflow_state"] = state["state"]
                if state.get("update_field"):
                    doc[state["update_field"]] = state.get("update_value") or ""
                self._stamp(doc)
                return doc["workflow_state"]
        raise self.app.TenantError("POST apply_workflow -> HTTP 417", 417, "WorkflowTransitionError", "Not a valid Workflow Action")

    # ---- the record API ----
    def _stamp(self, doc):
        self.count += 1
        doc["modified"] = self.saved_at()

    def _call(self, what, *about):
        self.calls.append((what, *about))
        if self.fail and (e := self.fail(what, *about)):
            raise e

    def _saved(self, doctype, doc, was):
        """What the site does at a save: the change's own state fetched on its line, and the save rule that keeps a sent change's lines."""
        if doctype == self.rng.LINE:
            if self.t[self.rng.CHANGE][doc["range_change"]]["workflow_state"] != self.rng.DRAFT:
                raise self.app.TenantError("a line of a sent change", 417, "ValidationError", "This change was sent.")
        kinds = {doctype: [doc], self.rng.NOTICE_LINE: doc.get("lines") or [] if doctype == self.rng.NOTICE else []}
        for long in [k for d, rows in kinds.items() for r in rows for k, v in r.items() if (d, k) in self.short and len(str(v or "")) > 140]:
            raise self.app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "CharacterLengthExceededError", f"{long} takes 140 characters")
        for n in self.notes:                                 # the manifest's own mails, by its own conditions
            if n["event"] == "Value Change" and n["document_type"] == doctype and was.get(n["value_changed"]) != doc.get(n["value_changed"]) and eval(n["condition"], {}, {"doc": Row(doc)}):      # noqa: S307
                to = n["recipients"][0]
                self.mail.append(("readers" if "receiver_by_role" in to else doc[to["receiver_by_document_field"]], doc.get("status") or ("Canceled" if doc.get("canceled_on") else "Approved"), doc.get("store") or doc["name"]))
        if doctype in (self.rng.RANGE, self.rng.READING) and [d for d in self.all(doctype, pair_key=doc["pair_key"]) if d["name"] != doc["name"]]:
            raise self.app.TenantError("a second line for one pair", 409, "UniqueValidationError")

    def doc(self, doctype, name):
        self._call("doc", doctype, name)
        if name not in self.t.get(doctype, {}):
            raise self.app.TenantError(f"GET {doctype} -> HTTP 404", 404)
        return copy.deepcopy(self.t[doctype][name])

    def insert(self, doctype, body):
        self._call("insert", doctype, body)
        name = f"{doctype.split()[-1][:3].upper()}-{self.count + 1:05}"
        doc = {k: v for k, v in body.items() if k != "doctype"}
        if doctype == "Material Request":
            doc = self._request(doc)
        if doctype == "Stock Entry":
            doc = self._entry(doc)
        if doctype in (self.rng.LINE, self.rng.RANGE, self.rng.ALLOCATION_ITEM):       # fetched from the item, as the site does at a save
            it = self.t["Item"].get(doc.get("item")) or {}
            doc.update(item_name=it.get("item_name"), **({"item_group": it.get("item_group")} if doctype != self.rng.LINE else {}))
        if doctype == self.rng.CHANGE:
            doc = {"workflow_state": self.flow["states"][0]["state"], "asked": 0, "progress": "", "begun": 0, "carried_out": 0, "starting_range": 0, "start_levels": 1, **doc}
        if doctype == self.rng.ALLOCATION:
            doc = {"workflow_state": self.out_flow["states"][0]["state"], "worked": 0, "checked": 0, "carried_out": 0, "drafting": "", "creation": f"{NOW[0].isoformat()} 09:00:00", "transfers": [], **doc}
        for k, v in doc.items():
            if isinstance(v, list):
                doc[k] = [{"name": f"{name}/{i}", **x} for i, x in enumerate(v)]
        self._saved(doctype, {**doc, "name": name}, {})
        self.put(doctype, name, **doc)
        return self.t[doctype][name]

    def update(self, doctype, name, body):
        self._call("update", doctype, name, body)
        doc = self.t[doctype][name]
        if body.get("modified", doc["modified"]) != doc["modified"]:
            raise self.app.TenantError("PUT -> HTTP 409", 409, "TimestampMismatchError")
        new = {**doc, **body}
        self._saved(doctype, new, doc)
        doc.update(copy.deepcopy(body))
        self._stamp(doc)
        return copy.deepcopy(doc)

    def delete(self, doctype, name):
        self._call("delete", doctype, name)
        del self.t[doctype][name]

    def insert_many(self, docs):
        for i in range(0, len(docs), 200):
            self._call("insert_many", docs[i:i + 200])
        return [self.insert(d["doctype"], d)["name"] for d in docs]

    def update_many(self, doctype, docs):
        lost = []
        for d in docs:
            try:
                self.update(doctype, d["name"], {k: v for k, v in d.items() if k != "name"})
            except self.app.TenantError as e:
                if e.code is None:
                    raise
                lost.append(d["name"])
        return lost

    @staticmethod
    def _passes(value, op, want):
        empty = value in (None, "")
        if op == "is":
            return bool(value) == (want == "set")
        if op in ("in", "not in"):
            fold = lambda v: v.casefold() if isinstance(v, str) else v      # noqa: E731 — the site's database reads no difference of case
            return (fold(value or "") in [fold(w) for w in want]) == (op == "in")
        if op in ("=", "!="):
            return ((value or 0 if isinstance(want, int) else value or "") == want) == (op == "=")
        if op == "between":
            return not empty and want[0] <= value <= want[1]
        return not empty and {"<=": value <= want, "<": value < want, ">=": value >= want, ">": value > want}[op] if value is not None else False

    def rows(self, doctype, fields, filters, order_by="", limit=0, group_by=""):
        self._call("rows", doctype, filters)
        if doctype in ("POS Invoice", "Sales Invoice"):      # what was sold is asked by these alone: never a customer, a cashier, a payment or a sale's number
            told = {f.split(" as ")[-1] for f in fields} - {"_net", "_units", "net", "units"}
            assert told <= {"category", "day", "till", "store", "against", "place", "item", "code", "price"}, f"the service asked a sale for {told}"
        if group_by and (sums := [m for f in fields if (m := PLAIN.match(f))]):      # one record type's own rows added up
            keys, groups = [k.strip() for k in group_by.split(",")], {}
            link = {"item_code": "Item", "warehouse": "Warehouse"}      # item_code.item_group: a field of the record a link names
            named = {f.partition(" as ")[2]: f.partition(" as ")[0] for f in fields if " as " in f and not PLAIN.match(f)}
            of = lambda d, k: self.t[link[k.split(".")[0]]].get(d.get(k.split(".")[0]), {}).get(k.split(".")[1]) if "." in k else d.get(k)      # noqa: E731
            for d in self.t.get(doctype, {}).values():
                if all(self._passes(of(d, f[0]), f[1], f[2]) for f in filters):
                    groups.setdefault(tuple(of(d, named.get(k, k)) for k in keys), []).append(d)
            return [{**dict(zip(keys, k)), **{m[3]: sum(d.get(m[2]) or 0 for d in g) if m[1] == "sum" else len(g) for m in sums}} for k, g in groups.items()]
        if group_by:
            sums = [m for f in fields if (m := SUM.match(f))]
            plain = [f if " as " in f else f"{f} as {f}" for f in fields if not SUM.match(f)]
            found, groups = self.rows(doctype, plain + [f"`tab{m[2]}`.{m[3]} as _{m[4]}" for m in sums], filters), {}
            for r in found:
                groups.setdefault(tuple(r[(FIELD.match(f) or [0] * 4)[3] or f.split(" as ")[1]] or "" for f in plain), []).append(r)
            return [{**dict(zip([f.split(" as ")[1] for f in plain], k)), **{m[4]: min(x[f"_{m[4]}"] for x in g) if m[1] == "min" else sum(x[f"_{m[4]}"] or 0 for x in g) if m[1] == "sum" else len(g) for m in sums}} for k, g in groups.items()]
        joined = {m[1] for f in fields if (m := FIELD.match(f))} | {f[0] for f in filters if len(f) == 4}
        out = []
        for doc in self.t.get(doctype, {}).values():
            if not all(self._passes(doc.get(f[0]), f[1], f[2]) for f in filters if len(f) == 3):
                continue
            for row in (doc.get(self.tables[next(iter(joined))]) or [None]) if joined else [None]:
                if not all(self._passes((row or {}).get(f[1]), f[2], f[3]) for f in filters if len(f) == 4):
                    continue
                got = {}
                for f in fields:
                    m = FIELD.match(f)
                    name, _, alias = f.partition(" as ")
                    got[(m[3] or m[2]) if m else alias or name] = (row or {}).get(m[2]) if m else (self.t[doctype].get(doc.get(name.split(".")[0])) or {}).get(name.split(".")[1]) if "." in name else doc.get(name)
                out.append(copy.deepcopy(got))
        for key, way in reversed([k.strip().rsplit(" ", 1) for k in order_by.split(",") if k.strip()]):
            name = m[2] if (m := FIELD.match(key)) else key
            if all(name in r for r in out):
                out.sort(key=lambda r, name=name: (r[name] is not None, r[name] or 0 if isinstance(r[name], (int, float)) else str(r[name] or "")), reverse=way == "desc")
        return out[:limit] if limit else out

    # ---- requests and orders, as the retailer's people and iVendNext leave them ----
    def _request(self, doc):
        """A draft request as the site saves it, with what it refuses: a day before today, one item on two lines."""
        for x in doc["items"]:
            if x["schedule_date"] < doc["transaction_date"] or doc["transaction_date"] != NOW[0].isoformat():
                raise self.app.TenantError("POST Material Request -> HTTP 417", 417, "ValidationError", "Row #1: Required By cannot be before Transaction Date.")
            if self.t["Item"][x["item_code"]].get("refused"):
                raise self.app.TenantError("POST Material Request -> HTTP 417", 417, "ValidationError", f"Item {x['item_code']} is not active or end of life has been reached")
        if len({x["item_code"] for x in doc["items"]}) != len(doc["items"]):
            raise self.app.TenantError("POST Material Request -> HTTP 417", 417, "ValidationError", "Same item cannot be entered multiple times.")
        assert len(doc["title"]) <= 140 and "set_warehouse" not in doc
        return {"docstatus": 0, "status": "Draft", "transfer_status": "", "amended_from": None, "per_ordered": 0, **doc,
                "items": [{"from_warehouse": None, **x, "stock_qty": x["qty"] * (x.get("conversion_factor") or 1), "ordered_qty": 0, "received_qty": 0} for x in doc["items"]]}

    def _entry(self, doc):
        """A draft transfer as the site saves it, with what it refuses."""
        for x in doc["items"]:
            if self.t["Item"][x["item_code"]].get("refused"):
                raise self.app.TenantError("POST Stock Entry -> HTTP 417", 417, "ValidationError", f"Valuation Rate for the Item {x['item_code']} is required")
        assert doc["purpose"] == doc["stock_entry_type"] == "Material Transfer" and len(doc["items"]) <= 500 and "docstatus" not in doc
        return {"docstatus": 0, "amended_from": None, "add_to_transit": 0, "per_transferred": 0, "posting_date": NOW[0].isoformat(), **doc, "items": [{"material_request_item": None, "transferred_qty": 0, **x, "transfer_qty": x["qty"] * (x.get("conversion_factor") or 1)} for x in doc["items"]]}

    def _shelf(self, item, place, by):
        b = self.t.setdefault("Bin", {}).get(f"{item}@{place}") or self.t["Bin"][self.put("Bin", f"{item}@{place}", item_code=item, warehouse=place, actual_qty=0, ordered_qty=0, indented_qty=0)]
        b["actual_qty"] += by

    def move(self, *names, by_way_of=None):
        """The warehouse submits transfers: at once into the store, or on their way through another warehouse."""
        for n in names:
            e = self.t["Stock Entry"][n]
            e.update(docstatus=1, add_to_transit=int(bool(by_way_of)))
            for x in e["items"]:
                x["t_warehouse"] = by_way_of or x["t_warehouse"]
                self._shelf(x["item_code"], x["s_warehouse"], -x["transfer_qty"])
                self._shelf(x["item_code"], x["t_warehouse"], x["transfer_qty"])

    def take_in(self, name, share=1.0):
        """What is on its way comes into the store, in part or whole."""
        e = self.t["Stock Entry"][name]
        for x in e["items"]:
            q = x["transfer_qty"] * share - x["transferred_qty"]
            x["transferred_qty"] += q
            self._shelf(x["item_code"], x["t_warehouse"], -q)
            self._shelf(x["item_code"], e[self.rng.FOR_STORE], q)
        e["per_transferred"] = 100 * share

    def brought(self, name, place, *lines, on=None):
        """A receipt: (item, accepted, rejected)."""
        self.put("Purchase Receipt", name, docstatus=1, is_return=0, posting_date=on or NOW[0].isoformat(), items=[{"name": f"{name}/{i}", "item_code": it, "warehouse": place, "stock_qty": q, "received_qty": q + (x[0] if x else 0)} for i, (it, q, *x) in enumerate(lines)])
        for it, q, *_x in lines:
            self._shelf(it, place, q)

    def submit(self, *names):
        for n in names:
            self.t["Material Request"][n].update(docstatus=1, status="Pending")

    def order(self, request, item, qty=None, status="To Receive", docstatus=1, factor=1, each=0):
        """An order made from a request's line: some of it, or all, at ``each`` a unit."""
        r = self.t["Material Request"][request]
        ln = next(x for x in r["items"] if x["item_code"] == item)
        qty = ln["stock_qty"] - ln["ordered_qty"] if qty is None else qty
        ln["ordered_qty"] += qty if docstatus == 1 else 0
        r["per_ordered"] = 100 * sum(x["ordered_qty"] for x in r["items"]) / sum(x["stock_qty"] for x in r["items"])
        return self.buy(item, qty, qty * each, ln["schedule_date"], docstatus=docstatus, status=status, material_request=request, material_request_item=ln["name"], warehouse=ln["warehouse"], conversion_factor=factor)

    def buy(self, item, qty, amount, due, got=0, docstatus=1, status="To Receive and Bill", company="Ace", supplier="Shoes Co", **line):
        """A supplier's order of one line, ``got`` of it received: its net amount in the company's money, before tax."""
        n = f"PO-{self.count + 1:05}"
        return self.put("Purchase Order", n, docstatus=docstatus, status=status, company=company, supplier_name=supplier, per_received=100 * min(got, qty / line.get("conversion_factor", 1)) / (qty / line.get("conversion_factor", 1)),
                        items=[{"name": f"{n}/0", "item_code": item, "item_group": self.t["Item"][item]["item_group"], "schedule_date": due, "stock_qty": qty, "qty": qty / line.get("conversion_factor", 1), "received_qty": got, "base_net_amount": amount, "conversion_factor": 1, **line}])

    def came(self, item, amount, on, kind="Purchase Receipt", company="Ace", rejected=0, units=0, **head):
        """Goods booked in, on a receipt or on a supplier's own invoice; below nought, a return."""
        n = f"{'PR' if kind == 'Purchase Receipt' else 'PI'}-{self.count + 1:05}"
        return self.put(kind, n, docstatus=1, company=company, posting_date=on, update_stock=1, is_return=int(amount < 0), **head, items=[{"name": f"{n}/0", "item_code": item, "item_group": self.t["Item"][item]["item_group"], "base_net_amount": amount, "stock_qty": units, "return_qty_from_rejected_warehouse": rejected}])

    def receive(self, order, qty=None):
        (ln,) = self.t["Purchase Order"][order]["items"]
        qty = ln["stock_qty"] if qty is None else qty
        ln["received_qty"] += qty / ln["conversion_factor"]
        self.t["Purchase Order"][order]["per_received"] = 100 * min(1, ln["received_qty"] / ln["qty"])
        mr = next(x for x in self.t["Material Request"][ln["material_request"]]["items"] if x["name"] == ln["material_request_item"])
        mr["received_qty"] += qty
        self.moved("Purchase Receipt", ln["item_code"], ln["warehouse"], qty)

    def send_on(self, request, item, qty=None, road=False):
        """A transfer of a request's line: in one step, or on its way through another warehouse."""
        r = self.t["Material Request"][request]
        ln = next(x for x in r["items"] if x["item_code"] == item)
        ln["ordered_qty"] += ln["stock_qty"] if qty is None else qty
        r["transfer_status"] = "In Transit" if road else r["transfer_status"]
        if not road:
            self.moved("Stock Entry", item, ln["warehouse"], ln["ordered_qty"])

    def moved(self, kind, item, store, qty, on=None):
        self.put("Stock Ledger Entry", f"SLE-{self.count + 1}", item_code=item, warehouse=store, actual_qty=qty, is_cancelled=0, voucher_type=kind, posting_date=on or NOW[0].isoformat())

    def left(self, item, cost, on, kind="Sales Invoice", store="Oak Street", company="Ace", units=None):
        """Goods that a sale took out of stock at a cost, on a day; below nought, what a customer brought back."""
        self.put("Stock Ledger Entry", f"SLE-{self.count + 1}", item_code=item, warehouse=store, actual_qty=-(units if units is not None else 1), is_cancelled=0, voucher_type=kind, posting_date=on, stock_value_difference=-cost, company=company)

    def till(self, name, store, company="Ace"):
        return self.put("POS Profile", name, warehouse=store, company=company, disabled=0)

    def rang(self, item, net, units, on, till="Oak 1", cost=None, mode="Sale", company="Ace", store="Oak Street"):
        """A till's sale of one line, before tax; below nought, a return. ``cost``: what it took out of stock that day."""
        n = f"PSINV-{self.count + 1:05}"
        self.put("POS Invoice", n, docstatus=1, company=company, posting_date=on, transaction_mode=mode, pos_profile=till, items=[{"name": f"{n}/0", "item_code": item, "item_group": self.t["Item"][item]["item_group"], "base_net_amount": net, "base_net_rate": net / units if units else 0, "stock_qty": units, "warehouse": store}])
        if cost is not None:
            self.left(item, cost, on, units=units, company=company, store=store)
        return n

    def billed(self, item, net, units, on, store="Oak Street", against=None, closes=0, opening="No", company="Ace", place="Oak Street"):
        """An invoice made beside the tills; ``closes``: one that a till's day close made, which is the till's sales again."""
        n = f"SINV-{self.count + 1:05}"
        return self.put("Sales Invoice", n, docstatus=1, company=company, posting_date=on, is_consolidated=closes, is_opening=opening, set_warehouse=store, return_against=against, items=[{"name": f"{n}/0", "item_code": item, "item_group": self.t["Item"][item]["item_group"], "base_net_amount": net, "base_net_rate": net / units if units else 0, "stock_qty": units, "warehouse": place}])

    def worth(self, item, value, store="Oak Street", units=1):
        """What a store's stock of an item is worth now."""
        self.put("Bin", f"{item}@{store}", item_code=item, warehouse=store, actual_qty=units, ordered_qty=0, indented_qty=0, stock_value=value)

    # ---- the wrapper names ----
    def call(self, method, timeout=None, **args):
        self._call(method, args)
        return getattr(self, "_" + method)(**args)

    def _apply_workflow(self, doc, action):
        return self.step(json.loads(doc)["name"], action, as_app=True)

    def report(self, name, filters, timeout=None):
        self._call("report", filters["store"][0], filters)
        (store,), first, last = filters["store"], *(datetime.date.fromisoformat(filters[k]) for k in ("from_date", "to_date"))
        days, out = (last - first).days + 1, []
        group = self.t["Item Group"].get(filters.get("item_group") or "All Item Groups")
        for code, it in self.t["Item"].items():
            g = self.t["Item Group"][it["item_group"]]
            if not (group["lft"] <= g["lft"] and g["rgt"] <= group["rgt"]):
                continue
            own = [r for r in it["reorder_levels"] if r["warehouse"] == store]
            live = own or ([r for r in self.t["Item"][it["variant_of"]]["reorder_levels"] if r["warehouse"] == store] if it["variant_of"] and not it["reorder_levels"] else [])
            units, new, stock = self.sales.get((store, code), (0, None, 0))
            if not live and units <= 0:
                continue
            style = it["has_variants"]
            stop = next((r["custom_mpos_not_ordered_from"] for r in (own or live) if r["custom_mpos_not_ordered_from"]), None)
            kept = next((r["custom_mpos_kept_until"] for r in (own or live) if r["custom_mpos_kept_until"] and r["custom_mpos_kept_until"] > last.isoformat()), None)
            a_day, lead = units / (new or days), it["lead_time_days"] or 7
            a_day = 0.0 if (store, code) in self.over else a_day
            level, qty = float(math.ceil(round(a_day * lead, 6))), float(math.ceil(round(a_day * 28, 6)))
            r = {"store": store, "item_code": code, "in_stock": stock, "sold": units, "request_type": live[0]["material_request_type"] if live else "Purchase", "level_now": live[0]["warehouse_reorder_level"] if live else None,
                 "qty_now": live[0]["warehouse_reorder_qty"] if live else None, "max_now": own[0]["custom_mpos_max_stock_level"] if own else 0.0, "ran_out": (store, code) in self.ran_out,
                 "first_here": (last - datetime.timedelta(days=new - 1)).isoformat() if new else None, "level_new": None, "qty_new": None, "max_new": None, "a_day": None}
            if self.had is not None:
                r["days_in_stock"] = self.had.get((store, code), days if units > 0 or stock > 0 else 0)
            if style:
                r["why"] = "A style: its sizes carry the levels."
            elif it["disabled"] or stop and stop <= NOW[0].isoformat():
                r.update(why="Not ordered here.", level_from_sales=level, qty_from_sales=qty)
            elif len(live) > 1:
                r["why"] = "It has two levels at this store, so it is left to you."
            elif kept:                                       # a level set for a season, or one that started again: the report leaves it alone and says what its sales call for (train T101)
                r.update(why="Kept as it was set.", kept_until=kept, level_from_sales=level, qty_from_sales=qty, a_day_from_sales=a_day)
            elif live and new and new <= 28:
                r["why"] = "Too soon to change its level."
            else:
                r.update(season_over=(store, code) in self.over, level_new=level, qty_new=qty, a_day=a_day, lead_time=lead, max_new=level + qty if r["max_now"] else None, why="")
            out.append(r)
        return out

    def _set_reorder_levels(self, rows):
        items = {r["item_code"] for r in rows}
        assert len(items) <= 200, "the writer takes 200 items a call"
        out = []
        for r in rows:
            it = self.t["Item"][r["item_code"]]
            style = [] if it["reorder_levels"] or not it["variant_of"] else self.t["Item"][it["variant_of"]]["reorder_levels"]
            here = [x for x in (style or it["reorder_levels"]) if x["warehouse"] == r["store"]]
            now = (here[0]["warehouse_reorder_level"], here[0]["warehouse_reorder_qty"], here[0]["custom_mpos_max_stock_level"]) if here else (None, None, 0)
            why = "It has two levels at this store, so it is left to you." if len(here) > 1 else "the level was changed after the report ran." if any(k in r and (r[k] if k != "max_now" else r[k] or 0) != v
                                                                                                                                                  for k, v in zip(("level_now", "qty_now", "max_now"), now)) else ""
            stop = r["not_ordered_from"] if "not_ordered_from" in r else here[0]["custom_mpos_not_ordered_from"] if here else None
            new = (r["level_new"], r["qty_new"], now[2] if r.get("max_new") is None else r["max_new"], stop or None)
            if not why and here and new == (*now, here[0]["custom_mpos_not_ordered_from"]):
                why = "Nothing to change: it already has these figures."
            if not why:
                it["reorder_levels"] += copy.deepcopy(style)
                row = next((x for x in it["reorder_levels"] if x["warehouse"] == r["store"]), None)
                if not row:
                    self.level(r["item_code"], r["store"], 0, 0, kind=r.get("request_type") or "Purchase")
                    row = it["reorder_levels"][-1]
                elif new[0] > 0 and not new[3] and ((row["custom_mpos_not_ordered_from"] or "9") <= NOW[0].isoformat() or not row["warehouse_reorder_level"]) and (row["custom_mpos_kept_until"] or "") < NOW[0].isoformat():      # it starts again: the save itself leaves it alone for a new item's days
                    row["custom_mpos_kept_until"] = (NOW[0] + datetime.timedelta(days=(it["lead_time_days"] or 7) + 28)).isoformat()
                row.update(warehouse_reorder_level=new[0], warehouse_reorder_qty=new[1], custom_mpos_max_stock_level=new[2], custom_mpos_not_ordered_from=new[3])
            out.append({"item_code": r["item_code"], "store": r["store"], "written": not why, "why": why or None})
        return {"rows": out, "note": self.note}

    def _item_prices(self, pos_profile, items):
        return {"pos_profile": pos_profile, "currency": "USD", "items": [{"item_code": i, "price_list_rate": self.t["Item"][i].get("price") or 0} for i in items if i in self.t["Item"]]}

    def _replenishment_draft(self, store, request_type):
        if self.t["Stock Settings"]["Stock Settings"]["auto_indent"]:
            return {"skipped": True, "drafts": [], "note": "This site raises its own reorders."}
        need = [{"item_code": i, "qty": r["warehouse_reorder_qty"]} for i, it in self.t["Item"].items() for r in it["reorder_levels"]
                if r["warehouse"] == store and r["material_request_type"] == request_type and (r["warehouse_reorder_level"] or r["warehouse_reorder_qty"])]
        if not need:
            return {"skipped": False, "drafts": []}
        was = next((d for d in self.drafts if d[0] == store and d[1] == request_type), None)
        if was:
            return {"skipped": False, "drafts": [{"store": store, "draft": was[2], "new": False, "not_drafted_today": [x for x in need]}]}
        self.drafts.append((store, request_type, f"MAT-{len(self.drafts) + 1}", [x["item_code"] for x in need]))
        return {"skipped": False, "drafts": [{"store": store, "draft": self.drafts[-1][2], "new": True, "lines": need}]}
