"""S64 0.2.0, a fresh counter, against a stand-in shop that values stock the way the engine does (``FreshShop``): a
batch made from its recipe at its ingredients' stock value, waste with its reason, a carcass broken into cuts (v15: a
Repack whose cut rates add up to the carcass's cost exactly; v16: the engine's Manufacture from the carcass recipe), a
tap sent again posting once, the day's plan from four same weekdays' sales and the requisition from the main store. A
tagging station is unchanged (``test_service.py``).

    python3 -m unittest discover -s samples/s64_production_station/tests -p 'test_*.py'
"""

import datetime
import json
import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service"), os.path.dirname(HERE)]
import app  # noqa: E402
import fakeshop as F  # noqa: E402
import pst  # noqa: E402
from test_service import Clock, service, signed  # noqa: E402

BAKERY, BUTCHERY, MAIN = "Bakery - GW", "Butchery - GW", "Main store - GW"


class FreshShop(F.Shop):
    """The shop with a bakery and a butchery: recipes (BOM), waste reasons, a price list, and stock entries valued as
    the engine values them: what leaves a store at its average value, a batch at what it drew, a v16 carcass split by
    its recipe's cost shares, and a v15 Repack's cuts at the rates set by hand."""

    def __init__(self, clock, v16=False):
        self.v16 = v16
        super().__init__(clock)

    def seed(self):
        super().seed()
        s = self.db["PP PST Settings"][F.COMPANY]
        s["counters"] = [
            {"counter": "Store 12 Bakery", "item_group": "Bakery", "warehouse": BAKERY, "main_store": MAIN,
             "crew": "Dee\nEli", "idx": 1},
            {"counter": "Store 12 Butchery", "item_group": "Butchery", "warehouse": BUTCHERY, "main_store": MAIN,
             "crew": "", "idx": 2}]
        self.put("PP PST Station", "PST-S-00003", title="Bakery", settings=F.COMPANY, counter="Store 12 Bakery",
                 number=0, link="", made_for="")
        self.put("PP PST Station", "PST-S-00004", title="Butchery", settings=F.COMPANY, counter="Store 12 Butchery",
                 number=0, link="", made_for="")
        for code, group, uom, stocked, bom in (
                ("LOAF", "Bakery", "Nos", 1, "BOM-LOAF-001"), ("ROLL", "Bakery", "Nos", 1, ""),
                ("FLOUR", "Ingredients", "Kg", 1, ""), ("BUTTER", "Ingredients", "Kg", 1, ""),
                ("RIBEYE", "Butchery", "Kg", 1, "BOM-RIB-001"), ("BRISKET", "Butchery", "Kg", 1, ""),
                ("BONE", "Butchery", "Kg", 1, ""), ("FOREQ", "Carcass", "Kg", 1, "")):
            self.put("Item", code, item_name=code.title(), item_group=group, stock_uom=uom, is_stock_item=stocked,
                     default_bom=bom, disabled=0)
        self.put("BOM", "BOM-LOAF-001", item="LOAF", item_name="Loaf", uom="Nos", quantity=10, docstatus=1, is_active=1,
                 items=[{"item_code": "FLOUR", "stock_qty": 5, "stock_uom": "Kg", "item_name": "Flour"},
                        {"item_code": "BUTTER", "stock_qty": 0.5, "stock_uom": "Kg", "item_name": "Butter"}],
                 **({"secondary_items": []} if self.v16 else {"scrap_items": []}))
        others = [{"item_code": "BRISKET", "item_name": "Brisket", "stock_uom": "Kg", "stock_qty": 35,
                   "name": "bsi-1", "secondary_item_type": "Co-Product", "cost_allocation_per": 25.93,
                   "valuation_type": "% of Component Cost"},
                  {"item_code": "BONE", "item_name": "Bone", "stock_uom": "Kg", "stock_qty": 15, "name": "bsi-2",
                   "secondary_item_type": "By-Product", "cost_allocation_per": 0,
                   "valuation_type": "% of Component Cost"}]
        self.put("BOM", "BOM-RIB-001", item="RIBEYE", item_name="Ribeye", uom="Kg", quantity=40, docstatus=1,
                 is_active=1, process_loss_percentage=0,
                 items=[{"item_code": "FOREQ", "stock_qty": 100, "stock_uom": "Kg", "item_name": "Forequarter"}],
                 **({"secondary_items": others} if self.v16 else
                    {"scrap_items": [{k: v for k, v in o.items() if k not in ("secondary_item_type",
                                                                                "cost_allocation_per", "valuation_type")}
                                     for o in others]}))
        for name, purpose in (("Material Issue", "Material Issue"), ("Expired", "Material Issue"),
                              ("Damaged", "Material Issue"), ("Material Receipt", "Material Receipt"),
                              ("Kitting", "Manufacture"), ("Repack", "Repack")):   # a v16 site's Manufacture type
            self.put("Stock Entry Type", name, purpose=purpose)
        self.put("Selling Settings", "Selling Settings", selling_price_list="Standard Selling")
        self.put("Item Price", "IP-RIB-OTHER", item_code="RIBEYE", price_list="Wholesale", price_list_rate=1.0,
                 valid_from=None)                                              # another list's price is read first
        for item, rate in (("RIBEYE", 55.98), ("BRISKET", 25.0)):
            self.put("Item Price", f"IP-{item}", item_code=item, price_list="Standard Selling", price_list_rate=rate,
                     valid_from=None)
        self.put("UOM", "Kg", must_be_whole_number=0)
        self.put("UOM", "Nos", must_be_whole_number=1)
        for wh in (BAKERY, BUTCHERY, MAIN):
            self.put("Warehouse", wh, custom_is_retail_store=0)
        self.receive(BAKERY, "FLOUR", 50, 1.6)
        self.receive(BAKERY, "BUTTER", 5, 2.0)
        self.receive(BUTCHERY, "FOREQ", 200, 5.0)

    def receive(self, wh, item, qty, rate):
        k = (item, wh)
        self.stock[k] = self.stock.get(k, 0) + qty
        self.values[k] = self.values.get(k, 0) + qty * rate

    def rate(self, item, wh):
        q = self.stock.get((item, wh), 0)
        return self.values.get((item, wh), 0) / q if q else 0.0

    # ── the engine's valuation of a stock entry ──
    def value(self, e):
        out = 0.0
        for r in e["items"]:
            if r.get("s_warehouse"):
                r["basic_rate"] = self.rate(r["item_code"], r["s_warehouse"])
                r["basic_amount"] = round(r["qty"] * r["basic_rate"], 2)
                out += r["basic_amount"]
        made = [r for r in e["items"] if r.get("t_warehouse") and not r.get("s_warehouse")]
        if e["purpose"] == "Manufacture":
            bom = self.db["BOM"][e["bom_no"]]
            shares = {o["name"]: o.get("cost_allocation_per", 0) for o in bom.get("secondary_items") or []}
            fg_share = 100 - sum(shares[r["bom_secondary_item"]] for r in made if r.get("bom_secondary_item"))
            for r in made:
                if r.get("is_finished_item"):
                    r["basic_rate"] = out * fg_share / 100 / r["qty"]
                else:
                    r["basic_rate"] = out * shares[r["bom_secondary_item"]] / 100 / r["qty"]
        elif e["purpose"] == "Repack":
            for r in made:
                if r.get("allow_zero_valuation_rate") and not r.get("set_basic_rate_manually"):
                    r["basic_rate"] = 0.0
                assert r.get("set_basic_rate_manually"), "a Repack's every output set by hand (newer v15 and v16 refuse it)"
        for r in made:
            if e["purpose"] == "Repack" and r.get("set_basic_rate_manually"):
                r["basic_amount"] = float(r.get("basic_amount") or 0)   # v15 computes none for a row set by hand
                continue
            r["basic_amount"] = round(r["qty"] * float(r.get("basic_rate") or 0), 2)
        e["total_outgoing_value"] = round(out, 2)
        e["total_incoming_value"] = round(sum(r["basic_amount"] for r in made), 2)
        e["value_difference"] = round(e["total_incoming_value"] - e["total_outgoing_value"], 2)

    def move(self, e):
        for r in e["items"]:
            if r.get("s_warehouse"):
                k = (r["item_code"], r["s_warehouse"])
                if self.stock.get(k, 0) + 1e-9 < r["qty"]:
                    raise app.TenantError("POST Stock Entry -> HTTP 417", 417, "NegativeStockError")
        for r in e["items"]:
            if r.get("s_warehouse"):
                k = (r["item_code"], r["s_warehouse"])
                self.values[k] -= r["basic_amount"]
                self.stock[k] -= r["qty"]
            if r.get("t_warehouse") and not r.get("s_warehouse"):
                self.receive(r["t_warehouse"], r["item_code"], r["qty"], float(r.get("basic_rate") or 0))

    def insert(self, doctype, body, timeout=None):
        if doctype not in ("Stock Entry", "Material Request"):
            return super().insert(doctype, body, timeout)
        self.calls.append(("insert", doctype, body.get("purpose") or body.get("material_request_type")))
        self._before("insert:" + doctype)
        e = json.loads(json.dumps(body))
        e.setdefault("posting_date", "2026-11-04")
        if doctype == "Stock Entry":
            self.value(e)
            if e.get("docstatus") == 1:
                self.move(e)
        name = self.next_name(doctype)
        self.put(doctype, name, **e)
        self._after("insert:" + doctype)
        return self.doc(doctype, name)

    def update(self, doctype, name, body, timeout=None):
        rec = self.db.get(doctype, {}).get(name)
        if doctype != "Stock Entry" or not rec or "items" not in body:
            return super().update(doctype, name, body)
        self.calls.append(("update", doctype, name, sorted(body)))
        self._before("update:" + doctype)
        if body.get("modified") != rec["modified"]:
            raise app.TenantError(f"PUT {doctype} -> HTTP 417", 417, app.STALE)
        e = json.loads(json.dumps({k: v for k, v in rec.items() if k != "_order"}))
        e.update({k: v for k, v in body.items() if k != "modified"})
        self.value(e)
        if e.get("docstatus") == 1:
            self.move(e)
        rec.update(e)
        self.clock.t += 0.001
        rec["modified"] = F.stamp(self.clock(), self.zone)
        self._after("update:" + doctype)
        return self.doc(doctype, name)

    def delete(self, doctype, name):
        self.calls.append(("delete", doctype, name))
        rec = self.db[doctype][name]
        assert rec.get("docstatus") == 0, "only a draft is deleted"
        del self.db[doctype][name]

    def rows(self, doctype, fields, filters, limit=500, start=0, order_by="", group_by=""):
        self._address(doctype, fields, filters, limit, group_by)
        if doctype == "Bin":
            self.calls.append(("rows", doctype, json.loads(json.dumps(filters)), group_by))
            out = []
            for (item, wh), q in sorted(self.stock.items()):
                r = {"item_code": item, "warehouse": wh, "actual_qty": q, "valuation_rate": self.rate(item, wh)}
                if self._match(r, filters):
                    out.append({f: r.get(f) for f in fields})
            return out[:limit]
        return super().rows(doctype, fields, filters, limit, start, order_by, group_by)


