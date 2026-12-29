"""S40's stand-in shop: the record API the service reads and writes (lots, items, bundles and their lot rows, sales
documents, the app's own records), the v1 lot read, and calls signed exactly as the shop signs them (base64
HMAC-SHA256 of ``<timestamp>.<body>``, sorted-key compact JSON). Used by every test file."""

import base64
import copy
import datetime
import hashlib
import hmac
import json
import os
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import recall  # noqa: E402

NOW = datetime.datetime(2026, 10, 22, 6, 0, tzinfo=datetime.timezone.utc).timestamp()   # 09:00 in Nairobi
TODAY = datetime.date(2026, 10, 22)
SECRETS = {"block": "s40-block", "quarantine": "s40-quarantine", "worklist": "s40-worklist", "dispose": "s40-dispose",
           "receipt": "s40-receipt", "disposal": "s40-disposal", "count": "s40-count"}
DISP, FRONT, QUAR = "Dispensary - ICG", "Front - ICG", "Quarantine - ICG"
STAMP = "2026-10-20 10:00:00.000001"


def day(n: int) -> str:
    return (TODAY + datetime.timedelta(days=n)).isoformat()


def settings():
    return {"hours_from_utc": 3, "min_shelf_days": 180, "supplier_note_required": 1, "erp_users": "sap@shop\n",
            "near_expiry_days": 90, "quarantine_stores": QUAR + "\nQuarantine 2 - ICG",
            "class_1_start_hours": 24, "class_1_days": 14, "class_1_depth": "Consumer",
            "class_2_start_hours": 72, "class_2_days": 21, "class_2_depth": "Retail",
            "class_3_start_hours": 120, "class_3_days": 28, "class_3_depth": "Wholesale",
            "witness_rule": "Items with a listed schedule", "witness_schedules": "", "schedule_field": "pp_rxc_schedules"}


def lots():
    """AMOX-A recalled with stock in two stores and three sales; AMOX-B already disabled; AMOX-N no expiry; PARA-A near
    expiry; PARA-B fresh; TRAM-X expired; TRAM-A fresh."""
    return {"AMOX-A": {"item": "AMOX", "expiry_date": day(400), "manufacturing_date": day(-300), "disabled": 0, "batch_qty": 34},
            "AMOX-B": {"item": "AMOX", "expiry_date": day(500), "manufacturing_date": day(-200), "disabled": 1, "batch_qty": 0},
            "AMOX-N": {"item": "AMOX", "expiry_date": None, "manufacturing_date": day(-30), "disabled": 0, "batch_qty": 5},
            "PARA-A": {"item": "PARA", "expiry_date": day(30), "manufacturing_date": day(-700), "disabled": 0, "batch_qty": 20},
            "PARA-B": {"item": "PARA", "expiry_date": day(600), "manufacturing_date": day(-100), "disabled": 0, "batch_qty": 50},
            "TRAM-X": {"item": "TRAM", "expiry_date": day(-3), "manufacturing_date": day(-700), "disabled": 0, "batch_qty": 4},
            "TRAM-A": {"item": "TRAM", "expiry_date": day(300), "manufacturing_date": day(-60), "disabled": 0, "batch_qty": 10},
            "SOAP-N": {"item": "SOAP", "expiry_date": None, "manufacturing_date": None, "disabled": 0, "batch_qty": 9}}


WAREHOUSES = {DISP: "iStore", FRONT: "iStore", QUAR: "iStore", "Quarantine 2 - ICG": "Other Co"}


def items():
    return {"AMOX": {"has_expiry_date": 1, "has_batch_no": 1, "stock_uom": "Box", "shelf_life_in_days": 730, "item_group": "Prescription Medicines",
                     "pp_rxc_schedules": [{"schedule": "POM", "effective_from": day(-900)}]},
            "PARA": {"has_expiry_date": 1, "has_batch_no": 1, "shelf_life_in_days": 0, "item_group": "Over-the-Counter Medicines",
                     "pp_rxc_schedules": []},
            "TRAM": {"has_expiry_date": 1, "has_batch_no": 1, "shelf_life_in_days": 0, "item_group": "Controlled Medicines",
                     "pp_rxc_schedules": [{"schedule": "CD Schedule 2", "effective_from": day(-900)}]},
            "SOAP": {"has_expiry_date": 0, "shelf_life_in_days": 0, "item_group": "Toiletries", "pp_rxc_schedules": []}}


