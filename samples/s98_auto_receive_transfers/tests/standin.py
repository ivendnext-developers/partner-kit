"""A stand-in for one retailer's site: the records the service reads and writes, the entry **End Transit** builds, the booking of a stock entry with its batches and
serial numbers, the app's own workflow, and the refusals a real site gives. Where a receiving line does not say which batch it is, it takes the oldest one in the
transit warehouse, as a real site does: that is the fault the app must never let happen.

``site.before`` and ``site.after`` hold {(method, record type): act}: an act runs once, and may raise (a call that breaks off) or do what a person does meanwhile."""

from __future__ import annotations

import copy
import datetime
import json
import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(TESTS)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path[:0] = [os.path.join(SAMPLE, "service"), SAMPLE, os.path.join(KIT, "tools", "app_template", "service")]
import app  # noqa: E402
import atr  # noqa: E402

with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
    MANIFEST = json.load(f)
atr.use_prefix(MANIFEST["prefix"])
NOW = datetime.datetime(2027, 2, 10, 12, 0, 0)
ME, PERSON = "app@integration.example", "sam@store.example"
ROAD, DEPOT, KEENE, UTICA = "On the road - F", "Depot - F", "Keene - F", "Utica - F"
EPS = 1e-9


def ago(**k) -> str:
    return (NOW - datetime.timedelta(**k)).strftime(atr.STAMP)


