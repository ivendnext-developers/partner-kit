"""A stand-in retailer for S79's tests: its records answered as the record API answers a list read (fields, the sums
``count``/``sum``/``max`` with ``group_by``, filters, ``order_by``, ``limit`` and ``limit_start``), a record read
with its child tables, inserts, updates and deletes kept, each read and write recorded."""

from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402
import seg  # noqa: E402

SUM = re.compile(r"(count|sum|max|min)\((\w+)\) as (\w+)")
# the fields each retailer record type the service reads has here: any other answers 417, as the site does
THEIRS = {"POS Invoice": {"name", "customer", "pos_profile", "posting_date", "docstatus", "is_return", "transaction_mode",
                          "base_net_total", "custom_pos_recall_reference", "return_against"},
          "Warehouse": {"name", "custom_cash_customer", "lft", "rgt"}, "POS Profile": {"name", "customer", "warehouse"},
          "Customer": {"name", "customer_group", "disabled", "modified", "custom_loyalty_member", "custom_loyaltyprogram", "custom_current_level"},
          "Loyalty Level": {"name", "loyalty_program", "minimum_value_to_attain_this_level"},
          "Loyalty Setup": {"name", "points_expiry_override_allowed", "grace_period_allowed_for_points_expiry_date_override"},
          "Loyalty Journal": {"customer", "loyalty_program", "loyalty_points", "expiry_date"},
          "Purpose": {"name", "purpose_name", "needs_no_consent"},
          "Consent": {"name", "customer", "purpose", "channel", "status", "modified"}}


def known(doctype) -> set:
    for k, v in THEIRS.items():
        if doctype == k or doctype.endswith(" " + k) and k in ("Purpose", "Consent"):
            return v
    own = {d["name"]: d for d in manifest()["doctypes"]}.get(doctype.replace(seg.PREFIX, "PP SEG", 1))
    return {f["fieldname"] for f in own["fields"]} | {"name", "modified", "workflow_state"} if own else set()


def _ok(v, op, want):
    if op == "=":
        return v == want or str(v) == str(want)
    if op == "!=":
        return str(v) != str(want)
    if op == "in":
        return v in want
    if op == "not in":
        return v not in want
    if op == "is":
        return bool(v) == (want == "set")
    if isinstance(v, (int, float)) or isinstance(want, (int, float)):
        a, b = float(v or 0), float(want or 0)
    else:
        a, b = str(v or ""), str(want)
    return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[op]


