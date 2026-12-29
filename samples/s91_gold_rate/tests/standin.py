"""A site for the tests, at the service's door (``Tenant``): the few record types the app reads, with the rules of iVendNext's that
the app leans on. What it keeps to, each read in the product's code or met on a bench:

  * a read answers the fields it was asked for and no other, and refuses a field the record type has not (417);
  * two price rows alike in item, list, unit, start day, customer, batch and packing unit are refused; the end day is not compared;
  * an end before the start is refused, so is a unit the item has not, and a price for a template item;
  * a save that carries an older ``modified`` than the record's is refused; a refused save answers 200 and names the record;
  * a field at level 1 is put back in silence when a person saves it;
  * among the rows in force the engine takes a customer's first, then a batch's, then the one that starts last (``rings``)."""

import copy
import datetime
import functools
import os
import sys
import threading
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app as A  # noqa: E402
import gold  # noqa: E402

ITEM = {"name", "stock_uom", "weight_per_unit", "weight_uom", "custom_is_weighted_item", "disabled", "has_variants", "modified"}
PRICE = {"name", "item_code", "price_list", "uom", "price_list_rate", "currency", "valid_from", "valid_upto", "packing_unit", "customer", "supplier", "batch_no", "selling", "modified", "modified_by"}
LIST = {"name", "currency", "selling", "enabled"}
RATE = set(A.RECORD) | {"rates"}
ROW = set(A.RECORD_ROWS)
LEVEL1 = {"says", "progress", "not_priced", "repriced", "replaced", "other_lists", "named_prices", "checked_rows"}


def one_at_a_time(call):
    """The service calls from several threads; this site answers one call at a time."""
    @functools.wraps(call)
    def locked(self, *a, **k):
        with self.lock:
            return call(self, *a, **k)
    return locked


class Store(dict):
    """The shops table."""

    def put(self, k, v):
        self[k] = copy.deepcopy(v)

    def get(self, k, default=None):
        return copy.deepcopy(dict.get(self, k, default))

    def delete(self, k):
        self.pop(k, None)