class Fresh(unittest.TestCase):
    V16 = False

    def setUp(self):
        self.clock = Clock()                     # Wednesday 4 November 2026, 14:30 at the site (UTC)
        self.shop = FreshShop(self.clock, v16=self.V16)
        self.svc = service(self.shop, self.clock)
        self.tokens = {}
        for st in ("PST-S-00003", "PST-S-00004", "PST-S-00001"):
            code, a = signed(self.svc, "/pst/link", "PP PST Station", [st], F.SECRET, self.clock())
            self.assertEqual(code, 200, a)
            self.tokens[st] = self.shop.db["PP PST Station"][st]["link"].split("&t=")[1]

    def call(self, path, station="PST-S-00003", **extra):
        code, body, _ = self.svc.handle("POST", path, {}, json.dumps(dict({"s": F.SITE, "t": self.tokens[station]},
                                                                          **extra)).encode())
        self.assertIn(code, (200, 503), body)          # 503: the shop did not answer (the page says tap again)
        return json.loads(body)

    def entries(self, purpose=None):
        return [e for e in self.shop.db.get("Stock Entry", {}).values() if purpose is None or e["purpose"] == purpose]

    def press(self, name, inputs=None, route="/pst/day", secret=None):
        ctx = {"v": 1, "user": "head@store", "lang": "en",
               "records": [{"doctype": "PP PST Production Day", "name": name}]}
        if inputs is not None:
            ctx["inputs"] = inputs
        raw = json.dumps({"point": "desk_action/1", "context": ctx}).encode()
        import base64
        import hashlib
        import hmac
        ts = str(int(self.clock()))
        sig = base64.b64encode(hmac.new((secret or F.DAY_SECRET).encode(), ts.encode() + b"." + raw,
                                        hashlib.sha256).digest()).decode()
        code, body, _ = self.svc.handle("POST", route, {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}, raw)
        if code != 200:
            return {"code": code, "body": json.loads(body)}
        return json.loads(body)["message"]


class Board(Fresh):
    def test_a_bakery_station_shows_what_it_makes_wastes_and_its_own_staff(self):
        a = self.call("/pst/board")
        self.assertTrue(a["fresh"])
        self.assertEqual((a["counter"], a["workers"]), ("Store 12 Bakery", ["Dee", "Eli"]))
        self.assertEqual([m["item"] for m in a["made"]], ["LOAF"])            # a roll has no recipe: not made here
        self.assertEqual(sorted(m["item"] for m in a["waste"]), ["LOAF", "ROLL"])
        self.assertEqual(a["reasons"], ["Damaged", "Expired"])                 # the plain Material Issue is no reason
        self.assertEqual(a["cuts"], [])

    def test_a_butchery_station_shows_the_carcass_and_its_cuts_and_the_settings_workers(self):
        a = self.call("/pst/board", station="PST-S-00004")
        self.assertEqual(a["workers"], ["Ana", "Ben"])
        (c,) = a["cuts"]
        self.assertEqual((c["bom"], c["carcass"]["item"]), ("BOM-RIB-001", "FOREQ"))
        self.assertEqual([o["item"] for o in c["outputs"]], ["RIBEYE", "BRISKET", "BONE"])
        self.assertEqual(a["made"], [])                                       # a carcass recipe is cut, never made

    def test_a_tagging_station_is_unchanged(self):
        a = self.call("/pst/board", station="PST-S-00001")
        self.assertNotIn("fresh", a)
        self.assertEqual(a["colour"], "Blue")

    def test_a_counter_the_settings_no_longer_name_says_so_and_posts_nothing(self):
        self.shop.db["PP PST Station"]["PST-S-00003"]["counter"] = "Store 99 Bakery"
        self.svc._stations.clear()
        a = self.call("/pst/board")
        self.assertEqual((a["fresh"], a["counter"]), (True, ""))
        b = self.call("/pst/make", worker="Dee", item="LOAF", qty=10, req="r" * 12)
        self.assertEqual(b, {"state": "refused", "why": "no_counter"})
        self.assertEqual(self.entries(), [])

    def test_a_fresh_station_sends_no_cart(self):
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE), {"state": "refused", "why": "no_cart"})


class Made(Fresh):
    def test_a_batch_is_the_engines_manufacture_at_its_ingredients_cost(self):
        a = self.call("/pst/make", worker="Dee", item="LOAF", qty=10, req="make-0001")
        self.assertEqual((a["state"], a["what"], self.shop.db["Stock Entry"][a["entry"]]["total_incoming_value"]), ("posted", "made", 9.0))
        (e,) = self.entries("Manufacture")
        self.assertEqual((e["bom_no"], e["fg_completed_qty"], e["docstatus"]), ("BOM-LOAF-001", 10, 1))
        self.assertEqual((e[pst.FIELD_STATION], e[pst.FIELD_REQ]), ("PST-S-00003", "make-0001"))
        self.assertEqual(e["stock_entry_type"], "Kitting")                       # the site's own Manufacture type
        lines = {(r["item_code"], r.get("s_warehouse"), r.get("t_warehouse")): r["qty"] for r in e["items"]}
        self.assertEqual(lines, {("FLOUR", BAKERY, None): 5.0, ("BUTTER", BAKERY, None): 0.5, ("LOAF", None, BAKERY): 10})
        built = pst.manufacture("C", BAKERY, "S", "r", "Dee", self.shop.db["BOM"]["BOM-LOAF-001"], 10, "Nos")
        self.assertFalse(any("basic_rate" in r for r in built["items"]))      # the engine values the batch
        self.assertAlmostEqual(self.shop.rate("LOAF", BAKERY), 0.9)            # 5 x 1.60 + 0.5 x 2.00 over 10
        self.assertEqual(e["value_difference"], 0)

    def test_a_site_with_no_manufacture_type_says_so_and_posts_nothing(self):
        del self.shop.db["Stock Entry Type"]["Kitting"]
        self.assertEqual(self.call("/pst/make", worker="Dee", item="LOAF", qty=1, req="make-0009"),
                         {"state": "refused", "why": "no_type", "item": "Loaf"})
        self.assertEqual(self.entries(), [])

    def test_the_standard_name_wins_when_the_site_has_both(self):
        self.shop.put("Stock Entry Type", "Manufacture", purpose="Manufacture")
        self.call("/pst/make", worker="Dee", item="LOAF", qty=1, req="make-0010")
        (e,) = self.entries("Manufacture")
        self.assertEqual(e["stock_entry_type"], "Manufacture")

    def test_half_a_batch_draws_half_the_recipe(self):
        self.call("/pst/make", worker="Eli", item="LOAF", qty=5, req="make-0002")
        (e,) = self.entries("Manufacture")
        self.assertEqual({r["item_code"]: r["qty"] for r in e["items"] if r.get("s_warehouse")},
                         {"FLOUR": 2.5, "BUTTER": 0.25})

    def test_a_part_of_something_counted_whole_says_so_and_how_many_the_recipe_makes(self):
        self.shop.fail["insert:Stock Entry"] = (0, "whole")
        a = self.call("/pst/make", worker="Dee", item="LOAF", qty=5, req="make-0701")
        self.assertEqual((a["why"], a.get("whole"), a.get("n"), a["item"]), ("engine", 1, "10", "Loaf"))
        self.shop.fail["insert:Stock Entry"] = (0, "whole")
        a = self.call("/pst/waste", worker="Dee", item="LOAF", qty=0.5, reason="Damaged", req="waste-0701")
        self.assertEqual((a["why"], a.get("whole"), a.get("n")), ("engine", 1, None))
        self.shop.fail["insert:Stock Entry"] = (0, "refuse")
        a = self.call("/pst/make", worker="Dee", item="LOAF", qty=5, req="make-0702")
        self.assertEqual((a["why"], a.get("whole")), ("engine", None))

    def cream(self, bom="BOM-CREAM-002"):
        """The loaf's recipe with 3 Kg of water, which is not stocked and has no recipe, and 1 Kg of cream, which is not stocked and has
        one: 2 Kg of sugar and 1 of water a Kg."""
        for code, default in (("CREAM", ""), ("WATER", ""), ("SUGAR", "")):
            self.shop.put("Item", code, item_name=code.title(), item_group="Ingredients", stock_uom="Kg", is_stock_item=int(code == "SUGAR"), default_bom=default, disabled=0)
        self.shop.put("BOM", "BOM-CREAM-002", item="CREAM", quantity=1, docstatus=1, is_active=1, scrap_items=[], secondary_items=[],
                      items=[{"item_code": "SUGAR", "stock_qty": 2, "stock_uom": "Kg"}, {"item_code": "WATER", "stock_qty": 1, "stock_uom": "Kg"}])
        self.shop.db["BOM"]["BOM-LOAF-001"]["items"] += [{"item_code": "WATER", "stock_qty": 3, "stock_uom": "Kg", "item_name": "Water"},
                                                        {"item_code": "CREAM", "stock_qty": 1, "stock_uom": "Kg", "item_name": "Cream", "bom_no": bom}]
        self.shop.receive(BAKERY, "SUGAR", 5, 1.0)

    def test_an_ingredient_that_is_not_stocked_is_left_out_or_opened_as_the_requisition_does(self):
        self.cream()
        a = self.call("/pst/make", worker="Dee", item="LOAF", qty=20, req="make-0801")
        self.assertEqual(a["state"], "posted", a)
        (e,) = self.entries("Manufacture")
        drawn = {r["item_code"]: (r["qty"], r["uom"]) for r in e["items"] if r.get("s_warehouse")}
        self.assertEqual(drawn, {"FLOUR": (10.0, "Kg"), "BUTTER": (1.0, "Kg"), "SUGAR": (4.0, "Kg")})
        items, boms = self.svc.parts(self.shop, F.SITE, {"LOAF"})
        self.assertEqual({k: q for k, (q, _) in drawn.items()}, pst.need_of({"LOAF": 20}, items, boms, {}))        # the same as is asked for

    def test_a_batch_short_of_what_goes_into_an_unstocked_part_names_it(self):
        self.cream()
        a = self.call("/pst/make", worker="Dee", item="LOAF", qty=50, req="make-0802")       # 10 Kg of sugar, 5 here
        self.assertEqual((a["state"], a["why"], a["item"]), ("refused", "short_part", "Sugar"))

    def test_unstocked_parts_in_a_loop_are_refused_in_words(self):
        self.cream()
        self.shop.db["BOM"]["BOM-CREAM-002"]["items"].append({"item_code": "CREAM", "stock_qty": 1, "stock_uom": "Kg", "bom_no": "BOM-CREAM-002"})
        a = self.call("/pst/make", worker="Dee", item="LOAF", qty=1, req="make-0803")
        self.assertEqual((a["state"], a["why"], self.entries()), ("refused", "engine", []))

    def test_a_recipe_of_stocked_ingredients_draws_what_it_always_did(self):
        bom = self.shop.db["BOM"]["BOM-LOAF-001"]
        items, boms = self.svc.parts(self.shop, F.SITE, {"LOAF"})
        self.assertEqual(pst.made_lines(bom, 7, items, boms), pst.made_lines(bom, 7))
        self.assertEqual(pst.made_lines(bom, 7), [("FLOUR", 3.5, "Kg"), ("BUTTER", 0.35, "Kg")])

    def test_the_ingredients_are_looked_up_once_for_many_batches(self):
        for n in range(3):
            self.call("/pst/make", worker="Dee", item="LOAF", qty=1, req=f"make-081{n}")
        reads = [f for kind, dt, f, _ in (c for c in self.shop.calls if c[0] == "rows") if dt == "Item" and any(x[-1] == ["BUTTER", "FLOUR"] for x in f)]
        self.assertEqual(len(reads), 1)

    def test_the_same_tap_sent_again_posts_once(self):
        self.shop.fail["insert:Stock Entry:lose"] = (0, "lose")
        a = self.call("/pst/make", worker="Dee", item="LOAF", qty=10, req="make-0003")
        self.assertEqual(a["state"], "unavailable")
        b = self.call("/pst/make", worker="Dee", item="LOAF", qty=10, req="make-0003")
        self.assertEqual(b["state"], "posted")
        self.assertEqual(len(self.entries("Manufacture")), 1)
        self.assertEqual(self.shop.stock[("LOAF", BAKERY)], 10)

    def test_stock_the_counter_does_not_hold_is_refused_in_words_and_nothing_moves(self):
        a = self.call("/pst/make", worker="Dee", item="LOAF", qty=200, req="make-0004")
        self.assertEqual((a["state"], a["why"], a["item"]), ("refused", "short_part", "Flour"))   # what it is short of
        self.assertEqual(self.entries(), [])
        self.assertEqual(self.shop.stock[("FLOUR", BAKERY)], 50)

    def test_what_the_page_cannot_choose(self):
        for body, why in (({"worker": "Ana"}, "no_worker"), ({"worker": "Dee", "qty": 0}, "no_qty"),
                          ({"worker": "Dee", "qty": "ten"}, "no_qty"), ({"worker": "Dee", "qty": 1, "item": "ROLL"},
                                                                        "no_recipe"),
                          ({"worker": "Dee", "qty": 1, "item": "RIBEYE"}, "no_recipe")):
            self.assertEqual(self.call("/pst/make", **dict({"item": "LOAF", "req": "make-0005"}, **body)),
                             {"state": "refused", "why": why}, body)
        self.assertEqual(self.entries(), [])


    def test_a_recipe_with_a_process_loss_draws_for_the_batch(self):
        self.shop.db["BOM"]["BOM-LOAF-001"]["process_loss_percentage"] = 10
        self.svc._boms.clear()
        self.call("/pst/make", worker="Dee", item="LOAF", qty=9, req="make-0006")
        (e,) = self.entries("Manufacture")
        self.assertEqual((e["fg_completed_qty"], e["process_loss_qty"]), (10.0, 1.0))
        self.assertEqual({r["item_code"]: r["qty"] for r in e["items"]}, {"FLOUR": 5.0, "BUTTER": 0.5, "LOAF": 9})

    def test_the_same_tap_while_it_is_still_posting_is_told_busy(self):
        self.svc._posting.add("make-0007")
        self.assertEqual(self.call("/pst/make", worker="Dee", item="LOAF", qty=1, req="make-0007"), {"state": "busy_post"})
        self.assertEqual(self.entries(), [])


