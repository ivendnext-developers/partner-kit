"""A stand-in for one retailer's record API, as S61's service uses it: the payout, the consignor's share, the items, the
till sales' and Desk invoices' lines and headers, the payouts' lines, and the payout lock. Reads honour the filters the
service sends (=, !=, in) and a table's ``parent``; a write carrying a stale ``modified`` is refused as the site does.
"""

from __future__ import annotations

import copy
import datetime
import json
import os

import consign

# 1.4.0: the payout's workflow as the manifest ships it, so a write that moves a payout's state is checked as the site
# checks it (``validate_workflow``): a step from the state before the save to the new one, allowed to a role the writer
# holds, whose condition holds on the payout AS IT WAS BEFORE the save
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json")) as _f:
    _WORKFLOW = json.load(_f)["workflows"][0]
APP_USER = "pp_csg@integration.example"          # the app's own user, as the install names it


TODAY = datetime.date.today().isoformat()     # a sale line is made when the test rings it


class Refused(Exception):
    pass


def _match(row: dict, flt) -> bool:
    f, op, v = flt[-3:]
    got = row.get(f)
    if op == "=":
        return got == v
    if op == "!=":
        return got != v
    if op == "in":
        return got in v
    if op == ">=":
        return got is not None and str(got) >= str(v)
    if op == "is":
        return (got in (None, "")) if v == "not set" else (got not in (None, ""))
    raise AssertionError(f"filter {op} not in the stand-in")


