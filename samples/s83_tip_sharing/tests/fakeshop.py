"""A stand-in for the retailer's record API: it knows only the fields the service may ask for (another name is refused, as the
site refuses it), leaves empty fields out of a record read on its own, refuses a save made on an older copy, a second record
of one name, a change to a locked sheet, and a step the workflow does not have. ``Till`` rings what a store rings."""

import copy
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import tip  # noqa: E402

MANIFEST = json.load(open(os.path.join(os.path.dirname(HERE), "manifest.json")))
APP_USER = "app@integration.example"
KNOWN = {
    "POS Profile": {"name", "warehouse", "company"},
    "Company": {"name", "default_currency"},
    "Mode of Payment": {"name", "type"},
    "POS Opening Entry": {"name", "pos_profile", "posting_date", "status", "pos_closing_entry", "custom_shift_start_on_terminal", "docstatus"},
    "Retail Time Clock Entry": {"name", "user", "store", "clock_in", "clock_out", "status", "hours", "needs_review"},
    "POS Invoice": {"name", "custom_pos_opening_entry", "pos_profile", "owner", "custom_mpos_check.server", "posting_date", "custom_mpos_tip_amount", "docstatus"},
    "Journal Entry": {"name", "custom_reference_1", "custom_reference_2", "custom_reference_3", "total_debit", "posting_date", "docstatus"},
}
STORE, CO = "Harbor Grill - HG", "Harbor Group"


