"""A stand-in for the retailer's site, as S89's service meets it: the record API, the workflow's own step call, a stock receipt that
books, gift cards and their balances, and the till's pickup of the page's answer. What it enforces was measured on a real site
(``development`` of 23 December 2026): a record read on its own leaves its empty fields out; a list read of a field that is not
there answers 417; a save that carries an older ``modified`` is refused; a workflow step is given once, to its role, when its
condition holds; the workflow, never a write, sets the finished mark; a serial in stock is not received again; a balance record
SETS the balance. The workflow is read from the manifest, so a test may change it as a retailer does."""

import copy
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import trd  # noqa: E402

MANIFEST = json.load(open(os.path.join(os.path.dirname(HERE), "manifest.json")))
STORE, STORE2, TILL, TILL2, PLACE, PLACE2 = "Main St - A", "Mall - A", "Main till", "Mall till", "Trade-ins Main - A", "Trade-ins Mall - A"
CO, LIABILITY, BY = "Acme", "Gift cards - A", "pp_trd@integration.example"
STD = {"name", "creation", "modified", "modified_by", "owner", "docstatus"}
KNOWN = {
    "Serial No": {"item_code", "warehouse"}, "Item": {*app.ITEM, *app.CARD_ITEM}, "Warehouse": {"company", "is_group", "disabled", "pp_trd_location", "pp_trd_limit"},
    "POS Profile": {"warehouse", "disabled", "company", "currency", "custom_payment_template"}, "Payment Template": set(), "Mode of Payment": {"type", "enabled"},
    "Account": {"account_type", "is_group", "disabled"}, "Company": {"default_currency", "enable_perpetual_inventory"}, "Stock Settings": {"allow_existing_serial_no"},
    "Stock Entry": {"pp_trd_trade_in", "stock_entry_type", "company", "items"}, "Gift Card": {"serial_number", "item_code", "total", "balance", "warehouse", "pp_trd_trade_in"}, "Gift Card Balance": {"gift_card", "balance"},
    "POS Invoice": {"return_against", "is_return", "posting_date"},
    **{d["name"]: {f["fieldname"] for f in d["fields"]} | {"workflow_state"} for d in MANIFEST["doctypes"]}}
CHILD = {"accounts", "payments", "payment_details", "items"}


def refuse(kind, code=417, words=""):
    raise app.TenantError(f"{kind}", code, kind, words)


