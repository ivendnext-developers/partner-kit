"""A stand-in shop for S43's service tests: the records the service reads and writes behind the same calls as
``service/app.py``'s ``ShopApi`` (``get_list``, ``insert``, ``update``, ``feed``, ``line_price``, ``bill_back``). Filters
are the shapes the service sends: ``[field, "=" | "in" | "!=" | "like" | ">=" | "<" | "is", value]``, or the same after a child table; a
blank in an ``in`` list also finds a field never set, as the store's read does. ``sent`` keeps every row a list read answered. An insert whose name exists answers the shop's
duplicate, and a claim that links a record the store does not have is refused, as is an empty list of events done. ``fail`` makes every call raise ``ShopUnreadable`` (a shop that is down); ``door`` False makes
``bill_back`` answer as a POS app with no payer door; ``refuse`` makes the door refuse it in those words; ``release`` is
the release whose price ``line_price`` answers."""

from __future__ import annotations

import copy
import itertools

import app
import dataset

P = "PP ICP"
TABLES = {app.LINE_DETAIL: app.LINE_DETAILS, "POS Invoice Item": "items", "Sales Invoice Item": "items"}        # a child record type → the field that holds it, where it is not ``lines``
# the tests' short names → the payer record's (header) and its lines' own names
SHORT = {"payer_code": app.DOOR["payer"], "payer_plan": app.DOOR["plan"], "payer_member": app.DOOR["member"],
         "payer_claim_ref": app.DOOR["claim_ref"], "payer_prescription": app.DOOR["prescription"],
         "payer_prescriber": app.DOOR["prescriber"], "payer_prescriber_licence": app.DOOR["prescriber_licence"],
         "payer_journal": app.DOOR["journal"], "payer_customer": app.DOOR["payer_customer"], "payer_label": app.DOOR["member_label"],
         "payer_service": app.DOOR["service"]}
LINE_SHORT = {"payer_share": app.DOOR["line_payer"], "patient_share": app.DOOR["line_patient"],
              "payer_covered_qty": app.DOOR["line_qty"], "payer_gtin": app.DOOR["line_gtin"],
              "payer_back": app.DOOR["line_back"]}