class FakeShop:
    def __init__(self):
        self.payouts: dict[str, dict] = {}
        self.consignors: dict[str, dict] = {}
        self.items: list[dict] = []
        self.lines = {"POS Invoice": [], "Sales Invoice": []}
        self.heads = {"POS Invoice": [], "Sales Invoice": []}
        self.rules = [{"name": "R1", "rule_name": consign.LOCK_RULE, "enabled": 1, "mode": "refuse"}]
        self.prices: list[dict] = []     # buying Item Prices: item_code, supplier, buying, uom, currency, price_list_rate, ...
        self.tax_rows: list[dict] = []   # v16 Item Wise Tax Detail: parent, parenttype, item_row, amount
        self.tax_v15: list[dict] = []    # the customers' release: parent, parenttype, item_wise_tax_detail (text)
        self.listed = False              # True: the site runs the listed 1.1 manifest (no terms or supplier)
        self.release = 16                # 15: no Item Wise Tax Detail record type (its read answers 404)
        self.writes: list[tuple[str, str, dict]] = []
        self.reads: list[tuple] = []
        self.refuse = None            # (status, kind) to raise on every call, as the site refusing the app's user
        self.default_company = "Shop Co"   # the site's default company, which a new payout takes when it names none
        self.user, self.roles = APP_USER, None     # who writes: the app's own user (its role, under any prefix), by default
        self.workflow = True               # False: a site whose steps have no condition (the listed 1.2.0)
        self.flow = copy.deepcopy(_WORKFLOW)       # 1.6.0: a retailer may change it (test_retailer_steps.py)
        self._t = 0

    def stamp(self) -> str:
        """A save's time: today's, each later than the last."""
        self._t += 1
        return f"{TODAY} 12:00:00.{self._t:06d}"

    # the records a test makes
    def payout(self, name, consignor="C1", company="Shop Co", up_to="2026-10-31", state=None, lines=(), **kw):
        self.payouts[name] = dict({"name": name, "consignor": consignor, "company": company, "up_to": up_to,
                                   "workflow_state": state or consign.DRAFT, "modified": self.stamp(),
                                   "lines": [dict(dict({"sale_row": str(r.get("sale_line", "")).split("/")[0]}, **r), parent=name)
                                             for r in lines], "currency": "USD"}, **kw)
        return self.payouts[name]

    def sale(self, typ, name, lines, company="Shop Co", day="2026-10-10", docstatus=1, is_return=0, consolidated=0,
             made=None, qty=1, conversion_rate=1, return_against=None, stock_qty=None, changed=None, mode=None, of=None, order=None):
        """``mode``: a till sale's ``transaction_mode`` (*Order*, *Delivery*, …; none: an ordinary sale). ``of``: ``{line: the
        sale's or the order's line it is of}`` (a return's, a hand-over's). ``order``: ``{line: its Sales Order's line}``."""
        self.heads[typ].append({"name": name, "docstatus": docstatus, "company": company, "posting_date": day,
                                "is_return": is_return, "is_consolidated": consolidated, "return_against": return_against,
                                "modified": TODAY + " 10:00:00",            # a cancel later rewrites it: today too
                                "conversion_rate": conversion_rate, "transaction_mode": mode or ("Sale" if typ == "POS Invoice" else None)})
        for i, (row, item, amount) in enumerate(lines):
            n = -qty if is_return else qty
            units = n if stock_qty is None else (-stock_qty if is_return else stock_qty)
            self.lines[typ].append({"name": row, "parent": name, "docstatus": docstatus, "item_code": item, "item_name": item.title(),
                                    "qty": n, "stock_qty": units, "base_net_amount": amount,
                                    "pos_invoice_item": (of or {}).get(row), "so_detail": (order or {}).get(row),
                                    "creation": (made or TODAY) + " 10:00:00",
                                    "modified": (changed or made or TODAY) + " 10:00:00"})

    # the record API
    def _tick(self):
        if self.refuse:
            from app import TenantError
            raise TenantError("refused", *self.refuse)

    def doc(self, doctype, name, timeout=None):
        self._tick()
        self.reads.append(("doc", doctype, name))
        if doctype != consign.PAYOUT or name not in self.payouts:
            from app import TenantError
            raise TenantError("not found", 404)
        # a record read on its own leaves its empty fields out, as the site does (a number is always sent)
        return {k: v for k, v in copy.deepcopy(self.payouts[name]).items() if v not in (None, "")}

    def rows(self, doctype, fields, filters, parent=None, timeout=None):
        self._tick()
        self.reads.append(("rows", doctype, tuple(fields), parent))
        if doctype == consign.CONSIGNOR:
            if self.listed and ("terms" in fields or "supplier" in fields):    # a site still on 1.1: no such field
                from app import TenantError
                raise TenantError("unknown field", 417, "DataError")
            src = [dict(v, name=k) for k, v in self.consignors.items()]
        elif doctype == "Item":
            src = self.items
        elif doctype in ("POS Invoice Item", "Sales Invoice Item"):
            assert parent == doctype[:-5], parent
            src = self.lines[doctype[:-5]]
        elif doctype in self.heads:
            src = self.heads[doctype]
            if any(len(f) == 4 for f in filters):        # a filter on the sale's lines: one row a line, as the site joins them
                assert all(f[0] == doctype + " Item" for f in filters if len(f) == 4), filters
                on = [f for f in filters if len(f) == 4]
                src = [dict(h, **{f"`tab{doctype} Item`.{k}": v for k, v in x.items()})
                       for h in src for x in self.lines[doctype] if x["parent"] == h["name"] and all(_match(x, f) for f in on)]
                filters = [f for f in filters if len(f) == 3]
        elif doctype == consign.LINE:
            assert parent == consign.PAYOUT
            src = [r for p in self.payouts.values() for r in p["lines"]]
        elif doctype == consign.PAYOUT:
            src = list(self.payouts.values())
        elif doctype == "PP CSG Payout Line" or doctype == consign.LINE:
            src = [r for p in self.payouts.values() for r in p["lines"]]
        elif doctype == "Retail Save Rule":
            src = self.rules
        elif doctype == "Item Price":
            src = self.prices
        elif doctype == "Item Wise Tax Detail":
            if self.release == 15:
                from app import TenantError
                raise TenantError("no such record type", 404)
            src = [r for r in self.tax_rows if r.get("parenttype") == parent]
        elif doctype == "Sales Taxes and Charges":
            if self.release != 15:              # v16 has no item_wise_tax_detail field: the site refuses the read
                from app import TenantError
                raise TenantError("unknown field", 417, "DataError")
            src = [r for r in self.tax_v15 if r.get("parenttype") == parent]
        else:
            raise AssertionError(doctype)
        out = [r for r in src if all(_match(r, f) for f in filters)]
        if fields == ["*"]:                     # the parent's own fields, never a table's rows
            return [{k: v for k, v in r.items() if not isinstance(v, list)} for r in copy.deepcopy(out)]
        return [{k.split(" as ")[-1]: r.get(k.split(" as ")[0]) for k in fields} for r in copy.deepcopy(out)]

    def insert(self, doctype, body):
        """A new payout, as the site makes one: named by its series, the default company when it names none."""
        self._tick()
        assert doctype == consign.PAYOUT, doctype
        company = body.get("company") or self.default_company
        if not company:
            from app import TenantError
            raise TenantError("mandatory", 417, "MandatoryError")
        name = f"CSG-P-{len(self.payouts) + 100:05d}"
        self.writes.append(("insert", name, copy.deepcopy(body)))
        return copy.deepcopy(self.payout(name, consignor=body["consignor"], company=company, up_to=body["up_to"],
                                         owner=self.user, creation=self.stamp()))

    def update(self, doctype, name, body):
        self._tick()
        if doctype == consign.CONSIGNOR:
            self.writes.append((doctype, name, copy.deepcopy(body)))
            self.consignors[name].update(body)
            return dict(self.consignors[name], name=name)
        p = self.payouts[name]
        if "modified" in body and body["modified"] != p["modified"]:   # the site checks only a sent one
            from app import TenantError
            raise TenantError("stale", 417, "TimestampMismatchError")
        body = {k: v for k, v in body.items() if k != "modified"}
        if "workflow_state" in body and body["workflow_state"] != p.get("workflow_state"):
            if not self.steps(p, self.roles or {consign.PREFIX + " Integration"}, to=body["workflow_state"]):
                from app import TenantError
                raise TenantError("Workflow State transition not allowed", 417, "WorkflowPermissionError")
        self.writes.append((doctype, name, copy.deepcopy(body)))
        if "lines" in body:
            body["lines"] = [dict(r, parent=name) for r in body["lines"]]
        p.update(body)
        p["modified"], p["modified_by"] = self.stamp(), self.user
        return copy.deepcopy(p)

    def steps(self, p: dict, roles, to: str | None = None) -> list[str]:
        """The workflow's steps from the payout's state that ``roles`` may take, as the site lists them (Desk's
        Actions, ``get_transitions``): allowed to one of the roles, and the condition true on the payout as it is."""
        here = p.get("workflow_state") or consign.DRAFT

        class Doc(dict):
            __getattr__ = dict.get

        out = []
        for t in self.flow["transitions"]:
            n = {k: (v.replace("PP CSG", consign.PREFIX) if isinstance(v, str) else v) for k, v in t.items()}
            if n["state"] != here or n["allowed"] not in roles or (to and n["next_state"] != to):
                continue
            if self.workflow and n.get("condition") and not eval(n["condition"], {"__builtins__": {}},  # noqa: S307
                                                                {"doc": Doc(copy.deepcopy(p))}):
                continue
            out.append(n["action"])
        return out