def groups():
    """The item groups as the site nests them (lft, rgt), with Pharmacy counter's own field on a group."""
    return {n: {"lft": l, "rgt": r, "pp_rxc_schedule": s} for n, l, r, s in (
        ("All Item Groups", 1, 20, None), ("Medicines", 2, 15, None), ("Prescription Medicines", 3, 4, None), ("Over-the-Counter Medicines", 5, 6, None),
        ("Controlled Medicines", 7, 14, None), ("Narcotics", 8, 11, None), ("Narcotic Tablets", 9, 10, None), ("Sleeping Tablets", 12, 13, None), ("Toiletries", 16, 17, None))}


def bundles():
    """The lot ledger. AMOX-A: 50 in; sold at the dispensary by a till sale whose day closed (its lot record now on the
    day's merged invoice, 3) and a Desk invoice (2), and by a till sale whose day is still open (its lot record on the POS
    sale, 3: it books no stock yet); 10 moved to the front store, 1 delivered there; a cancelled sale."""
    def b(name, vt, vn, wh, entries, **kw):
        return dict({"name": name, "voucher_type": vt, "voucher_no": vn, "warehouse": wh, "docstatus": 1,
                     "is_cancelled": 0, "entries": [{"batch_no": l, "qty": q} for l, q in entries]}, **kw)
    return [b("B1", "Purchase Receipt", "PR-1", DISP, [("AMOX-A", 50), ("AMOX-N", 5)]),
            b("B2", "POS Invoice", "POS-1", DISP, [("AMOX-A", -3)]),
            b("B3", "Sales Invoice", "SI-MERGED", DISP, [("AMOX-A", -3)]),
            b("B4", "Sales Invoice", "SI-2", DISP, [("AMOX-A", -2)]),
            b("B5", "Stock Entry", "STE-1", DISP, [("AMOX-A", -10)]),
            b("B6", "Stock Entry", "STE-1", FRONT, [("AMOX-A", 10)]),
            b("B7", "Delivery Note", "DN-1", FRONT, [("AMOX-A", -1)]),
            b("B8", "Sales Invoice", "SI-3", DISP, [("AMOX-A", -4)], docstatus=2, is_cancelled=1),
            b("B9", "Purchase Receipt", "PR-2", DISP, [("PARA-A", 20), ("PARA-B", 50)]),
            b("B10", "Purchase Receipt", "PR-3", DISP, [("TRAM-X", 4), ("TRAM-A", 10)]),
            b("B11", "Purchase Receipt", "PR-9", DISP, [("PARA-B", 6), ("PARA-A", 4)], docstatus=0)]


SALES_DOCS = {
    "POS Invoice": {"POS-1": {"customer": "CUST-1", "customer_name": "Amina Otieno", "posting_date": day(-5)}},
    "Sales Invoice": {"SI-MERGED": {"customer": "CUST-5", "customer_name": "Daniel Mutua", "posting_date": day(-6),
                                    "is_consolidated": 1},
                      "SI-2": {"customer": "CUST-2", "customer_name": "Brian Kamau", "posting_date": day(-2), "is_consolidated": 0},
                      "SI-3": {"customer": "CUST-3", "customer_name": "Cancelled Sale", "posting_date": day(-1), "is_consolidated": 0}},
    "Delivery Note": {"DN-1": {"customer": "CUST-4", "customer_name": "Westlands Clinic", "posting_date": day(-1)}}}


def _match(row: dict, flt, tree=None) -> bool:
    if len(flt) == 4:
        flt = flt[1:]
    f, op, v = flt
    x = row.get(f)
    if op == "=":
        return x == v
    if op == "!=":
        return x != v
    if op == "in":
        return x in v
    if op == "<=":
        return x is not None and x <= v
    if op == ">":
        return x is not None and x > v
    if op == "is":
        return (x in (None, "")) if v == "not set" else (x not in (None, ""))
    if op == "descendants of (inclusive)":      # the site works the names out from the tree, then compares them
        top = tree[v]
        return x in tree and top["lft"] <= tree[x]["lft"] and tree[x]["rgt"] <= top["rgt"]
    raise AssertionError(f"the stand-in does not know {op}")