class Shop:
    def __init__(self):
        self.n, self.day, self.lock, self.log, self.faults, self.seen = 0, "2027-02-10", threading.RLock(), [], [], []
        self.answers, self.answered = {}, set()                      # nonce → the till's picked-up details
        wf = MANIFEST["workflows"][0]
        self.states, self.steps = copy.deepcopy(wf["states"]), copy.deepcopy(wf["transitions"])
        self.used = {}                                               # card → the sale that holds it (a parked one too)
        self.t = {dt: {} for dt in KNOWN}
        self.put("Company", CO, default_currency="USD", enable_perpetual_inventory=1)
        self.put("Stock Settings", "Stock Settings", allow_existing_serial_no=1)
        for store, place, till, limit in ((STORE, PLACE, TILL, 200), (STORE2, PLACE2, TILL2, 0)):
            self.put("Warehouse", store, company=CO, is_group=0, disabled=0, pp_trd_location=place, pp_trd_limit=limit)
            self.put("Warehouse", place, company=CO, is_group=0, disabled=0)
            self.put("POS Profile", till, warehouse=store, disabled=0, company=CO, currency="USD", payments=[{"mode_of_payment": "Cash"}, {"mode_of_payment": "Gift card"}])
        self.put("Account", LIABILITY, account_type="", is_group=0, disabled=0)
        self.put("Mode of Payment", "Gift card", type="Gift Certificate", enabled=1, accounts=[{"company": CO, "default_account": LIABILITY}])
        self.put("Item", "CREDIT", item_name="Trade-in credit", disabled=0, custom_is_gift_card=1, custom_allow_multiple_redemptions=1, custom_expiry_days=0, custom_recharge=0, custom_cashback=0, custom_use_as_store_credit=0)
        for code, name in (("P13", "Phone 13"), ("U13", "Used Phone 13"), ("P12", "Phone 12")):
            self.put("Item", code, item_name=name, disabled=0, end_of_life="2099-12-31", is_stock_item=1, has_serial_no=1, valuation_method="", use_serial_no_wise_valuation=1)
        self.put(trd.SETTINGS, trd.THE_ONE, title=trd.THE_ONE, enabled=1, card_item="CREDIT")
        self.put(trd.PRICE, "P13", item="P13", stock_item="U13", enabled=1, like_new=250, good=180, worn=90)
        self.put(trd.PRICE, "P12", item="P12", stock_item="U13", enabled=1, like_new=150, good=0, worn=40)

    # ── the test's own side ──
    def put(self, dt, name, **kw):
        self.t[dt][name] = {"name": name, "docstatus": 0, "creation": f"{self.day} 09:00:00", "modified": "m0", "modified_by": "Administrator", **kw}
        return self.t[dt][name]

    def trades(self):
        return list(self.t[trd.TRADE].values())

    def made(self, name):
        """([receipts' docstatus], [[balance, total] of each card], [each balance record]) of a trade-in."""
        cards = [c for c in self.t["Gift Card"].values() if c.get("pp_trd_trade_in") == name]
        return ([r["docstatus"] for r in self.t["Stock Entry"].values() if r.get("pp_trd_trade_in") == name], [[c["balance"], c["total"]] for c in cards],
                [b["balance"] for b in self.t["Gift Card Balance"].values() if b["gift_card"] in {c["name"] for c in cards}])

    def person(self, name, action, role="Retail Manager", user="maya@acme.example"):
        """A step a person takes in Desk, under Actions."""
        return self.step(name, action, {role}, user)

    def fail(self, verb, doctype, times=1, after=False, error=None):
        """The next ``times`` calls of ``verb`` on ``doctype`` fail; ``after``: the site did it and its answer was lost."""
        self.faults.append([verb, doctype, times, after, error or app.TenantError("no answer")])

    def _fault(self, verb, doctype, late):
        for f in self.faults:
            if f[0] == verb and f[1] == doctype and f[3] == late and f[2] > 0:
                f[2] -= 1
                raise f[4]

    def _tick(self):
        self.n += 1
        return f"m{self.n}"

    # ── the site's side: the door's own names ──
    def doc(self, dt, name):
        with self.lock:
            self._fault("doc", dt, False)
            self.seen.append(("doc", dt, "*"))
            if name not in self.t[dt]:
                refuse("DoesNotExistError", 404)
            return {k: copy.deepcopy(v) for k, v in self.t[dt][name].items() if v not in (None, "")}

    def rows(self, dt, fields, filters, limit=0, order_by="", timeout=None):
        with self.lock:
            self._fault("rows", dt, False)
            self.seen.append(("rows", dt, tuple(fields)))
            line = len(json.dumps([fields, filters]))
            assert line < 4000, "the request line is too long for a real site"
            want, table = [], None
            for f in fields:
                path, _, alias = f.partition(" as ")
                head, _, col = path.partition(".")
                if col:
                    assert head in CHILD, f
                    table = head
                elif path not in KNOWN[dt] | STD:
                    refuse("DataError")
                want.append((path, alias or path))
            out = []
            for r in self.t[dt].values():
                if all(self._holds(dt, r, f) for f in filters):
                    for c in (r.get(table) or [{}]) if table else [{}]:
                        out.append({alias: copy.deepcopy(c.get(p.split(".")[1]) if "." in p else r.get(p)) for p, alias in want})
            if order_by.startswith("creation"):
                out.reverse() if order_by.endswith("desc") else None
            return out[:limit] if limit else out

    def _holds(self, dt, r, f):
        field, op, value = f
        if field not in KNOWN[dt] | STD:
            refuse("DataError")
        v = r.get(field)
        if op == "is":
            return (v not in (None, "")) == (value == "set")
        if op == "Timespan":
            day = str(v)[:10]
            return day == self.day if value == "today" else day <= self.day
        if op == "in":
            return v in value
        v, value = (v or 0, value) if isinstance(value, (int, float)) else (v or "", value)
        return {"=": v == value, "!=": v != value}[op]

    def insert(self, dt, body):
        with self.lock:
            self._fault("insert", dt, False)
            bad = set(body) - KNOWN[dt] - STD
            assert not bad, f"{dt} has no {bad}"
            if dt == trd.TRADE:
                if any(r.get("open_serial") == body["open_serial"] for r in self.trades()):
                    refuse("UniqueValidationError", 409)
                self.n += 1
                name = f"TRD-{self.n:05d}"
                row = self.put(dt, name, **body, workflow_state=self.states[0]["state"], finished_as="")
            elif dt == "Stock Entry":
                name, item = f"STE-{len(self.t[dt]) + 1}", body["items"][0]
                unit = self.t["Serial No"].get(item["serial_no"])
                if self.t["Item"][item["item_code"]]["disabled"]:
                    refuse("ValidationError", 417, "Item is not active")
                if unit and unit.get("warehouse"):
                    refuse("SerialNoDuplicateError", 417, f"Serial No {item['serial_no']} is already present in the warehouse {unit['warehouse']}.")
                assert item["basic_rate"] > 0 and item["expense_account"] and body["docstatus"] == 1
                row = self.put(dt, name, **body)
                self.t["Serial No"][item["serial_no"]] = {"name": item["serial_no"], "item_code": item["item_code"], "warehouse": item["t_warehouse"]}
            elif dt == "Gift Card":
                name = body["serial_number"]
                if name in self.t[dt]:
                    refuse("DuplicateEntryError", 409)
                row = self.put(dt, name, **body)
            else:
                name = f"BAL-{len(self.t[dt]) + 1}"
                row = self.put(dt, name, **body)
                self.t["Gift Card"][body["gift_card"]]["balance"] = body["balance"]
            row.update(modified=self._tick(), modified_by=BY)
            self.log.append(("insert", dt, name))
            self._fault("insert", dt, True)
            return copy.deepcopy(row)

    def update(self, dt, name, body):
        with self.lock:
            self._fault("update", dt, False)
            row = self.t[dt][name]
            if "modified" in body and body["modified"] != row["modified"]:
                refuse("TimestampMismatchError")
            bad = set(body) - KNOWN[dt] - STD
            assert not bad, f"{dt} has no {bad}"
            assert "workflow_state" not in body and "finished_as" not in body, "a step is the workflow's, never a write"
            if dt == "Stock Entry" and body.get("docstatus") == 2:
                unit = self.t["Serial No"][row["items"][0]["serial_no"]]
                if unit["warehouse"] != row["items"][0]["t_warehouse"]:
                    refuse("ValidationError", 417, "The serial number is not in the location")
                unit["warehouse"] = None
            row.update({k: v for k, v in body.items() if k != "modified"}, modified=self._tick(), modified_by=BY)
            self.log.append(("update", dt, name))
            self._fault("update", dt, True)
            return {k: copy.deepcopy(v) for k, v in row.items() if v not in (None, "")}

    def step(self, name, action, roles, user):
        with self.lock:
            row = self.t[trd.TRADE][name]
            for t in self.steps:
                if t["state"] == row["workflow_state"] and t["action"] == action and t["allowed"] in roles:
                    if t.get("condition"):
                        doc = type("Doc", (), {"checked_move": row.get("checked_move"), "modified_by": row["modified_by"]})
                        if not eval(t["condition"], {"__builtins__": {}}, {"doc": doc}):          # the manifest's own words, on the record as saved
                            continue
                    to = next(s for s in self.states if s["state"] == t["next_state"])
                    row["workflow_state"] = to["state"]
                    if to.get("update_field"):
                        row[to["update_field"]] = to.get("update_value") or ""
                    row.update(modified=self._tick(), modified_by=user)
                    return {k: copy.deepcopy(v) for k, v in row.items() if v not in (None, "")}
            refuse("WorkflowTransitionError", 417, "Not a valid Workflow Action")

    def method(self, name, body):
        with self.lock:
            what = name.rsplit(".", 1)[-1]
            self._fault("method", what, False)
            if what == "get_gift_card_status":
                return {"redeemed": bool(self.used.get(body["gift_card_no"]))}
            assert what == "apply_workflow"
            out = self.step(body["doc"]["name"], body["action"], {"PP TRD Integration"}, BY)
            self._fault("method", what, True)
            return out

    def answer(self, raw, ts, sig):
        with self.lock:
            self._fault("answer", "page", False)
            body = json.loads(raw)
            if body["ctx_nonce"] in self.answered:
                refuse("DuplicateEntryError", 409)
            self.answered.add(body["ctx_nonce"])
            for r in body["result"]["sale_attributes"]:
                assert 0 < len(r["attribute_value"]) <= 140 and r["sale_attribute"] in {a["name"] for a in MANIFEST["sale_attributes"]}
            self.answers[body["ctx_nonce"]] = ({r["sale_attribute"]: r["attribute_value"] for r in body["result"]["sale_attributes"]}, raw, ts, sig)
