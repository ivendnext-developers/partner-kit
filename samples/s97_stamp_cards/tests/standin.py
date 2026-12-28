"""A retailer's site made up for the tests: it answers the calls ``retailer.Site`` makes, field by field, from records held here, and keeps every call so a test
can say what was read. It enforces what the real site does and the service leans on: a list read returns only the fields asked for, a line for each child row,
a save with an old ``modified`` is refused, a second card with one number is refused, and the customer's own group is written on a card at each save."""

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
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service"), os.path.join(KIT, "tools", "app_template", "service")]
import app  # noqa: E402
import retailer  # noqa: E402
import stc  # noqa: E402

NOW = datetime.datetime(2026, 7, 10, 9, 30, tzinfo=datetime.timezone.utc).timestamp()
CO, TILL, STORE_CUSTOMER, TILL_CUSTOMER = "Northgate", "Mall Till 1", "Cash Customer", "Walk-in"
SECRETS = {"check": "check-secret", "card": "key-secret", "earn": "earn-secret", "look": "look-secret"}
PAGE = "https://stamps.partner.example"


def campaign(**k) -> dict:
    """Spring stamps: a stamp for each 20.00 spent in one sale from 1 May to 31 July, swapped until 14 August."""
    return {"name": "Spring stamps", "title": "Spring stamps", "company": CO, "giving": 1, "collect_from": "2026-05-01", "collect_until": "2026-07-31",
            "swap_until": "2026-08-14", "pp_stc_rewards": 3, "count_by": stc.SPENT, "for_one": 20.0, "most_a_sale": 0, "goods_are": stc.ALL_BUT, "goods": [], "tills": [], "customer_groups": [],
            "steps": [{"stamps": 6, "coupon": "HALF6", "coupon_first": "HALF6", "reward": "Half price on a cream"},
                      {"stamps": 8, "coupon": "HALF8", "coupon_first": "HALF8", "reward": "Half price on a serum"},
                      {"stamps": 11, "coupon": "TEN11", "coupon_first": "TEN11", "reward": "10 off"}], **k}