class Standin:
    """One site. It answers what ``app.Site`` answers."""

    def __init__(self, fields_on=True):
        self.now, self.fields_on = NOW, fields_on
        self.t = {k: {} for k in ("Warehouse", app.ENTRY, app.REQUEST, app.BUNDLE, app.COUNT, atr.RECORD)}
        self.stock: dict = {}                                       # {(item, warehouse): [[batch, serial, units], …]}, oldest first
        self.kinds: dict = {}                                       # {item: (keeps batches, keeps serial numbers)}
        self.before, self.after, self.calls, self.moves = {}, {}, [], []
        self.no_cancel = ""                                         # the words a cancel is refused with
        self.rules: list = []                                       # (state, next, role) of the workflow, the retailer's own steps too
        self.reset_steps()
        self.until, self.seq = None, 0
        for name in (DEPOT, ROAD, KEENE, UTICA):
            self.t["Warehouse"][name] = {"name": name, "company": "Fernbank", "is_group": 0, "disabled": 0, atr.HOURS: 0, atr.START: None, atr.TELL: []}

    def reset_steps(self):
        self.rules = [(t["state"], t["next_state"], t["allowed"]) for t in MANIFEST["workflows"][0]["transitions"]]

    # ── a chain's own doings ──

    def on(self, store, hours=72, start="2027-01-01", people=("maya@store.example",)):
        self.t["Warehouse"][store].update({atr.HOURS: hours, atr.START: start, atr.TELL: [{"user": p} for p in people]})

    def number(self, kind) -> str:
        self.seq += 1
        return f"{kind}-{self.seq:05d}"

    def have(self, item, wh, units, batches=False, numbers=False):
        self.kinds[item] = (batches, numbers)
        self.stock.setdefault((item, wh), []).extend([[b, s, float(q)] for b, s, q in units])

    def units(self, item, wh) -> dict:
        out: dict = {}
        for b, s, q in self.stock.get((item, wh)) or []:
            if abs(q) > EPS:
                k = s or b or ""
                out[k] = round(out.get(k, 0) + q, 6)
        return out

    def held(self, item, wh) -> float:
        return round(sum(q for _b, _s, q in self.stock.get((item, wh)) or []), 6)

    def ship(self, lines, store=KEENE, hours=100, posted=None, costs=0, name=None, request=True, frm=DEPOT):
        """A submitted shipment. Each line: {item, qty, uom?, factor?, batch?, serials?, hidden? (its text left out, as Desk's window leaves it), store?}."""
        name = name or self.number("STE")
        asked = self.number("REQ")
        sent, req = [], []
        for i, x in enumerate(lines, 1):
            line, units = f"{name}-{i}", x["qty"] * x.get("factor", 1)
            picked = [(b, s, q) for b, s, q in x.get("units") or ([(x.get("batch"), s, 1) for s in x["serials"]] if x.get("serials") else [(x.get("batch"), None, units)])]
            bundle = self._bundle(x["item"], [(b, s, -q) for b, s, q in picked]) if any(self.kinds.get(x["item"]) or ()) else None
            for b, s, q in picked:
                self.stock.setdefault((x["item"], ROAD), []).append([b, s, float(q)])
            told = not x.get("hidden")
            sent.append({"name": line, "idx": i, "item_code": x["item"], "item_name": x["item"].title(), "qty": x["qty"], "uom": x.get("uom", "Nos"), "conversion_factor": x.get("factor", 1),
                         "transfer_qty": units, "transferred_qty": 0, "s_warehouse": frm, "t_warehouse": ROAD, "batch_no": x.get("batch") if told else None,
                         "serial_no": "\n".join(x.get("serials") or []) if told and x.get("serials") else None, "serial_and_batch_bundle": bundle,
                         "material_request_item": f"{asked}-{i}" if request and x.get("request", True) else None, "ste_detail": None})
            req.append({"name": f"{asked}-{i}", "warehouse": x.get("store", store)})
        self.t[app.REQUEST][asked] = {"name": asked, "items": req}
        self.t[app.ENTRY][name] = {"name": name, "docstatus": 1, "purpose": "Material Transfer", "add_to_transit": 1, "per_transferred": 0.0, "company": "Fernbank", "owner": PERSON, "outgoing_stock_entry": None,
                                   "modified": ago(hours=hours), "creation": ago(hours=hours), "posting_date": (posted or ago(hours=hours))[:10], "total_additional_costs": costs,
                                   "additional_costs": [{"amount": costs}] if costs else [], "items": sent}
        return name

    def count(self, item, store=KEENE, hours=1, posted=None, docstatus=1, clock="9:00:00"):
        """A count entered ``hours`` ago (before 0: by a clock that has moved on), and dated ``posted``."""
        n = self.number("CNT")
        self.t[app.COUNT][n] = {"name": n, "docstatus": docstatus, "modified": ago(hours=hours), "posting_date": (posted or ago(hours=hours))[:10], "posting_time": clock, "items": [{"name": n + "-1", "item_code": item, "warehouse": store}]}

    def moved(self, item, qty, to=None, hours=1, frm=ROAD):
        """Stock taken out of the transit warehouse by an entry of its own: a plain transfer, or a write-off."""
        n = self.number("STE")
        for b, s, q in self._take(item, frm, None, [], qty):
            self._move(item, frm, b, s, -q)
            if to:
                self._move(item, to, b, s, q)
        self.t[app.ENTRY][n] = {"name": n, "docstatus": 1, "purpose": "Material Transfer" if to else "Material Issue", "add_to_transit": 0, "per_transferred": 0, "company": "Fernbank", "owner": PERSON, "outgoing_stock_entry": None,
                                "modified": ago(hours=hours), "creation": ago(hours=hours), "posting_date": ago(hours=hours)[:10], "total_additional_costs": 0, "items": [{"name": n + "-1", "idx": 1, "item_code": item, "s_warehouse": frm, "t_warehouse": to}]}
        return n

    def by_hand(self, shipment, qty=None, submit=True, race=False):
        """A person's receipt, by **End Transit**. ``race``: it began before the app's was booked, so the site's own check passed it."""
        d = self._offer(shipment, race)
        if qty is not None:
            d["items"] = [dict(d["items"][0], qty=qty, transfer_qty=qty)]
        return self._book({**d, "docstatus": int(submit)}, PERSON, race)["name"]

    def cancel(self, name, by=PERSON):
        if self.no_cancel:
            raise app.SiteError("PUT Stock Entry -> HTTP 417", 417, "NegativeStockError", self.no_cancel)
        d = self.t[app.ENTRY][name]
        d.update(docstatus=2, modified=self.now.strftime(atr.STAMP))
        for ln in d["items"]:
            for b, s, q in ln["_moved"]:
                self._move(ln["item_code"], ln["t_warehouse"], b, s, -q)
                self._move(ln["item_code"], ln["s_warehouse"], b, s, q)
        self._received(d["outgoing_stock_entry"])

    def receipts(self, shipment, docstatus=1) -> list:
        return [d["name"] for d in self.t[app.ENTRY].values() if d.get("outgoing_stock_entry") == shipment and d["docstatus"] == docstatus]

    def record(self, shipment) -> dict | None:
        return self.t[atr.RECORD].get(shipment)

    def at(self, shipment):
        """(the record's state without the prefix, its mark, how many receipts stand), or None for no record."""
        r = self.record(shipment)
        return (r["workflow_state"].replace(atr.PREFIX + " ", ""), r.get("finished_as") or "", len(self.receipts(shipment))) if r else None

    # ── the stock ──

    def _bundle(self, item, units) -> str:
        n = self.number("SBB")
        self.t[app.BUNDLE][n] = {"name": n, "entries": [{"name": f"{n}-{i}", "batch_no": b, "serial_no": s, "qty": q} for i, (b, s, q) in enumerate(units)]}
        return n

    def _move(self, item, wh, batch, serial, qty):
        rows = self.stock.setdefault((item, wh), [])
        for r in rows:
            if r[0] == batch and r[1] == serial:
                r[2] += qty
                return
        rows.append([batch, serial, float(qty)])

    def _take(self, item, wh, batch, numbers, qty) -> list:
        """The units a line takes: those it names, else the oldest there."""
        keeps, out, left = self.kinds.get(item) or (False, False), [], qty
        for b, s, q in list(self.stock.get((item, wh)) or []):
            if left <= EPS or q <= EPS or (batch and b != batch) or (numbers and s not in numbers):
                continue
            n = min(q, left)
            out.append((b if keeps[0] else None, s if keeps[1] else None, n))
            left -= n
        if left > EPS:
            raise app.SiteError("POST Stock Entry -> HTTP 417", 417, "NegativeStockError", f"{left} units of {item} needed in {wh}")
        return out

    def _received(self, shipment):
        d = self.t[app.ENTRY][shipment]
        for ln in d["items"]:
            ln["transferred_qty"] = sum(g["transfer_qty"] for r in self.t[app.ENTRY].values() if r.get("outgoing_stock_entry") == shipment and r["docstatus"] == 1 for g in r["items"] if g["ste_detail"] == ln["name"])
        d["per_transferred"] = round(100 * sum(min(x["transferred_qty"], x["transfer_qty"]) for x in d["items"]) / sum(x["transfer_qty"] for x in d["items"]), 2)
        d["modified"] = self.now.strftime(atr.STAMP)

    def _offer(self, shipment, race=False) -> dict:
        s = self.t[app.ENTRY][shipment]
        stores = {ln["name"]: ln["warehouse"] for r in self.t[app.REQUEST].values() for ln in r["items"]}
        items = []
        for ln in s["items"]:
            left = ln["transfer_qty"] - (0 if race else ln["transferred_qty"])
            if left <= EPS:
                continue
            g = {**{k: ln[k] for k in ("item_code", "item_name", "uom", "conversion_factor", "batch_no", "serial_no")}, "name": None, "doctype": "Stock Entry Detail", "__islocal": 1, "docstatus": 0, "qty": left / ln["conversion_factor"],
                 "transfer_qty": left, "s_warehouse": ln["t_warehouse"], "t_warehouse": stores.get(ln["material_request_item"], ""), "ste_detail": ln["name"], "against_stock_entry": shipment, "basic_rate": 4.0}
            if not self.fields_on and ln["serial_and_batch_bundle"]:
                g["serial_and_batch_bundle"] = self._bundle(ln["item_code"], [(e["batch_no"], e["serial_no"], -e["qty"]) for e in self.t[app.BUNDLE][ln["serial_and_batch_bundle"]]["entries"]])
            items.append(g)
        return {"doctype": app.ENTRY, "__islocal": 1, "docstatus": 0, "purpose": "Material Transfer", "stock_entry_type": "Material Transfer", "company": s["company"], "outgoing_stock_entry": shipment, "set_posting_time": 1,
                "posting_date": ago()[:10], "posting_time": "12:00:00", "additional_costs": copy.deepcopy(s["additional_costs"]), "owner": ME, "items": items}

    def _book(self, body, owner, race=False) -> dict:
        n, shipment = self.number("STE"), body["outgoing_stock_entry"]
        sent = {ln["name"]: ln for ln in self.t[app.ENTRY][shipment]["items"]}
        lines = []
        for i, g in enumerate(body["items"], 1):
            s = sent[g["ste_detail"]]
            if body["docstatus"] == 1 and not race and s["transferred_qty"] + g["transfer_qty"] > s["transfer_qty"] + EPS:
                raise app.SiteError("POST Stock Entry -> HTTP 417", 417, "ValidationError", f"Row {i}: Transferred quantity cannot be greater than the requested quantity.")
            if not g["t_warehouse"]:
                raise app.SiteError("POST Stock Entry -> HTTP 417", 417, "MandatoryError", f"Target warehouse is mandatory for row {i}")
            got = {**g, "name": f"{n}-{i}", "idx": i, "transferred_qty": 0, "material_request_item": None, "serial_and_batch_bundle": g.get("serial_and_batch_bundle"), "_moved": []}
            if body["docstatus"] == 1:
                named = self.t[app.BUNDLE][got["serial_and_batch_bundle"]]["entries"] if got["serial_and_batch_bundle"] else None
                moved = [(e["batch_no"], e["serial_no"], abs(e["qty"])) for e in named] if named else self._take(g["item_code"], g["s_warehouse"], g.get("batch_no"), atr.serials(g.get("serial_no")), g["transfer_qty"])
                for b, x, q in moved:
                    self._move(g["item_code"], g["s_warehouse"], b, x, -q)
                    self._move(g["item_code"], g["t_warehouse"], b, x, q)
                got["_moved"] = moved
                if any(self.kinds.get(g["item_code"]) or ()) and not named:
                    got["serial_and_batch_bundle"] = self._bundle(g["item_code"], [(b, x, -q) for b, x, q in moved])
            lines.append(got)
        stamp = self.now.strftime(atr.STAMP)
        costs = sum(c["amount"] for c in body.get("additional_costs") or [])
        self.t[app.ENTRY][n] = {"add_to_transit": 0, "per_transferred": 0, **body, "name": n, "owner": owner, "creation": f"{stamp}.{self.seq:06d}", "modified": stamp, "total_additional_costs": costs, "items": lines}
        if body["docstatus"] == 1:
            self._received(shipment)
        return self.t[app.ENTRY][n]

    # ── what ``app.Site`` answers ──

    def left(self) -> float:
        return float("inf") if self.until is None else self.until

    def close(self):
        pass

    def time_zone(self) -> str:
        return "America/New_York"

    def _call(self, method, what, act):
        self.calls.append((method, what))
        for at in (self.before, None, self.after):
            if at is None:
                out = act()
            elif (method, what) in at:
                at.pop((method, what))()
        return copy.deepcopy(out)

    def rows(self, doctype, fields, filters, order_by="name asc", limit=0, start=0):
        return self._call("GET", doctype, lambda: self._rows(doctype, fields, filters, order_by, limit, start))

    def _rows(self, doctype, fields, filters, order_by, limit, start):
        child = next((x.split(".")[0] for x in fields if "." in x), None) or ({"Stock Reconciliation Item": "items", "Material Request Item": "items", "Stock Entry Detail": "items"}.get(next((f[0] for f in filters if len(f) == 4), "")))
        flat = [(d, c) for d in self.t[doctype].values() for c in ((d.get(child) or [{}]) if child else [{}])]
        kept = [(d, c) for d, c in flat if all(self._holds((c if len(f) == 4 else d).get(f[-3]), f[-2], f[-1]) for f in filters)]
        for key in reversed(order_by.split(", ")):
            k, way = key.split(" ")
            kept.sort(key=lambda x: (x[1].get(k[6:]) if k.startswith("items.") else str(x[0].get(k) or "")), reverse=way == "desc")
        out = []
        for d, c in kept:
            row = {}
            for f in fields:
                name, _, as_ = f.partition(" as ")
                src, key = (c, name.split(".")[1]) if "." in name else (d, name)
                if key not in src and src:
                    raise AssertionError(f"{doctype} has no field {name}")
                row[as_ or key] = src.get(key)
            out.append(row)
        return out[start:start + limit] if limit else out[start:]

    @staticmethod
    def _holds(v, op, want) -> bool:
        if op == "is":
            return (v not in (None, "", 0)) == (want == "set")
        if op == "in":
            return v in want
        if op == "not in":
            return (v or "") not in want
        if op == "=":
            return (v or 0) == want if isinstance(want, int) else v == want
        a, b = (float(v or 0), want) if isinstance(want, (int, float)) else (str(v or ""), want)
        return {">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]

    def insert(self, doctype, body, timeout=0):
        return self._call("POST", doctype, lambda: self._book(copy.deepcopy(body), ME) if doctype == app.ENTRY else self._made(body))

    def _made(self, body):
        if body["shipment"] in self.t[atr.RECORD]:
            raise app.SiteError("POST -> HTTP 409", 409, "DuplicateEntryError")
        rec = {"name": body["shipment"], "owner": ME, "creation": self.now.strftime(atr.STAMP), "workflow_state": atr.state(atr.RECEIVING), "receipt": None, "received_on": None, "undo_owed": 0, "finished_as": None, "why": None,
               **copy.deepcopy(body)}
        self.t[atr.RECORD][rec["name"]] = rec
        self.moves.append((rec["name"], atr.RECEIVING))
        return rec

    def update(self, doctype, name, body, timeout=0):
        def act():
            if doctype == app.ENTRY:
                self.cancel(name, ME)
                return {"name": name}
            rec, to = self.t[doctype][name], body.get("workflow_state")
            if to and to != rec["workflow_state"]:
                if (rec["workflow_state"], to, atr.ROLE) not in self.rules:
                    raise app.SiteError("PUT -> HTTP 417", 417, "WorkflowPermissionError", "Workflow State transition not allowed")
                self.moves.append((name, to.replace(atr.PREFIX + " ", "")))
            rec.update(body)
            return rec
        return self._call("PUT", doctype, act)

    def person_moves(self, name, to, mark=None):
        self.t[atr.RECORD][name].update(workflow_state=to, finished_as=mark)

    def offered(self, shipment):
        return self._call("POST", app.THE_RECEIPT, lambda: self._offer(shipment))

    # ── a pass ──

    def work(self, now=None) -> dict:
        self.now = now or self.now
        return app.Pass(self, self.now).work()

    def later(self, **k):
        """The site's clock moves on, and a pass runs."""
        self.now = self.now + datetime.timedelta(**(k or {"minutes": 15}))
        return self.work()


def broken_off():
    raise app.SiteError("POST Stock Entry -> TimeoutError")