class Wasted(Fresh):
    def test_waste_is_a_material_issue_whose_type_is_the_reason(self):
        self.call("/pst/make", worker="Dee", item="LOAF", qty=10, req="make-0101")
        a = self.call("/pst/waste", worker="Dee", item="LOAF", qty=2, reason="Expired", req="waste-0001")
        self.assertEqual((a["state"], a["what"], self.shop.db["Stock Entry"][a["entry"]]["total_outgoing_value"], a["reason"]), ("posted", "wasted", 1.8, "Expired"))
        (e,) = self.entries("Material Issue")
        self.assertEqual((e["stock_entry_type"], e[pst.FIELD_STATION]), ("Expired", "PST-S-00003"))
        self.assertEqual(self.shop.stock[("LOAF", BAKERY)], 8)

    def test_a_reason_the_retailer_did_not_name_and_another_counters_item_are_refused(self):
        self.assertEqual(self.call("/pst/waste", worker="Dee", item="LOAF", qty=1, reason="Material Issue",
                                   req="waste-0002")["why"], "no_reason")
        self.assertEqual(self.call("/pst/waste", worker="Dee", item="RIBEYE", qty=1, reason="Expired",
                                   req="waste-0003")["why"], "no_item_here")
        self.assertEqual(self.entries(), [])


class CutV15(Fresh):
    WEIGHTS = {"RIBEYE": 40, "BRISKET": 35, "BONE": 15}

    def cut(self, req="cut-00001", used=100, weights=None):
        return self.call("/pst/cut", station="PST-S-00004", worker="Ana", bom="BOM-RIB-001", used=used,
                         weights=weights or self.WEIGHTS, req=req)

    def test_the_cuts_add_up_to_the_carcass_cost_exactly_split_by_weight_times_price(self):
        a = self.cut()
        self.assertEqual((a["state"], a["what"], self.shop.db["Stock Entry"][a["entry"]]["total_incoming_value"], a["no_value"]), ("posted", "cut", 500.0, ["Bone"]))
        (e,) = self.entries("Repack")
        self.assertEqual((e["docstatus"], e["value_difference"]), (1, 0))
        amt = {r["item_code"]: r["basic_amount"] for r in e["items"] if r.get("t_warehouse")}
        self.assertEqual(amt, {"RIBEYE": 359.51, "BRISKET": 140.49, "BONE": 0.0})
        self.assertEqual(round(sum(amt.values()), 2), 500.0)
        self.assertEqual({r["item_code"] for r in e["items"] if r.get("set_basic_rate_manually")},
                         {"RIBEYE", "BRISKET", "BONE"})                         # every output by hand; bone at 0
        self.assertEqual({r["item_code"] for r in e["items"] if r.get("allow_zero_valuation_rate")}, {"BONE"})
        self.assertEqual(self.shop.stock[("FOREQ", BUTCHERY)], 100)            # 10 kg shrinkage: input less outputs

    def test_the_rates_follow_the_cost_the_engine_read_not_the_counters_guess(self):
        self.shop.values[("FOREQ", BUTCHERY)] = 200 * 5.0                      # the guess reads 5.00 ...
        orig = self.shop.value

        def dearer(e):                                                         # ... the engine values it at 5.50
            for r in e["items"]:
                if r.get("s_warehouse"):
                    self.shop.values[(r["item_code"], r["s_warehouse"])] = 200 * 5.5
            orig(e)
        self.shop.value = dearer
        self.cut()
        (e,) = self.entries("Repack")
        self.assertEqual((e["total_outgoing_value"], e["total_incoming_value"]), (550.0, 550.0))

    def test_a_lost_answer_continues_the_same_draft_and_posts_once(self):
        self.shop.fail["update:Stock Entry:lose"] = (0, "lose")
        self.assertEqual(self.cut(req="cut-00002")["state"], "unavailable")
        self.assertEqual(self.cut(req="cut-00002")["state"], "posted")
        self.assertEqual(len(self.entries("Repack")), 1)
        self.assertEqual(self.shop.stock[("FOREQ", BUTCHERY)], 100)

    def test_a_draft_whose_submit_failed_is_continued_by_the_same_tap(self):
        self.shop.fail["update:Stock Entry"] = (0, "down")
        self.assertEqual(self.cut(req="cut-00003")["state"], "unavailable")
        (e,) = self.entries("Repack")
        self.assertEqual(e["docstatus"], 0)
        self.assertEqual(self.cut(req="cut-00003")["state"], "posted")
        self.assertEqual([x["docstatus"] for x in self.entries("Repack")], [1])

    def test_the_weights_are_checked_before_anything_is_posted(self):
        self.assertEqual(self.cut(req="cut-00004", weights={"BRISKET": 35})["why"], "no_main")
        self.assertEqual(self.cut(req="cut-00005", used=80)["why"], "too_much")
        self.assertEqual(self.entries(), [])

    def test_no_price_on_the_list_means_no_value_never_a_wholesale_price(self):
        del self.shop.db["Item Price"]["IP-BRISKET"]
        self.cut(req="cut-00006")
        (e,) = self.entries("Repack")
        amt = {r["item_code"]: r["basic_amount"] for r in e["items"] if r.get("t_warehouse")}
        self.assertEqual(amt, {"RIBEYE": 500.0, "BRISKET": 0.0, "BONE": 0.0})

    def test_a_price_for_one_customer_supplier_or_lot_never_passes_for_the_items(self):
        del self.shop.db["Item Price"]["IP-BRISKET"]
        for i, own in enumerate(({"customer": "Ana"}, {"supplier": "Meat Co"}, {"batch_no": "LOT-1"})):
            self.shop.put("Item Price", f"IP-OWN-{i}", item_code="BRISKET", price_list="Standard Selling", price_list_rate=99, valid_from="2026-11-01", **own)
        self.assertNotIn("BRISKET", self.svc.prices(self.shop, ["RIBEYE", "BRISKET"]))

    def test_no_price_on_any_cut_splits_by_weight_never_unvalued(self):
        for k in ("IP-RIBEYE", "IP-BRISKET"):
            del self.shop.db["Item Price"][k]
        self.cut(req="cut-00007")
        (e,) = self.entries("Repack")
        amt = {r["item_code"]: r["basic_amount"] for r in e["items"] if r.get("t_warehouse")}
        self.assertEqual(amt, {"RIBEYE": 222.23, "BRISKET": 194.44, "BONE": 83.33})
        self.assertEqual(e["value_difference"], 0)

    def test_a_submit_the_shop_refuses_deletes_its_draft(self):
        orig = self.shop.move

        def short(e):
            raise app.TenantError("PUT Stock Entry -> HTTP 417", 417, "NegativeStockError")
        self.shop.move = short
        a = self.cut(req="cut-00008")
        self.assertEqual((a["state"], a["why"], a["item"]), ("refused", "short", "Forequarter"))
        self.assertEqual(self.entries(), [])                                   # no draft left to submit by hand
        self.shop.move = orig

    def test_the_entry_shows_what_each_cut_is_worth(self):
        self.cut(req="cut-00009")
        (e,) = self.entries("Repack")
        self.assertEqual((e["total_outgoing_value"], e["total_incoming_value"]), (500.0, 500.0))
        self.assertTrue(any(c[0] == "update" and "set_posting_time" in c[3] for c in self.shop.calls))