class Shop:
    def __init__(self, zone="UTC"):
        self.zone = zone
        self.profiles = [{"name": "Till A", "customer": "Walk-in", "warehouse": "Store A"},
                         {"name": "Till B", "customer": "Walk-in B", "warehouse": "Store B"}]
        # the till puts a sale nobody is named on, on its store's Cash Customer: Store A's is the till's own too, Store D's
        # is on no till, Store E has none
        # the store tree: every store under All stores, Store B alone in the group North
        self.warehouses = [{"name": "Store A", "custom_cash_customer": "Walk-in", "lft": 2, "rgt": 3},
                           {"name": "Store D", "custom_cash_customer": "Cash D", "lft": 4, "rgt": 5},
                           {"name": "Store E", "custom_cash_customer": None, "lft": 6, "rgt": 7},
                           {"name": "North", "custom_cash_customer": None, "lft": 8, "rgt": 11},
                           {"name": "Store B", "custom_cash_customer": None, "lft": 9, "rgt": 10},
                           {"name": "All stores", "custom_cash_customer": None, "lft": 1, "rgt": 12}]
        self.programs, self.levels, self.journal = [], [], []
        self.loyalty_error = None                    # what a read of the loyalty records raises
        self.late = None                             # called before each read of a sale's lines: a slow site
        self.no_warehouse_right = False              # a site not updated: the app's role has no Read on Warehouse
        self.invoices, self.customers, self.records = [], {}, {}
        self.purposes = {"Offers and news": {"name": "Offers and news", "needs_no_consent": 0},
                         "Service messages": {"name": "Service messages", "needs_no_consent": 1}}
        self.consents = []
        self.settings = {"worked_out_on": None, "customers": 0, "still_to_write": 0}
        self.calls, self.writes, self.refuse, self.n, self.consent_missing = [], [], set(), 0, False
        self.consent_slow = False

    def update_site(self):
        """The site takes 0.4.0: its settings answer the new tick box at 0."""
        self.settings.update(loyalty_read=0, loyalty_note="")

    # --- the retailer's own records, as a test sets them up
    def program(self, name, levels=(), grace=None):
        self.programs.append({"name": name, "points_expiry_override_allowed": 0 if grace is None else 1,
                              "grace_period_allowed_for_points_expiry_date_override": 30 if grace is None else grace})
        self.levels += [{"name": n, "loyalty_program": name, "minimum_value_to_attain_this_level": at} for n, at in levels]

    def member(self, name, program, level, *lots, **kw):
        """A loyalty member with (expiry day, points) rows in the journal."""
        if name not in self.customers:
            self.customer(name, **kw)
        self.customers[name].update(custom_loyalty_member=1, custom_loyaltyprogram=program, custom_current_level=level)
        self.journal += [{"customer": name, "loyalty_program": program, "loyalty_points": p, "expiry_date": d} for d, p in lots]

    def customer(self, name, group="Individual", disabled=0, modified="2026-01-01 00:00:00"):
        self.customers[name] = {"name": name, "customer_group": group, "disabled": disabled, "modified": modified}

    def sale(self, name, customer, day, net, till="Till A", mode="Sale", ret=False, docstatus=1, changes=None, lines=None):
        """``changes``: the order (or quotation) this one was made from; a changed order stays submitted beside it.
        ``lines``: {item group: its net}, else all of it is Soap."""
        self.invoices.append({"name": name, "customer": customer, "posting_date": day, "pos_profile": till,
                              "base_net_total": -abs(net) if ret else net, "docstatus": docstatus,
                              "is_return": 1 if ret else 0, "transaction_mode": "Return" if ret else mode, "custom_pos_recall_reference": changes,
                              "return_against": None,
                              "lines": {g: -abs(v) if ret else v for g, v in (lines or {"Soap": net}).items()}})

    def cancel(self, name, order, day, net):
        """An order's cancel, whole or in part (``net``), as the till books it: a return in the mode *Order* that names it."""
        o = next(i for i in self.invoices if i["name"] == order)
        self.sale(name, o["customer"], day, net, till=o["pos_profile"], ret=True)
        self.invoices[-1].update(transaction_mode="Order", return_against=order)

    def segment(self, name, state=None, stores=(), groups=(), **conds):
        doc = dict({"segment_name": name, "workflow_state": state or seg.ACTIVE, "size_now": 0, "still_to_come": 0,
                    "note": "", "home_stores": [{"store": s} for s in stores],
                    "customer_groups": [{"customer_group": g} for g in groups]}, **conds)
        self.records[name] = dict(doc, name=name, _dt=seg.SEGMENT, modified="2026-01-01 00:00:00")
        return name

    def consent(self, customer, channel, status="Given", modified="2026-12-01 10:00:00", purpose="Offers and news"):
        self.consents.append({"customer": customer, "channel": channel, "status": status, "purpose": purpose,
                              "modified": modified})

    # --- the record API
    def doc(self, doctype, name):
        self.calls.append(("doc", doctype))
        if doctype == "System Settings":
            return {"time_zone": self.zone}
        if doctype == seg.SETTINGS:
            return dict(self.settings)
        rec = self.records.get(name)
        if rec and rec["_dt"] == doctype:
            return {k: v for k, v in rec.items() if k != "_dt"}
        raise app.TenantError(f"GET {doctype} -> HTTP 404", 404)

    def _source(self, doctype):
        if doctype == "POS Profile":
            return [dict(p) for p in self.profiles]
        if doctype == "Warehouse" and not self.no_warehouse_right:
            return [dict(w) for w in self.warehouses]
        if doctype == "Customer":
            return [dict(c) for c in self.customers.values()]
        if doctype.startswith("Loyalty "):
            if self.loyalty_error:
                raise self.loyalty_error
            return [dict(r) for r in {"Loyalty Setup": self.programs, "Loyalty Level": self.levels, "Loyalty Journal": self.journal}[doctype]]
        if doctype in (seg.ACTIVITY, seg.MEMBER, seg.SEGMENT, seg.BOUGHT):
            return [dict(r) for r in self.records.values() if r["_dt"] == doctype]
        if doctype.endswith(" Purpose") or doctype.endswith(" Consent"):
            if self.consent_missing:
                raise app.TenantError(f"GET {doctype} -> HTTP 403", 403, "PermissionError")
            if self.consent_slow:
                raise app.TenantError(f"GET {doctype} -> TimeoutError")
            return [dict(p) for p in self.purposes.values()] if doctype.endswith(" Purpose") else \
                [dict(c) for c in self.consents]
        if doctype == "POS Invoice":
            return [dict(i) for i in self.invoices]
        raise app.TenantError(f"GET {doctype} -> HTTP 403", 403)

    def rows(self, doctype, fields, filters, order_by="", limit=0, group_by="", start=0, named=False):
        self.calls.append(("rows", doctype, [list(f) for f in filters], group_by, start, named))
        of_lines = any(seg.LINE in f for f in fields)
        if of_lines:                                  # a read of the sales' lines, each with its sale's own fields
            if self.late:
                self.late()
            fields = [f.replace(f"{seg.LINE}.", "").replace("items.item_group as item_group", "item_group") for f in fields]
            group_by = group_by.replace(f"{seg.LINE}.", "")
        cols = [f[0] for f in filters] + [g.strip() for g in group_by.split(",") if g.strip()] + \
            [(SUM.fullmatch(f).group(2) if SUM.fullmatch(f) else f) for f in fields] + \
            [p.strip().split(" ")[0] for p in order_by.split(",") if p.strip()]
        bad = [c for c in cols if c not in known(doctype) | ({"item_group", "base_net_amount"} if of_lines else set())]
        if bad and doctype in THEIRS or bad and known(doctype):
            raise app.TenantError(f"GET {doctype} -> HTTP 417 ({bad})", 417, "DataError")
        src = self._source(doctype)
        if of_lines:
            src = [dict(r, item_group=g, base_net_amount=v) for r in src for g, v in r["lines"].items()]
        src = [r for r in src if all(_ok(r.get(f[0]), f[1], f[2]) for f in filters)]
        sums = {m.group(3): (m.group(1), m.group(2)) for m in (SUM.fullmatch(f) for f in fields) if m}
        plain = [f for f in fields if not SUM.fullmatch(f)]
        if sums:
            keys = [g.strip() for g in group_by.split(",")] if group_by else []
            groups: dict = {}
            for r in src:
                groups.setdefault(tuple(r.get(k) for k in keys), []).append(r)
            out = []
            for k, rs in groups.items():
                row = dict(zip(keys, k))
                row.update({f: rs[0].get(f) for f in plain if f not in row})
                for alias, (fn, col) in sums.items():
                    vals = [r.get(col) for r in rs]
                    row[alias] = len(vals) if fn == "count" else sum(float(v or 0) for v in vals) if fn == "sum" \
                        else min(vals) if fn == "min" else max(str(v) for v in vals)
                out.append(row)
            if not keys and not out:
                out = [{a: 0 for a in sums}]
        else:
            out = src
        for part in reversed([p.strip() for p in order_by.split(",") if p.strip()]):
            key, _, way = part.partition(" ")        # sorted before the columns are cut, as the site's database does
            out.sort(key=lambda x: str(x.get(key) or ""), reverse=way.strip() == "desc")
        if not sums:
            out = [{f: r.get(f) for f in plain} for r in out]
        out = out[start:]
        return out[:limit] if limit else out

    def insert(self, doctype, body):
        self.n += 1
        if body.get("customer") in self.refuse:
            raise app.TenantError(f"POST {doctype} -> HTTP 417", 417, "ValidationError")
        if doctype == seg.MEMBER and body.get("segment") not in self.records:
            raise app.TenantError(f"POST {doctype} -> HTTP 417", 417, "LinkValidationError")
        level = body.get("loyalty_level")
        if level and level not in {x["name"] for x in self.levels}:
            raise app.TenantError(f"POST {doctype} -> HTTP 417", 417, "LinkValidationError")
        name = f"{ {seg.MEMBER: 'SEG-M', seg.BOUGHT: 'SEG-B'}.get(doctype, 'SEG-A')}-{self.n:07d}"
        rec = dict(body, name=name, _dt=doctype, modified=f"2026-12-16 00:00:{self.n % 60:02d}")
        self.records[name] = rec
        self.writes.append(("insert", doctype, name, dict(body)))
        return {k: v for k, v in rec.items() if k != "_dt"}

    def update(self, doctype, name, body):
        if name in self.refuse:
            raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, "ValidationError")
        self.writes.append(("update", doctype, name, dict(body)))
        if doctype == seg.SETTINGS:
            self.settings.update(body)
            return dict(self.settings)
        self.records[name].update(body, modified="2026-12-16 12:00:00")
        return dict(self.records[name])

    def delete(self, doctype, name):
        if name in self.refuse:
            raise app.TenantError(f"DELETE {doctype} -> HTTP 417", 417, "LinkExistsError")
        self.writes.append(("delete", doctype, name, None))
        del self.records[name]

    # --- what a test reads back
    def activity(self):
        return {r["customer"]: r for r in self.records.values() if r["_dt"] == seg.ACTIVITY}

    def members(self, segment):
        return sorted(r["customer"] for r in self.records.values() if r["_dt"] == seg.MEMBER and r["segment"] == segment)


    def bought(self):
        return {(r["segment"], r["store"]): r for r in self.records.values() if r["_dt"] == seg.BOUGHT}


SECRET, BUYS_SECRET = "count-secret", "buys-secret"


def service(shop, now, clock=None):
    """S79's service for one retailer, the stand-in as its door and ``now`` its clock (seconds since 1970)."""
    return app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s", "IVN_COUNT_SECRET": SECRET, "IVN_BUYS_SECRET": BUYS_SECRET,
                        "SEG_PREFIX": "PP SEG", "SEG_CONSENT_PREFIX": "PP CNS"}, tenant=shop, now=lambda: now,
                       **({"clock": clock} if clock else {}))


def manifest() -> dict:
    with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)