class World:
    def __init__(self, *campaigns):
        self.campaigns = [copy.deepcopy(c) for c in campaigns] or [campaign()]
        self.docs, self.cards, self.calls, self.down, self.n = [], [], [], None, 0
        self.coupons = {"HALF6": "HALF6", "HALF8": "HALF8", "TEN11": "TEN11", "WELCOME": "WELCOME10"}
        self.inactive, self.limit, self.ends, self.undated, self.stores = set(), 15.0, {}, set(), {}        # a coupon's last day, and its stores when not every one
        self.terms = {"HALF6": ("Percent", 50), "HALF8": ("Percent", 50), "TEN11": ("Amount", 10), "WELCOME": ("Percent", 5)}
        self.tills = [{"name": TILL, "company": CO, "currency": "USD", "warehouse": "Mall - NG", "warehouse.warehouse_name": "Mall", "customer": TILL_CUSTOMER, "disabled": 0, "custom_mpos_aggregate_discount_threshold": 0}]
        self.customers = {"C-1": "Retail", "C-2": "Retail"}
        self.groups = [("All", 1, 8), ("Retail", 2, 5), ("Members", 3, 4), ("Staff", 6, 7)]
        self.item_groups = [("Goods", 1, 12), ("Beauty", 2, 7), ("Skincare", 3, 4), ("Serums", 5, 6), ("Grocery", 8, 9), ("Gift cards", 10, 11)]
        self.looking = False
        self.meanwhile = None                       # called once, just before a card is saved: another till at the same moment

    # ---------- what happened at the tills ----------

    def sale(self, total, day="2026-06-01", customer="C-1", lines=None, reward=None, mode="Sale", name=None, **k) -> str:
        """``lines``: (item, item group, units, amount); one grocery line of ``total`` when none. ``reward``: {coupon: [line numbers]}."""
        self.n += 1
        name = name or f"S-{self.n:03d}"
        lines = lines if lines is not None else [("RICE", "Grocery", 1, total)]
        self.docs.append({"name": name, "docstatus": 1, "customer": customer, "company": CO, "pos_profile": TILL, "posting_date": day, "posting_time": f"9:{self.n % 60:02d}:00",
                          "base_grand_total": total, "base_rounded_total": 0, "base_net_total": total, "base_discount_amount": 0, "apply_discount_on": "Grand Total",
                          "total_qty": sum(x[2] for x in lines), "is_return": 0, "return_against": None, "transaction_mode": mode, stc.PREVIOUS: None,
                          "custom_deliver_against": None, "custom_mpos_sale_ref": f"ref-{name.lower()}",
                          "items": [{"name": f"{name}/{i}", "idx": i, "item_code": x[0], "item_group": x[1], "qty": x[2], "base_amount": x[3],
                                     "pos_invoice_item": x[4] if len(x) > 4 else None} for i, x in enumerate(lines, 1)],
                          "custom_coupons": [{"coupon_name": c, "item_row_reference": i, "discount_amount": str(lines[i - 1][3])} for c, on in (reward or {}).items() for i in on], **k})
        return name

    def doc(self, name) -> dict:
        return next(d for d in self.docs if d["name"] == name)

    def back(self, sale, units: dict, fee=0, day="2026-06-02", mode="Sale Return") -> str:
        """``units``: {line number: units that came back}, at the price they were sold at."""
        d = self.doc(sale)
        rows = [(x["item_code"], x["item_group"], -u, -round(x["base_amount"] / x["qty"] * u, 2), x["name"]) for i, u in units.items() for x in d["items"] if x["idx"] == i]
        return self.sale(sum(r[3] for r in rows) + fee, day, d["customer"], rows, mode=mode, is_return=1, return_against=sale)

    def handed_over(self, order) -> str:
        d = self.doc(order)
        name = self.sale(d["base_grand_total"], mode="Delivery", customer=d["customer"], lines=[(x["item_code"], x["item_group"], x["qty"], x["base_amount"], x["name"]) for x in d["items"]])
        self.doc(name).update({stc.PREVIOUS: order, "custom_deliver_against": order, "custom_coupons": copy.deepcopy(d["custom_coupons"])})
        return name

    def changed(self, order, total, lines, reward=None, day="2026-06-05") -> str:
        return self.sale(total, day, self.doc(order)["customer"], lines, reward, mode="Order", **{stc.PREVIOUS: order})

    # ---------- the site's answers ----------

    def card(self, customer="C-1", name="Spring stamps") -> dict | None:
        return next((c for c in self.cards if (c["customer"], c["campaign"]) == (customer, name)), None)

    def _records(self, doctype):
        return {"POS Invoice": self.docs, stc.CAMPAIGN: self.campaigns, stc.CARD: self.cards,
                "Coupon": [{"name": n, "coupon_code": c, "active": int(n not in self.inactive), "has_valid_date": int(n in self.ends and n not in self.undated), "end_date": self.ends.get(n),
                            "table_applicable_source": [{"source_type": "Warehouse", "source": x} for x in self.stores.get(n, ("Mall - NG", "Airport - NG"))], **dict(zip(("discount_type", "discount_percent"), self.terms.get(n, ("Percent", 5))))}
                           for n, c in self.coupons.items()],
                "POS Profile": self.tills, "Warehouse": [{"name": "Mall - NG", "custom_cash_customer": STORE_CUSTOMER}],
                "Customer Group": [dict(zip(("name", "lft", "rgt"), g)) for g in self.groups],
                "Item Group": [dict(zip(("name", "lft", "rgt"), g)) for g in self.item_groups]}[doctype]

    @staticmethod
    def _holds(doc, f) -> bool:
        if len(f) == 4:
            table = {"Transaction Coupon": "custom_coupons", retailer.STORES_OF: "table_applicable_source", stc.CARD_TILL: "by_till"}[f[0]]
            return any(World._holds(r, f[1:]) for r in doc.get(table) or [])
        k, op, v = f
        x = doc.get(k)
        return {"=": lambda: x == v, ">=": lambda: str(x) >= str(v), "in": lambda: x in v, "is": lambda: bool(x)}[op]()

    def rows(self, doctype, q) -> list:
        fields, out = json.loads(q["fields"]), []
        if q.get("group_by"):                       # the site adds up the cards' lines, a row for each till
            assert (doctype, q["group_by"]) == (stc.CARD, f"`tab{stc.CARD_TILL}`.till")
            lines, sums = [r for d in self.cards if all(self._holds(d, f) for f in json.loads(q["filters"])) for r in d.get("by_till") or []], {}
            for r in lines:
                sums.setdefault(r["till"], []).append(r)
            return [{"till": n, **{a: sum(r[b] for r in rs) for a, b in (("given", "stamps_given"), ("used", "rewards_used"), ("off", "taken_off"))}} for n, rs in sums.items()]
        if fields == [f"sum(`tab{stc.CARD}`.stamps_earned) as earned"]:
            return [{"earned": sum(d["stamps_earned"] for d in self.cards if all(self._holds(d, f) for f in json.loads(q["filters"]))) or None}]
        if fields[0] == f"`tab{stc.CARD_TILL}`.stores_limit as own":             # what the site copied onto the card written last
            at = (max if q["order_by"] == "modified desc" else min)((d for d in self.cards if d.get("by_till")), key=lambda d: d["modified"], default=None)
            return [{"own": at["by_till"][0]["stores_limit"], "modified": at["modified"]}] if at else []
        if any(f.startswith("tab") for f in fields):                             # as the site does: it reads "tab" as the start of a table's name
            raise retailer.SiteError("DocType not found", 404)
        if fields == retailer.COUPON_STORE:
            return [{"name": d["name"], "at": r["source"]} for d in self._records(doctype) if all(self._holds(d, f) for f in json.loads(q["filters"])) for r in d["table_applicable_source"]]
        asked = {f.split(" as ")[0] for f in fields} | {f[-3] if len(f) == 3 else f"{f[0] if f[0] == retailer.STORES_OF else 'custom_coupons'}.{f[1]}" for f in json.loads(q["filters"])}
        if doctype in retailer.READS:
            assert asked <= retailer.READS[doctype], f"{doctype}: {asked - retailer.READS[doctype]} is not in READS"
        for d in self._records(doctype):
            if not all(self._holds(d, f) for f in json.loads(q["filters"])):
                continue
            table = next((f.split(".")[0] for f in fields if "." in f and f.split(" as ")[0] not in d), None)
            for child in (d.get(table) or [{}]) if table else [{}]:         # a parent with no such row: one line, its fields blank
                out.append({(f.split(" as ")[-1]): d[f.split(" as ")[0]] if f.split(" as ")[0] in d else child.get(f.split(" as ")[0].split(".")[1]) if "." in f else d.get(f) for f in fields})
        return out[: q["limit_page_length"] or None]

    def _saved(self, card):
        card["customer_group"] = self.customers.get(card["customer"])
        for r in card.get("by_till") or []:
            r["stores_limit"] = self.limit if r["limit_from"] == "Retail Setting" else None
        self.n += 1
        card["modified"] = f"2026-07-10 09:30:{self.n:06d}"

    def answer(self, path, query, body):
        self.calls.append((urllib.parse.unquote(path), query, body))
        if self.down:
            raise retailer.SiteError("down", *self.down)
        path = urllib.parse.unquote(path)
        if path.startswith("/api/resource/"):
            kind, _, name = path[14:].partition("/")
            if not name:
                return {"data": self.rows(kind, query)}
            got = [d for d in self._records(kind) if d["name"] == name]
            if not got:
                raise retailer.SiteError("gone", 404)
            return {"data": copy.deepcopy(got[0])}
        for d in json.loads(body["docs"]):
            if path.endswith("insert_many"):
                if any(c["name"] == d["card_number"] for c in self.cards):
                    raise retailer.SiteError("twice", 409, "DuplicateEntryError")
                card = {"name": d["card_number"], "stamps_held": 0, "in_use": None, **d}
                self.cards.append(card)
                self._saved(card)
            else:
                if self.meanwhile:
                    now, self.meanwhile = self.meanwhile, None
                    now()
                card = next(c for c in self.cards if c["name"] == d["docname"])
                if d.get("modified") and d["modified"] != card["modified"]:
                    return {"message": {"failed_docs": [{"doc": d, "exc": "x\nframework.exceptions.TimestampMismatchError: changed"}]}}
                card.update({k: v for k, v in d.items() if k not in ("doctype", "docname", "modified")})
                self._saved(card)
        return {"message": {"failed_docs": []} if path.endswith("bulk_update") else ["x"]}

    # ---------- the calls the tills and the customer make ----------

    def service(self, **conf) -> app.Service:
        world = self

        class Door(retailer.Site):
            def _call(self, path, timeout, query=None, body=None):
                assert 0 < timeout <= (app.BUDGET["look"] if world.looking else app.READ_S)
                return world.answer(path, query, body)
        self.at = [NOW]
        self.svc = app.Service({"IVN_SHOP_URL": "https://northgate.example", "IVN_SHOP_KEY": "k:s", "STC_PAGE_URL": PAGE,
                                **{f"IVN_{'KEY' if k == 'card' else k.upper()}_SECRET": v for k, v in SECRETS.items()}, **conf}, site=Door, now=lambda: self.at[0], clock=lambda: self.at[0])
        return self.svc

    def post(self, point, body, secret=None, headers=None):
        """(status, answer) of one signed call."""
        svc = getattr(self, "svc", None) or self.service()
        raw, ts = json.dumps(body).encode(), str(int(self.at[0]))
        sig = base64.b64encode(hmac.new((secret or SECRETS[point]).encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        code, out, _h = svc.handle("POST", f"/stc/{point}", {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig, **(headers or {})}, raw)
        return code, json.loads(out)

    def ask(self, *coupons, customer="C-1", sale="new", till=TILL, terminal="Counter 1", company=CO, stage="sale", day="DAY-1", **k):
        """The check's answer: ``allow``, or the words of the refusal, or the status when it was not judged."""
        code, out = self.post("check", {"point": "check/1", "context": {
            "v": 1, "point": "check", "stage": stage, "sale_ref": sale, "coupon_codes": sorted(coupons), "customer": customer, "customer_group": self.customers.get(customer, ""),
            "company": company, "pos_profile": till, "pos_terminal": terminal, "pos_opening": day, "operator": "ann@northgate.example", "currency_exponent": 2, **k}})
        return code if code != 200 else out.get("reason") or out["verdict"]

    def press(self, customer="C-1", till=TILL, sale="another", company=CO):
        code, out = self.post("card", {"app": "pp_stc", "key": "pp_stc_card", "returns": ["message"], "context": {"customer": customer, "pos_profile": till, "company": company, "sale_ref": sale, "lines": []}})
        return out["message"]["body"] if code == 200 else code

    def look(self, name="Spring stamps"):
        """*Check campaign* pressed in Desk: (its level, its words)."""
        self.looking = True
        code, out = self.post("look", {"point": "desk_action/1", "context": {"v": 1, "records": [{"doctype": stc.CAMPAIGN, "name": name, "fields": {"name": name}}], "inputs": {}, "user": "ellen@northgate.example"}})
        self.looking = False
        return (out["message"]["level"], out["message"]["body"]) if code == 200 else code

    def earn(self, invoice, walk_in=False, till=TILL):
        d = self.doc(invoice)
        code, out = self.post("earn", {"point": "earn/1", "context": {"v": 1, "invoice": invoice, "customer": d["customer"], "customer_group": self.customers.get(d["customer"], ""),
                                                                      "walk_in": walk_in, "pos_profile": till, "company": CO}})
        return out if code == 200 else code

    def open(self, link, **over):
        svc = getattr(self, "svc", None) or self.service()
        q = dict(urllib.parse.parse_qsl(link.partition("#")[2]), **over)
        code, out, _h = svc.handle("POST", "/stc/open", {}, json.dumps(q).encode())
        return code, json.loads(out)