class FakeShop:
    def __init__(self):
        self.tables: dict = {}
        self.calls: list = []
        self.sent: list = []
        self.events: list = []
        self.done: set = set()
        self.failed: list = []
        self.billed: list = []
        self.asked: list = []
        self.fail = False
        self.door = True
        self.refuse = None
        self.release = "26.12.0"
        self.language = "en"
        self.default_list = {}
        self.seq = itertools.count(1)

    def add(self, doctype, **rec):
        self.tables.setdefault(doctype, []).append(dict({"modified": "2026-10-23 11:00:00.000000", "owner": "mary@store.example"}, **copy.deepcopy(rec)))
        return rec

    def rows(self, doctype):
        return self.tables.setdefault(doctype, [])

    def find(self, doctype, name):
        return next((r for r in self.rows(doctype) if r.get("name") == name), None)

    def record_of(self, name, doctype="POS Invoice"):
        """The payer record a booked sale names (stored, so a test can change it)."""
        return self.find(app.RECORD, self.find(doctype, name)[app.LINK])

    @staticmethod
    def _match(r, filters):
        for *table, f, op, v in filters or []:
            if table:                               # a filter on a child table's field: some row of it matches
                if not any(FakeShop._match(l, [[f, op, v]]) for l in r.get(TABLES.get(table[0], "lines")) or []):
                    return False
                continue
            have = r.get(f)
            if op not in ("=", "in", "!=", "like", ">=", "<") and (op != "is" or v not in ("set", "not set")):
                raise AssertionError(f"a filter this stand-in does not know: {op} {v}")
            if (op == "=" and have != v) or (op == "in" and (have or "") not in v) or (op == "is" and bool(have) != (v == "set")) or (op == "!=" and have == v) or \
                    (op == "like" and v.strip("%") not in (have or "")) or (op == ">=" and v and (have or "") < v) or (op == "<" and (have or "") >= v):
                return False
        return True

    def _down(self, what):
        self.calls.append(what)
        if self.fail:
            raise app.ShopUnreadable("down")

    def get_list(self, url, key, doctype, fields, filters=None, limit=0, order=None):
        """A field of the lines (``lines.paid as paid``, of one child table a read) answers a row for each line, and only the
        lines a filter on the lines' own fields keeps, in no set order (here: backwards), as the store's list read does. An alias the record itself has as a field
        is refused: the store answers the record's own."""
        self._down(("list", doctype, filters))
        have = [r for r in self.rows(doctype) if self._match(r, filters)]
        if order:
            f, _, way = order.partition(" ")
            have.sort(key=lambda r: str(r.get(f) or ""), reverse=way == "desc")
        own, of_lines = [f for f in fields if "." not in f], [f.partition(".")[2].split(" as ") for f in fields if "." in f]
        (table,) = {f.partition(".")[0] for f in fields if "." in f} or {"lines"}
        assert not {n for _, n in of_lines} & {k for r in have for k in r}, "an alias the record has as a field"
        on_lines, out = [f[1:] for f in filters or [] if len(f) == 4], []
        for r in have:
            head = {f: copy.deepcopy(r.get(f)) for f in own}
            if of_lines:
                lines = [dict(l, idx=i) for i, l in enumerate(r.get(table) or [], 1)]
                out += [head | {name: copy.deepcopy(l.get(f)) for f, name in of_lines}
                        for l in [l for l in lines if self._match(l, on_lines)][::-1] or [{}]]
            else:
                out.append(head)
        out = out[:limit] if limit else out
        self.sent += [(doctype, r) for r in out]
        return out

    def get_one(self, url, key, doctype, name):
        """The site's settings (*System Settings*), the one record read whole: 403 on a site that has not given the app the right."""
        if self.fail:
            raise app.ShopUnreadable("down")
        if self.language is None:
            raise app.KeyRefused("the shop answered 403")
        return {"name": name, "language": self.language}

    def insert(self, url, key, doctype, doc):
        self._down(("insert", doctype))
        name = doc.get("claim_ref") if doctype in (f"{P} Claim", f"{P} Approval") else doc.get("name") or f"{doctype[-5:]}-{next(self.seq)}"
        if self.find(doctype, name):
            return {"duplicate": True}
        if doctype == f"{P} Claim" and any(doc.get(f) and not self.find(f"{P} {f.title()}", doc[f]) for f in ("payer", "plan", "member")):
            raise app.ShopUnreadable("the shop answered 417")
        rec = dict(copy.deepcopy(doc), name=name, owner="mary@store.example", modified="2026-10-23 11:00:00.000000", creation=f"2026-10-23 11:00:00.{next(self.seq):06d}")
        for i, l in enumerate(rec.get("lines") or []):
            l.setdefault("name", f"{name}-row{i + 1}")
        self.rows(doctype).append(rec)
        return {"data": copy.deepcopy(rec)}

    def update(self, url, key, doctype, name, values, wait=0):
        self._down(("update", doctype, name))
        r = self.find(doctype, name)
        if values.get("modified") and values["modified"] != r.get("modified"):
            raise app.ShopUnreadable("the shop answered 417")       # saved since it was read
        r.update(copy.deepcopy(values), modified=f"2026-10-23 12:00:00.{next(self.seq):06d}")

    def feed(self, url, key, call, body):
        self._down(("feed", call))
        if call == "events":                   # the oldest not done, up to the limit; a page token while more wait
            waiting = [e for e in self.events if e["id"] not in self.done]
            limit = body.get("limit", 100)
            return {"events": waiting[:limit], "page": "more" if len(waiting) > limit else None}
        if call == "done":
            if not body["ids"]:
                raise app.ShopUnreadable("the shop answered 417")
            self.done.update(body["ids"])
            return {"done": len(body["ids"])}
        self.failed.append(body)
        return {}

    def line_price(self, url, key, ask):
        """iVendNext's own price of a line, written from its code of each release (``release``), not from the service's: the
        rows in the line's unit, the first whose packing unit the quantity fits; with none, the stock unit's first; from 27.1.0
        a customer's own in the stock unit before everyone's. ``default_list`` {item: price}: a store that falls back to its
        default list answers that where the price is 0 or none."""
        self._down(("price", ask["item_code"], ask["uom"]))
        self.asked.append(copy.deepcopy(ask))
        day, me, qty, factor = ask["transaction_date"], ask["customer"], ask["qty"], ask["conversion_factor"]

        def found(unit):
            some = [r for r in self.rows("Item Price") if r["item_code"] == ask["item_code"] and r["price_list"] == ask["price_list"]
                    and (r.get("uom") or "") in ("", unit) and not r.get("batch_no") and not r.get("supplier")
                    and (r.get("customer") or "") in ("", me) and (r.get("valid_from") or "2000-01-01") <= day <= (r.get("valid_upto") or "2500-12-31")]
            for f in ("uom", "valid_from", "customer"):
                some.sort(key=lambda r: r.get(f) or "", reverse=True)
            return some

        def fitting(some, n):
            return [r for r in some if not r.get("packing_unit") or n % r["packing_unit"] == 0][:1]
        take = found(ask["uom"])
        if take:
            take = fitting(take, qty)
            if self.release == "27.1.0" and not (take and take[0].get("customer")) and ask["uom"] != ask["stock_uom"]:
                own = fitting(found(ask["stock_uom"]), round(qty * factor, 3))
                take = own if own and own[0].get("customer") else take
        else:
            take = found(ask["stock_uom"])[:1]
        price = None if not take else take[0]["price_list_rate"] * (1 if take[0].get("uom") == ask["uom"] else factor)
        return price or self.default_list.get(ask["item_code"], price)

    def bill_back(self, url, key, body):
        self._down(("bill_back", body.get("claim_ref")))
        if not self.door:
            return None
        if self.refuse:                         # the door's own words, as ShopApi reads them from its 417
            return {"refused": self.refuse}
        self.billed.append(body)
        return {"journal": f"JV-{len(self.billed)}"}

    def ordinary(self, name, doctype="POS Invoice"):
        """A sale no payer pays part of (no payer record), with its feed event: a chain's day is mostly these."""
        self.add(doctype, name=name, docstatus=1, customer="Walk-in", is_return=0, items=[{"idx": 1, "name": f"{name}-1"}])
        ev = {"POS Invoice": "sale.booked", "Sales Invoice": "invoice.booked"}[doctype]
        self.events.append({"id": f"ev-{len(self.events) + 1}", "event": ev, "doc_type": doctype, "doc_name": name})

    # ── a shop with the generic insurer set up ────────────────────────────────

    def generic(self):
        ds = dataset.load("datasets/generic_insurer.json")
        for r in dataset.records(ds):
            dt = r.pop("doctype")
            self.add(dt, name=r.get("code") or r["title"], **r)
        self.add("Customer", name="Generic Insurer", disabled=0)     # the payer's own record (the data set's)
        self.add("Customer", name="C1", **{"pp_icp_insurance_barred": 0})
        self.add("Customer", name="C2", **{"pp_icp_insurance_barred": 1})
        self.add(f"{P} Member", name="m1", customer="C1", plan="Generic Silver", payer="GEN-INS", active=1,
                 member_number="GEN-000123", card_serial="", policy_number="POL-9", valid_from="2026-01-01",
                 valid_to="2026-12-31")
        self.add(f"{P} Member", name="m2", customer="C2", plan="Generic Silver", payer="GEN-INS", active=1,
                 member_number="GEN-000999", valid_to="2026-12-31")
        self.add("Price List", name="Generic Insurer Prices", currency="KES")
        for code, group, rate in (("PHD-AMOX-500", "Prescription Medicines", 120),
                                  ("PHD-PARA-500", "Over-the-Counter Medicines", 25),
                                  ("PHD-TRAM-50", "Controlled Medicines", 0)):
            self.add("Item", name=code, item_group=group, stock_uom="Nos")
            self.add("Item Price", item_code=code, price_list="Generic Insurer Prices", uom="Nos", price_list_rate=rate)
        self.add("Item", name="PHD-VITC", item_group="Over-the-Counter Medicines")   # on no list of the insurer
        return self

    def book(self, name, lines, doctype="POS Invoice", **kw):
        """A sale as the payer door books it (payer.md §4b): the sale names its payer record (``app.LINK``), which holds
        the payer's fields and, per sale line by its position, the line's; with its feed event. The tests write the
        short names below; each is stored on the record under the door's name."""
        doc = {"name": name, "docstatus": 1, "customer": "C1", "posting_date": "2026-10-23", "set_warehouse": "Pharmacy Dispensary",
               "is_return": 0, "payer_code": "GEN-INS", "payer_plan": "Generic Silver", "payer_member": "m1",
               "payer_claim_ref": f"GEN-INS-{name}", "payer_prescription": "RX-77", "payer_prescriber": "Dr A",
               "payer_prescriber_licence": "L-1", "payer_journal": f"JV-{name}", "payer_customer": "Generic Insurer",
               "payer_label": "…0123", "payer_service": "our-service", "items": lines}
        doc.update(kw)
        rec = {"name": f"PR-{name}", "sale_doctype": doctype, "sale": name, "lines": []}
        rec.update({SHORT[k]: doc.pop(k) for k in list(doc) if k in SHORT})
        items, sums = [], {"payer_share": 0, "payer_back": 0}
        for i, it in enumerate(doc.get("items") or [], 1):
            sums = {k: v + abs(app.C.D(it.get(k))) for k, v in sums.items()}
            rec["lines"].append({"line": i, **{LINE_SHORT[k]: v for k, v in it.items() if k in LINE_SHORT}})
            items.append({"idx": i, **{k: v for k, v in it.items() if k not in LINE_SHORT}})
        doc["items"] = items
        rec[app.DOOR["line_payer"]], rec[app.DOOR["line_back"]] = str(sums["payer_share"]), str(sums["payer_back"])      # the sale's own totals
        doc[app.LINK] = rec["name"]
        self.add(app.RECORD, **rec)
        self.add(doctype, **doc)
        ev = {"POS Invoice": "return.booked" if doc["is_return"] else "sale.booked",
              "Sales Invoice": "invoice.booked"}[doctype]
        self.events.append({"id": f"ev-{len(self.events) + 1}", "event": ev, "doc_type": doctype, "doc_name": name})
        return doc