class Site:
    zone = "Asia/Kolkata"

    def __init__(self, today="2026-12-24", currency="USD"):
        self.clock = datetime.datetime.fromisoformat(f"{today} 09:00:00")
        self.items, self.prices, self.lists, self.rates = {}, {}, {}, {}
        self.settings = {"price_lists": [], "rounding_step": 0, "rounding": "Nearest", "says": ""}
        self.lock = threading.RLock()
        self.n, self.calls, self.log, self.fail, self.before = 0, [], [], None, None
        self.list("Store", currency)

    # ── a person's side ──

    def tick(self, seconds=1):
        self.clock += datetime.timedelta(seconds=seconds)
        return self.clock.strftime("%Y-%m-%d %H:%M:%S.%f")

    @property
    def today(self):
        return self.clock.date().isoformat()

    def day(self, offset):
        return (self.clock.date() + datetime.timedelta(days=offset)).isoformat()

    def list(self, name, currency="USD", named=True, selling=1, enabled=1):
        self.lists[name] = {"name": name, "currency": currency, "selling": selling, "enabled": enabled}
        if named:
            self.settings["price_lists"].append({"price_list": name})

    def item(self, code, weight=10, purity="24K", making=0, unit="Gram", price=None, uoms=None, **kw):
        self.items[code] = {"name": code, "stock_uom": "Nos", "weight_per_unit": weight, "weight_uom": unit, gold.F_PURITY: purity, gold.F_MAKING: making, "custom_is_weighted_item": 0, "disabled": 0,
                            "has_variants": 0, "uoms": {"Nos": 1, **(uoms or {})}, "modified": self.tick(), **kw}
        if price is not None:
            self.price(code, price)
        return code

    def edit(self, code, **kw):
        self.items[code].update(kw, modified=self.tick())

    def price(self, code, rate, plist="Store", uom="Nos", frm="2026-01-01", to=None, pack=0, customer=None, batch=None):
        self.n += 1
        row = {"name": f"P{self.n:05d}", "item_code": code, "price_list": plist, "uom": uom, "price_list_rate": rate, "currency": self.lists[plist]["currency"], "valid_from": frm, "valid_upto": to, "packing_unit": pack,
               "customer": customer, "supplier": None, "batch_no": batch, "selling": self.lists[plist]["selling"], "modified": self.tick(), "modified_by": "a person"}
        why = self.refuses(row)
        if why:
            raise ValueError(why)
        self.prices[row["name"]] = row
        return row["name"]

    def rate(self, rates, offset=0, tick=0):
        """A Gold rate as its keeper saves it: made, or its rows' figures typed again."""
        on = self.day(offset)
        rec = self.rates.get(on) or {**dict.fromkeys(RATE), "name": on, "day": on, "workflow_state": gold.DRAFT, "confirmed_as": "", "checked_rows": 0, "rates": []}
        rows = {r["purity"]: r for r in rec["rates"]}
        rec["rates"] = [{**dict.fromkeys(ROW), "name": f"{on}-{i}", **rows.get(p, {}), "idx": i + 1, "purity": p, "rate": r} for i, (p, r) in enumerate(rates)]
        rec.update(change_is_right=tick, modified=self.tick())
        self.rates[on] = rec
        return rec

    def offered(self, offset=0):
        """Is Confirm offered? The workflow's own condition, from the manifest."""
        rec = self.rates[self.day(offset)]
        return rec["workflow_state"] == gold.DRAFT and bool(condition(rec))

    def press(self, action, offset=0):
        rec = self.rates[self.day(offset)]
        if action == "Confirm":
            assert self.offered(offset), rec["says"]
        rec.update({"workflow_state": gold.CONFIRMED, "confirmed_as": "Confirmed"} if action == "Confirm" else {"workflow_state": gold.DRAFT, "confirmed_as": ""}, modified=self.tick())

    def refuses(self, row):
        item = self.items[row["item_code"]]
        if row["uom"] not in item["uoms"]:
            return f"engine.X: UOM {row['uom']} not found in Item {row['item_code']}"
        if item["has_variants"]:
            return "engine.X: a template"
        if row["valid_from"] and row["valid_upto"] and row["valid_upto"] < row["valid_from"]:
            return "engine.X: the end is before the start"
        same = ("item_code", "price_list", "uom", "valid_from", "customer", "batch_no", "packing_unit")
        if any(all((r[k] or None) == (row[k] or None) for k in same) for r in self.prices.values() if r["name"] != row["name"]):
            return "engine.stock.ItemPriceDuplicateItem: Item Price appears multiple times"
        return ""

    def rings(self, code, plist="Store", uom="Nos", on=None, customer=None, batch=None):
        """The price the till rings: 0 with none in force."""
        on = on or self.today
        rows = [r for r in self.prices.values() if r["item_code"] == code and r["price_list"] == plist and r["uom"] == uom and (r["valid_from"] or "") <= on <= (r["valid_upto"] or "9999")
                and r["customer"] in (None, customer) and r["batch_no"] in (None, batch)]
        rows.sort(key=lambda r: (r["customer"] or "", r["batch_no"] or "", r["valid_from"] or ""), reverse=True)
        return rows[0]["price_list_rate"] if rows else 0

    def live(self, code, plist="Store", on=None):
        on = on or self.today
        return sorted((r["uom"], r["price_list_rate"], r["valid_from"], r["valid_upto"]) for r in self.prices.values()
                      if r["item_code"] == code and r["price_list"] == plist and (r["valid_from"] or "") <= on <= (r["valid_upto"] or "9999"))

    # ── the service's door ──

    def _call(self, *what):
        self.calls.append(what)
        if self.before:
            self.before(what)
        if self.fail and self.fail(what):
            raise A.TenantError("the site did not answer", 502)

    @one_at_a_time
    def doc(self, doctype, name):
        self._call("doc", doctype)
        return copy.deepcopy(self.settings) if doctype == gold.SETTINGS else {"time_zone": self.zone}

    @one_at_a_time
    def rows(self, doctype, fields, filters, order_by="name asc", limit=0, or_filters=None):
        self._call("rows", doctype, tuple(fields), tuple(map(str, filters)))
        query = {"fields": fields, "filters": filters, "order_by": order_by, "limit_page_length": limit, **({"or_filters": or_filters} if or_filters else {})}
        address = f"GET /api/resource/{doctype}?" + A._query(query)
        assert len(address) < 4000, f"a customer's site refuses an address of {len(address)}"
        table, known, joined = {"Item": (self.items, ITEM | {gold.F_PURITY, gold.F_MAKING}, "uoms"), A.PRICE: (self.prices, PRICE, None), "Price List": (self.lists, LIST, None), gold.RATE: (self.rates, RATE, "rates")}[doctype]
        out = []
        for rec in table.values():
            if all(self._holds(doctype, rec, f, known) for f in filters) and (not or_filters or any(self._holds(doctype, rec, f, known) for f in or_filters)):
                subs = [{}]
                if joined and any(str(f).startswith(f"{joined}.") for f in fields):
                    subs = [{"uom": u, "conversion_factor": c} for u, c in rec["uoms"].items()] if joined == "uoms" else (rec["rates"] or [{}])
                out += [self._shown(f_, rec, sub, known, joined, fields) for sub in subs for f_ in [None]]
        by, _, way = order_by.partition(" ")
        out.sort(key=lambda r: str(r["_by"].get(by) or ""), reverse=way == "desc")
        for r in out:
            r.pop("_by")
        return copy.deepcopy(out[:limit] if limit else out)

    def _shown(self, _, rec, sub, known, joined, fields):
        out = {"_by": rec}
        for f in fields:
            source, _, name = str(f).partition(" as ")
            if "." in source:
                assert source.split(".")[0] == joined, f
                out[name] = sub.get(source.split(".")[1])
            else:
                if source not in known:
                    raise A.TenantError(f"no field {source}", 417)
                out[name or source] = rec.get(source)
        return out

    def _holds(self, doctype, rec, f, known):
        field, op, value = f
        if "." in field:
            assert (doctype, field) == (A.PRICE, f"item_code.{gold.F_PURITY}"), f
            rec, field = self.items[rec["item_code"]], gold.F_PURITY
        elif field not in known:
            raise A.TenantError(f"no field {field}", 417)
        got = rec.get(field)
        if op == "is":
            return bool(got) == (value == "set")
        if op == "in":
            return got in value
        if op == "!=":
            return got != value
        if op == "=":
            return (got or 0) == value if isinstance(value, int) else got == value
        return bool(got) and {">": str(got) > value, ">=": str(got) >= value, "<": str(got) < value}[op]

    def me(self):
        self._call("me", "me")
        return "the app"

    @one_at_a_time
    def insert(self, doctype, body):
        self._call("insert", doctype)
        assert doctype == A.PRICE
        self.n += 1
        row = {**dict.fromkeys(PRICE), "name": f"P{self.n:05d}", "packing_unit": 0, "currency": self.lists[body["price_list"]]["currency"], "selling": 1, **body}
        if self.refuses(row):
            raise A.TenantError("refused", 417, A._why(self.refuses(row)))
        self.prices[row["name"]] = {**row, "modified": self.tick(0), "modified_by": "the app"}
        self.log.append(("made", row["name"], row["item_code"], row["valid_from"]))
        return {**row, "item_name": "the name", "item_description": "the description"}

    @one_at_a_time
    def save(self, doctype, docs):
        self._call("save", doctype)
        out = {}
        for d in docs:
            name, body = d["docname"], {k: v for k, v in d.items() if k != "docname"}
            if doctype == gold.SETTINGS:
                assert set(body) == {"says"}
                self.settings.update(body)
            elif doctype == gold.RATE:
                rec = self.rates[name]
                if body.pop("modified") != rec["modified"]:
                    out[name] = "changed since"
                    continue
                assert set(body) <= RATE, set(body) - RATE
                for r in body.get("rates", []):
                    assert set(r) == ROW, set(r) ^ ROW
                rec.update(copy.deepcopy(body), modified=self.tick(0))
            else:
                row = {**self.prices[name], **body}
                why = self.refuses(row)
                if why:
                    out[name] = A._why(why)
                    continue
                self.log.append(("ended" if row["valid_upto"] < self.today else "written", name, row["item_code"], row["valid_from"]))
                self.prices[name] = {**row, "modified": self.tick(0), "modified_by": "the app"}
        return out


