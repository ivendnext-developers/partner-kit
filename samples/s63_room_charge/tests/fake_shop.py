"""An in-memory stand-in for one shop's record API, for S63's laptop tests: it names a post row by its sale, refuses a second
(``Duplicate``, as the shop's 409), and filters as the service does. Not the shop: the programme's bench proves the same against
a real one. The shape is S52's ``tests/fake_shop.py``: a defect there is a defect here.
"""

from __future__ import annotations

import copy
import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "service"))
from shop import Duplicate, ShopError  # noqa: E402

POST, SET = "PP RMC Post", "PP RMC Settings"
STORE = "Harbour Hotel Bar"
SALE_FIELDS = {"name", "docstatus", "set_warehouse", "posting_date", "currency", "is_return", "return_against",
               "custom_mpos_tip_amount", "custom_mpos_roundup_amount"}
TABLES = {"payments": {"idx", "mode_of_payment", "amount", "type"},
          "custom_pos_invoice_sale_attribute": {"sale_attribute", "attribute_value"}}
TYPES = {"Cash": "Cash", "Credit Card": "Credit Card"}      # a mode's type, as the sale's payment row holds it; a tile is Custom


class FakeShop:
    def __init__(self, url: str = "https://hotel.example"):
        self.url, self.db, self.lock, self.down = url, {}, threading.Lock(), False
        self.site_time = "2026-12-28 07:15:00.123456"               # the site's own clock, on every record it writes
        self.unread, self.hidden, self.asked = set(), set(), []     # unread: fields the app may not read; hidden: sales

    def put(self, dt, name, **fields):
        self.db.setdefault(dt, {})[name] = dict(fields, name=name, doctype=dt)
        return self.db[dt][name]

    def sale_rows(self, filters, fields):
        """A sale by its named fields, one row for each row of the one table asked for (its fields empty when there is none):
        an unreadable field is left out without a word, and the rows of a table come in no set order."""
        self.asked.append((list(fields), filters))
        [[_n, _op, name], *more] = filters
        rec, asked = self.db.get("POS Invoice", {}).get(name), [f.partition(" as ") for f in fields]
        if not rec or name in self.hidden:
            return []
        [table] = {f.split(".")[0] for f, _, _a in asked if "." in f}
        rows = rec.get(table) or []
        for _dt, f, op, v in more:
            assert op == "in"
            rows = [r for r in rows if r.get(f) in v]
        if not rows and more:
            return []
        out = []
        for r in reversed(rows or [{}]):
            row = {}
            for f, _, alias in asked:
                assert f in SALE_FIELDS or f.split(".")[1] in TABLES[table], f"417 {f}"
                if f not in self.unread:
                    row[alias or f] = copy.deepcopy(r.get(f.split(".")[1]) if "." in f else rec.get(f))
            out.append(row)
        return out

    def get(self, dt, name):
        assert dt != "POS Invoice", "a sale is never opened whole"
        if self.down:
            raise ShopError(0, "unreachable")
        d = self.db.get(dt, {}).get(name)
        return copy.deepcopy(d) if d else None

    def list(self, dt, filters=None, fields=("name",), order_by="", limit=0):
        if self.down:
            raise ShopError(0, "unreachable")
        if dt == "POS Invoice":
            return self.sale_rows(filters, fields)
        def keep(d, f, op, v):
            assert op in ("=", "in"), f"filter {op} not in the stand-in"
            return d.get(f) in v if op == "in" else d.get(f) == v
        rows = [d for d in self.db.get(dt, {}).values() if all(keep(d, f, op, v) for f, op, v in filters or [])]
        if "*" in fields:
            return [copy.deepcopy(d) for d in rows]
        return [{k: d.get(k) for k in set(fields) | {"name"}} for d in rows]

    def insert(self, doc):
        with self.lock:
            dt, name = doc["doctype"], doc["sale"]
            if name in self.db.get(dt, {}):
                raise Duplicate(409, f"{dt} {name} already exists")
            self.db.setdefault(dt, {})[name] = dict(copy.deepcopy(doc), name=name, modified=self.site_time)
            return dict(self.db[dt][name])

    def update(self, dt, name, fields):
        with self.lock:
            if name not in self.db.get(dt, {}):
                raise ShopError(404, f"{dt} {name} not found")
            self.db[dt][name].update(copy.deepcopy(fields), modified=self.site_time)
            return self.db[dt][name]


class FakeFeed:
    """The event feed's door, in memory: events stay until ``done``."""

    def __init__(self, events=()):
        self.waiting, self.notes = list(events), {}

    def events(self, limit=100, page=None):
        return list(self.waiting), None, len(self.waiting)

    def done(self, ids):
        self.waiting = [e for e in self.waiting if e["id"] not in ids]
        return len(ids)

    def failed(self, id_, note):
        self.notes[id_] = note


def hotel_shop(system="Simulator", tip_code="TIP", store=STORE, roundup_code=None) -> FakeShop:
    """``roundup_code`` None: the row as a site still on an earlier package holds it (no such field)."""
    t = FakeShop()
    row = {"store": store, "hotel_system": system, "connection": "", "charge_code": "FNB", "tip_code": tip_code,
           "mode_of_payment": "Room Charge"}
    if roundup_code is not None:
        row["roundup_code"] = roundup_code
    t.put(SET, SET, stores=[row])
    return t


def sale(t: FakeShop, name: str, room="412", guest="Smith", folio="R-1001 (412 Smith)", paid=(("Room Charge", 120.0),), tip="",
         is_return=0, against=None, store=STORE, chip=(), roundup=()):
    """``paid``: ((mode, amount), ...); each row carries its mode's own type, as the till books it (``TYPES``, else *Custom*).
    ``chip``: the tips the till's tip chip booked, ((mode, amount), ...): one tip journal per tipped leg, as POS tip.py
    writes them (the sale, "Tip", the mode), and their sum on the sale's ``custom_mpos_tip_amount``. ``roundup``: the same
    for the charity round-ups (the sale, "Round-up", the mode; their sum on ``custom_mpos_roundup_amount``)."""
    details = [("Room", room), ("Guest", guest), ("Folio", folio), ("Tip", tip)]
    for n, (mode, amount) in enumerate(chip):
        t.put("Journal Entry", f"JV-{name}-{n}", docstatus=1, custom_reference_1=name, custom_reference_2="Tip",
              custom_reference_3=mode, total_debit=amount)
    for n, (mode, amount) in enumerate(roundup):
        t.put("Journal Entry", f"JV-{name}-R{n}", docstatus=1, custom_reference_1=name, custom_reference_2="Round-up",
              custom_reference_3=mode, total_debit=amount)
    return t.put("POS Invoice", name, docstatus=1, is_return=is_return, return_against=against, set_warehouse=store, currency="USD",
                 posting_date="2026-11-08", payments=[{"idx": i, "mode_of_payment": m, "amount": a, "type": TYPES.get(m, "Custom")} for i, (m, a) in enumerate(paid, 1)],
                 customer_name="Ada Obi", contact_mobile="+234 1", contact_email="ada@example.com", owner="server@hotel.example",
                 custom_mpos_tip_amount=round(sum(a for _m, a in chip), 2),
                 custom_mpos_roundup_amount=round(sum(a for _m, a in roundup), 2),
                 custom_pos_invoice_sale_attribute=[{"sale_attribute": k, "attribute_value": v} for k, v in [*details, ("Allergy", "nuts")] if v])