class Shop:
    def __init__(self, rule_made="2026-12-16 09:00:00"):
        self.t = {k: [] for k in KNOWN}
        self.t["Company"] = [{"name": CO, "default_currency": "USD"}]
        self.t["Mode of Payment"] = [{"name": "Cash", "type": "Cash"}, {"name": "Credit Card", "type": "Bank"}]
        self.settings = {"time_zone": "America/New_York", "number_format": "#,###.##", "currency_precision": ""}
        self.rules, self.sheets, self.names = {}, {}, {}
        self.flow = [{k: s.get(k) for k in ("state", "action", "next_state", "allowed", "condition")} for s in copy.deepcopy(MANIFEST["workflows"][0]["transitions"])]
        self.sets = {s["state"]: s.get("update_value") for s in MANIFEST["workflows"][0]["states"] if "update_field" in s}
        self.locked = {"states": set(MANIFEST["save_rules"][0]["states"]), "fields": MANIFEST["save_rules"][0]["locked_fields"]}
        self.made, self.tick, self.calls, self.writes, self.refuse, self.before = rule_made, 0, [], [], None, None
        self.till(STORE, "Grill-1")

    # ---- what the retailer has ----
    def till(self, store, name):
        self.t["POS Profile"].append({"name": name, "warehouse": store, "company": CO})

    def rule(self, store=STORE, how=tip.HOURS, people=(), roles=(), **kw):
        self.rules[store] = {"name": store, "store": store, "how": how, "share_cash": 0, "week_starts_on": "Monday", "creation": self.made, "modified": self._now(),
                             "people": [self._person(p, a, r) for p, a, r in people], "roles": [{"tip_role": r, "percent": x} for r, x in roles], **kw}
        return self.rules[store]

    def _person(self, p, a=None, r=None):
        return {"name": f"row-{p}", "person": p, "person_name": self.names.get(p, p.title()), "in_pool": a, "tip_role": r}

    def open(self, date, till="Grill-1", status="Open", terminal=None):
        name = f"OPE-{len(self.t['POS Opening Entry']) + 1}"
        self.t["POS Opening Entry"].append({"name": name, "pos_profile": till, "posting_date": date, "status": status, "docstatus": 1,
                                            "pos_closing_entry": None, "custom_shift_start_on_terminal": terminal or till})
        return name

    def close(self, name):
        o = next(o for o in self.t["POS Opening Entry"] if o["name"] == name)
        self.closings = getattr(self, "closings", 0) + 1
        o.update(status="Closed", pos_closing_entry=f"CLO-{self.closings}")

    def reopen(self, name):
        next(o for o in self.t["POS Opening Entry"] if o["name"] == name).update(status="Open", pos_closing_entry=None)

    def sell(self, opening, who, legs, on=None, server=None, docstatus=1, kinds=None):
        """One tipped sale: ``legs`` [(mode, amount)], one journal each; ``kinds`` names another kind for a leg."""
        o = next(o for o in self.t["POS Opening Entry"] if o["name"] == opening)
        name, on = f"INV-{len(self.t['POS Invoice']) + 1}", on or o["posting_date"]
        assert o["status"] == "Open", "the site books no sale into a closed day"
        kinds = kinds or ["Tip"] * len(legs)
        self.t["POS Invoice"].append({"name": name, "custom_pos_opening_entry": opening, "pos_profile": o["pos_profile"], "owner": who, "custom_mpos_check.server": server,
                                      "posting_date": on, "custom_mpos_tip_amount": sum(a for (_, a), k in zip(legs, kinds) if k == "Tip"), "docstatus": docstatus})
        for (mode, amount), kind in zip(legs, kinds):
            self.t["Journal Entry"].append({"name": f"JE-{len(self.t['Journal Entry']) + 1}", "custom_reference_1": name, "custom_reference_2": kind,
                                            "custom_reference_3": mode, "total_debit": amount, "posting_date": on, "docstatus": 1})
        return name

    def shift(self, who, start, hours=None, store=STORE, review=0):
        at = datetime.datetime.fromisoformat(start)
        row = {"name": f"CLK-{len(self.t['Retail Time Clock Entry']) + 1}", "user": who, "store": store, "clock_in": str(at), "clock_out": None, "status": "Clocked in",
               "hours": 0, "needs_review": review}
        if hours is not None:
            row.update(clock_out=str(at + datetime.timedelta(hours=hours)), status="Clocked out", hours=hours)
        self.t["Retail Time Clock Entry"].append(row)
        return row

    # ---- the record API ----
    def _now(self):
        self.tick += 1
        return f"2027-01-01 00:00:00.{self.tick:06d}"

    def _called(self, *what):
        self.calls.append(what)
        if self.refuse and self.refuse(what):
            raise app.TenantError("refused", 403)

    @staticmethod
    def _fits(row, f):
        field, op, v = f
        x = row.get(field)
        if op == "is":
            return bool(x) == (v == "set")
        if op == "in":
            return x in v
        if op == "!=":
            return x != v
        if x is None:
            return False
        return {"=": x == v, ">": x > v, ">=": str(x) >= str(v), "<": str(x) < str(v), "<=": str(x) <= str(v)}[op]

    def rows(self, doctype, fields, filters, timeout=None):
        self._called("rows", doctype, json.dumps(filters))
        if doctype == tip.RULE and any(f.startswith("people.") for f in fields):
            return [{"name": r["name"], "person": p["person"]} for r in self.rules.values() for p in r["people"]]
        if doctype in (tip.RULE, tip.SHEET):
            table = (self.rules if doctype == tip.RULE else self.sheets).values()
        else:
            asked = {f.split(" as ")[0] for f in fields} | {f[0] for f in filters}
            if asked - KNOWN[doctype]:
                raise app.TenantError(f"unknown field {asked - KNOWN[doctype]}", 417)
            table = self.t[doctype]
        return [{f.split(" as ")[-1]: r.get(f.split(" as ")[0]) for f in fields} for r in table if all(self._fits(r, f) for f in filters)]

    def doc(self, doctype, name, timeout=None):
        self._called("doc", doctype, name)
        if doctype == "System Settings":
            return dict(self.settings)
        table = {tip.RULE: self.rules, tip.SHEET: self.sheets}[doctype]
        if name not in table:
            raise app.TenantError("not found", 404, "DoesNotExistError")
        return {k: v for k, v in copy.deepcopy(table[name]).items() if v not in (None, "")}

    def insert(self, doctype, body, timeout=None):
        self._called("insert", doctype)
        name = f"TIP-{body['store']}-{body['week_from']}"
        if name in self.sheets:
            raise app.TenantError("duplicate", 409, "DuplicateEntryError")
        self.sheets[name] = {**copy.deepcopy(body), "name": name, "workflow_state": tip.DRAFT, "modified": self._now(), "modified_by": APP_USER, "by_hand": []}
        self._fetch(self.sheets[name])
        self.writes.append(("insert", name))
        return self.doc(doctype, name)

    def _fetch(self, sheet):
        for r in sheet.get("shares") or []:
            r.setdefault("person_name", self.names.get(r["person"], r["person"].title()))

    def update(self, doctype, name, body, timeout=None, user=APP_USER, roles=("PP TIP Integration",)):
        self._called("update", doctype, name)
        if self.before:                                     # someone saves in the same second
            f, self.before = self.before, None
            f()
        rec = {tip.RULE: self.rules, tip.SHEET: self.sheets}[doctype][name]
        body = copy.deepcopy(body)
        if "modified" in body and body.pop("modified") != rec["modified"]:
            raise app.TenantError("stale", 417, "TimestampMismatchError")
        to = body.get("workflow_state", rec.get("workflow_state"))
        if doctype == tip.SHEET:
            if to != rec["workflow_state"]:
                self._step(rec, to, roles)
            if rec["workflow_state"] in self.locked["states"]:
                wrong = [k for k in self.locked["fields"] if k in body and body[k] != rec.get(k)]
                if wrong:
                    raise app.TenantError(f"locked {wrong}", 417, "ValidationError")
        if doctype == tip.RULE and "people" in body:
            assert all("person_name" not in r for r in body["people"])
            body["people"] = [self._person(r["person"], r.get("in_pool"), r.get("tip_role")) for r in body["people"]]
        rec.update(body, modified=self._now(), modified_by=user)
        if doctype == tip.SHEET:
            self._fetch(rec)
            self.writes.append(("update", name))
        return self.doc(doctype, name)

    def _step(self, rec, to, roles):
        for s in self.flow:
            if s["state"] == rec["workflow_state"] and s["next_state"] == to and s["allowed"] in roles:
                if not s.get("condition") or (rec.get("checked_move") == "Send" and rec["modified_by"].endswith("@integration.example")):
                    return
        raise app.TenantError("no step", 417, "WorkflowPermissionError")

    # ---- a person in Desk ----
    def person(self, name, action, *roles):
        rec = self.sheets[name]
        s = next((s for s in self.flow if s["state"] == rec["workflow_state"] and s["action"].endswith(action) and s["allowed"] in roles and not s.get("condition")), None)
        if not s:
            raise AssertionError(f"no {action} at {rec['workflow_state']} for {roles}")
        self.update(tip.SHEET, name, {"workflow_state": s["next_state"]}, user="person@shop.example", roles=roles)
        if s["next_state"] in self.sets:
            rec["finished_as"] = self.sets[s["next_state"]]

    def by_hand(self, name, *lines):
        self.update(tip.SHEET, name, {"by_hand": [{"person": p, "amount": a, "why": "said so"} for p, a in lines]}, user="mia@shop.example")