def condition(rec):
    """The manifest's own condition on Confirm, evaluated as the site does."""
    import json
    with open(os.path.join(os.path.dirname(HERE), "manifest.json")) as f:
        wf = json.load(f)["workflows"][0]

    class Doc(dict):
        __getattr__ = dict.get
    doc = Doc(rec, rates=[Doc(r) for r in rec["rates"]])
    return eval(next(t["condition"] for t in wf["transitions"] if t.get("condition")), {"__builtins__": {"round": round, "int": int}}, {"doc": doc})  # noqa: S307 — our own manifest


class World:
    """A site, the shops table and the service's passes over it, on one clock."""

    def __init__(self, **kw):
        self.site, self.store, self.did = Site(**kw), Store(), None

    def go(self, passes=1, until=1e9):
        for _ in range(passes):
            self.site.tick(60)
            t = self.site.clock
            p = A.Pass(self.site, A.Memory(self.store, "shop"), t, until, clock=lambda: (self.site.clock - t).total_seconds())
            p.book["zone"] = "Asia/Kolkata"
            self.did = p.run()
        return self.did

    def morning(self, rates=(("24K", 72.5), ("22K", 66.4)), offset=0):
        self.site.rate(list(rates), offset)
        self.go()
        if "has no rate from an earlier day" in (self.rec(offset)["says"] or ""):          # a purity's first rate: the person looks, and ticks
            self.site.rate(list(rates), offset, tick=1)
            self.go()
        self.site.press("Confirm", offset)
        return self.go()

    def rec(self, offset=0):
        return self.site.rates[self.site.day(offset)]

    def book(self):
        return A.Memory(self.store, "shop").book()

    def pay(self, *lines, stage="sale", at=None, price_list="Store", currency=None, **more):
        """The answer at Pay to lines the till prices itself: (code, qty) or a dict that says otherwise."""
        rows = []
        for n, ln in enumerate(lines, 1):
            ln = ln if isinstance(ln, dict) else dict(zip(("item_code", "qty"), ln))
            uom, qty = ln.get("uom", "Nos"), ln.get("qty", 1)
            rate = ln["rate"] if "rate" in ln else self.site.rings(ln["item_code"], price_list, uom, at) if ln["item_code"] in self.site.items else 9
            off = Decimal(str(ln.get("off", 0)))
            scale = Decimal(10) ** gold.digits(self.site.lists["Store"]["currency"])
            rows.append({"line_no": n, "item_code": ln["item_code"], "item_name": ln.get("name", ln["item_code"]), "item_group": "Gold", "qty_milli": int(qty * 1000), "uom": uom, "rate_minor": int((Decimal(str(rate)) - off) * scale),
                         "amount_minor": 0, "discount_minor": int(off * scale * qty), "is_free_item": ln.get("free", 0), "promo_qty_milli": 0, "line_attributes": []})
        context = {"v": 1, "point": "check", "stage": stage, "currency": currency or self.site.lists["Store"]["currency"], "price_list": price_list, "lines": rows, **more}
        m = A.Memory(self.store, "shop")
        return gold.judge(context, m.book(), m.entries([r["item_code"] for r in rows]), at or self.site.today)