class FakeTenant:
    def __init__(self, settings_=None, refuse=None, stale_lot=None, prefix="pp_rcl"):
        self.settings = settings() if settings_ is None else (None if settings_ is False else settings_)
        self.lots, self.items, self.bundles, self.sales = lots(), items(), bundles(), copy.deepcopy(SALES_DOCS)
        self.groups = groups()
        for v in self.lots.values():
            v["modified"] = STAMP
        self.own = {}                   # (record type, name) -> record
        self.refuse, self.stale_lot, self.p = refuse, stale_lot, prefix
        self.writes, self.reads = [], []
        self.entries = []               # submitted stock entries naming a disposal record: rows as the record API lists them
        self.lock_rule_on = True
        self.warehouses = dict(WAREHOUSES)
        self.parents = {}               # store -> its parent warehouse
        self.stock_entries = []         # what the record API was asked to make: (body, the shop's answer)
        self.refuse_transfer = None     # a store whose transfer the shop refuses
        self.fail_reblock = set()       # lots the shop will not let the app block again
        self.lock_rule_edit = {}
        self.prices = []                # Item Price rows, as the site holds them
        self.received = []              # the price rows that left the site
        self.item_answers = []          # what left the site of its items
        self.tables, self.columns = set(), {}       # item tables with no row anywhere · a table's own columns
        self.no_read = set()            # the record types whose *Read* the app's role has lost
        self.hidden = {}                # an item field the app's role may not read -> what a read of its columns does (404, or leaves them out)
        self.issue_check = None         # the shop's disposal check, run on the app's own issue before it books
        self.issue_times_out = False    # the issue books, but its answer never reaches the app
        self.negative_stock = False     # the shop allows negative stock: the engine then skips its lot check
        self.lacks = set()              # fields an earlier version's records do not have: the site ignores them in a write
        self.selling = None             # Selling Settings' default selling price list (None: the app may not read it)
        self.price_lists = {"Standard Selling": "KES", "Members": "KES", "Dollar list": "USD"}

    def put_own(self, kind: str, name: str, rec: dict):
        self.own[(f"{self.p.upper().replace('_', ' ')} {kind}", name)] = dict(rec, name=name, modified=STAMP)

    def get_own(self, kind: str, name: str) -> dict:
        return self.own[(f"{self.p.upper().replace('_', ' ')} {kind}", name)]

    def _gate(self, what):
        self.reads.append(what)
        if self.refuse or what[1] in self.no_read - {"Item"}:
            raise app.TenantError(f"-> HTTP {self.refuse or 403}", self.refuse or 403)

    def doc(self, doctype, name):
        self._gate(("doc", doctype, name))
        if doctype == "Selling Settings":
            if self.selling is None:
                raise app.TenantError("GET -> HTTP 403", 403, "PermissionError")
            return {"name": name, "selling_price_list": self.selling}
        if doctype == "Price List":
            return {"name": name, "currency": self.price_lists[name]}
        if doctype.endswith(" Settings"):
            if self.settings is None or name != "Default":
                raise app.TenantError("GET -> HTTP 404", 404)
            return dict(self.settings, name="Default")
        if doctype == "Item":
            if name not in self.items:
                raise app.TenantError("GET -> HTTP 404", 404)
            return {"name": name, **{k: copy.deepcopy(v) for k, v in self.items[name].items() if v is not None}}
        if (doctype, name) in self.own:         # a record read leaves empty fields out
            return {k: copy.deepcopy(v) for k, v in self.own[(doctype, name)].items() if v is not None}
        raise app.TenantError("GET -> HTTP 404", 404)

    def rows(self, doctype, fields, filters, most=0):
        self._gate(("rows", doctype, json.dumps(filters, sort_keys=True)))
        line = len("GET /api/resource/" + urllib.parse.quote(doctype) + "?" + urllib.parse.urlencode(
            {"fields": json.dumps(fields), "filters": json.dumps(filters), "limit_page_length": 0}) + " HTTP/1.1")
        assert line <= 4094, f"a site refuses a request line of {line} bytes"
        if doctype == "Batch":
            out = [dict(v, name=k) for k, v in self.lots.items()]
        elif doctype == "Item":
            out = self._item_rows([f for f in fields if f != "name"])
            for flt in filters:             # a filter may ask by a field that the answer does not show
                out = [r for r in out if _match({**self.items[r["name"]], "name": r["name"]}, flt, self.groups)]
            self.item_answers += out
            return copy.deepcopy(out)
        elif doctype == "Item Group":
            # every app may list the groups' names and ask by any field of theirs, but is shown the name alone; a field that is not there is refused
            if any(f != "name" and not any(f in g for g in self.groups.values()) for f, *_ in filters):
                raise app.TenantError("GET Item Group -> HTTP 417", 417, "DataError")
            return [{"name": n} for n, g in self.groups.items() if all(_match({**g, "name": n}, flt) for flt in filters)]
        elif doctype == "Serial and Batch Bundle":
            out = [dict({k: v for k, v in b.items() if k != "entries"}, **e) for b in self.bundles for e in b["entries"]]
        elif doctype in self.sales:
            out = [dict(v, name=k) for k, v in self.sales[doctype].items()]
        elif doctype == "Stock Entry":
            out = [dict(r) for r in self.entries]
        elif doctype == "Item Price":
            out = [dict(r) for r in self.prices]
        elif doctype == "Warehouse":
            out = [{"name": k, "company": v, "parent_warehouse": self.parents.get(k)} for k, v in self.warehouses.items()]
        elif doctype == "Retail Save Rule":
            P = self.p.upper().replace('_', ' ')
            out = [dict({"name": "r1", "rule_name": f"{P} disposal locked once the visit is recorded",
                         "enabled": 1 if self.lock_rule_on else 0, "mode": "refuse", "states": f"{P} Visit recorded",
                         "locked_fields": "store\nnotice\nreason\nlines\nofficer_name\nauthority\nofficer_id\nvisit_date\n"
                                          "signed_form\nattested_by\nmethod\nprior_notice_on", "bypass_roles": ""}, **self.lock_rule_edit)]
        elif doctype.endswith("Recall Notice") and any(len(f) == 4 for f in filters):
            out = [dict(lot) for (dt, _), r in self.own.items() if dt == doctype for lot in r.get("lots") or []]
        else:
            out = [copy.deepcopy(r) for (dt, _), r in self.own.items() if dt == doctype]
            if fields == ["*"]:         # a wildcard answers with the record's own fields, never its tables
                out = [{k: v for k, v in r.items() if not isinstance(v, list)} for r in out]
        for flt in filters:
            out = [r for r in out if _match(r, flt)]
        if fields != ["*"]:       # a list read answers with the fields it was asked for, no more
            out = [{f: r.get(f) for f in (x.split(".")[-1].strip("`") for x in fields)} for r in out]
        if doctype == "Item Price":
            self.received += out
        return copy.deepcopy(out)

    def _item_rows(self, fields):
        """A list read of items as release 26.12.0 answers the app's own user (measured): a field asked for that is a table is left
        out, and one that no item has is refused (417); a table's columns (``table.column``) come one row a table row, blank for an item with none; a column
        the table does not have, and ``x.column`` where ``x`` is no table, are refused (417)."""
        if "Item" in self.no_read:          # every app may list the items' names: no error, and nothing but the name
            return [{"name": name} for name in self.items]
        has = {f for v in self.items.values() for f in v} | {"has_expiry_date", "has_batch_no", "stock_uom", "variant_of", "item_group", f"{self.p}_min_shelf_days",
                                                             f"{self.p}_shelf_life_exempt"}
        tables = {f for v in self.items.values() for f, x in v.items() if isinstance(x, list)} | self.tables
        for f in self.hidden:
            if any(x.startswith(f + ".") for x in fields) and self.hidden[f]:
                raise app.TenantError("GET Item -> HTTP 404", 404, "DoesNotExistError")
        if any("." not in f and f not in has for f in fields):
            raise app.TenantError("GET Item -> HTTP 417", 417, "ValidationError")
        out = []
        for name, v in self.items.items():
            row = {"name": name, **{f: v.get(f) for f in fields if "." not in f and f in has and f not in tables}}
            deep = [f.split(".") for f in fields if "." in f]
            if any(t not in tables or c not in self.columns.get(t, ("schedule", "effective_from")) for t, c in deep):
                raise app.TenantError("GET Item -> HTTP 417", 417, "ValidationError")
            cols = [c for _, c in deep]
            row = {k: x for k, x in row.items() if k not in self.hidden}
            if any(t in self.hidden for t, _ in deep):
                cols = []
            for r in (v.get(deep[0][0]) if deep else None) or [{}]:
                out.append(dict(row, **{c: r.get(c) for c in cols}))
        return out

    def create(self, doctype, body, timeout=None):
        self._gate(("create", doctype))
        if doctype == "Stock Entry":
            return self._issue(body) if body.get("purpose") == "Material Issue" else self._transfer(body)
        if doctype.endswith("Recall Store Progress"):
            name = f"{body.get('notice')}--{body.get('store')}"
        elif doctype.endswith("Disposal Record") and "name" not in body:       # the shop names it DSP-#####
            name = f"DSP-{sum(1 for dt, _ in self.own if dt == doctype) + 1:05d}"
            body = dict(body, workflow_state=f"{self.p.upper().replace('_', ' ')} Draft")
        else:
            name = body["name"]
        if (doctype, name) in self.own:
            raise app.TenantError("POST -> HTTP 409", 409, "DuplicateEntryError")
        self.own[(doctype, name)] = dict(body, name=name, modified=STAMP)
        self.writes.append(("create", doctype, name, body))
        return self.own[(doctype, name)]

    def held(self, store, lot, own=True):
        """What a store holds of a lot. ``own``: by the stock ledger (a till document, a pick list and an invoice that moves
        no stock book nothing). Else by the shop's lot check, which counts every submitted lot row but a pick list's and
        the till's own hand-overs': it refuses to move more than that too (measured on our test bench)."""
        out = 0
        for b in self.bundles:
            doc = (self.sales.get(b["voucher_type"]) or {}).get(b["voucher_no"]) or {}
            if b["docstatus"] != 1 or b["is_cancelled"] or b["warehouse"] != store or b["voucher_type"] == "Pick List" \
                    or doc.get("transaction_mode") == "Delivery" \
                    or own and (b["voucher_type"] == "POS Invoice" or doc.get("update_stock") == 0):
                continue
            out += sum(e["qty"] for e in b["entries"] if e["batch_no"] == lot)
        return out

    def _transfer(self, body):
        """A submitted Material Transfer, as the shop books it: refused for a disabled lot (the shop's own lot fence) or
        for more than the store holds; else its bundle rows move the stock."""
        if any(r["s_warehouse"] == self.refuse_transfer for r in body["items"]):
            raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "ValidationError")
        assert body.get("docstatus") == 1 and body.get("purpose") == "Material Transfer"
        for row in body["items"]:
            lot = self.lots[row["batch_no"]]
            if lot["disabled"]:
                raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "ValidationError")
            if row["qty"] > min(self.held(row["s_warehouse"], row["batch_no"], own) for own in (False, True)) + 1e-9:
                raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "NegativeStockError")
        name = f"MAT-STE-{len(self.stock_entries) + 1:05d}"
        for i, row in enumerate(body["items"]):
            for wh, sign in ((row["s_warehouse"], -1), (row["t_warehouse"], 1)):
                self.bundles.append({"name": f"{name}-{i}-{sign}", "voucher_type": "Stock Entry", "voucher_no": name,
                                     "warehouse": wh, "docstatus": 1, "is_cancelled": 0,
                                     "entries": [{"batch_no": row["batch_no"], "qty": sign * row["qty"]}]})
        self.stock_entries.append((copy.deepcopy(body), name))
        self.writes.append(("create", "Stock Entry", name, body))
        return {"name": name, "docstatus": 1}

    def _issue(self, body):
        """A submitted Material Issue, as the shop books it: refused for a disabled lot (the shop's own lot fence), for
        more than the store holds, or by the shop's disposal check (``issue_check``: the app's own check, called as the
        shop calls it); else its bundle rows take the stock and the record API lists its lines."""
        name = f"MAT-STE-{len(self.stock_entries) + 1:05d}"
        if self.issue_check and self.issue_check(dict(body, name=name)) != "allow":
            raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "ValidationError")
        for row in body["items"]:
            if row.get("batch_no") and self.lots[row["batch_no"]]["disabled"]:
                raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "ValidationError")
            held = sum(e["qty"] for b in self.bundles if b["docstatus"] == 1 and not b["is_cancelled"]
                       and b["warehouse"] == row["s_warehouse"] and b["voucher_type"] not in ("POS Invoice", "Pick List")
                       for e in b["entries"] if e["batch_no"] == row.get("batch_no"))
            if row["qty"] > held + 1e-9 and not self.negative_stock:
                raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "NegativeStockError")
        key = f"{self.p}_disposal_record"
        for i, row in enumerate(body["items"]):
            self.bundles.append({"name": f"{name}-{i}", "voucher_type": "Stock Entry", "voucher_no": name,
                                 "warehouse": row["s_warehouse"], "docstatus": 1, "is_cancelled": 0,
                                 "entries": [{"batch_no": row.get("batch_no"), "qty": -row["qty"]}]})
            self.entries.append({"name": name, key: body.get(key), "docstatus": 1, "item_code": row["item_code"],
                                 "batch_no": row.get("batch_no"), "transfer_qty": row["qty"],
                                 "serial_and_batch_bundle": None})
        self.stock_entries.append((copy.deepcopy(body), name))
        self.writes.append(("create", "Stock Entry", name, body))
        if self.issue_times_out:
            raise app.TenantError("POST Stock Entry -> TimeoutError")
        return {"name": name, "docstatus": 1}

    def save(self, doctype, name, body):
        """A save that answers nothing (``bulk_update``)."""
        self._gate(("save", doctype, name))
        if doctype == "Batch":
            if body.get("disabled") == 1 and name in self.fail_reblock:
                raise app.TenantError("SAVE -> HTTP 417", 417, "ValidationError")
            if name == self.stale_lot or body.get("modified") != self.lots[name]["modified"]:
                raise app.TenantError("SAVE -> HTTP 417", 417, "TimestampMismatchError")
            self.lots[name].update({k: v for k, v in body.items() if k != "modified"})
            self.lots[name]["modified"] = "2026-10-22 09:00:00.000001"
        else:
            rec = self.own[(doctype, name)]
            if body.get("modified") != rec["modified"]:
                raise app.TenantError("SAVE -> HTTP 417", 417, "TimestampMismatchError")
            rec.update({k: v for k, v in body.items() if k != "modified" and k not in self.lacks})
            rec["modified"] = "2026-10-22 09:00:00.000002"
        self.writes.append(("save", doctype, name, body))

    def method(self, name, args):
        """``get_batch_qty``: the shop's own lot read — disabled lots left out, expired lots kept (``for_stock_levels``),
        draft and cancelled bundles and POS sales' own bundles never counted."""
        self._gate(("method", name, json.dumps(args, sort_keys=True)))
        assert name == "get_batch_qty" and args.get("for_stock_levels")
        tot = {}
        for b in self.bundles:
            if b["docstatus"] != 1 or b["voucher_type"] in ("POS Invoice", "Pick List"):
                continue
            if args.get("warehouse") and b["warehouse"] != args["warehouse"]:
                continue
            for e in b["entries"]:
                if self.lots[e["batch_no"]]["disabled"]:
                    continue
                k = (e["batch_no"], b["warehouse"])
                tot[k] = tot.get(k, 0) + e["qty"]
        return [{"batch_no": l, "warehouse": w, "qty": q} for (l, w), q in sorted(tot.items()) if q > 0]


