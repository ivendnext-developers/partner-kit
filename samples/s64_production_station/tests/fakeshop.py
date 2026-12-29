"""A stand-in for the retailer's iVendNext, for S64's service tests: the record API (filters, grouped reads, ``modified``
checks, a unique field, the till's lines by their mode), the till's partner calls the service makes (get_count,
bulk_update) and the engine's label encoder and barcode reader, with a price-in-barcode mask like a thrift shop's: two start
digits, the item's 5-digit barcode, the price in cents in 5 digits and one filler digit. Stock entries submitted as
they are made move the shop's stock, so a test can count what a cart posted.

``old_engine = True`` makes the encoder write a price as the engine did before its label fix of 12 October 2026 (the
product of a binary float, its last five characters kept): $19.99 then reads back as $999.98.
"""

from __future__ import annotations

import datetime
import json
import re
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "service"))
import app  # noqa: E402

SITE = "thrift.example.com"
SECRET, WORK_SECRET, DAY_SECRET = "link-secret-for-tests", "work-secret-for-tests", "day-secret-for-tests"
PAGE = "https://production-station.example.app"
ROOM, STORE, OUTLET = "Processing room - GW", "Store 12 - GW", "Outlet - GW"
COMPANY = "Thrift Test Co"
SENTINEL = "29"


def stamp(t: float, zone: str) -> str:
    import zoneinfo
    return datetime.datetime.fromtimestamp(t, zoneinfo.ZoneInfo(zone)).replace(tzinfo=None).isoformat(sep=" ")