class CutV16(CutV15):
    V16 = True

    def test_the_cuts_add_up_to_the_carcass_cost_exactly_split_by_weight_times_price(self):
        a = self.cut()
        self.assertEqual((a["state"], self.shop.db["Stock Entry"][a["entry"]]["total_incoming_value"]), ("posted", 500.0))
        (e,) = self.entries("Manufacture")
        self.assertEqual((e["bom_no"], e["fg_completed_qty"], e["docstatus"]), ("BOM-RIB-001", 40, 1))
        self.assertFalse(any(r.get("set_basic_rate_manually") for r in e["items"]))     # the engine splits it
        rows = {r["item_code"]: (r.get("bom_secondary_item"), r.get("secondary_item_type")) for r in e["items"]
                if r.get("t_warehouse") and not r.get("is_finished_item")}
        self.assertEqual(rows, {"BRISKET": ("bsi-1", "Co-Product"), "BONE": ("bsi-2", "By-Product")})
        zero = {r["item_code"] for r in e["items"] if r.get("allow_zero_valuation_rate")}
        self.assertEqual(zero, {"BONE"})                                      # no share: no value, allowed
        self.assertEqual({r.get("valuation_type") for r in e["items"] if r.get("bom_secondary_item")},
                         {"% of Component Cost"})
        amt = {r["item_code"]: r["basic_amount"] for r in e["items"] if r.get("t_warehouse")}
        self.assertEqual(amt, {"RIBEYE": 370.35, "BRISKET": 129.65, "BONE": 0.0})
        self.assertNotIn("set_posting_time", json.dumps(self.shop.calls))     # one call: nothing to hold

    def test_the_rates_follow_the_cost_the_engine_read_not_the_counters_guess(self):
        self.assertNotIn("basic_rate", json.dumps(pst.cut_by_recipe(
            "C", BUTCHERY, "S", "r", "Ana", self.shop.db["BOM"]["BOM-RIB-001"], 100, {"RIBEYE": 40, "BRISKET": 35,
                                                                                        "BONE": 15},
            {"FOREQ": "Kg", "RIBEYE": "Kg", "BRISKET": "Kg", "BONE": "Kg"})))

    def test_a_lost_answer_continues_the_same_draft_and_posts_once(self):
        self.shop.fail["insert:Stock Entry:lose"] = (0, "lose")
        self.assertEqual(self.cut(req="cut-00002")["state"], "unavailable")
        self.assertEqual(self.cut(req="cut-00002")["state"], "posted")
        self.assertEqual(len(self.entries("Manufacture")), 1)

    def test_a_draft_whose_submit_failed_is_continued_by_the_same_tap(self):
        self.skipTest("v16 posts the Manufacture submitted in one call: there is no draft")

    def test_no_price_on_the_list_means_no_value_never_a_wholesale_price(self):
        self.skipTest("v16 splits by the recipe's cost shares, not by price")

    def test_a_submit_the_shop_refuses_deletes_its_draft(self):
        self.skipTest("v16 posts the Manufacture submitted in one call: there is no draft")

    def test_no_price_on_any_cut_splits_by_weight_never_unvalued(self):
        self.skipTest("v16 splits by the recipe's cost shares, not by price")

    def test_the_entry_shows_what_each_cut_is_worth(self):
        self.cut(req="cut-00009")
        (e,) = self.entries("Manufacture")
        self.assertEqual((e["total_outgoing_value"], e["total_incoming_value"]), (500.0, 500.0))

    def test_a_manual_recipe_row_keeps_the_recipes_rate(self):
        b = json.loads(json.dumps(self.shop.db["BOM"]["BOM-RIB-001"]))
        b["secondary_items"][0].update(valuation_type="Manual", base_cost=70.0, stock_qty=35)
        e = pst.cut_by_recipe("C", BUTCHERY, "S", "r", "Ana", b, 100, {"RIBEYE": 40, "BRISKET": 35, "BONE": 15},
                              {"FOREQ": "Kg", "RIBEYE": "Kg", "BRISKET": "Kg", "BONE": "Kg"})
        row = next(r for r in e["items"] if r["item_code"] == "BRISKET")
        self.assertEqual((row["set_basic_rate_manually"], row["basic_rate"]), (1, 2.0))

    def test_a_manual_rows_rate_is_read_for_that_row_alone(self):
        """The brisket's rate is set by hand, 70.00 for 35 Kg; the bone's is not: its cost never leaves the site."""
        brisket, bone = self.shop.db["BOM"]["BOM-RIB-001"]["secondary_items"]
        brisket.update(valuation_type="Manual", base_cost=70.0, cost=70.0)
        bone.update(base_cost=12.0, cost=12.0)
        seen, rows = [], self.shop.rows
        self.shop.rows = lambda *a, **k: [seen.append(r) or r for r in rows(*a, **k)]
        self.assertEqual(self.cut()["state"], "posted")
        (e,) = self.entries("Manufacture")
        row = next(r for r in e["items"] if r["item_code"] == "BRISKET")
        self.assertEqual((row["set_basic_rate_manually"], row["valuation_type"]), (1, "Manual"))
        self.assertEqual(next(b for b in self.svc.boms(self.shop, F.SITE, ["BOM-RIB-001"]).values())["secondary_items"][0]["base_cost"], 70.0)
        self.assertEqual([r.get("base_cost") for r in seen if "base_cost" in r], [70.0])

    def test_a_recipe_with_a_process_loss_gets_the_batch_the_engine_checks(self):
        b = dict(self.shop.db["BOM"]["BOM-RIB-001"], process_loss_percentage=10)
        e = pst.cut_by_recipe("C", BUTCHERY, "S", "r", "Ana", b, 100, {"RIBEYE": 36, "BRISKET": 35, "BONE": 15},
                              {"FOREQ": "Kg", "RIBEYE": "Kg", "BRISKET": "Kg", "BONE": "Kg"})
        self.assertEqual((e["fg_completed_qty"], e["process_loss_qty"]), (40.0, 4.0))


