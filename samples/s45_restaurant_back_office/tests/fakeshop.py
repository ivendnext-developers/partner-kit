"""A stand-in for the shop's record API, enough for S45's service: the settings with the shop's ``modified`` check,
till sales and their lines (read through their record type), items and recipes, the app's issues, the shop's stock
(a Material Issue refused for want of stock, as the shop refuses one when negative stock is off), the stock ledger,
counts and food cost records. It is the shop as S45 reads it, never the shop's own rules beyond these."""

import copy
import itertools

import app

CO = "Café Co"
STORE = "Café - CC"


def settings(**kw):
    return dict({"name": CO, "company": CO, "start_from": "2026-10-20 00:00:00", "deliveries_from": "2026-10-20 00:00:00", "days_back": 7, "kitchen_store": None,
                 "run_started": "", "modified": "2026-10-20 09:00:00.000001",
                 "day_parts": [{"day_part": "Lunch", "from_time": "11:00:00", "to_time": "16:00:00"}],
                 "allergens": "Milk\nEggs\nCereals containing gluten\nSesame"}, **kw)


ITEMS = {
    "BUN": {"is_stock_item": 1, "stock_uom": "Nos", "pp_rbo_allergens": "Cereals containing gluten, Sesame"},
    "PATTY": {"is_stock_item": 1, "stock_uom": "Nos"},
    "MILK": {"is_stock_item": 1, "stock_uom": "Litre", "pp_rbo_allergens": "Milk"},
    "BEANS": {"is_stock_item": 1, "stock_uom": "Kg"},
    "SODA": {"is_stock_item": 1, "stock_uom": "Nos"},
    "BURGER": {"is_stock_item": 0, "default_bom": "BOM-BURGER", "pp_rbo_allergens": "Cereals containing gluten"},
    "COFFEE": {"is_stock_item": 0, "default_bom": "BOM-COFFEE", "pp_rbo_allergens": "Milk, Diary"},
    "SALAD": {"is_stock_item": 0},
}
BOMS = {
    "BOM-BURGER": {"docstatus": 1, "is_active": 1, "quantity": 1,
                   "items": [{"item_code": "BUN", "stock_qty": 1}, {"item_code": "PATTY", "stock_qty": 1}]},
    "BOM-COFFEE": {"docstatus": 1, "is_active": 1, "quantity": 1,
                   "items": [{"item_code": "BEANS", "stock_qty": 0.018}, {"item_code": "MILK", "stock_qty": 0.15}]},
}


def asked(row, filters):
    """Whether the shop's list read answers ``row``: every filter holds (a blank counts as "" in *not in*, as there)."""
    return all({"=": lambda a: a == v, "!=": lambda a: a != v, ">": lambda a: (a or 0) > v, ">=": lambda a: a >= v, "<": lambda a: a < v, "in": lambda a: a in v, "not in": lambda a: (a or "") not in v,
                "is": lambda a: bool(a) == (v == "set")}[op](row.get(f)) for f, op, v in filters)


def with_items(docs, fields, filters, child):
    """A list read that names its rows' fields (``items.qty as qty``): a row a line, as the shop answers; a filter on the
    child table names it first."""
    own = [f for f in filters if len(f) == 3]
    out = []
    for d in docs:
        if not asked(dict({"is_return": 0}, **d), own):
            continue
        lines = [ln for ln in d.get("items") or [] if asked(ln, [f[1:] for f in filters if len(f) == 4 and f[0] == child])]
        for ln in lines if any(f.startswith("items.") for f in fields) else [{}]:
            out.append({f.split(" as ")[-1].split(".")[-1]: (ln.get(f[6:].split(" as ")[0]) if f.startswith("items.") else d.get(f)) for f in fields})
    return out