class Shop:
    def __init__(self, clock, zone="UTC", bars=("70102", "70103", "70302", "70303")):
        self.clock, self.zone, self.bars = clock, zone, bars
        self.db: dict = {}
        self.seq: dict = {}
        self.calls: list = []
        self.asked: list = []            # (record type, fields) of each read of one: a cost must never be among a recipe's or a stock entry's
        self.stock: dict = {}            # (item, warehouse) -> qty
        self.values: dict = {}           # (item, warehouse) -> stock value
        self.sales: list = []            # (day, warehouse, item, qty[, the till line's other fields]) the till booked;
        # its fields may name ``header`` (its sale's own fields: the header's mode, docstatus) and ``box`` (units a box)
        self.notes: list = []            # delivery notes: {name, posting_date, creation, docstatus, is_return, return_against, items}
        self.one_row: list = []          # (record type, order, day) of each read that asks for a day's first row alone
        self.busy = True                 # the store sold something else on every day asked for; False: only ``sales`` and ``notes`` left it
        self.note_right = True           # False: a site that has not updated, whose app may read no delivery note
        self.base = "https://" + SITE
        self.old_engine = False
        self.fail: dict = {}             # op -> (after how many more calls, "refuse" | "lose" | "slow")
        self.no_grouping = False         # the record API refuses a grouped read
        self.settings_rights = True
        self.hooks: dict = {}            # name -> a function run once at that point (another call's write in between)
        self.seed()

    # ── the shop's records ──
    def put(self, doctype, name, **values):
        rec = dict(values, name=name, doctype=doctype, modified=stamp(self.clock(), self.zone),
                   creation=values.get("creation") or stamp(self.clock(), self.zone))
        rec.setdefault("_order", self.clock() + len(self.db.get(doctype, {})) * 1e-6)
        self.db.setdefault(doctype, {})[name] = rec
        return rec

    def seed(self):
        self.put("System Settings", "System Settings", time_zone=self.zone)
        self.put("Barcode Mask", "Thrift label", start_sentinel=SENTINEL)
        for (code, group, colour), bar in zip((("TOPS-BLU", "Women's tops", "Blue"), ("TOPS-GRN", "Women's tops", "Green"),
                                               ("SHIRT-BLU", "Men's shirts", "Blue"), ("SHIRT-GRN", "Men's shirts", "Green")),
                                              self.bars):
            self.put("Item", code, item_group=group, pp_pst_tag_colour=colour, custom_barcode_mask="Thrift label",
                     disabled=0, stock_uom="Nos", barcodes=[{"barcode": bar}])
        for wh, store in ((ROOM, 0), (STORE, 1), (OUTLET, 1)):
            self.put("Warehouse", wh, custom_is_retail_store=store)
        self.put("PP PST Settings", COMPANY, company=COMPANY, room=ROOM, currency="USD", tag_width_mm=50, tag_height_mm=30,
                 first_week="2026-11-02", day_colour="", day_colour_on=None,
                 colours=[{"colour": "Blue", "idx": 1}, {"colour": "Green", "idx": 2}],
                 workers=[{"worker_name": "Ana", "active": 1, "idx": 1}, {"worker_name": "Ben", "active": 1, "idx": 2},
                          {"worker_name": "Cy", "active": 0, "idx": 3}],
                 price_points=[{"category": "Women's tops", "price": 4.99, "idx": 1},
                               {"category": "Women's tops", "price": 6.99, "idx": 2},
                               {"category": "Women's tops", "price": 19.99, "idx": 3},
                               {"category": "Men's shirts", "price": 6.99, "idx": 4}],
                 places=[{"warehouse": STORE, "label": "Store 12", "idx": 1}, {"warehouse": OUTLET, "label": "Outlet", "idx": 2},
                         {"warehouse": ROOM, "label": "Keep here", "idx": 3}])
        self.put("PP PST Station", "PST-S-00001", title="Station 3", settings=COMPANY, number=0, link="", made_for="")
        self.put("PP PST Station", "PST-S-00002", title="Station 4", settings=COMPANY, number=0, link="", made_for="")

    def next_name(self, doctype):
        prefix = {"PP PST Tag": "PST-T-", "PP PST Cart": "PST-C-", "PP PST Report": "PST-R-", "Stock Entry": "MAT-STE-",
                  "PP PST Station": "PST-S-"}.get(doctype, doctype[:3].upper() + "-")
        self.seq[doctype] = self.seq.get(doctype, 0) + 1
        return f"{prefix}{self.seq[doctype]:05d}"

    def _fault(self, op):
        f = self.fail.get(op)
        if not f:
            return None
        n, kind = f
        if n > 0:
            self.fail[op] = (n - 1, kind)
            return None
        del self.fail[op]
        return kind

    def _before(self, op):
        kind = self._fault(op)
        if kind == "refuse":
            raise app.TenantError(f"{op} -> HTTP 417", 417, "ValidationError")
        if kind == "whole":
            raise app.TenantError(f"{op} -> HTTP 417", 417, app.WHOLE)
        if kind == "down":
            raise app.TenantError(f"{op} -> TimeoutError")     # no answer, nothing written

    def _after(self, op):
        if self._fault(op + ":lose") == "lose":
            raise app.TenantError(f"{op} -> TimeoutError")   # written, and the answer lost

    # ── the door the service uses (app.Tenant's methods) ──
    def doc(self, doctype, name):
        self.calls.append(("doc", doctype, name))
        self._before("doc:" + doctype)
        if doctype == "System Settings" and not self.settings_rights:
            raise app.TenantError("GET System Settings -> HTTP 403", 403, "PermissionError")
        rec = self.db.get(doctype, {}).get(name)
        if rec is None:
            raise app.TenantError(f"GET {doctype} -> HTTP 404", 404, "DoesNotExistError")
        return json.loads(json.dumps({k: v for k, v in rec.items() if k != "_order"}))

    @staticmethod
    def _match(rec, filters):
        for *_, fld, op, val in filters:          # [field, op, value], or [child record type, field, op, value]
            have = rec.get(fld)
            if op == "=" and not (have == val or (str(have) == str(val) and have is not None)):
                if not (isinstance(have, str) and isinstance(val, str) and have.lower() == val.lower()):
                    return False
            elif op == "!=" and have == val:
                return False
            elif op == "in" and have not in val:
                return False
            elif op == "not in" and (have or "") in val:
                return False
            elif op == "is" and val == "set" and not have:
                return False
            elif op == "is" and val == "not set" and have:
                return False
            elif op == ">=" and not (have is not None and str(have) >= str(val)):
                return False
            elif op == "<=" and not (have is not None and str(have) <= str(val)):
                return False
        return True

    _url, rows_in = app.Tenant._url, app.Tenant.rows_in      # the service's own: how many names one address takes

    def _address(self, doctype, fields, filters, limit, group_by):
        line = "GET " + app.Tenant._url(self, doctype, {"fields": fields, "filters": filters, "limit_page_length": limit, **(
            {"group_by": group_by} if group_by else {})})[len(self.base):] + " HTTP/1.1"
        assert len(line) <= 4094, f"a site refuses a request line of {len(line)} bytes"

    def _till(self, fields, filters, group_by):
        """The till's lines, as the record API answers a read of POS Invoice by its lines' fields: a line's own mode, the
        line it hands over or gives back, and its stock units summed by item when the read is grouped."""
        out: list = []
        for i, (day, wh, item, qty, *more) in enumerate(self.sales):
            own = dict(more[0]) if more else {}
            box = own.pop("box", 1)
            mode = own.get("transaction_mode", "Sale")
            sale = {"name": f"SALE-{i}", "creation": f"{day} 10:00:00", "is_return": 0, "custom_sale_order_reference_number": None,
                    "consolidated_invoice": None, "custom_deliver_against": None, "return_against": None, "customer": "Ada",
                    "posting_date": day, "docstatus": 1, "transaction_mode": "Sale" if mode == "FulFillment" else mode,
                    **own.pop("header", {})}                    # the till's own: a sale paid now for later is headed *Sale*
            r = {"warehouse": wh, "item_code": item, "qty": qty / box, "stock_qty": qty, "name": f"row-{i}",
                 "transaction_mode": "Sale", "custom_original_transaction_mode": None, "pos_invoice_item": None, "so_detail": None, **own}
            if self._match(sale, [f for f in filters if len(f) == 3]) and self._match(r, [f for f in filters if len(f) == 4]):
                out.append((sale, r))
        if fields == ["posting_date as day"]:       # whether goods left a store on a day
            return self._days(out, fields, filters)
        if not group_by:
            return self._picked(out, fields)
        out = [r for _, r in out]
        if group_by:
            m = re.fullmatch(r"sum\(`tabPOS Invoice Item`\.(\w+)\) as units", fields[1])
            assert group_by == "`tabPOS Invoice Item`.item_code" and fields[0] == "items.item_code as item" and m, (group_by, fields)
            by: dict = {}
            for r in out:
                by[r["item_code"]] = by.get(r["item_code"], 0) + r[m.group(1)]
            return [{"item": k, "units": v} for k, v in sorted(by.items())]

    TABLES = ("items", "secondary_items", "scrap_items")

    def _rows_of(self, doctype, fields, filters):
        """A record's own fields and one of its tables', a row a table row (a record with none answers one row, the table's
        fields blank), as the record API answers. A table the site's record type does not have is refused."""
        table = next(f.split(".")[0] for f in fields if f.split(".")[0] in self.TABLES)
        out = []
        for rec in self.db.get(doctype, {}).values():
            if self._match(rec, [f for f in filters if len(f) == 3]):
                if table not in rec:            # as a site's list read answers a table its record type does not have
                    raise app.TenantError(f"GET {doctype} -> HTTP 500", 500, "AttributeError")
                for i, r in enumerate(rec[table] or [{}]):
                    r = dict({"idx": i + 1, "name": f"{rec['name']}-{table}-{i}"} if rec[table] else {}, **r)
                    if not self._match(r, [f for f in filters if len(f) == 4]):
                        continue
                    pick = [f.partition(" as ")[::2] for f in fields]
                    out.append({alias or f: (r.get(f.split(".")[1]) if "." in f else rec.get(f)) for f, alias in pick})
        return out[::-1]        # in no order of the record's own: the reader sorts them

    @staticmethod
    def _picked(pairs, fields):
        """One row a (document, line) pair, as the record API answers: ``items.<field>`` off the line, the rest off the document."""
        pick = [f.partition(" as ")[::2] for f in fields]
        for f, _ in pick:               # a field the stand-in does not hold is a field the site would refuse
            assert all(f.rsplit(".", 1)[-1] in (r if f.startswith("items.") else d) for d, r in pairs), f
        return [{alias or f: (r if f.startswith("items.") else d)[f.rsplit(".", 1)[-1]] for f, alias in pick} for d, r in pairs]

    def _days(self, pairs, fields, filters):
        return self._picked(pairs, fields) or [{"day": f[-1]} for f in filters if f[-3] == "posting_date" and self.busy]

    def _notes(self, fields, filters):
        if not self.note_right:
            raise app.TenantError("GET Delivery Note -> HTTP 403", 403, "PermissionError")
        pairs = [(n, r) for n in self.notes for r in n["items"] if self._match(n, [f for f in filters if len(f) == 3])
                 and self._match(r, [f for f in filters if len(f) == 4])]
        return self._picked(pairs, fields)

    def rows(self, doctype, fields, filters, limit=500, start=0, order_by="", group_by=""):
        self.calls.append(("rows", doctype, json.loads(json.dumps(filters)), group_by))
        self.asked.append((doctype, tuple(fields)))
        self._address(doctype, fields, filters, limit, group_by)
        if limit == 1 and fields == ["posting_date as day"]:
            self.one_row.append((doctype, order_by, next(f[-1] for f in filters if f[-3] == "posting_date" and f[-2] == "=")))
        self._before("rows:" + doctype)
        if doctype == app.TILL:
            return self._till(fields, filters, group_by)[start:start + limit]
        if doctype == "Delivery Note":
            return self._notes(fields, filters)[start:start + limit]
        if any(f.split(".")[0] in self.TABLES for f in fields):
            return self._rows_of(doctype, fields, filters)[start:start + limit]
        if limit == 20 and doctype != "PP PST Cart":
            raise AssertionError("a read with the record API's default page of 20")
        recs = [r for r in self.db.get(doctype, {}).values() if self._match(r, filters)]
        hook = self.hooks.pop("rows:" + doctype, None)
        if hook:
            hook()
        key, rev = (order_by.split() + ["asc"])[:2] if order_by else ("_order", "asc")
        key = "_order" if key in ("creation", "_order") else key
        recs.sort(key=lambda r: (r.get(key) is None, r.get(key)), reverse=rev == "desc")
        if group_by:
            if self.no_grouping:
                raise app.TenantError(f"GET {doctype} -> HTTP 417", 417, "DataError")
            keys = [k.strip() for k in group_by.split(",")]
            acc: dict = {}
            for r in recs:
                k = tuple(r.get(x) for x in keys)
                acc[k] = acc.get(k, 0) + int(r.get("quantity") or 0)
            out = [dict(zip(keys, k), pieces=v) for k, v in acc.items()]
            return out[start:start + limit]
        out = []
        for r in recs:
            if doctype == "Item" and any(f.startswith("barcodes.") for f in fields):
                for b in r.get("barcodes") or [{}]:
                    out.append({**{f: r.get(f) for f in fields if "." not in f}, "barcode": b.get("barcode")})
            else:
                out.append({f: r.get(f) for f in fields})
        return out[start:start + limit]

    def insert(self, doctype, body, timeout=None):
        self.calls.append(("insert", doctype, body.get("purpose") or ""))
        self._before("insert:" + doctype)
        if doctype == "PP PST Cart" and body.get("open_for") and any(
                r.get("open_for") == body["open_for"] for r in self.db.get(doctype, {}).values()):
            raise app.TenantError("POST PP PST Cart -> HTTP 409", 409, "DuplicateEntryError")
        if doctype == "PP PST Tag" and body.get("req") and any(
                r.get("req") == body["req"] for r in self.db.get(doctype, {}).values()):
            raise app.TenantError("POST PP PST Tag -> HTTP 417", 417, "UniqueValidationError")   # as the bench answered
        if self._fault("refuse:" + (body.get("purpose") or "")) == "refuse":
            raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "ValidationError")
        name = self.next_name(doctype)
        rec = self.put(doctype, name, **body)
        if doctype == "Stock Entry" and body.get("docstatus") == 1:
            for line in body["items"]:
                q = line["qty"]
                if line.get("s_warehouse"):
                    k = (line["item_code"], line["s_warehouse"])
                    if self.stock.get(k, 0) < q:
                        self.db[doctype].pop(name)
                        raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "NegativeStockError")
                    self.stock[k] -= q
                if line.get("t_warehouse"):
                    k = (line["item_code"], line["t_warehouse"])
                    self.stock[k] = self.stock.get(k, 0) + q
                    self.values[k] = self.values.get(k, 0) + q * float(line.get("basic_rate") or 0)
        self._after("insert:" + doctype)
        return self.doc(doctype, name)

    def update(self, doctype, name, body, timeout=None):
        self.calls.append(("update", doctype, name, sorted(body)))
        self._before("update:" + doctype)
        hook = self.hooks.pop("update:" + doctype, None)
        if hook:
            hook()
        rec = self.db.get(doctype, {}).get(name)
        if rec is None:
            raise app.TenantError(f"PUT {doctype} -> HTTP 404", 404, "DoesNotExistError")
        if "modified" in body and body["modified"] != rec["modified"]:
            raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, app.STALE)
        if doctype == "PP PST Cart" and body.get("open_for") and any(
                r.get("open_for") == body["open_for"] and r["name"] != name for r in self.db[doctype].values()):
            raise app.TenantError("PUT PP PST Cart -> HTTP 409", 409, "DuplicateEntryError")
        rec.update({k: v for k, v in body.items() if k != "modified"})
        self.clock.t += 0.001                      # a save always writes a new modified
        rec["modified"] = stamp(self.clock(), self.zone)
        self._after("update:" + doctype)
        return self.doc(doctype, name)

    def call(self, verb, body=None, query=None, timeout=None):
        self.calls.append(("call", verb))
        self._before("call:" + verb)
        if verb == "get_count":
            return len(self.rows(query["doctype"], ["name"], json.loads(query["filters"]), limit=100000))
        if verb == "bulk_update":
            for d in json.loads(body["docs"]):
                rec = self.db[d["doctype"]][d["docname"]]
                rec.update({k: v for k, v in d.items() if k not in ("doctype", "docname")})
            self._after("call:bulk_update")
            return {"failed_docs": []}
        raise AssertionError("unexpected call " + verb)

    def engine(self, path, query):
        self.calls.append(("engine", path.rsplit(".", 1)[-1]))
        self._before("engine")
        if path == app.LABEL:
            item = self.db["Item"].get(query["item_code"])
            if not item or not item.get("custom_barcode_mask") or not item.get("barcodes"):
                return ""
            price = float(query["price"])
            cents = (str(price * 100)[-5:] if self.old_engine else str(int(round(price * 100)))).zfill(5)[-5:]
            return SENTINEL + item["barcodes"][0]["barcode"] + cents + "0"
        if path == app.RESOLVE:
            code = query["barcode"]
            if not code.startswith(SENTINEL) or len(code) != 13:
                return {"barcode_masked": False}
            try:
                price = float(code[7:12]) / 100
            except ValueError:
                return {"barcode_masked": True, "error": "Barcode mask resolution failed. Check Error Log."}
            return {"barcode_masked": True, "item_barcode": code[2:7], "item_code": None, "scanned_price": price}
        raise AssertionError(path)

    # ── what a test reads back ──
    def touch(self, doctype, name):
        """Another call's write of the record: a new ``modified``."""
        self.clock.t += 0.5
        self.db[doctype][name]["modified"] = stamp(self.clock(), self.zone)

    def tags(self, **match):
        return [r for r in self.db.get("PP PST Tag", {}).values() if all(r.get(k) == v for k, v in match.items())]

    def entries(self, purpose=None):
        return [r for r in self.db.get("Stock Entry", {}).values() if purpose is None or r.get("purpose") == purpose]