class Day(Fresh):
    def setUp(self):
        super().setUp()
        # four Wednesdays back: 12, 8, 10, 10 loaves sold at the bakery (and rolls, which are not made here)
        for day, n in (("2026-10-28", 12), ("2026-10-21", 8), ("2026-10-14", 10), ("2026-10-07", 10)):
            self.shop.sales.append((day, BAKERY, "LOAF", n))
            self.shop.sales.append((day, BAKERY, "ROLL", 30))
        self.shop.sales.append(("2026-10-29", BAKERY, "LOAF", 99))             # a Thursday: not read
        self.shop.put("PP PST Production Day", "PST-D-00001", counter="Store 12 Bakery", day=None, settings="",
                      requisition="", summary="", lines=[])

    def test_the_plan_is_the_average_of_four_same_weekdays_and_the_day_counts_what_was_made_and_wasted(self):
        self.call("/pst/make", worker="Dee", item="LOAF", qty=6, req="make-0201")
        self.call("/pst/waste", worker="Dee", item="LOAF", qty=1, reason="Damaged", req="waste-0201")
        msg = self.press("PST-D-00001")
        self.assertEqual(msg["level"], "success", msg)
        d = self.shop.db["PP PST Production Day"]["PST-D-00001"]
        self.assertEqual(d["lines"], [{"item": "LOAF", "planned": 10.0, "made": 6.0, "wasted": 1.0}])
        self.assertEqual(d["day"], "2026-11-04")
        self.assertIn("Wednesdays", d["summary"])
        self.assertTrue(d["summary"].startswith("2026-11-04 at "), d["summary"])

    def test_the_days_words_write_dates_as_the_site_does(self):
        self.shop.db["System Settings"]["System Settings"]["date_format"] = "dd/mm/yyyy"
        self.assertTrue(self.press("PST-D-00001")["body"].startswith("04/11/2026 at "))
        self.shop.stock[("FLOUR", BAKERY)] = 2
        msg = self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        self.assertTrue(msg["body"].endswith("needed by 05/11/2026."), msg["body"])
        self.assertEqual(self.shop.db["PP PST Production Day"]["PST-D-00001"]["day"], "2026-11-04")

    def test_the_requisition_asks_the_main_store_for_the_parts_of_what_is_left_less_what_the_counter_holds(self):
        self.press("PST-D-00001")                                              # 10 loaves planned, none made
        self.shop.stock[("FLOUR", BAKERY)] = 2                                 # 5 kg needed, 2 kg here
        msg = self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        self.assertEqual(msg["level"], "success", msg)
        (mr,) = self.shop.db["Material Request"].values()
        self.assertEqual((mr["material_request_type"], mr["set_from_warehouse"], mr["set_warehouse"], mr["docstatus"]),
                         ("Material Transfer", MAIN, BAKERY, 1))
        self.assertEqual({r["item_code"]: r["qty"] for r in mr["items"]}, {"FLOUR": 3.0})   # butter: 5 kg already here
        self.assertEqual(self.shop.db["PP PST Production Day"]["PST-D-00001"]["requisition"], mr["name"])
        again = self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        self.assertIn("already raised", again["body"])
        self.assertEqual(len(self.shop.db["Material Request"]), 1)

    def test_a_requisition_needs_sales_and_a_main_store(self):
        kept, self.shop.sales = self.shop.sales, []
        self.assertIn("No sales of these items were found", self.press("PST-D-00001", {"needed_by": "2026-11-05"})["body"])
        self.shop.sales = kept
        self.shop.db["PP PST Settings"][F.COMPANY]["counters"][0]["main_store"] = ""
        self.assertIn("Set the main store", self.press("PST-D-00001", {"needed_by": "2026-11-05"})["body"])
        self.assertNotIn("Material Request", self.shop.db)

    def test_a_recipe_with_a_loss_asks_for_the_batch(self):
        self.shop.db["BOM"]["BOM-LOAF-001"]["process_loss_percentage"] = 20
        self.press("PST-D-00001")                                              # 10 planned: a batch of 12.5
        self.shop.stock[("FLOUR", BAKERY)] = 0
        self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        (mr,) = self.shop.db["Material Request"].values()
        self.assertEqual({r["item_code"]: r["qty"] for r in mr["items"]}, {"FLOUR": 6.25})

    def test_a_part_counted_whole_is_asked_for_whole(self):
        self.shop.put("Item", "EGG", item_name="Egg", item_group="Ingredients", stock_uom="Nos", is_stock_item=1,
                      default_bom="", disabled=0)
        self.shop.db["BOM"]["BOM-LOAF-001"]["items"].append({"item_code": "EGG", "stock_qty": 3, "stock_uom": "Nos"})
        self.svc._boms.clear()
        self.shop.sales.append(("2026-10-28", BAKERY, "LOAF", -12))               # 7 loaves planned, 2.1 eggs: asked for 3
        self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        (mr,) = self.shop.db["Material Request"].values()
        self.assertEqual({r["item_code"]: r["qty"] for r in mr["items"]}, {"EGG": 3.0})

    def test_a_requisition_the_shop_refuses_says_so_and_raises_none(self):
        self.press("PST-D-00001")
        self.shop.stock[("FLOUR", BAKERY)] = 0
        self.shop.fail["insert:Material Request"] = (0, "refuse")
        msg = self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        self.assertEqual(msg["level"], "warning")
        self.assertIn("Nothing was raised", msg["body"])
        self.assertNotIn("Material Request", self.shop.db)

    def test_a_requisition_raised_but_not_written_back_is_found_by_its_title(self):
        self.press("PST-D-00001")
        self.shop.stock[("FLOUR", BAKERY)] = 0
        self.shop.fail["update:PP PST Production Day"] = (1, "down")    # the day worked out again, then the write-back
        self.press("PST-D-00001", {"needed_by": "2026-11-05"})          # raised; the day's write-back lost
        again = self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        self.assertIn("already raised", again["body"])
        self.assertEqual(len(self.shop.db["Material Request"]), 1)

    def test_no_answer_carries_a_false_refresh(self):                    # Desk refuses a whole answer that does
        msgs = [self.press("PST-D-00001", {"needed_by": "2026-11-05"})]  # nothing to make yet
        raw = [pst.message("x", "warning", refresh=False), pst.message("y")]
        self.assertEqual([("refresh" in r, r.get("refresh")) for r in raw], [(False, None), (True, True)])
        self.assertTrue(all(m.get("body") for m in msgs))

    def test_a_day_whose_plan_is_made_says_so(self):
        self.shop.sales = []                                                     # the walk's day: no sales yet
        self.call("/pst/make", worker="Dee", item="LOAF", qty=10, req="make-0301")
        self.assertIn("the day's plan is made", self.press("PST-D-00001", {"needed_by": "2026-11-05"})["body"])

    def test_a_carcass_recipe_asks_for_carcasses(self):
        self.shop.put("PP PST Production Day", "PST-D-00002", counter="Store 12 Butchery", day="2026-11-04",
                      settings=F.COMPANY, requisition="", summary="", lines=[])
        self.shop.sales += [("2026-10-28", BUTCHERY, "RIBEYE", 80), ("2026-10-21", BUTCHERY, "BRISKET", 120)]
        self.shop.stock[("FOREQ", BUTCHERY)] = 0
        msg = self.press("PST-D-00002", {"needed_by": "2026-11-05"})
        (mr,) = self.shop.db["Material Request"].values()
        self.assertEqual({r["item_code"]: r["qty"] for r in mr["items"]}, {"FOREQ": 50.0})     # by the main cut alone,
        self.assertIn("check the other cuts' lines", msg["body"])                               # and the answer says so
        d = self.shop.db["PP PST Production Day"]["PST-D-00002"]
        self.assertEqual({r["item"]: r["planned"] for r in d["lines"]}, {"RIBEYE": 20.0, "BRISKET": 30.0})

    def test_other_cuts_alone_raise_no_requisition_and_say_why(self):
        self.shop.put("PP PST Production Day", "PST-D-00002", counter="Store 12 Butchery", day="2026-11-04",
                      settings=F.COMPANY, requisition="", summary="", lines=[])
        self.shop.sales.append(("2026-10-21", BUTCHERY, "BRISKET", 120))
        msg = self.press("PST-D-00002", {"needed_by": "2026-11-05"})
        self.assertEqual((msg["level"], "Material Request" in self.shop.db), ("warning", False))
        self.assertIn("A carcass is asked for by its main cut alone", msg["body"])

    # ── 0.5.0: a till line counts on the day its goods left the store, once ──
    def planned(self, *sales):
        """The loaf's plan when the till booked ``sales`` (day, units, the line's own fields) and nothing else."""
        self.shop.sales = [(day, BAKERY, "LOAF", n, line) for day, n, line in sales]
        self.press("PST-D-00001")
        return {r["item"]: r["planned"] for r in self.shop.db["PP PST Production Day"]["PST-D-00001"]["lines"]}.get("LOAF", 0)

    def test_an_order_counts_once_on_the_day_it_is_handed_over(self):
        W, TH = "2026-10-28", "2026-10-29"                                      # a Wednesday of the plan's, and its Thursday
        order, later = {"transaction_mode": "Order"}, {"transaction_mode": "FulFillment"}
        out = {"transaction_mode": "Delivery", "custom_original_transaction_mode": "Order", "pos_invoice_item": "row-0"}
        for name, want, sales in (
                ("an ordinary sale", 1, [(W, 4, {})]), ("a sale with no mode", 1, [(W, 4, {"transaction_mode": None})]),
                ("an order waiting", 0, [(W, 4, order)]), ("ordered and handed over", 1, [(W, 4, order), (W, 4, out)]),
                ("ordered Thursday, handed over Wednesday", 1, [(TH, 4, order), (W, 4, out)]),
                ("ordered Wednesday, handed over Thursday", 0, [(W, 4, order), (TH, 4, out)]),
                ("in two visits, two Wednesdays", 1, [(W, 4, order), (W, 2, out), ("2026-10-21", 2, out)]),
                ("changed to 8 and handed over", 2, [(W, 4, order), (W, 8, order), (W, 8, dict(out, pos_invoice_item="row-1"))]),
                ("cancelled on another day", 0, [(W, 4, order), (TH, -4, order)]),
                ("paid now, collected later", 1, [(W, 4, later), (W, 4, dict(out, custom_original_transaction_mode="FulFillment"))]),
                ("one sale: this now, another item later", 1, [(W, 4, {}), ("2026-10-29", 4, later)]),
                ("a sale headed as an order holds a line taken now", 1, [(W, 4, {"header": {"transaction_mode": "Order"}})]),
                ("sold in two boxes of six", 3, [(W, 12, {"box": 6})]),
                ("a sale put aside, never finished", 0, [(W, 4, {"header": {"docstatus": 0}})]),
                ("a sale canceled in the back office", 0, [(W, 4, {"header": {"docstatus": 2}})]),
                ("quoted", 0, [(W, 4, {"transaction_mode": "Quotation"})])):
            with self.subTest(name):
                self.assertEqual(self.planned(*sales), want)

    def test_a_return_counts_only_when_the_goods_had_left(self):
        W = "2026-10-28"
        back = {"transaction_mode": "Sale Return", "custom_original_transaction_mode": "Sale", "pos_invoice_item": "row-0"}
        paid = dict(back, custom_original_transaction_mode="FulFillment")
        out = {"transaction_mode": "Delivery", "custom_original_transaction_mode": "FulFillment", "pos_invoice_item": "row-0",
               "header": {"custom_deliver_against": "SALE-0"}}
        self.assertEqual(self.planned((W, 8, {}), (W, -4, back)), 1)
        later = {"transaction_mode": "FulFillment"}
        self.assertEqual(self.planned((W, 4, later), (W, 8, {}), (W, -4, paid)), 2)           # paid, given back, never left
        self.assertEqual(self.planned((W, 4, later), (W, 4, out), (W, 8, {}), (W, -4, paid)), 2)     # collected, then returned
        gone = dict(out, header={"docstatus": 2, "custom_deliver_against": "SALE-0"})                                        # its hand-over canceled: never left
        self.assertEqual(self.planned((W, 4, later), (W, 4, gone), (W, 8, {}), (W, -4, paid)), 2)
        asked = [c[2] for c in self.shop.calls if c[1] == app.TILL and any(f[-3] == "pos_invoice_item" for f in c[2])]
        self.assertEqual(asked, [])                                     # by its sale: a site keeps no index on the row it hands over

    def test_a_part_that_is_not_stocked_is_asked_for_by_the_recipe_its_line_names(self):
        """The loaf's cream is not stocked and has no default recipe: its line names one, 1 Kg of it from 2 Kg of sugar."""
        self.shop.put("Item", "CREAM", item_name="Cream", item_group="Ingredients", stock_uom="Kg", is_stock_item=0, default_bom="", disabled=0)
        self.shop.put("Item", "SUGAR", item_name="Sugar", item_group="Ingredients", stock_uom="Kg", is_stock_item=1, default_bom="", disabled=0)
        self.shop.put("BOM", "BOM-CREAM-002", item="CREAM", quantity=1, docstatus=1, is_active=1, scrap_items=[], items=[{"item_code": "SUGAR", "stock_qty": 2, "stock_uom": "Kg"}])
        self.shop.db["BOM"]["BOM-LOAF-001"]["items"][1] = {"item_code": "CREAM", "stock_qty": 1, "stock_uom": "Kg", "bom_no": "BOM-CREAM-002"}
        self.shop.stock[("FLOUR", BAKERY)] = 0
        self.press("PST-D-00001", {"needed_by": "2026-11-05"})                       # 10 loaves
        (mr,) = self.shop.db["Material Request"].values()
        self.assertEqual({r["item_code"]: r["qty"] for r in mr["items"]}, {"FLOUR": 5.0, "SUGAR": 2.0})

    def test_no_recipe_and_no_stock_entry_is_opened_whole(self):
        """Opened whole, each brings every item's cost. Named fields alone, and no cost among them."""
        self.shop.stock[("FLOUR", BAKERY)] = 99
        self.call("/pst/make", worker="Dee", item="LOAF", qty=6, req="make-0501")
        self.call("/pst/make", worker="Dee", item="LOAF", qty=6, req="make-0501")          # its answer lost: found again
        self.call("/pst/waste", worker="Dee", item="LOAF", qty=1, reason="Expired", req="waste-0501")
        self.call("/pst/waste", worker="Dee", item="LOAF", qty=1, reason="Expired", req="waste-0501")
        self.shop.stock[("FLOUR", BAKERY)] = 0
        self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        self.assertEqual(len(self.shop.db["Stock Entry"]), 2)
        opened = [c for c in self.shop.calls if c[0] == "doc" and c[1] in ("BOM", "Stock Entry")]
        self.assertEqual(len(opened), 2, opened)                        # each new entry's own answer (the stand-in's), never a read
        cost = {f.split(" as ")[0] for t, fields in self.shop.asked if t in ("BOM", "Stock Entry") for f in fields if any(
            w in f for w in ("cost", "rate", "amount", "valuation", "price", "*"))}
        self.assertEqual(cost, {f"secondary_items.{f}" for f in ("cost_allocation_per", "valuation_type")})

    def test_a_requisition_works_the_day_out_again(self):
        self.press("PST-D-00001")                                                      # 10 loaves to make
        self.call("/pst/make", worker="Dee", item="LOAF", qty=6, req="make-0401")      # then 6 are made
        self.shop.stock[("FLOUR", BAKERY)] = 0
        self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        (mr,) = self.shop.db["Material Request"].values()
        self.assertEqual({r["item_code"]: r["qty"] for r in mr["items"]}, {"FLOUR": 2.0})             # 4 loaves' flour
        (line,) = self.shop.db["PP PST Production Day"]["PST-D-00001"]["lines"]
        self.assertEqual((line["planned"], line["made"]), (10.0, 6.0))

    def test_two_presses_at_once_raise_one_requisition(self):
        self.shop.stock[("FLOUR", BAKERY)] = 0
        seen = []

        def other():        # another person's press, answered while this one is still working the day out
            seen.append(self.press("PST-D-00001", {"needed_by": "2026-11-05"}))
        self.shop.hooks["update:PP PST Production Day"] = other
        msg = self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        self.assertIn("raised", seen[0]["body"])
        self.assertIn("was changed while this was worked out", msg["body"])
        self.assertEqual(len(self.shop.db["Material Request"]), 1)

    def test_a_canceled_requisition_is_raised_again(self):
        self.shop.stock[("FLOUR", BAKERY)] = 0
        self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        (mr,) = self.shop.db["Material Request"].values()
        self.assertIn("To ask again, cancel it first.", self.press("PST-D-00001", {"needed_by": "2026-11-05"})["body"])
        mr["docstatus"] = 2
        self.assertIn("MAT-00002 raised", self.press("PST-D-00001", {"needed_by": "2026-11-05"})["body"])
        self.assertEqual(self.shop.db["PP PST Production Day"]["PST-D-00001"]["requisition"], "MAT-00002")
        self.shop.db["Material Request"]["MAT-00002"]["docstatus"] = 2
        self.shop.stock[("FLOUR", BAKERY)] = 99                                      # nothing to ask for now: the day names none
        self.assertIn("No requisition raised", self.press("PST-D-00001", {"needed_by": "2026-11-05"})["body"])
        self.assertEqual(self.shop.db["PP PST Production Day"]["PST-D-00001"]["requisition"], "")

    def test_a_requisition_raised_while_this_press_worked_is_not_raised_twice(self):
        self.shop.stock[("FLOUR", BAKERY)] = 0
        self.shop.hooks["update:PP PST Production Day"] = lambda: self.shop.put("Material Request", "MAT-00009", title="Production day PST-D-00001", docstatus=1)
        self.assertIn("MAT-00009 is already raised", self.press("PST-D-00001", {"needed_by": "2026-11-05"})["body"])
        self.assertEqual(list(self.shop.db["Material Request"]), ["MAT-00009"])

    def test_a_day_planned_a_week_ahead_reads_the_last_four_weekdays_that_are_over(self):
        self.shop.sales.append(("2026-11-04", BAKERY, "LOAF", 4))               # today, a Wednesday, still selling
        for day, want in (("2026-11-04", 10.0), ("2026-11-11", 10.0), ("2026-11-18", 10.0), ("2026-11-10", 0), ("2026-10-28", 7.0)):
            self.shop.db["PP PST Production Day"]["PST-D-00001"]["day"] = day
            body = self.press("PST-D-00001")["body"]
            self.assertLessEqual(len(body), 279)
            self.assertEqual({r["item"]: r["planned"] for r in self.shop.db["PP PST Production Day"]["PST-D-00001"]["lines"]}.get("LOAF", 0), want, day)

    # ── 0.7.2: a weekday on which the store sold nothing at all is passed over ──
    WED = ("2026-10-28", "2026-10-21", "2026-10-14", "2026-10-07", "2026-09-30", "2026-09-23", "2026-09-16", "2026-09-09")     # newest first

    def shut(self, *days, sold=40, item="LOAF"):
        """The bakery sold ``sold`` on each Wednesday but ``days``, and nothing else anywhere: what the plan says, and its words."""
        self.shop.busy, self.shop.sales = False, [(d, BAKERY, item, sold) for d in self.WED if d not in days]
        self.press("PST-D-00001")
        d = self.shop.db["PP PST Production Day"]["PST-D-00001"]
        return {r["item"]: r["planned"] for r in d["lines"]}.get("LOAF", 0), d["summary"]

    def test_two_weekdays_the_store_was_shut_are_passed_over_and_the_plan_is_the_usual_one(self):
        self.shop.db["System Settings"]["System Settings"]["date_format"] = "dd/mm/yyyy"
        self.assertEqual(self.shut("2026-10-28", "2026-10-21"), (40.0, (
            "04/11/2026 at Store 12 Bakery: 1 item; the plan is the average sold or handed over on the last 4 Wednesdays the store was open. "
            "Customers' orders still waiting are not in it. Nothing was sold there on 21/10/2026 and 28/10/2026, so those days are passed over.")))
        self.assertIn("Nothing was sold there on 21/10/2026, so that day is passed over.", self.shut("2026-10-21")[1])
        self.assertIn("on 07/10/2026, 21/10/2026 and 28/10/2026, so those", self.shut("2026-10-28", "2026-10-21", "2026-10-07")[1])
        plain = self.shut("2026-09-09", "2026-09-16", "2026-09-23", "2026-09-30")          # shut before the four that are read: nothing to say
        self.assertEqual(plain, (40.0, "04/11/2026 at Store 12 Bakery: 1 item; the plan is the average sold or handed over on the last 4 Wednesdays. "
                                       "Customers' orders still waiting are not in it."))

    def test_the_requisition_after_a_shut_day_asks_for_the_usual_plan(self):
        self.shut("2026-10-28", "2026-10-21")
        self.shop.stock[("FLOUR", BAKERY)] = 0
        self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        (mr,) = self.shop.db["Material Request"].values()
        self.assertEqual({r["item_code"]: r["qty"] for r in mr["items"]}["FLOUR"], 20.0)      # 40 loaves

    def test_an_item_not_sold_on_a_day_the_store_was_open_counts_as_nothing(self):
        self.shop.busy, self.shop.sales = False, [(d, BAKERY, "LOAF" if d != "2026-10-28" else "MILK", 40) for d in self.WED]       # milk: no item of this counter's
        self.press("PST-D-00001")
        self.assertEqual({r["item"]: r["planned"] for r in self.shop.db["PP PST Production Day"]["PST-D-00001"]["lines"]}, {"LOAF": 30.0})

    def test_a_new_store_is_planned_from_the_weekdays_it_has(self):
        self.assertEqual(self.shut(*self.WED[3:])[0], 40.0)
        self.assertIn("on the last 3 Wednesdays the store was open. Customers'", self.shut(*self.WED[3:])[1])
        self.assertIn("on the last Wednesday the store was open. Customers'", self.shut(*self.WED[1:])[1])

    def test_a_sister_store_open_that_day_does_not_open_this_one(self):
        self.shop.sales = [(d, BAKERY, "LOAF", 40) for d in self.WED[2:]] + [(d, BUTCHERY, "LOAF", 40) for d in self.WED[:2]]
        self.shop.busy = False
        self.press("PST-D-00001")
        self.assertEqual({r["item"]: r["planned"] for r in self.shop.db["PP PST Production Day"]["PST-D-00001"]["lines"]}, {"LOAF": 40.0})

    def test_an_order_taken_or_a_return_on_a_shut_day_does_not_open_it_and_a_delivery_does(self):
        self.shop.busy = False
        usual = [(d, BAKERY, "LOAF", 40) for d in self.WED[1:]]
        back = (self.W, BAKERY, "LOAF", -4, {"transaction_mode": "Sale Return", "custom_original_transaction_mode": "Sale", "header": {"is_return": 1}})
        self.assertEqual(self.loaves([*usual, self.order(8)]), 40.0)
        self.assertEqual(self.loaves([*usual, back]), 40.0)
        self.assertEqual(self.loaves([*usual, (self.W, BAKERY, "ROLL", 6, {"header": {"docstatus": 2}})]), 40.0)       # a sale canceled
        self.assertEqual(self.loaves(usual, (("N1", ("SO1", 8, "ROLL", BUTCHERY)), {})), 40.0)                 # the sister store's delivery
        self.assertEqual(self.loaves([*usual, self.order(8)], (("N1", ("SO1", 8)), {})), 32.0)          # 8 left on a note that day: 128 over 4
        self.assertEqual(self.loaves([*usual, self.order(8)], (("N1", ("SO1", 8)), {"back": "N0"})), 40.0)      # goods brought back on a note
        self.shop.note_right = False                # a site that has not updated: its till's days alone
        self.assertEqual(self.loaves([*usual, self.order(8)], (("N1", ("SO1", 8)), {})), 40.0)

    def test_a_store_that_sold_nothing_for_eight_weeks_is_told_so(self):
        self.shut(*self.WED)
        d = self.shop.db["PP PST Production Day"]["PST-D-00001"]
        self.assertEqual(d["lines"], [])
        self.assertIn("on the last 4 Wednesdays. No sales of these items were found at Bakery - GW", d["summary"])

    # ── 0.6.0: an order the back office delivers, or a Handheld ──
    W, W2, TH = "2026-10-28", "2026-10-21", "2026-10-29"      # two Wednesdays of the plan's, and a Thursday

    def order(self, qty, day=W, so="SO1", name="O1", item="LOAF", **header):
        return (day, BAKERY, item, qty, {"transaction_mode": "Order", "so_detail": f"{so}-{item}", "header": dict(
            {"name": name, "custom_sale_order_reference_number": so, "creation": f"{day} 09:00:00"}, **header)})

    def hand_over(self, qty, day=W, so="SO1", name="D1", of="O1", at="12:00:00", item="LOAF", **line):
        return (day, BAKERY, item, qty, dict({"transaction_mode": "Delivery", "custom_original_transaction_mode": "Order", "so_detail": f"{so}-{item}", "header": {
            "name": name, "custom_sale_order_reference_number": so, "custom_deliver_against": of, "creation": f"{day} {at}"}}, **line))

    def note(self, name, *rows, day=W, at="15:00:00", back=None, state=1, by="against_sales_order", who="Ada"):
        """A delivery note of ``rows`` (order or invoice, units[, item[, store]])."""
        self.shop.notes.append({"name": name, "posting_date": day, "creation": f"{day} {at}", "docstatus": state, "is_return": int(bool(back)), "return_against": back, "customer": who, "items": [
            {"name": f"{name}-{i}", "against_sales_order": None, "so_detail": None, "against_sales_invoice": None, "si_detail": None, "item_code": item, "stock_qty": q, "qty": 1, "warehouse": wh,
             by: so, {"against_sales_order": "so_detail", "against_sales_invoice": "si_detail"}[by]: f"{so}-{item}"}
            for i, (so, q, item, wh) in enumerate((*r, *("LOAF", BAKERY)[len(r) - 2:]) for r in rows)]})

    def loaves(self, sales, *notes):
        self.shop.notes = []
        for a, k in notes:
            self.note(*a, **k)
        self.shop.sales = list(sales)
        self.svc._items.clear()
        self.press("PST-D-00001")
        return {r["item"]: r["planned"] for r in self.shop.db["PP PST Production Day"]["PST-D-00001"]["lines"]}.get("LOAF", 0)

    def test_an_order_delivered_without_the_till_counts_once_on_its_notes_day(self):
        N = lambda *a, **k: (a, k)  # noqa: E731
        O, D, W, W2, TH = self.order, self.hand_over, self.W, self.W2, self.TH  # noqa: E741
        paid = (W, BAKERY, "LOAF", 4, {"transaction_mode": "FulFillment", "header": {"name": "S1", "consolidated_invoice": "INV1"}})
        now = (W, BAKERY, "LOAF", 4, {"header": {"name": "S1", "consolidated_invoice": "INV1"}})
        paid8 = (W, BAKERY, "LOAF", 8, {"transaction_mode": "FulFillment", "header": {"name": "S1", "consolidated_invoice": "INV1"}})
        brought = lambda n: (W, BAKERY, "LOAF", -n, {"transaction_mode": "Sale Return", "custom_original_transaction_mode": "FulFillment", "pos_invoice_item": "row-0", "header": {  # noqa: E731
            "name": "R1", "is_return": 1, "return_against": "S1"}})
        inv = "against_sales_invoice"
        for name, want, sales, notes in (
                ("delivered in the back office", 1, [O(4, TH)], [N("N1", ("SO1", 4))]),
                ("delivered on another weekday", 0, [O(4)], [N("N1", ("SO1", 4), day=TH)]),
                ("handed over at the till, whose own note is the same goods", 1, [O(4), D(4)], [N("N1", ("SO1", 4), at="12:00:01")]),
                ("two here, two at the till", 1, [O(4), D(2)], [N("N1", ("SO1", 2), at="11:00:00"), N("N2", ("SO1", 2), at="12:00:01")]),
                ("one weekday by the back office, another at the till", 1, [O(4, W2), D(2)], [N("N1", ("SO1", 2), day=W2), N("N2", ("SO1", 2), at="12:00:01")]),
                ("half by the back office, the other half at the till on another weekday", 1, [O(8), D(4, TH)],
                 [N("N1", ("SO1", 4), at="11:00:00"), N("N2", ("SO1", 4), day=TH, at="12:00:01")]),
                ("handed over at the till, canceled there, then delivered by the back office", 1,
                 [O(4), (W, BAKERY, "LOAF", 4, {"transaction_mode": "Delivery", "so_detail": "SO1-LOAF", "header": {
                     "name": "D1", "docstatus": 2, "custom_sale_order_reference_number": "SO1", "custom_deliver_against": "O1", "creation": f"{W} 12:00:00"}})],
                 [N("N1", ("SO1", 4), at="12:00:01", state=2), N("N2", ("SO1", 4), at="16:00:00")]),
                ("the till's hand-over names no line of the order", 1, [O(4), D(2, so_detail=None)], [N("N1", ("SO1", 2), at="11:00:00"), N("N2", ("SO1", 2), at="12:00:01")]),
                ("changed at the till to 8, then delivered", 2, [O(4), O(8, name="O2")], [N("N1", ("SO1", 8))]),
                ("the note canceled", 0, [O(4)], [N("N1", ("SO1", 4), state=2)]),
                ("canceled and delivered again", 1, [O(4)], [N("N1", ("SO1", 4), state=2), N("N2", ("SO1", 4), at="16:00:00")]),
                ("the till's own note canceled, and written again by the back office with two more", 1.5, [O(6), D(4)],
                 [N("N1", ("SO1", 4), at="12:00:01", state=2), N("N2", ("SO1", 6), at="16:00:00")]),
                ("eight delivered, four brought back the same day", 1, [O(8)], [N("N1", ("SO1", 8)), N("R1", ("SO1", -4), back="N1", at="16:00:00")]),
                ("all brought back the same day", 0, [O(4)], [N("N1", ("SO1", 4)), N("R1", ("SO1", -4), back="N1", at="16:00:00")]),
                ("four brought back on another weekday", 2, [O(8)], [N("N1", ("SO1", 8)), N("R1", ("SO1", -4), back="N1", day=TH)]),
                ("handed over at the till, brought back to the back office", 1, [O(4), D(4)], [N("N1", ("SO1", 4), at="12:00:01"), N("R1", ("SO1", -4), back="N1", at="16:00:00")]),
                ("two orders on one note", 1, [O(2), O(2, so="SO2", name="O2")], [N("N1", ("SO1", 2), ("SO2", 2))]),
                ("a canceled hand-over beside the back office's delivery", 1,
                 [O(4), (W, BAKERY, "LOAF", 4, {"transaction_mode": "Delivery", "so_detail": "SO1-LOAF", "header": {
                     "name": "D1", "docstatus": 2, "custom_sale_order_reference_number": "SO1", "custom_deliver_against": "O1", "creation": f"{W} 12:00:00"}})],
                 [N("N1", ("SO1", 4), at="16:00:00")]),
                ("half at the till and given back there, the other half by the back office", 1,
                 [O(8), D(4, pos_invoice_item="row-0"), (W, BAKERY, "LOAF", -4, {"transaction_mode": "Sale Return", "custom_original_transaction_mode": "Order", "pos_invoice_item": "row-0", "header": {
                     "name": "R1", "is_return": 1, "return_against": "D1", "custom_deliver_against": "O1", "creation": f"{W} 14:00:00"}})],
                 [N("N2", ("SO1", 4), at="12:00:01"), N("N3", ("SO1", 4), at="16:00:00")]),
                ("a note that names no order and no invoice, beside an ordinary delivery", 1, [O(4)], [N("N0", (None, 4), at="09:00:00"), N("N1", ("SO1", 4))]),
                ("delivered from another store", 0, [O(4)], [N("N1", ("SO1", 4, "LOAF", BUTCHERY))]),
                ("an order no till took", 0, [], [N("N1", ("SO9", 4))]),
                ("a sale paid in full, delivered from its invoice", 1, [paid], [N("N1", ("INV1", 4), by=inv)]),
                ("a sale paid in full, collected at the till, whose own note names the invoice", 1,
                 [paid, D(4, header={"name": "D1", "consolidated_invoice": "INV1", "custom_deliver_against": "S1", "creation": f"{W} 12:00:00"}, so_detail=None)],
                 [N("N1", ("INV1", 4), by=inv, at="12:00:01")]),
                ("the same, brought back to the till", 0, [paid, brought(4)], [N("N1", ("INV1", 4), by=inv)]),
                ("eight paid for, four delivered, all given back at the till", 0, [paid8, brought(8)], [N("N1", ("INV1", 4), by=inv)]),
                ("eight paid for and delivered, four brought back to the till", 1, [paid8, brought(4)], [N("N1", ("INV1", 8), by=inv)]),
                ("paid for, given back at the till before it left", 0, [paid, brought(4)], []),
                ("the same beside four taken now, whose note the till made", 2, [paid, now], [N("N0", ("INV1", 4), by=inv, at="10:00:01"), N("N1", ("INV1", 4), by=inv)])):
            with self.subTest(name):
                self.assertEqual(self.loaves(sales, *notes), want)

    def test_two_returns_never_give_back_more_than_the_note_took(self):
        """Eight paid for, four delivered by the back office, and four brought back twice: four came back, four had never left."""
        W, un = self.W, {"transaction_mode": "Sale Return", "custom_original_transaction_mode": "FulFillment", "pos_invoice_item": "row-0"}
        sales = [(W, BAKERY, "LOAF", 8, {"transaction_mode": "FulFillment", "header": {"name": "S1", "consolidated_invoice": "INV1"}}), (W, BAKERY, "LOAF", 8, {})] + [
            (W, BAKERY, "LOAF", -4, dict(un, header={"name": f"R{i}", "is_return": 1, "return_against": "S1"})) for i in (1, 2)]
        self.assertEqual(self.loaves(sales, (("N1", ("INV1", 4)), {"by": "against_sales_invoice"})), 2)

    def test_a_return_never_hides_a_delivery(self):
        """Four delivered by the back office; four handed over at the till and brought back to the back office, the same day: added
        up with their signs the notes and the hand-over come to nothing, and the first four must still count."""
        self.assertEqual(self.loaves([self.order(8), self.hand_over(4)], (("N1", ("SO1", 4)), {"at": "11:00:00"}), (("N2", ("SO1", 4)), {"at": "12:00:01"}),
                                     (("R1", ("SO1", -4)), {"back": "N2", "at": "16:00:00"})), 2)

    def test_a_site_that_has_not_updated_keeps_its_plan(self):
        sales = [self.order(4), (self.W, BAKERY, "LOAF", 8, {})]
        self.assertEqual(self.loaves(sales, (("N1", ("SO1", 4)), {})), 3)
        self.shop.note_right = False
        self.assertEqual(self.loaves(sales, (("N1", ("SO1", 4)), {})), 2)

    def test_a_paid_sale_brought_back_on_a_site_that_has_not_updated_takes_nothing_off(self):
        self.shop.note_right = False
        paid = (self.W, BAKERY, "LOAF", 4, {"transaction_mode": "FulFillment", "header": {"name": "S1", "consolidated_invoice": "INV1"}})
        back = (self.W, BAKERY, "LOAF", -4, {"transaction_mode": "Sale Return", "custom_original_transaction_mode": "FulFillment", "pos_invoice_item": "row-0",
                                             "header": {"name": "R1", "is_return": 1, "return_against": "S1"}})
        self.assertEqual(self.loaves([paid, back, (self.W, BAKERY, "LOAF", 8, {})], (("N1", ("INV1", 4)), {"by": "against_sales_invoice"})), 2)

    def notes_read(self):
        return sum(c[:2] == ("rows", "Delivery Note") for c in self.shop.calls)

    def test_a_sale_with_one_item_taken_now_is_explained_without_a_lookup_by_invoice(self):
        """The till makes a note of the item taken now, at once: the plan's own days explain it, so no sale is looked up by its invoice."""
        W, inv = self.W, "against_sales_invoice"
        now = (W, BAKERY, "LOAF", 4, {"header": {"name": "S1", "consolidated_invoice": "INV1"}})
        self.assertEqual(self.loaves([now], (("N0", ("INV1", 4)), {"by": inv, "at": "10:00:01"})), 1)
        self.assertEqual(self.notes_read(), 1)

    def test_a_paid_sale_is_found_however_long_before_its_delivery_by_its_customer_and_invoice(self):
        """A site keeps no index on a sale's invoice and one on its customer: by the invoice alone it reads every sale it ever rang."""
        inv = {"by": "against_sales_invoice", "who": "Zoë"}
        for day in ("2026-07-29", "2026-07-27", "2025-01-08"):          # 91 and 93 days before the delivery, and 658
            sale = (day, BAKERY, "LOAF", 4, {"transaction_mode": "FulFillment", "header": {"name": "S1", "consolidated_invoice": "INV1", "customer": "Zoë"}})
            self.assertEqual(self.loaves([sale], (("N1", ("INV1", 4)), inv)), 1, day)
        asked = [[f[-3:] for f in c[2]] for c in self.shop.calls if c[1] == app.TILL and any(f[0] == "consolidated_invoice" for f in c[2])]
        by_day, by_buyer = [fs for fs in asked if any(f[0] == "posting_date" for f in fs)], [fs for fs in asked if ["customer", "in", ["Zoë"]] in fs]
        self.assertEqual((len(by_day), len(by_buyer), len(asked)), (12, 3, 15))      # the plan's own four days, one by one, or the customer: never neither

    def test_the_customers_of_hundreds_of_paid_sales_fit_a_request_line(self):
        n = 300
        sales = [("2026-05-01", BAKERY, "LOAF", 4, {"transaction_mode": "FulFillment", "header": {
            "name": f"S{i}", "consolidated_invoice": f"ACC-SINV-2026-{i:05d}", "customer": f"Supérette Côte d'Émeraude {i}"}}) for i in range(n)]
        notes = [((f"N{i}", (f"ACC-SINV-2026-{i:05d}", 4)), {"by": "against_sales_invoice", "who": f"Supérette Côte d'Émeraude {i}"}) for i in range(n)]
        self.assertEqual(self.loaves(sales, *notes), n)

    def test_the_customer_is_asked_for_a_paid_sales_note_alone(self):
        self.assertEqual(self.loaves([self.order(4)], (("N1", ("SO1", 4)), {})), 1)
        self.assertFalse([f for _t, fields in self.shop.asked for f in fields if "customer" in f])

    def test_a_full_page_of_notes_writes_no_plan(self):
        self.press("PST-D-00001")
        before = dict(self.shop.db["PP PST Production Day"]["PST-D-00001"])
        self.shop.notes = []
        self.note("N1", *[("SO1", 1)] * app.TAGS_MAX)
        self.press("PST-D-00001")
        self.assertEqual(self.shop.db["PP PST Production Day"]["PST-D-00001"], before)

    def test_a_delivery_note_read_that_fails_never_writes_a_low_plan(self):
        self.press("PST-D-00001")
        before = dict(self.shop.db["PP PST Production Day"]["PST-D-00001"])
        self.shop.fail["rows:Delivery Note"] = (0, "down")
        self.press("PST-D-00001")
        self.assertEqual(self.shop.db["PP PST Production Day"]["PST-D-00001"], before)

    def test_a_read_of_the_open_days_that_fails_writes_no_plan(self):
        for what in (app.TILL, "Delivery Note"):                # a day not answered is never taken for a shut one
            self.shut("2026-10-28")
            before = dict(self.shop.db["PP PST Production Day"]["PST-D-00001"])
            self.shop.fail["rows:" + what] = (0, "down")
            self.press("PST-D-00001")
            self.assertEqual(self.shop.db["PP PST Production Day"]["PST-D-00001"], before, what)

    def test_the_till_is_asked_for_an_items_lines_a_day_at_a_time(self):
        """Four days in one read go through every line ever sold of a popular item."""
        self.shop.calls.clear()
        self.assertEqual(self.press("PST-D-00001")["level"], "success")
        days = [f[-2:] for c in self.shop.calls if c[:2] == ("rows", app.TILL) for f in c[2] if f[-3] == "posting_date"]
        self.assertTrue(days and all(op == "=" for op, _ in days), days)
        self.assertEqual({r["item"]: r["planned"] for r in self.shop.db["PP PST Production Day"]["PST-D-00001"]["lines"]}, {"LOAF": 10.0})

    def test_whether_a_day_was_open_is_one_row_a_day_in_the_days_own_order(self):
        """A read of the eight days together goes through every sale of the chain on them."""
        self.shut("2026-10-28")
        self.assertEqual(sorted(a for a in self.shop.one_row if a[0] == app.TILL), [(app.TILL, "posting_date asc", d) for d in sorted(self.WED)])
        self.assertEqual([a for a in self.shop.one_row if a[0] == "Delivery Note"], [("Delivery Note", "posting_date asc", "2026-10-28")])      # asked of a day with no sale alone

    def test_orders_the_till_handed_over_whole_take_two_reads_and_hundreds_fit_a_request_line(self):
        O, D = self.order, self.hand_over  # noqa: E741
        many = [x for i in range(400) for x in (O(4, so=f"COMMANDE-ÉTÉ-{i:05d}", name=f"O{i}"), D(4, so=f"COMMANDE-ÉTÉ-{i:05d}", name=f"D{i}", of=f"O{i}"))]
        notes = [((f"N{i}", (f"COMMANDE-ÉTÉ-{i:05d}", 4)), {"at": "12:00:01"}) for i in range(400)]
        self.assertEqual(self.loaves(many, *notes), 400)
        self.assertEqual(sum(c[:2] == ("rows", "Delivery Note") for c in self.shop.calls), 1)
        self.shop.calls.clear()
        for _day, _wh, _item, _q, line in many:         # a till that writes no Sales Order on its hand-over: the order says which
            if line["transaction_mode"] == "Delivery":
                line["header"]["custom_sale_order_reference_number"] = None
        self.assertEqual(self.loaves(many, *notes), 400)
        self.assertEqual(sum(c[:2] == ("rows", "Delivery Note") for c in self.shop.calls), 1)
        self.shop.calls.clear()
        self.assertEqual(self.loaves([x for x in many if x[4]["transaction_mode"] == "Order"], *notes), 400)       # all by the back office
        self.assertGreater(sum(c[:2] == ("rows", "Delivery Note") for c in self.shop.calls), 2)

    def test_the_summary_says_what_the_plan_leaves_out(self):
        self.assertTrue(self.press("PST-D-00001")["body"].endswith("Wednesdays. Customers' orders still waiting are not in it."))

    def test_a_counter_with_no_recipe_is_told_so(self):
        self.shop.db["Item"]["LOAF"]["default_bom"] = ""
        self.assertIn("No item of this counter has a recipe yet", self.press("PST-D-00001")["body"])

    def test_a_counter_of_hundreds_of_items_fits_a_sites_request_line(self):   # the stand-in shop refuses a longer one
        for i in range(400):
            code, part = f"PASTELARIA PÃO Nº {i:04d}", f"INGREDIENTE Ç {i:04d}"
            self.shop.put("Item", part, item_name=part, item_group="Ingredients", stock_uom="Kg", is_stock_item=1, default_bom="", disabled=0)
            self.shop.put("Item", code, item_name=code, item_group="Bakery", stock_uom="Nos", is_stock_item=1, default_bom=f"BOM-{i}", disabled=0)
            self.shop.put("BOM", f"BOM-{i}", item=code, quantity=1, docstatus=1, is_active=1, scrap_items=[],
                          items=[{"item_code": part, "stock_qty": 1, "stock_uom": "Kg"}])
            self.shop.sales.append(("2026-10-28", BAKERY, code, 4))
        msg = self.press("PST-D-00001", {"needed_by": "2026-11-05"})
        self.assertIn("400 items from", msg["body"])          # each item's own part (the loaf's are at the counter)

    def test_a_counter_typed_wrong_is_told_the_names(self):
        self.shop.db["PP PST Production Day"]["PST-D-00001"]["counter"] = "Bakery"
        self.assertTrue(self.press("PST-D-00001")["body"].endswith("then press again: Store 12 Bakery, Store 12 Butchery."))
        rows = self.shop.db["PP PST Settings"][F.COMPANY]["counters"]
        rows += [dict(rows[0], counter=f"Store {i} Bakery and confectionery", idx=i) for i in range(20, 60)]
        said = self.press("PST-D-00001")["body"]
        self.assertTrue("save, then press again" in said and said.endswith("and 37 more."), said)


    def test_the_production_day_is_answered_by_its_own_service_never_the_reports(self):
        msg = self.press("PST-D-00001", route="/pst/work", secret=F.WORK_SECRET)
        self.assertEqual((msg["code"], msg["body"]), (400, {"error": "not a PP PST Report"}))
        self.assertEqual(self.press("PST-D-00001", route="/pst/day", secret=F.WORK_SECRET)["code"], 401)


