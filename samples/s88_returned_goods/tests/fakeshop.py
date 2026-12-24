"""A stand-in for the retailer's site: it knows only the fields the service may ask for (another name answers 417, as the site does), joins a
record to its table's rows, leaves empty fields out of a record read on its own, refuses a save made on an older copy, a second record of
one name, and a step the workflow does not have. Around it, what a store does: ``came_back`` (a return at the till, posted into the returns
store), ``submit``, ``cancel``, ``delete`` and ``lower`` a draft, ``by_hand`` (stock moved with no sheet), ``person`` (a save in Desk)."""

import copy
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import rgc  # noqa: E402

MANIFEST = json.load(open(os.path.join(os.path.dirname(HERE), "manifest.json"), encoding="utf-8"))
APP_USER, MAIN, BACK, FIX, OUTBOUND, CO = "app@integration.example", "Main - DR", "Returns - DR", "Repairs - DR", "Supplier returns - DR", "Demo Retail"
LINE = {"name", "parent", "parenttype", "docstatus", "creation", "idx", "item_code", "warehouse", "serial_no", "batch_no", "serial_and_batch_bundle"}
KNOWN = {
    "POS Profile": {"name", "warehouse", "disabled", "custom_mpos_return_warehouse", "custom_mpos_returns_not_for_sale"},
    "Warehouse": {"name", "warehouse_name", "company", "is_group", "disabled", "is_rejected_warehouse"},
    "Bin": {"item_code", "warehouse", "actual_qty"},
    "Item": {"name", "item_name", "stock_uom", "has_serial_no", "has_batch_no", "custom_mpos_returnable_container"},
    "Serial No": {"name", "item_code", "batch_no", "warehouse"},
    "Batch": {"name", "item", "expiry_date", "disabled"},
    "POS Invoice": {"name", "posting_date", "pos_profile", "consolidated_invoice", "custom_consolidated_credit_note", "custom_reasons"},
    "POS Invoice Item": LINE | {"stock_qty", "transaction_mode", "pos_invoice_item", "custom_is_fulfillment_delivered"},
    "Packed Item": LINE | {"qty", "parent_detail_docname"},
    "Item Reason Code": {"reason_code", "reason_type", "item_row_reference"},
    "Reason Code Master": {"name", "description", "reason_type"},
    "Serial and Batch Bundle": {"name", "entries"}, "Serial and Batch Entry": {"serial_no", "batch_no", "qty"},
    "Stock Entry": {"name", "owner", "docstatus", "creation", "stock_entry_type", "items", "pp_rgc_sheet"},
    "Stock Entry Detail": {"item_code", "transfer_qty", "s_warehouse", "t_warehouse", "serial_no", "batch_no", "serial_and_batch_bundle"},
}
TABLES = {("POS Invoice", "custom_reasons"): "Item Reason Code", ("Serial and Batch Bundle", "entries"): "Serial and Batch Entry", ("Stock Entry", "items"): "Stock Entry Detail",
          (rgc.SHEET, "pieces"): rgc.PIECE}
FROM_27 = {"custom_mpos_returns_not_for_sale", "custom_mpos_returnable_container"}


