"""A stand-in for one retailer's record API, as S65's service uses it: the store's POS Profiles, its till days and
closes with their rows, the cash-out reasons, the methods and their notes and coins, the till's spot counts, the store,
and the cash office's own records. Reads honour the filters the service sends (=, !=, <, in, is), a table's ``parent``,
``order_by`` on one field and ``limit``; a record read leaves its empty fields out, and a list read that names a field
the site ``lacks`` answers 417, as the site does; a write carrying a stale ``modified`` is refused as the site does, and an
insert into a workflow state the app's role has no step to is refused.
"""

from __future__ import annotations

import copy

import cof


def _match(row: dict, flt) -> bool:
    f, op, v = flt[-3:]
    got = row.get(f)
    if op == "=":
        return got == v
    if op == "!=":
        return got != v
    if op == ">":
        return got is not None and str(got) > str(v)
    if op == "<":
        return got is not None and str(got) < str(v)
    if op == ">=":
        return got is not None and str(got) >= str(v)
    if op == "<=":
        return got is not None and str(got) <= str(v)
    if op == "in":
        return got in v
    if op == "is":
        return bool(got) == (v == "set")
    raise AssertionError(f"filter {op} not in the stand-in")


class FakeShop:
    def __init__(self, store="Westlands - QS"):
        self.store = store
        self.profiles = [{"name": "Till 1", "warehouse": store, "currency": "KES"},
                         {"name": "Till 2", "warehouse": store, "currency": "KES"},
                         {"name": "Other till", "warehouse": "Other - QS", "currency": "KES"}]
        self.warehouses = [{"name": store, "company": "Quick Shop", "pp_cof_treasury_above": 500.0},
                           {"name": "Other - QS", "company": "Quick Shop", "pp_cof_treasury_above": 0}]
        self.reasons = [{"name": "PICKUP", "reason_type": "Cash Out", "pp_cof_pickup": 1},
                        {"name": "SUPPLIER", "reason_type": "Cash Out", "pp_cof_pickup": 0}]
        self.modes = [{"name": "Cash", "type": "Cash", "custom_counted": 1}, {"name": "M-Pesa", "type": "Custom", "custom_counted": 1},
                      {"name": "Card", "type": "Credit Card", "custom_counted": 1}]
        self.denoms = [{"parent": "Cash", "code": c, "description": f"KES {v:g}", "value": v}
                       for c, v in (("K1000", 1000.0), ("K500", 500.0), ("K200", 200.0), ("K100", 100.0),
                                    ("K50", 50.0), ("K20", 20.0), ("K10", 10.0), ("K5", 5.0), ("K1", 1.0))]
        self.openings, self.opening_rows, self.moves = [], [], []
        self.closes, self.close_rows, self.spot = [], [], []
        self.defaults = [{"parent": p, "mode_of_payment": "Cash", "default": 1} for p in ("Till 1", "Till 2", "Other till")]
        self.expenses: list[dict] = []          # 0.2: the till's store expenses, one row a line
        self.own: dict[str, dict[str, dict]] = {}       # the cash office's records: {doctype: {name: record}}
        self.writes: list[tuple[str, str, dict]] = []
        self.inserts: list[tuple[str, dict]] = []
        self.reads: list[tuple] = []
        self.lacks: set[str] = set()  # the fields a site not yet updated does not have
        self.refuse = None            # (status, kind) to raise on every call, as the site refusing the app's user
        self._t = 0
        self._n = 0

    # ── the records a test makes ──
    def till_day(self, name, profile, day="2026-12-09", float_=5000.0, moves=(), close=None, docstatus=1, team=None):
        """A till day: its opening (float in cash), its cash movements [(type, reason, amount)], and its close
        {method: (expected, counted)} when it closed."""
        self.openings.append({"name": name, "pos_profile": profile, "posting_date": day, "docstatus": docstatus,
                              "custom_active_pos_terminal": f"{profile}-T", "custom_team": team})
        self.opening_rows.append({"parent": name, "mode_of_payment": "Cash", "opening_amount": float_})
        for i, (typ, reason, amount) in enumerate(moves):
            self.moves.append({"name": f"{name}-m{i}", "parent": name, "transaction_type": typ,
                               "reason_code": reason, "amount": amount})
        if close is not None:
            self.shut(name, f"{name}-CL", profile, day, close, docstatus)

    def shut(self, name, c, profile, day, close, docstatus=1):
        """The close ``c`` of the till day ``name``; a row's third figure says whether it was marked counted, its fourth
        the row's currency."""
        self.closes.append({"name": c, "pos_profile": profile, "posting_date": day, "docstatus": docstatus,
                            "custom_pos_terminal": f"{profile}-T", "user": f"cashier-{profile[-1]}@shop.example",
                            "pos_opening_entry": name})
        for mode, (exp, got, *more) in close.items():
            self.close_rows.append({"parent": c, "mode_of_payment": mode, "expected_amount": exp, "closing_amount": got,
                                    "difference": round(got - exp, 3), "custom_is_counted": more[0] if more else 1,
                                    "custom_currency": more[1] if more[1:] else "KES"})

    def record(self, doctype, name, **fields):
        rec = dict({"name": name, "modified": f"m-{name}-0"}, **fields)
        self.own.setdefault(doctype, {})[name] = rec
        return rec

    def safe_day(self, name="SAFE-1", day="2026-12-09", state=None, **kw):
        return self.record(cof.SAFE, name, store=kw.pop("store", self.store), date=day,
                           workflow_state=state or cof.S_OPEN, lines=kw.pop("lines", []), **kw)

    # ── the record API ──
    def _tick(self):
        if self.refuse:
            from app import TenantError
            raise TenantError("refused", *self.refuse)

    def doc(self, doctype, name, timeout=None):
        self._tick()
        self.reads.append(("doc", doctype, name))
        rec = self.own.get(doctype, {}).get(name)
        if rec is None:
            from app import TenantError
            raise TenantError("not found", 404)
        return {k: v for k, v in copy.deepcopy(rec).items() if v is not None}

    def _source(self, doctype, parent):
        if doctype == "POS Profile":
            return self.profiles
        if doctype == "Warehouse":
            return self.warehouses
        if doctype == "Reason Code Master":
            return self.reasons
        if doctype == "Mode of Payment":
            return self.modes
        if doctype == "POS Opening Entry":
            return self.openings
        if doctype == "POS Closing Entry":
            return self.closes
        if doctype == "POS Opening Entry Detail":
            assert parent == "POS Opening Entry", parent
            return self.opening_rows
        if doctype == "Cash In Out":
            assert parent == "POS Opening Entry", parent
            return self.moves
        if doctype == "POS Closing Entry Detail":
            assert parent == "POS Closing Entry", parent
            return self.close_rows
        if doctype == "Currency Denomination":
            assert parent == "Mode of Payment", parent
            return self.denoms
        if doctype == "Retail Drawer Spot Count":
            return self.spot
        if doctype == "POS Payment Method":
            assert parent == "POS Profile", parent
            return self.defaults
        if doctype == "Store Expense":
            return self.expenses
        if doctype == cof.SLINE:
            assert parent == cof.SAFE, parent
            return [dict(r, parent=n) for n, d in self.own.get(cof.SAFE, {}).items() for r in d.get("lines") or []]
        if doctype in self.own or doctype in (cof.SAFE, cof.BANK, cof.REV, cof.AUDIT):
            return list(self.own.get(doctype, {}).values())
        raise AssertionError(doctype)

    def rows(self, doctype, fields, filters, parent=None, order_by=None, limit=0, timeout=None):
        self._tick()
        self.reads.append(("rows", doctype, tuple(fields), parent))
        if self.lacks & ({*fields} | {f[-3] for f in filters}):
            from app import TenantError
            raise TenantError("no such field", 417, "DataError")
        source = self._source(doctype, parent)
        if doctype == cof.SAFE and any(f"`tab{cof.SLINE}`" in f for f in fields):       # a safe day's lines read through it
            source = [dict(r, **{k: d.get(k) for k in ("name", "store", "date")}) for d in source for r in d.get("lines") or []]
        out = [r for r in source if all(_match(r, f) for f in filters)]
        if order_by:
            field, _, way = order_by.partition(" ")
            out.sort(key=lambda r: str(r.get(field) or ""), reverse=way.strip() == "desc")
        if limit:
            out = out[:limit]
        if fields == ["*"]:
            return copy.deepcopy(out)
        keys = [f.split(" as ")[-1] for f in fields]          # a table's field read through its parent, by its alias
        return [{k: r.get(k) for k in keys} for r in copy.deepcopy(out)]

    def insert(self, doctype, body, timeout=None):
        self._tick()
        if doctype == cof.REV and body.get("workflow_state") not in (None, cof.R_OPEN):   # never straight into a later state
            from app import TenantError
            raise TenantError("no step", 417, "WorkflowPermissionError")
        self._n += 1
        name = f"VAR-{self._n:05d}"
        rec = dict(body, name=name, modified=f"m-{name}-0")
        rec.setdefault("workflow_state", cof.R_OPEN)
        self.own.setdefault(doctype, {})[name] = rec
        self.inserts.append((doctype, copy.deepcopy(body)))
        return copy.deepcopy(rec)

    def update(self, doctype, name, body, timeout=None):
        self._tick()
        p = self.own[doctype][name]
        if "modified" in body and body["modified"] != p["modified"]:   # the site checks only a sent one
            from app import TenantError
            raise TenantError("stale", 417, "TimestampMismatchError")
        body = {k: v for k, v in body.items() if k != "modified"}
        self.writes.append((doctype, name, copy.deepcopy(body)))
        self.calls = getattr(self, "calls", 0) + 1
        p.update(copy.deepcopy(body))
        self._t += 1
        p["modified"] = f"m-{name}-{self._t}"
        return copy.deepcopy(p)