class FakeTenant:
    base, _url, _query = "https://cafe.example", app.Tenant._url, staticmethod(app.Tenant._query)   # the address it would read

    def __init__(self, sales=None, stock=None, settings_=None, refuse=None, stale_lock=0, lose_answer=0,
                 refuse_entry=None, old_records=False, notes=()):
        self.settings = {CO: settings_ or settings()}
        self.sales = sales if sales is not None else [
            {"name": "S1", "posting_date": "2026-10-22", "posting_time": "12:00:00", "owner": "ana@x",
             "set_warehouse": STORE, "pos_profile": "Café", "company": CO, "docstatus": 1,
             "items": [{"item_code": "BURGER", "qty": 2, "stock_qty": 2, "net_amount": 160}]},
            {"name": "S2", "posting_date": "2026-10-22", "posting_time": "12:30:00", "owner": "ben@x",
             "pos_profile": "Café", "company": CO, "docstatus": 1,
             "items": [{"item_code": "COFFEE", "qty": 1, "stock_qty": 1, "net_amount": 27}]}]
        self.items, self.boms = copy.deepcopy(ITEMS), copy.deepcopy(BOMS)
        self.stock = dict(stock if stock is not None else {"BUN": 20, "PATTY": 20, "MILK": 5, "BEANS": 1})
        self.issues, self.entries, self.foodcosts, self.checks = {}, {}, {}, {}
        self.groups = {}                         # an item group → the one over it
        self.open_checks, self.places = {}, {}                   # the till's checks of tables and tabs (Retail Open Check)
        self.ledger, self.recos, self.reco_at, self.reco_as = [], {}, {}, {}       # reco_at: a count → its (posting date, time); none: long ago; reco_as: what else differs (a draft)
        self.refuse, self.stale_lock, self.lose_answer, self.refuse_entry = refuse, stale_lock, lose_answer, refuse_entry
        self.old_records = old_records          # the app's records as before 1.2.0: an issue line names no till row
        self.notes = notes                      # the shop's delivery notes; None: the app's role may not read them
        self.n = itertools.count(1)
        self.calls = []

    # ── reads ──
    def _gate(self, what):
        self.calls.append(what)
        if self.refuse and what.startswith(self.refuse[0]):
            raise app.TenantError(f"{what} -> HTTP {self.refuse[1]}", self.refuse[1])

    def doc(self, doctype, name):
        self._gate(f"GET {doctype}")
        if doctype.endswith(" Settings"):
            if name not in self.settings:
                raise app.TenantError("404", 404)
            return {k: v for k, v in copy.deepcopy(self.settings[name]).items() if v is not None}      # a site leaves an empty field out of a record it opens
        if doctype.endswith(" Issue"):
            return copy.deepcopy(self.issues[name])
        if doctype.endswith(" Allergen Check") and name in self.checks:
            return copy.deepcopy(self.checks[name])
        if doctype.endswith(" Food Cost"):
            if name not in self.foodcosts:
                raise app.TenantError("404", 404)
            return copy.deepcopy(self.foodcosts[name])
        raise app.TenantError("404", 404)

    def rows(self, doctype, fields, filters, parent=None, or_filters=()):
        self._gate(f"LIST {doctype}")
        size = len(f"GET {self._url(doctype, self._query(fields, filters, parent, or_filters))} HTTP/1.1")
        assert size <= 4094, f"a site refuses a request line of {size} bytes"
        if self.old_records and "row" in fields + [f[0] for f in filters]:
            raise app.TenantError(f"LIST {doctype} -> HTTP 417", 417, "DataError")     # a field this site's records lack
        if doctype == "Delivery Note":
            if self.notes is None:
                raise app.TenantError("LIST Delivery Note -> HTTP 403", 403, "PermissionError")
            return with_items(self.notes, fields, filters, "Delivery Note Item")
        if doctype == "POS Invoice" and "consolidated_invoice" in (own := [f[0] for f in filters]) and "customer" not in own:
            raise app.TenantError("LIST POS Invoice -> TimeoutError")   # no index on a sale's invoice: 7 seconds at a million sales
        if doctype == "POS Invoice" and any(f.startswith("items.") for f in fields):
            return with_items(self.sales, fields, filters, "POS Invoice Item")
        if doctype == "POS Invoice":
            return [{k: s.get(k) for k in fields} for s in self.sales if asked(dict({"is_return": 0}, **s), filters)]
        if doctype == "POS Invoice Item":
            assert parent == "POS Invoice", "a table is read through its record type"
            if not {"name", "parent"} & {f[0] for f in filters}:
                raise app.TenantError("LIST POS Invoice Item -> TimeoutError")      # no index: the same, for every line ever sold
            lines = [dict({"transaction_mode": "Sale"}, **ln, parent=s["name"], docstatus=s["docstatus"])
                     for s in self.sales for ln in s["items"]]
            return [{k: ln.get(k) for k in fields} for ln in lines if asked(ln, filters)]    # only the fields asked for
        if doctype.endswith(" Issue Line"):
            assert parent and parent.endswith(" Issue"), "a table is read through its record type"
            lines = [dict(ln, parent=n) for n, i in self.issues.items() for ln in i.get("lines") or []]
            return [{k: ln.get(k) for k in fields} for ln in lines if asked(ln, filters)]
        if doctype == "Retail Floor Place":
            names = next(v for f, op, v in filters if f == "name")
            return [{"name": n, "label": label} for n, label in self.places.items() if n in names]
        if doctype == "Retail Open Check":
            names = next(v for f, op, v in filters if f == "name")
            return [dict({k: c.get(k) for k in fields}, name=n) for n, c in self.open_checks.items() if n in names]
        if doctype == "POS Profile":
            return [{"name": "Café", "warehouse": STORE}]
        if doctype == "Item":
            if any(f == "default_bom" for f, _op, _v in filters):       # the whole menu, or a group and those under it
                under = next((v for f, op, v in filters if op == "descendants of (inclusive)"), None)
                return [{"name": n} for n, i in self.items.items() if i.get("default_bom") and asked(dict({"is_sales_item": 1, "disabled": 0}, **i), [f for f in filters if f[1] == "="])
                        and not i.get("disabled") and (not under or under in (i.get("item_group"), self.groups.get(i.get("item_group"))))]
            names = next((v for f, op, v in filters if f == "name"), list(self.items))
            return [dict(self.items[n], name=n) for n in names if n in self.items]
        if doctype == "BOM":
            names = next(v for f, op, v in filters if f == "name")
            return [{"name": n, "quantity": b["quantity"], "is_active": b.get("is_active"), "docstatus": b.get("docstatus")}
                    for n, b in self.boms.items() if n in names]
        if doctype == "BOM Item":
            assert parent == "BOM", "a table is read through its record type"
            names = next(v for f, op, v in filters if f == "parent")
            return [dict(r, parent=n) for n, b in self.boms.items() if n in names for r in b["items"]]
        if doctype.endswith(" Issue Sale"):
            assert parent and parent.endswith(" Issue"), "a table is read through its record type"
            names = next(v for f, op, v in filters if f == "parent")
            return [{k: dict(c, parent=n).get(k) for k in fields} for n, i in self.issues.items() if n in names
                    for c in i.get("checks") or []]
        if doctype.endswith(" Issue"):
            out = list(self.issues.values())
            if or_filters:          # [table, field, ">", 0]: an issue with a check row holding one
                out = [i for i in out if any(c.get(f) > v for _t, f, _op, v in or_filters for c in i.get("checks") or [])]
            for f, op, v in filters:
                out = [i for i in out if (i.get(f) in v if op == "in" else i.get(f) >= v if op == ">=" else
                                          (v[0] <= i.get(f) <= v[1]) if op == "between" else
                                          i.get(f) != v if op == "!=" else (i.get(f) or 0) > v if op == ">" else
                                          bool(i.get(f)) == (v == "set") if op == "is" else i.get(f) == v)]
            return [{k: i.get(k) for k in fields} for i in out]
        if doctype == "Stock Entry":
            out = list(self.entries.values())
            for f, op, v in filters:
                if op == "is":
                    out = [e for e in out if bool(e.get(f)) == (v == "set")]
                elif op == "between":
                    out = [e for e in out if v[0] <= e.get(f) <= v[1]]
                else:
                    out = [e for e in out if e.get(f) == v]
            return [{k: e.get(k) for k in fields} for e in out]
        if doctype == "Bin":
            names = next(v for f, op, v in filters if f == "item_code")
            return [{"item_code": n, "actual_qty": self.stock.get(n, 0)} for n in names if n in self.stock]
        if doctype == "Stock Ledger Entry":
            return copy.deepcopy(self.ledger)
        if doctype == "Stock Reconciliation":
            docs = [dict({"purpose": "Stock Reconciliation", "docstatus": 1, "company": CO}, name=n, items=[dict({"warehouse": STORE}, **r) for r in rows],
                         **dict(zip(("posting_date", "posting_time"), self.reco_at.get(n, ("2026-10-01", "09:00:00")))), **self.reco_as.get(n, {}))
                    for n, rows in self.recos.items()]
            if any(f.startswith("items.") for f in fields):
                return with_items(docs, fields, filters, "Stock Reconciliation Item")
            return [{k: d.get(k) for k in fields} for d in docs if asked(d, [f for f in filters if f[1] != "between"])]
        if doctype == "Stock Reconciliation Item":
            assert parent == "Stock Reconciliation"
            return [{k: r.get(k) for k in fields} for n, rows in self.recos.items() for r in (dict({"warehouse": STORE}, **x, parent=n) for x in rows) if asked(r, filters)]
        if doctype.endswith(" Settings"):
            return [copy.deepcopy(s) for s in self.settings.values()]
        raise app.TenantError("403", 403)

    def list(self, doctype, filters, fields):
        return self.rows(doctype, fields, filters)

    def rows_in(self, doctype, fields, field, names, filters=(), parent=None):
        return app.Tenant.rows_in(self, doctype, fields, field, names, filters, parent)

    def count(self, name, at, store=STORE, like=None, **shelf):
        """A Stock Manager's count (Stock Reconciliation): the books now read what is on the shelf. ``like``: a draft, say, which moves nothing."""
        self.reco_at[name] = at
        self.recos[name] = [{"item_code": k, "qty": v, "current_qty": self.stock.get(k, 0), "warehouse": store} for k, v in shelf.items()]
        self.reco_as[name] = like or {}
        if not like and store == STORE:
            self.stock.update(shelf)

    def _held(self, body) -> set:
        """The parts a row dated after ``body`` holds the quantity of: the site replays the two in order, so ``body`` moves nothing there."""
        at = (body.get("posting_date"), body.get("posting_time"))
        return {r["item_code"] for n, rows in self.recos.items() if at[0] and not self.reco_as.get(n) and self.reco_at.get(n, ("",)) > at for r in rows}

    # ── writes ──
    def create(self, doctype, body):
        self._gate(f"POST {doctype}")
        if doctype.endswith(" Allergen Check"):
            name = f"RBO-ALC-{next(self.n):05d}"
            self.checks[name] = dict(copy.deepcopy(body), name=name)
            return {"name": name}
        if doctype.endswith(" Issue"):
            name = f"RBO-ISS-{next(self.n):05d}"
            self.issues[name] = dict(copy.deepcopy(body), name=name, stock_entry=None)
            return {"name": name}
        if doctype == "Stock Entry":
            if self.refuse_entry:
                raise app.TenantError("POST Stock Entry -> HTTP 417", 417, self.refuse_entry[0], self.refuse_entry[1])
            need = {r["item_code"]: r["qty"] for r in body["items"]}
            short = [k for k, v in need.items() if self.stock.get(k, 0) + 1e-9 < v]
            if short:
                raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "NegativeStockError",
                                      f"{short[0]} needed in {body['from_warehouse']}")
            if not body["items"]:
                raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "ValidationError", "Items are required")
            for k, v in need.items():
                self.stock[k] -= 0 if k in self._held(body) else v
            name = f"MAT-STE-{next(self.n):05d}"
            self.entries[name] = dict(copy.deepcopy(body), name=name, docstatus=1)
            if self.lose_answer:            # booked, then the answer never came back
                self.lose_answer -= 1
                raise app.TenantError("POST Stock Entry -> TimeoutError")
            return {"name": name}
        raise app.TenantError("403", 403)

    def update(self, doctype, name, body):
        self._gate(f"PUT {doctype}")
        if doctype.endswith(" Settings"):
            s = self.settings[name]
            if self.stale_lock:             # another press stamped the record between our read and our write
                self.stale_lock -= 1
                s.update(run_started="", modified="2026-10-22 10:00:00.999999")
            if "modified" in body and body["modified"] != s["modified"]:
                raise app.TenantError("PUT -> HTTP 417", 417, "TimestampMismatchError")
            s.update({k: v for k, v in body.items() if k != "modified"})
            s["modified"] = f"2026-10-22 10:00:{next(self.n):02d}.000001"
            return copy.deepcopy(s)
        if doctype.endswith(" Allergen Check"):
            self.checks[name].update(copy.deepcopy(body))
            return copy.deepcopy(self.checks[name])
        if doctype.endswith(" Issue"):
            self.issues[name].update(body)
            return copy.deepcopy(self.issues[name])
        if doctype.endswith(" Food Cost"):
            f = self.foodcosts[name]
            if body.get("modified") and body["modified"] != f.get("modified"):
                raise app.TenantError("PUT -> HTTP 417", 417, "TimestampMismatchError")
            f.update({k: v for k, v in body.items() if k != "modified"})
            return copy.deepcopy(f)
        raise app.TenantError("403", 403)
