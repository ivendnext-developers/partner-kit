"""A stand-in retailer for S95's tests: the record types the service reads, the record API's list read with its child tables joined and its
sums, and the app's own records and workflow as ``manifest.json`` ships them. A save is refused when it names a field the record has not, or
changes one a person typed; a promotion's when it is not a plan's own, or names one of its two dates alone, as a site does; a step of the
workflow when it is not offered. ``mail`` holds what the notifications would send."""

import copy
import datetime
import itertools
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
FIELD = re.compile(r"^`tab(.+?)`\.(\w+)(?: as (\w+))?$")
SUM = re.compile(r"^sum\((?:`tab(.+?)`\.)?(\w+)\) as (\w+)$")
CHILD = {"Retail Service Mode": "modes", "Sales Taxes and Charges": "taxes", "Item Tax": "taxes", "Item Tax Template Detail": "taxes", "UOM Conversion Detail": "uoms", "POS Invoice Item": "items", "Packed Item": "packed_items",
         "Transaction Promotion Bonus Buys Detail": "custom_promotions", "Promotion Buy Side": "table_buy_items", "Promotion Get Side": "table_get_items", "Promotion Applicability Detail": "table_applicable_source"}
OFFER, SERVICE = "Promotion Bonus Buys Master", "pp_mdp@integration.example"
TODAY = datetime.date(2026, 12, 28)          # the Monday example A is read on
SYSTEM = {"time_zone": "UTC", "first_day_of_the_week": "Monday", "rounding_method": "Commercial Rounding", "number_format": "#,###.##", "currency_precision": "", "use_number_format_from_currency": 0}


def ago(days, today=TODAY):
    return (today - datetime.timedelta(days=days)).isoformat()