def signed(raw: bytes, secret: str, ts: str | None = None) -> dict:
    ts = ts or str(int(NOW))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig, "X-iVendNext-Request-Id": "rq-1"}


def raw_of(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def press_body(record_type: str, name: str, fields: dict, user: str = "officer@shop") -> bytes:
    return raw_of({"point": "desk_action/1", "context": {
        "v": 1, "action": "x", "label": "x", "user": user, "lang": "en", "idempotency_key": "k-1", "inputs": {},
        "records": [{"doctype": record_type, "name": name, "fields": fields}]}})


def check_body(record_type: str, fields: dict, user: str = "receiver@shop") -> bytes:
    return raw_of({"point": "doccheck/1", "context": {
        "v": 1, "company": "iStore", "doctype": record_type, "event": "submit", "name": fields.get("name", "DOC-1"),
        "user": user, "lang": "en", "fields": fields}})


def service(tenant, **conf):
    secrets = {f"PP_SECRET_{k.upper()}": v for k, v in SECRETS.items()}
    return app.Service(dict(secrets, **conf), tenant, now=NOW)


def call(svc, route: str, raw: bytes, secret: str | None = None):
    sub = app.ROUTES[route]
    return svc.handle("POST", route, signed(raw, secret or SECRETS[sub]), raw)