class Split(unittest.TestCase):
    def test_the_shares_always_add_up_to_the_cost_to_the_cent(self):
        rnd = random.Random(7)
        for _ in range(2000):
            cost = round(rnd.uniform(0.01, 9999), 2)
            cuts = [(f"C{i}", round(rnd.uniform(0.1, 60), 3), rnd.choice([0, None, round(rnd.uniform(0.5, 90), 2)]))
                    for i in range(rnd.randint(1, 7))]
            out = pst.cut_amounts(cost, cuts)                     # with no price at all, by weight: never unvalued
            self.assertEqual(round(sum(out.values()), 2), cost, (cost, cuts, out))
            self.assertTrue(all(v >= 0 for v in out.values()))

    def test_a_plan_is_the_units_of_four_days_over_four_never_below_none(self):
        self.assertEqual(pst.plan_of({"A": 8, "B": 2, "C": 0, "D": -4}), {"A": 2.0, "B": 0.5})
        self.assertEqual(pst.plan_of({"A": 9}, 3), {"A": 3.0})

    def test_a_bakery_shut_on_two_holiday_fridays_reads_the_four_before_them(self):
        D = datetime.date
        fridays = [D(2026, 11, 13) + datetime.timedelta(days=7 * i) for i in range(12)]
        shut = {D(2026, 12, 25), D(2027, 1, 1)}
        for day, want in ((D(2027, 1, 8), [D(2026, 12, 18), D(2026, 12, 11), D(2026, 12, 4), D(2026, 11, 27)]),
                          (D(2027, 1, 22), [D(2027, 1, 15), D(2027, 1, 8), D(2026, 12, 18), D(2026, 12, 11)]),
                          (D(2027, 1, 29), [D(2027, 1, 22), D(2027, 1, 15), D(2027, 1, 8), D(2026, 12, 18)])):
            read, over = pst.open_days(pst.same_weekdays(day, day), set(fridays) - shut)
            self.assertEqual((read, over), (want, [D(2027, 1, 1), D(2026, 12, 25)]), day)


if __name__ == "__main__":
    unittest.main()