class Door:
    def __init__(self, mdp, app, today=TODAY, flow=None):
        self.mdp, self.app, self.today = mdp, app, today
        self.t: dict = {}
        self.count, self.calls, self.ends, self.fail = 0, [], [], None
        with open(os.path.join(os.path.dirname(HERE), "manifest.json"), encoding="utf-8") as f:
            manifest = json.loads(f.read().replace("PP MDP", mdp.PREFIX))
        shipped, self.flow, self.notes, self.mail = manifest["doctypes"], flow or manifest["workflows"][0], manifest["notifications"], []
        self.shape = {d["name"]: {x["fieldname"]: x for x in d["fields"]} for d in shipped}
        self.put("System Settings", "System Settings", **SYSTEM)
        self.put("Selling Settings", "Selling Settings", selling_price_list="Retail", fallback_to_default_price_list=0, validate_selling_price=0)
        self.put("Retail Setting", "Retail Setting", refund_for_promotional_items=1)
        self.put("Company", "Ace", default_currency="USD")
        self.put("Currency", "USD", symbol="$", symbol_on_right=0, number_format="#,###.##")
        self.price_list("Retail")
        self.put("Item Group", "All Item Groups", lft=1, rgt=10, parent_item_group="", taxes=[])
        self.put("Item Group", "Winter", lft=2, rgt=5, parent_item_group="All Item Groups", taxes=[])
        self.put("Item Group", "Coats", lft=3, rgt=4, parent_item_group="Winter", taxes=[])
        self.put("Item Group", "Garden", lft=6, rgt=7, parent_item_group="All Item Groups", taxes=[])

    # ---- what the retailer has ----
    def put(self, doctype, name, **row):
        self.count += 1
        self.t.setdefault(doctype, {})[name] = {"name": name, "modified": f"{self.count:06}", "creation": "2026-11-01 08:00:00", **row}
        return name

    def price_list(self, name, currency="USD"):
        return self.put("Price List", name, currency=currency, selling=1)

    def store(self, name, plist="Retail", till=True, company="Ace", tax="", category="", modes=(), **more):
        self.put("Warehouse", name, **{"company": company, "is_group": 0, "disabled": 0, "custom_is_retail_store": 1, "email_id": f"{name.lower().replace(' ', '.')}@ace.example", "custom_selling_price_list": plist, "custom_item_tax_template": None, **more})
        if till:
            self.put("POS Profile", f"{name} till", warehouse=name, company=company, disabled=0, selling_price_list=plist, taxes_and_charges=tax, tax_category=category, modes=[{"tax_category": m} for m in modes])
        return name

    def item(self, code, name=None, of=None, group="Coats", price=None, plist="Retail", **more):
        self.put("Item", code, **{"item_name": name or code, "item_group": group, "brand": "", "variant_of": of, "has_variants": 0, "stock_uom": "Nos", "sales_uom": None, "disabled": 0, "is_stock_item": 1, "is_sales_item": 1,
                                  "last_purchase_rate": 0, "valuation_rate": 0, "custom_is_gift_card": 0, "custom_is_weighted_item": 0, "uoms": [{"uom": "Nos", "conversion_factor": 1}], "taxes": [], **more})
        if price is not None:
            self.price(code, price, plist)
        return code

    def price(self, item, rate, plist="Retail", since="2026-01-01", upto=None, uom="Nos", **more):
        return self.put("Item Price", f"P{self.count + 1:06}", **{"item_code": item, "price_list": plist, "uom": uom, "packing_unit": 0, "price_list_rate": rate, "valid_from": since, "valid_upto": upto, "selling": 1, "customer": None, "supplier": None, "batch_no": None, **more})

    def stock(self, item, store, units, cost=0, ordered=0):
        self.put("Bin", f"{item}@{store}", item_code=item, warehouse=store, actual_qty=units, ordered_qty=ordered, valuation_rate=cost)

    def moved(self, item, store, qty, on, kind="Sales Invoice", canceled=0):
        """A row of the stock ledger: a sale is below nought."""
        self.put("Stock Ledger Entry", f"L{self.count + 1:06}", item_code=item, warehouse=store, actual_qty=qty, posting_date=on, voucher_type=kind, is_cancelled=canceled)

    def rung(self, item, store, qty, mode="Sale", line_mode="Sale", invoice=None, docstatus=1, credit=None, parts=(), on=None, promo=None, back=0, against=None, older=None, sent_from=None, **line):
        """``promo``: (the promotion, what it took off, the units the till wrote down for it)."""
        rows = [{"promotion_name": promo[0], "item_row_reference": 1, "item_code": item, "store": store, "discount_amount": str(promo[1]), "quantity": str(promo[2] if len(promo) > 2 else qty)}] if promo else []
        me = f"R{self.count + 1:06}"
        return self.put("POS Invoice", me, docstatus=docstatus, transaction_mode=mode, consolidated_invoice=invoice, custom_consolidated_credit_note=credit, posting_date=on or self.today.isoformat(), is_return=back, return_against=against,
                        custom_pos_recall_reference=older, custom_promotions=rows, packed_items=[{"item_code": i, "warehouse": store, "target_warehouse": sent_from, "qty": n, "parent_detail_docname": f"{me}-1"} for i, n in parts],
                 items=[{"name": f"{me}-1", "idx": 1, "item_code": item, "warehouse": store, "target_warehouse": sent_from, "stock_qty": qty, "net_amount": 0, "transaction_mode": line_mode, "custom_is_fulfillment_delivered": 0, "custom_is_fulfillment_returned": 0, **line}])

    def blank(self, doctype):
        return {k: 0 if x["fieldtype"] in ("Check", "Int", "Float", "Currency") else [] if x["fieldtype"] == "Table" else None for k, x in self.shape[doctype].items() if "Break" not in x["fieldtype"]}

    def plan(self, title="Winter", stores=(), steps=(), lines=(), last=None, **more):
        """``steps`` as (first day, percent); ``lines`` as an item, or (item, {starts_at, own_1 …})."""
        rows = [x if isinstance(x, tuple) else (x, {}) for x in lines]
        return self.put(self.mdp.PLAN, f"MDP-{self.count + 1:05}", **{
            **self.blank(self.mdp.PLAN), "plan_title": title, "workflow_state": self.mdp.DRAFT, "owner": "dana@ace.example", "modified_by": "dana@ace.example", "last_day": last, "stores": [{"name": f"s{i}", "store": s} for i, s in enumerate(stores)],
            "steps": [{"name": f"t{i}", "idx": i + 1, "from_date": d, "percent": p} for i, (d, p) in enumerate(steps)], "lines": [{"name": f"l{i}", "idx": i + 1, "item": x, "starts_at": "", **own} for i, (x, own) in enumerate(rows)], **more})

    def offer(self, name, items, stores, start, end, place=9999, percent=10, group=False, bill=0, spares=0, buys=(), title=None):
        """A promotion somebody made by hand."""
        kind = "Item Group" if group else "Item"
        return self.put(OFFER, name, description=title or name, active=1, has_valid_date=1, start_date=start, end_date=end, sequence_number=place, discount_percent=bill, exclude_discounted_items=spares, table_applicable_source=[{"source_type": "Warehouse", "source": s} for s in stores],
                        table_buy_items=[{"source_type": "Item", "source_key": i} for i in buys], table_get_items=[{"source_type": kind, "source_key": i, "uom": "Nos", "discount": percent} for i in items])

    def offers(self, on=None):
        """{promotion: (first day, last day, {size: percent})} of the ticked ones, or of those that run on a day."""
        return {n: (o["start_date"], o["end_date"], {r["source_key"]: r["discount"] for r in o["table_get_items"]}) for n, o in sorted(self.t.get(OFFER, {}).items()) if o["active"] and n.startswith("MDP-") and (not on or o["start_date"] <= on <= o["end_date"])}

    def person(self, name, who="dana@ace.example", **change):
        """A person's own save of a plan, in the form."""
        self.count += 1
        self.t[self.mdp.PLAN][name].update(copy.deepcopy(change), modified=f"{self.count:06}", modified_by=who)

    def actions(self, name) -> dict:
        """{action: the step} the workflow offers on a plan now, by its condition (whoever holds which role)."""
        doc = self.t[self.mdp.PLAN][name]
        return {t["action"].removeprefix(self.mdp.PREFIX + " "): t for t in self.flow["transitions"] if t["state"] == doc["workflow_state"] and self._holds(t, doc)}

    @staticmethod
    def _holds(t, doc):
        return not t.get("condition") or bool(eval(t["condition"], {"__builtins__": {}}, {"doc": type("Doc", (), doc)()}))      # noqa: S307 — the manifest's own condition

    def step(self, name, action, who="nadia@ace.example"):
        """A person's step under Actions; its state's own field is written with it."""
        if action not in self.actions(name):
            raise self.app.TenantError(f"{action} is not offered", 417, "WorkflowTransitionError")
        doc, to = self.t[self.mdp.PLAN][name], self.actions(name)[action]["next_state"]
        before, state = dict(doc), next(x for x in self.flow["states"] if x["state"] == to)
        self.count += 1
        doc.update(workflow_state=to, modified=f"{self.count:06}", modified_by=who, **({state["update_field"]: state.get("update_value")} if state.get("update_field") else {}))
        self._tell(self.mdp.PLAN, before, doc)

    def _tell(self, doctype, before, doc):
        for n in self.notes:
            hit = n["document_type"] == doctype and (before is None if n["event"] == "New" else before is not None and before.get(n["value_changed"]) != doc.get(n["value_changed"]))
            if hit and self._holds(n, doc):
                self.mail.append((n["name"].removeprefix(self.mdp.PREFIX + " "), doc["name"], doc.get("store_email") or ""))

    # ---- the record API ----
    def until(self, end):
        self.ends.append(end)                                # a press's reads stop here; ``fail`` plays the read that does not come back
        return self

    def _call(self, what, *about):
        self.calls.append((what, *about))
        if self.fail and (e := self.fail(what, *about)):
            raise e

    def doc(self, doctype, name):
        self._call("doc", doctype, name)
        if name not in self.t.get(doctype, {}):
            raise self.app.TenantError(f"GET {doctype} -> HTTP 404", 404)
        got = copy.deepcopy(self.t[doctype][name])
        return {k: [{f: v for f, v in r.items() if v not in (None, "")} for r in x] if isinstance(x, list) else x for k, x in got.items() if x not in (None, "")}       # a record read on its own leaves its empty fields out

    def _refuse(self, words, kind="ValidationError", code=417):
        raise self.app.TenantError(f"PUT -> HTTP {code}", code, kind, words)

    def insert(self, doctype, body):
        self._call("insert", doctype, body)
        assert doctype in (OFFER, self.mdp.NOTICE), f"the service makes no {doctype}"
        body = copy.deepcopy(body)
        if doctype == OFFER:
            assert re.match(r"^MDP-\d+-S\d+-\d+$", body["id"]), f"{body['id']} is not a plan's own"
            assert body["id"] not in self.t.get(OFFER, {})
            self._offer(body)
        else:
            assert not set(body) - set(self.shape[doctype]), set(body) - set(self.shape[doctype])
            assert not {f for r in body["lines"] for f in r} - set(self.shape[self.mdp.NOTICE_LINE])
            body = {**self.blank(doctype), "creation": f"{self.count:06}", **body}
        name = self.put(doctype, body["id"] if doctype == OFFER else f"MDP-N-{self.count + 1:05}", **body)
        self.t[doctype][name].update(owner=SERVICE, modified_by=SERVICE)
        self._tell(doctype, None, self.t[doctype][name])
        return copy.deepcopy(self.t[doctype][name])

    def _offer(self, body):
        if ("start_date" in body) != ("end_date" in body):
            self._refuse("", "TypeError", 500)
        assert body.get("start_date", "") <= body.get("end_date", "")
        assert "table_applicability" not in body or len(body["table_applicability"]) == 7

    def update(self, doctype, name, body):
        self._call("update", doctype, name, body)
        doc = self.t[doctype][name]
        if doctype != self.mdp.PLAN:
            assert doctype == self.mdp.NOTICE or (doctype == OFFER and re.match(r"^MDP-\d+-S\d+-\d+$", name)), f"the service saves its own records alone, not {doctype} {name}"
            if doctype == OFFER:
                self._offer(body)
            self.count += 1
            doc.update(copy.deepcopy(body), modified=f"{self.count:06}", modified_by=SERVICE)
            return copy.deepcopy(doc)
        if "modified" in body and body["modified"] != doc["modified"]:
            raise self.app.TenantError("PUT -> HTTP 409", 409, "TimestampMismatchError")
        for k, v in body.items():
            if k in ("modified", "workflow_state"):
                continue
            x = self.shape[doctype][k]
            if x["fieldtype"] != "Table":
                assert x.get("read_only"), f"{k} is a person's"
                assert not (x["fieldtype"] == "Data" and len(str(v or "")) > 140), f"{k} takes 140 characters"
                continue
            was = {r["name"]: r for r in doc[k]}
            for r in v:
                for f, new in r.items():
                    assert f in ("name", "idx") or f in self.shape[x["options"]], f"{f} is not on {x['options']}"
                    typed = f not in ("name", "idx") and not self.shape[x["options"]][f].get("read_only")
                    assert not (typed and r.get("name") and (new or "") != (was[r["name"]].get(f) or "")), f"{f} is a person's"
                    assert not (f not in ("name", "idx") and self.shape[x["options"]][f]["fieldtype"] == "Data" and len(str(new or "")) > 140), f"{f} takes 140 characters"
            assert {r["name"] for r in v if r.get("name")} == {n for n, r in was.items() if k != "steps" or r.get("from_date") or r.get("percent")}, "a row a person typed was lost"
        to = body.get("workflow_state")
        if to and to != doc["workflow_state"] and not any(t["state"] == doc["workflow_state"] and t["next_state"] == to and t["allowed"].endswith("Integration") and self._holds(t, doc) for t in self.flow["transitions"]):
            self._refuse(f"Not a valid Workflow Action: {to}", "WorkflowPermissionError")          # judged on the record as it was before the save
        before = dict(doc)
        doc.update(copy.deepcopy(body))
        for k in ("lines", "steps"):
            for i, r in enumerate(doc[k]):
                r.setdefault("name", f"{k}{self.count}-{i}")
                r.setdefault("idx", i + 1)
            doc[k].sort(key=lambda r: r["idx"])                      # a site keeps the number each row came with
        self.count += 1
        doc.update(modified=f"{self.count:06}", modified_by=SERVICE)
        self._tell(doctype, before, doc)
        return copy.deepcopy(doc)

    @staticmethod
    def _passes(value, op, want):
        if op == "is":
            return (value not in (None, "")) == (want == "set")
        if op in ("in", "not in"):
            return (value in want) == (op == "in")
        if op in ("like", "not like"):
            return bool(re.match("^" + re.escape(want).replace("%", ".*") + "$", str(value or ""))) == (op == "like")
        if op == "between":
            return value is not None and want[0] <= value <= want[1]
        if op in ("=", "!="):
            return ((value or 0 if isinstance(want, int) else value or "") == want) == (op == "=")
        return value is not None and {"<": value < want, ">": value > want, ">=": value >= want, "<=": value <= want}[op]

    def rows(self, doctype, fields, filters, order_by="", limit=0, group_by=""):
        self._call("rows", doctype, filters)
        tables = {m[1] for f in fields if (m := FIELD.match(f) or SUM.match(f)) and m[1]} | {f[0] for f in filters if len(f) == 4}
        out = []
        for doc in self.t.get(doctype, {}).values():
            if not all(self._passes(doc.get(f[0]), f[1], f[2]) for f in filters if len(f) == 3):
                continue
            for beside in itertools.product(*[[(t, x) for x in (doc.get(CHILD[t]) or [{}])] for t in sorted(tables)]):       # each row of one table stands beside every row of the other
                of = dict(beside)
                if not all(self._passes(of[f[0]].get(f[1]), f[2], f[3]) for f in filters if len(f) == 4):
                    continue
                got = {}
                for f in fields:
                    if m := SUM.match(f):
                        got[m[3]] = float((of[m[1]] if m[1] else doc).get(m[2]) or 0)
                    elif m := FIELD.match(f):
                        got[m[3] or m[2]] = of[m[1]].get(m[2])
                    else:
                        f, _, alias = f.partition(" as ")
                        assert f in doc, f"{doctype} has no {f}: a site answers 417"
                        got[alias or f] = doc[f]
                out.append(got)
        if group_by:
            sums, groups = [m[3] for f in fields if (m := SUM.match(f))], {}
            for r in out:
                k = tuple(v for a, v in r.items() if a not in sums)
                if k in groups:
                    for a in sums:
                        groups[k][a] += r[a]
                else:
                    groups[k] = r
            out = list(groups.values())
        return copy.deepcopy(out)