class Shop:
    def __init__(self, release=27):
        self.release, self.tick, self.n, self.made = release, 0, 0, 0
        self.t = {k: [] for k in KNOWN if k not in TABLES.values()}
        self.t[rgc.SHEET] = []
        self.known = {**KNOWN, **{d["name"]: {"name", "creation", "modified", "modified_by", "workflow_state", *(f["fieldname"] for f in d["fields"])} for d in MANIFEST["doctypes"]}}
        for n, name, more in ((MAIN, "Main store", {}), (BACK, "Returns", {}), (FIX, "Repairs", {}), (OUTBOUND, "Supplier returns", {"is_rejected_warehouse": 1}), ("All - DR", "All", {"is_group": 1}),
                              ("Closed - DR", "Closed", {"disabled": 1}), ("Other - OC", "Other", {"company": "Other Co"})):
            self.t["Warehouse"].append({"name": n, "warehouse_name": name, "company": CO, "is_group": 0, "disabled": 0, "is_rejected_warehouse": 0, **more})
        self.till("Main-1", MAIN, BACK, tick=1)
        self.t["Reason Code Master"] = [{"name": n, "description": w, "reason_type": "Sale Return"} for n, w in (("SIZE", "Wrong size"), ("FAULT", "Does not work"))]
        self.settings = {"System Settings": {"time_zone": "America/New_York"}, "Stock Settings": {}, "Retail Setting": {}}
        self.flow = copy.deepcopy(MANIFEST["workflows"][0]["transitions"])
        self.calls, self.fail, self.before = [], None, None

    # ---- what the retailer has ----
    def till(self, name, store, returns=None, tick=0, disabled=0):
        self.t["POS Profile"].append({"name": name, "warehouse": store, "disabled": disabled, "custom_mpos_return_warehouse": returns, "custom_mpos_returns_not_for_sale": tick})

    def item(self, code, name=None, serial=0, lot=0, uom="Nos", container=0):
        if not any(i["name"] == code for i in self.t["Item"]):
            self.t["Item"].append({"name": code, "item_name": name or code.title(), "stock_uom": uom, "has_serial_no": serial, "has_batch_no": lot, "custom_mpos_returnable_container": container})
        return next(i for i in self.t["Item"] if i["name"] == code)

    def lot(self, name, expiry=None, disabled=0):
        self.t["Batch"].append({"name": name, "expiry_date": expiry, "disabled": disabled})

    def stock(self, item, qty, store=BACK, serial=None, lot=None):
        """``qty`` more (or less) of ``item`` in ``store``."""
        self.item(item, serial=int(bool(serial)), lot=int(bool(lot)))
        for x in self.t["Batch"]:
            if x["name"] == lot:
                x["item"] = item
        b = next((b for b in self.t["Bin"] if (b["item_code"], b["warehouse"], b.get("lot")) == (item, store, lot)), None)
        if not b:
            b = {"item_code": item, "warehouse": store, "actual_qty": 0, "lot": lot}
            self.t["Bin"].append(b)
        b["actual_qty"] = rgc.num(b["actual_qty"] + qty)
        for s in rgc.serials(serial):
            have = next((x for x in self.t["Serial No"] if x["name"] == s), None)
            if not have:
                have = {"name": s, "item_code": item, "batch_no": lot}
                self.t["Serial No"].append(have)
            have["warehouse"] = store if qty > 0 else None

    def by_hand(self, item, qty, to=MAIN, serial=None, lot=None):
        self.stock(item, -qty, BACK, serial, lot)
        self.stock(item, qty, to, serial, lot)

    def came_back(self, *lines, mode="Sale Return", on="2026-12-23", reason=None, posted="credit", till="Main-1", stock=True, handed=None):
        """One return at the till. A line is (item, qty) or a dict; ``reason``: one code, or for an Item Return one a line."""
        self.n += 1
        sale = f"R-{self.n:03d}"
        self.t["POS Invoice"].append({"name": sale, "posting_date": on, "pos_profile": till, "consolidated_invoice": "SI-1" if posted == "sale" else None,
                                      "custom_consolidated_credit_note": "CN-1" if posted == "credit" else None, "custom_reasons": []})
        for i, x in enumerate(lines):
            x = dict(zip(("item", "qty"), x)) if isinstance(x, tuple) else x
            origin = None
            if handed is not None:
                origin = f"{sale}-of-{i}"
                self.t["POS Invoice Item"].append({"name": origin, "parent": "S-1", "idx": 1, "item_code": x["item"], "transaction_mode": "FulFillment", "custom_is_fulfillment_delivered": int(handed), "docstatus": 1})
            row = {"name": f"{sale}-{i}", "parent": sale, "parenttype": "POS Invoice", "docstatus": 1, "creation": f"{on} 12:00:00", "idx": i + 1, "item_code": x["item"], "warehouse": BACK, "transaction_mode": mode,
                   "stock_qty": -x["qty"], "serial_no": x.get("serial"), "batch_no": x.get("lot"), "serial_and_batch_bundle": None, "pos_invoice_item": origin}
            if x.get("bundle"):
                self.t["Serial and Batch Bundle"].append({"name": f"B-{sale}-{i}", "entries": x["bundle"]})
                row.update(serial_no=None, batch_no=None, serial_and_batch_bundle=f"B-{sale}-{i}")
            self.t["POS Invoice Item"].append(row)
            for j, p in enumerate(x.get("parts") or []):
                self.t["Packed Item"].append({**row, "name": f"{sale}-{i}-p{j}", "item_code": p["item"], "qty": -p["qty"], "serial_no": p.get("serial"), "warehouse": MAIN, "parent_detail_docname": row["name"]})
                if stock:
                    self.stock(p["item"], p["qty"], serial=p.get("serial"))
            if stock and not x.get("parts"):
                self.stock(x["item"], x["qty"], serial=x.get("serial"), lot=x.get("lot"))
            if reason:
                code = reason if isinstance(reason, str) else reason[i]
                if mode == "Item Return" or i == 0:
                    self.t["POS Invoice"][-1]["custom_reasons"].append({"reason_type": mode, "reason_code": code, "item_row_reference": i if mode == "Item Return" else 0})
        return sale

    def entry(self, name):
        return next(e for e in self.t["Stock Entry"] if e["name"] == name)

    def drafts(self, state=0):
        return [e for e in self.t["Stock Entry"] if e["docstatus"] == state]

    def submit(self, *names):
        for e in [self.entry(n) for n in names] or self.drafts():
            e["docstatus"] = 1
            self._moves(e, 1)

    def cancel(self, name):
        self.entry(name)["docstatus"] = 2
        self._moves(self.entry(name), -1)

    def _moves(self, e, way):
        for r in e["items"]:
            for store, n in ((r["s_warehouse"], -way), (r.get("t_warehouse"), way)):
                if store:
                    self.stock(r["item_code"], n * r["transfer_qty"], store, None, r.get("batch_no"))
            for s in rgc.serials(r.get("serial_no")):
                next(x for x in self.t["Serial No"] if x["name"] == s)["warehouse"] = r.get("t_warehouse") if way > 0 else r["s_warehouse"]

    def amend(self, name):
        e = {**copy.deepcopy(self.entry(name)), "name": f"{name}-1", "docstatus": 0}
        self.t["Stock Entry"].append(e)
        return e

    def delete(self, name):
        self.t["Stock Entry"].remove(self.entry(name))

    # ---- the record API ----
    def _now(self):
        self.tick += 1
        return f"2027-01-01 00:00:00.{self.tick:06d}"

    def _called(self, *what):
        self.calls.append(what)
        if self.fail:
            self.fail(what)

    def _field(self, doctype, f):
        if f not in self.known[doctype] or (self.release < 27 and f in FROM_27):
            raise app.TenantError(f"unknown field {doctype}.{f}", 417, "DataError")

    @staticmethod
    def _fits(row, op, f, v):
        x = row.get(f)
        if op == "is":
            return (x not in (None, "")) == (v == "set")
        if op == "like":
            return v.strip("%") in (x or "")
        if op == "in":
            return x in v
        if op == "!=":
            return (x or "") != v
        if x is None:
            x = 0 if isinstance(v, (int, float)) else ""
        return {"=": x == v, ">": x > v, ">=": x >= v, "<": x < v}[op]

    def rows(self, doctype, fields, filters, timeout=None, parent="", order_by="", limit=0):
        self._called("rows", doctype, json.dumps([fields, filters]))
        assert len(json.dumps([fields, filters])) < 4000, "the site refuses a longer address"
        kids = {t: (f, c) for (d, f), c in TABLES.items() for t in (f, c) if d == doctype}
        want, table = [], None
        for f in fields:
            path, _, alias = f.partition(" as ")
            head, _, tail = path.partition(".")
            if tail:
                table = kids[head]
            self._field(table[1] if tail else doctype, tail or path)
            want.append((bool(tail), tail or path, alias or path))
        mine = [f for f in filters if len(f) == 3]
        theirs = [f[1:] for f in filters if len(f) == 4]
        for f in filters:
            table = table or (kids[f[0]] if len(f) == 4 else None)
            self._field(f[0] if len(f) == 4 else doctype, f[-3])
        out = []
        for r in self.t[doctype]:
            if all(self._fits(r, op, f, v) for f, op, v in mine):
                for c in (r.get(table[0]) or ([] if theirs else [{}])) if table else [{}]:
                    if all(self._fits(c, op, f, v) for f, op, v in theirs):
                        out.append((r, c))
        if order_by:
            f, _, way = order_by.partition(" ")
            out.sort(key=lambda x: (x[0].get(f) is not None, x[0].get(f)), reverse=way == "desc")
        return [{alias: (c if tail else r).get(f) for tail, f, alias in want} for r, c in out][:limit or None]

    def lots(self, store, timeout=None):
        self._called("lots", store)
        return [{"batch_no": b["lot"], "warehouse": store, "qty": b["actual_qty"]} for b in self.t["Bin"] if b["warehouse"] == store and b.get("lot")]

    def sheet(self, name):
        return next(s for s in self.t[rgc.SHEET] if s["name"] == name)

    def doc(self, doctype, name, timeout=None):
        self._called("doc", doctype, name)
        if doctype in self.settings:
            return dict(self.settings[doctype])
        assert doctype == rgc.SHEET, f"{doctype} opened whole"
        got = next((s for s in self.t[rgc.SHEET] if s["name"] == name), None)
        if not got:
            raise app.TenantError("not found", 404, "DoesNotExistError")
        out = {k: v for k, v in copy.deepcopy(got).items() if v not in (None, "")}
        out["pieces"] = [{k: v for k, v in p.items() if v not in (None, "")} for p in out.get("pieces") or []]
        return out

    def _pieces(self, rows):
        for i, r in enumerate(rows, 1):
            for f in r:
                self._field(rgc.PIECE, f) if f not in ("name", "idx") else None
            self.made += 0 if r.get("name") else 1
            r.update(name=r.get("name") or f"piece-{self.made}", idx=i)
            r.setdefault("settled", 0)
        return rows

    def insert(self, doctype, body, timeout=None):
        self._called("insert", doctype, json.dumps(body))
        body = copy.deepcopy(body)
        if doctype == "Stock Entry":
            name = f"STE-{len([c for c in self.calls if c[:2] == ('insert', 'Stock Entry')]):03d}"
            for r in body["items"]:
                r["transfer_qty"] = r["qty"] * r["conversion_factor"]
            self.t["Stock Entry"].append({**body, "name": name, "owner": APP_USER, "docstatus": 0, "creation": self._now()})
            return {"name": name, "docstatus": 0, "total_outgoing_value": 41.5}
        name = f"{body['store']} {body['sheet_number']}"
        if any(s["name"] == name for s in self.t[rgc.SHEET]):
            raise app.TenantError("duplicate", 409, "DuplicateEntryError")
        self.t[rgc.SHEET].append({**body, "name": name, "workflow_state": rgc.OPEN, "creation": self._now(), "modified": self._now(), "modified_by": APP_USER, "pieces": self._pieces(body["pieces"])})
        return self.doc(doctype, name)

    def update(self, doctype, name, body, timeout=None, user=APP_USER, roles=(rgc.INTEGRATION,)):
        self._called("update", doctype, name, json.dumps(sorted(body)))
        if self.before:                                     # someone saves in the same second
            f, self.before = self.before, None
            f()
        rec, body = self.sheet(name), copy.deepcopy(body)
        if body.pop("modified", rec["modified"]) != rec["modified"]:
            raise app.TenantError("stale", 417, "TimestampMismatchError")
        to = body.get("workflow_state", rec["workflow_state"])
        if to != rec["workflow_state"] and not any(self._allows(s, rec, to, roles) for s in self.flow):
            raise app.TenantError("no step", 417, "WorkflowPermissionError")
        if "pieces" in body:
            body["pieces"] = self._pieces(body["pieces"])
        for f in body:
            self._field(rgc.SHEET, f)
        rec.update(body, modified=self._now(), modified_by=user)
        return self.doc(doctype, name)

    @staticmethod
    def _allows(s, rec, to, roles):
        return (s["state"], s["next_state"]) == (rec["workflow_state"], to) and s["allowed"] in roles and (
            not s.get("condition") or (rec.get("checked_move") == rgc.MOVE and rec["modified_by"].endswith("@integration.example")))

    # ---- a person in Desk ----
    def person(self, name, *rows, user="mia@shop.example"):
        """A save of the sheet with ``rows``: (which row, by its item or serial number, or its number; what is typed)."""
        pieces = self.doc(rgc.SHEET, name)["pieces"]
        for which, typed in rows:
            p = next(p for p in pieces if which in (p["idx"], p["item"], p.get("serial_no"), p.get("lot")) and not p.get("outcome"))
            p.update(typed)
        self.update(rgc.SHEET, name, {"pieces": pieces}, user=user)

    def step(self, name, to, *roles):
        self.update(rgc.SHEET, name, {"workflow_state": to}, user="boss@shop.example", roles=roles)


class Clock:
    """The service's clock and the site's: they move only when told."""

    def __init__(self, at="2026-12-24T10:00:00-05:00"):
        self.at = datetime.datetime.fromisoformat(at).timestamp()

    def __call__(self):
        return self.at

    def on(self, **kw):
        self.at += datetime.timedelta(**kw).total_seconds()
