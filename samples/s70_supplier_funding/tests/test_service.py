"""S70's laptop tests: the real service, a stand-in for the retailer's record API, and presses signed exactly as the
retailer signs them (base64 HMAC-SHA256 of ``<timestamp>.<body>``).

    python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'

The bench harness (the Partner Programme's ``appf_spf_bench.py``) presses the real Desk button on a real funding over real
till sales; these prove the service's own duties fast, and are what the mutation canary turns RED. The signing helpers
and the many-retailer shape are S68's (``samples/s68_daily_flash/tests/test_service.py``): a defect there is a defect
here."""

import base64
import copy
import datetime
import hashlib
import hmac
import json
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import shops  # noqa: E402
import spf  # noqa: E402

SECRET, SEND_SECRET = "s70-work-secret", "s70-send-secret"
URL, SITE = "https://shop.example", "shop.example"
NOW = datetime.datetime(2026, 12, 10, 4, 0, tzinfo=datetime.timezone.utc).timestamp()   # 07:00 in Nairobi
CONF = {"IVN_SHOP_URL": URL, "IVN_SHOP_KEY": "k:s", "IVN_WORK_SECRET": SECRET, "IVN_SEND_SECRET": SEND_SECRET}
APP = "pp_spf@integration.example"      # the app's own user, as the install makes it
A, B = "Gateway - R1", "Sandton - R1"
MILK, BREAD = "MILK-1L", "BREAD-WHITE"
ROW = app._c(app.ROW, "{}")


def master(**kw):
    m = {"name": "P-MILK", "description": "Milk 20% off", "has_valid_date": 1, "start_date": "2026-12-01",
         "end_date": "2026-12-07", "active": 1,
         "table_buy_items": [{"source_type": "Item", "source_key": MILK}],
         "table_get_items": [], "table_applicable_source": [{"source_type": "Warehouse", "source": A},
                                                             {"source_type": "Warehouse", "source": B}]}
    m.update(kw)
    return m


def shape(store, units, discount, item=MILK, n=1, **line):
    """One promotion row beside the line it names, as the record API groups them: the line sold at the promotion's own
    price unless ``line`` says otherwise."""
    s = {"store": store, "item": item, "line": 1, "units": str(units), "discount": str(discount), "n": n, "idx": 1,
         "line_item": item, "qty": units, "list_rate": 100, "typed_rate": 0, "rules": "",
         "rate": 100 - discount / units}
    return {**s, **line}


def line(parent, qty, rate=90, day="2026-12-03", name="L1", item=MILK, **kw):
    """One line of a till sale read by name, at 100 in the list."""
    return {"parent": parent, "day": day, "is_return": 1 if qty < 0 else 0, "name": name, "idx": 1, "item": item, "store": A,
            "qty": qty, "rate": rate, "list_rate": 100, "typed_rate": 0, "rules": "", "sales": qty * rate, **kw}


def promo_row(parent, units, discount, line=1):
    return {"parent": parent, "line": line, "promotion": "P-MILK", "store": A, "item": MILK, "units": str(units),
            "discount": str(discount)}


class FakeTenant:
    """The retailer's record API, and every call."""

    def __init__(self):
        self.fundings = {"SPF-1": {"name": "SPF-1", "promotion": "P-MILK", "supplier": "Dairy Co", "basis": spf.PER_UNIT,
                                   "per_unit": 2, "cap": 0, "items": [], "status": spf.AGREED_TERMS}}
        self.claims, self.masters = {}, {"P-MILK": master()}
        self.calls, self.writes, self.inserts, self.refuse, self.slow, self.after_insert = [], [], [], None, {}, None
        self.after_update = None
        # the claim's workflow as it ships; ``test_retailer_steps.py`` changes it as an administrator does
        self.flow = [{"state": spf.DRAFT, "action": "Send", "next_state": spf.SENT, "allowed": "app"},
                     {"state": spf.SENT, "action": "Agree", "next_state": spf.AGREED, "allowed": "Buyer"},
                     {"state": spf.SENT, "action": "Reopen", "next_state": spf.DRAFT, "allowed": "Buyer"}]
        self.updated = True             # False: a site still on the version before, with no field for the mark
        self.zone = "Africa/Nairobi"
        self.companies, self.warehouses = [{"name": "Demo", "default_currency": "KES"}], {}
        self.rows_sold = [shape(A, 10, 8.0), shape(B, 5, 4.0)]        # the promotion's rows beside their lines
        self.till = {"during": [{"item": MILK, "store": A, "units": 10, "sales": 900},
                                {"item": MILK, "store": B, "units": 5, "sales": 450}],
                     "before": [{"item": MILK, "store": A, "units": 10, "sales": 1000}], "transactions": 12}
        self.count_by_store = [{"transactions": 12, "store": A}]
        self.online = [{"item": MILK, "store": A, "units": 1, "sales": 90}]
        self.changes, self.placed, self.cancels, self.till_orders = [], [], [], []
        self.returns = []
        self.loose, self.given = [], None       # goods back with no sale named; the items the till gave it on (None: the rows')
        self.sold_lines = []
        self.sold_rows = []
        self.others = [{"name": "P-DAIRY", "description": "Dairy week", "has_valid_date": 1, "start_date": "2026-12-05",
                        "end_date": "2026-12-14"}]
        self.other_rows = {"Promotion Buy Side": [{"name": "P-DAIRY", "source_type": "Item Group", "source_key": "Dairy"},
                                                  {"name": "P-MILK", "source_type": "Item", "source_key": MILK}],
                           "Promotion Get Side": [],
                           "Promotion Applicability Detail": [{"name": "P-DAIRY", "source_type": "Warehouse", "source": A}]}

    def _check(self, kind):
        self.calls.append(kind)
        if self.refuse:
            raise app.TenantError("refused", self.refuse)
        if kind[1] in self.slow:
            self.slow[kind[1]]()

    def doc(self, doctype, name, timeout=None):
        self._check(("doc", doctype, name))
        if doctype == "System Settings":
            return {"time_zone": self.zone}
        found = {spf.FUNDING: self.fundings, spf.CLAIM: self.claims, app.MASTER: self.masters}.get(doctype, {}).get(name)
        if found:                       # a record read on its own leaves its empty fields out, as the site does
            return {k: v for k, v in copy.deepcopy(found).items() if v is not None}
        raise app.TenantError("not found", 404)

    def rows(self, doctype, fields, filters, timeout=None, group_by=""):
        self._check(("rows", doctype, json.dumps(fields), json.dumps(filters), group_by))
        text = json.dumps(fields)
        if doctype == "Company":
            return copy.deepcopy(self.companies)
        if doctype == "Warehouse":
            names = next(x[2] for x in filters if x[0] == "name")
            return [{"name": w, "company": self.warehouses.get(w)} for w in names]
        if doctype == spf.CLAIM:
            want = next(x[2] for x in filters if x[0] == "funding")
            return [{"name": n} for n, c in self.claims.items() if c.get("funding") == want]
        if doctype == spf.FUNDING:              # the promotion's fundings, a row for each of their items (one with none where it lists none)
            want = next(x[2] for x in filters if x[0] == "promotion")
            return [{**{k: f.get(k) for k in ("name", "supplier", "basis", "status")}, "item": i.get("item")} for f in self.fundings.values()
                    if f.get("promotion") == want for i in f.get("items") or [{}]]
        if doctype == "Item":
            return [{"name": MILK, "item_group": "Dairy", "valuation_rate": 50}, {"name": BREAD, "item_group": "Bakery"}]
        if doctype == "Bin":
            return [{"item_code": MILK, "warehouse": A, "valuation_rate": 60}]
        if doctype == app.MASTER:
            if '"description"' in text:
                return copy.deepcopy(self.others)
            table = next(t for t in self.other_rows if f"`tab{t}`" in text)
            return copy.deepcopy(self.other_rows[table])
        if doctype in ("POS Invoice", "Sales Invoice"):
            if fields == [f"{app._c(app.ROW, 'item_code')} as item"]:
                return [{"item": i} for i in (self.given if self.given is not None else sorted({r["item"] for r in self.rows_sold}))]
            if [app.TILL_LINE, "qty", "<", 0] in filters:           # goods back with no sale named
                return copy.deepcopy(self.loose)
            if " as previous" in text:                             # the orders that replace another
                return copy.deepcopy(self.changes)
            if " as day" in text and len(fields) == 2:             # the day an order was first placed
                return copy.deepcopy(self.placed) if ["transaction_mode", "=", "Order"] in filters else [
                    {"name": n, "day": "2026-12-03"} for f in filters if f[0] == "name" for n in f[2]]
            if app.TILL_ORDER in text:                             # which Sales Orders are the till's
                return copy.deepcopy(self.till_orders)
            if "return_against as sale" in text:                   # the cancelled orders
                return copy.deepcopy(self.cancels)
            names = next((x[2] for x in filters if x[0] == "name" and x[1] == "in"), None)
            if names and " as list_rate" in text:                  # the lines of the named sales
                return copy.deepcopy([r for r in self.sold_lines if r["parent"] in names])
            if names and "item_row_reference" in text:             # the promotion's rows on them
                return copy.deepcopy([r for r in self.sold_rows if r["parent"] in names])
            during = any(x[:2] == ["posting_date", "between"] and x[2][1] >= "2026-12-01" for x in filters)
            part = "shapes" if "as n\"" in text else "transactions" if "count(distinct" in text else "lines" if "sum(" in text else ""
            if part == "shapes":                                   # the promotion's rows, each beside its sale's lines
                return copy.deepcopy(self.rows_sold)
            if part == "transactions":                             # the sales with a funded item
                if doctype == "POS Invoice":
                    return copy.deepcopy(self.count_by_store) if " as store" in text else [{"transactions": self.till["transactions"]}]
                return [{"transactions": 1, **{k: r[k] for k in ("sales_order", "store") if k in r}} for r in self.online]
            if part == "lines":                                    # the funded items' lines, by item and store
                if doctype == "Sales Invoice":
                    return copy.deepcopy(self.online) if during else []
                return copy.deepcopy(self.till["during" if during else "before"])
            if "return_against" in text:
                return copy.deepcopy(self.returns)
        raise AssertionError(f"the stand-in does not know {doctype} {text}")

    def person(self, name, action, role):
        """A step under *Actions*: from the state the claim is in, by the step's role, or KeyError as it is not offered."""
        c = self.claims[name]
        step = next((s for s in self.flow if (s["state"], s["action"], s["allowed"]) == (c["workflow_state"], action, role)), None)
        if not step:
            raise KeyError(f"{action} is not offered to {role} at {c['workflow_state']}")
        c.update(step.get("sets") or {}, workflow_state=step["next_state"], modified=str(int(c["modified"]) + 1), modified_by=f"{role}@shop.example")

    def insert(self, doctype, body, timeout=None):
        self._check(("insert", doctype))
        name = f"SPF-CLM-{len(self.claims) + 1}"
        self.claims[name] = dict(copy.deepcopy(body), name=name, workflow_state=spf.DRAFT, modified="0", modified_by=APP)
        self.inserts.append(name)
        if self.after_insert:
            self.after_insert()
        return {"name": name}

    def update(self, doctype, name, body, timeout=None):
        self._check(("update", doctype, name))
        self.writes.append((doctype, name, copy.deepcopy(body)))
        if doctype == spf.FUNDING:
            self.fundings[name].update(copy.deepcopy(body))
            return self.fundings[name]
        claim = self.claims[name]       # as the site saves it: a stale write refused, then the workflow's own step
        if body.get("modified", claim["modified"]) != claim["modified"]:
            raise app.TenantError("stale", 417, app.STALE)
        if body.get("workflow_state", claim["workflow_state"]) != claim["workflow_state"] and not (
                any((s["state"], s["next_state"], s["allowed"]) == (claim["workflow_state"], body["workflow_state"], "app") for s in self.flow)
                and claim.get("checked_move") == "Send" and claim["modified_by"] == APP):
            raise app.TenantError("no such step", 417, "WorkflowPermissionError")
        if claim["workflow_state"] in (spf.SENT, spf.AGREED) and set(spf.CLAIM_FIGURES + ("lines", "supplier")) & set(body):
            raise app.TenantError("locked", 417, "ValidationError")
        claim.update({k: v for k, v in copy.deepcopy(body).items() if k != "modified" and (self.updated or k != spf.MARK)},
                     modified=str(int(claim["modified"]) + 1), modified_by=APP)
        answer = copy.deepcopy(claim)
        if self.after_update:
            self.after_update(body)
        return answer


def signed(raw, secret=SECRET, ts=None, site=None):
    ts = str(int(ts if ts is not None else time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    h = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}
    if site:
        h[shops.SITE_HEADER] = site
    return h


def body_for(name="SPF-1", doctype=None, records=None):
    recs = records if records is not None else [{"doctype": doctype or spf.FUNDING, "name": name, "fields": {"name": name}}]
    return json.dumps({"point": "desk_action/1", "context": {"v": 1, "action": "a", "label": "Work out",
                                                             "user": "promo@x", "lang": "en", "idempotency_key": "k",
                                                             "inputs": {}, "records": recs}}).encode()


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class ServiceTest(unittest.TestCase):
    def setUp(self):
        spf.use_prefix("PP SPF")
        self.shop, self.clock = FakeTenant(), Clock()
        self.svc = app.Service(CONF, tenant=self.shop, now=lambda: NOW, clock=self.clock)

    def press(self, name="SPF-1", headers=None, raw=None):
        raw = raw if raw is not None else body_for(name)
        code, body, _ = self.svc.handle("POST", "/spf/work", headers or signed(raw), raw)
        return code, json.loads(body)

    def words(self, answer):
        return answer["message"]["body"]

    def send(self, name="SPF-CLM-1", headers=None, raw=None):
        raw = raw if raw is not None else body_for(name, spf.CLAIM)
        code, body, _ = self.svc.handle("POST", "/spf/send", headers or signed(raw, SEND_SECRET), raw)
        return code, json.loads(body)

    def claim(self):
        c = self.shop.claims["SPF-CLM-1"]
        return c["workflow_state"], c["claim_amount"], c.get("checked_move")

    def test_s1_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read(self):
        raw = body_for()
        for h in (signed(raw, secret="other"), signed(raw, ts=time.time() - 3600)):
            code, _ = self.press(headers=h, raw=raw)
            self.assertEqual(code, 401)
        self.assertEqual(self.shop.calls, [])

    def test_s2_a_press_on_anything_but_one_funding_is_refused_before_any_read(self):
        for raw in (body_for(doctype=spf.CLAIM), body_for(records=[]),
                    body_for(records=[{"doctype": spf.FUNDING, "name": "A"}, {"doctype": spf.FUNDING, "name": "B"}])):
            code, _ = self.press(raw=raw)
            self.assertEqual(code, 400)
        self.assertEqual(self.shop.calls, [])

    def test_s3_an_ended_promotion_on_agreed_terms_makes_its_claim_in_draft_and_the_funding_ends(self):
        code, a = self.press()
        self.assertEqual(code, 200, a)
        (name,) = self.shop.inserts
        c = self.shop.claims[name]
        self.assertEqual((c["units"], c["claim_amount"], c["workflow_state"], c["supplier"]), (15.0, 30.0, spf.DRAFT, "Dairy Co"))
        self.assertEqual([(x["store"], x["units"]) for x in c["lines"]], [(A, 10.0), (B, 5.0)])     # the till's rows
        self.assertEqual((c["period_from"], c["period_to"], c["currency"]), ("2026-12-01", "2026-12-07", "KES"))
        f = self.shop.fundings["SPF-1"]
        self.assertEqual((f["status"], c["funding"], f["units"], f["sales"], f["funding"]), (spf.ENDED, "SPF-1", 16.0, 1440.0, 30.0))
        self.assertEqual((f["lift"], f["cost"], f["margin"], f["transactions"]), (60.0, 910.0, 560.0, 13))   # online in the results
        self.assertEqual(f["lift_words"], "+60%")       # 0.3: the lift in words, beside the number
        self.assertEqual([x["promotion"] for x in f["clashes"]], ["P-DAIRY"])
        self.assertTrue(self.words(a).startswith(f"Claim {name} made: 30.00 KES, in Draft. Worked out."), self.words(a))

    def test_s4_pressed_again_with_nothing_changed_writes_nothing(self):
        self.press()
        writes = len(self.shop.writes)
        code, a = self.press()
        self.assertEqual(code, 200)
        self.assertEqual(len(self.shop.writes), writes)
        self.assertTrue(self.words(a).startswith("Its claim SPF-CLM-1: 30.00 KES, unchanged. No change"), self.words(a))
        self.assertEqual(len(self.shop.inserts), 1)

    def not_yet_updated(self):
        """A site on an earlier version: the save drops the fields it lacks."""
        real = self.shop.update
        self.shop.update = lambda dt, name, body, timeout=None: real(
            dt, name, {k: v for k, v in body.items() if k not in spf.NEWER}, timeout)

    def test_s4b_a_site_not_yet_updated_still_says_no_change(self):
        # 0.3: a site still on 0.2 has no Lift in units words field and drops it from the save; an unchanged press
        # there still writes nothing
        self.not_yet_updated()
        self.press()
        self.assertNotIn("promo_units", self.shop.fundings["SPF-1"])
        self.assertNotIn("lift_words", self.shop.fundings["SPF-1"])
        writes = len(self.shop.writes)
        code, a = self.press()
        self.assertEqual((code, len(self.shop.writes)), (200, writes))
        self.assertIn("No change", self.words(a))

    def test_s4c_after_an_update_the_first_press_fills_the_words(self):
        # an updated site's kept funding reads the field's default with the same figures: the press writes the words
        self.press()
        self.shop.fundings["SPF-1"]["lift_words"] = "Press Work out"
        writes = len(self.shop.writes)
        code, a = self.press()
        self.assertEqual((code, len(self.shop.writes)), (200, writes + 1))
        self.assertEqual(self.shop.fundings["SPF-1"]["lift_words"], "+60%")

    def test_s5_a_claim_sent_stays_as_sent(self):
        self.press()
        (name,) = self.shop.inserts
        self.shop.claims[name]["workflow_state"] = spf.SENT
        self.shop.rows_sold[0] = shape(A, 99, 8.0)
        code, a = self.press()
        self.assertEqual(self.shop.claims[name]["units"], 15.0)
        self.assertFalse([w for w in self.shop.writes if w[0] == spf.CLAIM])
        self.assertTrue(self.words(a).startswith(f"Its claim {name} was sent, so it stays as sent at 30.00 KES; the sales "
                                                 "now give 208.00 KES."), self.words(a))

    def test_s6_a_draft_claim_is_worked_out_again(self):
        self.press()
        (name,) = self.shop.inserts
        self.shop.rows_sold[1] = shape(B, 6, 4.0)
        code, a = self.press()
        self.assertEqual(self.shop.claims[name]["claim_amount"], 32.0)
        self.assertTrue(self.words(a).startswith(f"Its claim {name} worked out again: 32.00 KES (it was 30.00)."), self.words(a))

    def test_s7_a_running_promotion_has_its_results_and_no_claim_yet(self):
        self.shop.masters["P-MILK"]["end_date"] = "2026-12-31"
        code, a = self.press()
        self.assertEqual(self.shop.inserts, [])
        self.assertTrue(self.words(a).startswith("Press Work out again after 2026-12-31, when the promotion has ended, "
                                                 "to make the claim."), self.words(a))
        self.assertIn("on the 10 days before", self.shop.fundings["SPF-1"]["summary"])      # the days run so far
        self.assertEqual(self.shop.fundings["SPF-1"]["status"], spf.AGREED_TERMS)
        self.assertEqual(self.shop.fundings["SPF-1"]["units"], 16.0)

    def test_s8_proposed_terms_make_no_claim_and_say_so(self):
        self.shop.fundings["SPF-1"]["status"] = spf.PROPOSED
        code, a = self.press()
        self.assertEqual(self.shop.inserts, [])
        self.assertTrue(self.words(a).startswith("Set Status to Agreed once the supplier agrees, then press again"), self.words(a))
        self.shop.masters["P-MILK"]["end_date"] = "2026-12-31"
        code, a = self.press()
        self.assertTrue(self.words(a).startswith("Set Status to Agreed once the supplier agrees, and press again after "
                                                 "2026-12-31"), self.words(a))

    def test_s8b_our_own_promotion_has_its_results_and_never_a_claim(self):
        f = self.shop.fundings["SPF-1"]
        # a funded, agreed funding switched to our own: its hidden status stays Agreed, and still no claim
        f.update(basis=spf.OWN, supplier="", per_unit=None, status=spf.AGREED_TERMS)
        self.not_yet_updated()
        code, a = self.press()
        self.assertEqual(code, 200, a)
        self.assertEqual(self.shop.inserts, [])                               # ended, yet no claim
        self.assertFalse([w for w in self.shop.writes if w[0] == spf.CLAIM])
        self.assertEqual((f["units"], f["discount"], f["funding"], f["net_cost"], f["status"]),
                         (16.0, 12.0, 0.0, 12.0, spf.AGREED_TERMS))
        self.assertEqual([x["promotion"] for x in f["clashes"]], ["P-DAIRY"])
        self.assertTrue(self.words(a).startswith("Worked out. 16.00 units sold"), self.words(a))
        self.assertIn("No supplier funds it: net cost 12.00 KES", self.words(a))
        self.assertNotIn("Status", self.words(a))
        code, a = self.press()                                                # pressed again: nothing written
        self.assertTrue(self.words(a).startswith("No change since it was last worked out."), self.words(a))

    def test_s8c_our_own_promotions_status_says_so_on_a_site_that_has_it(self):
        # 0.4: the results report draws no mark, so its Status read Proposed on our own promotion
        f = self.shop.fundings["SPF-1"]
        f.update(basis=spf.OWN, supplier="", per_unit=None, status=spf.PROPOSED, promo_units=0.0)     # an updated site
        self.press()
        self.assertEqual((f["status"], f["promo_units"]), (spf.OWN_STATUS, 15.0))
        self.assertIn("No change", self.words(self.press()[1]))
        # switched to a supplier who pays: it is not agreed yet, so no claim is made
        f.update(basis=spf.PER_UNIT, supplier="Dairy Co", per_unit=2)
        self.assertTrue(self.words(self.press()[1]).startswith("Set Status to Agreed"))
        self.assertEqual(self.shop.inserts, [])

    def test_s9_units_returned_are_taken_off_the_claim(self):
        self.shop.returns = [{"name": "R1", "return_against": "S1", "source_line": "L1", "qty": -2}]
        self.shop.sold_lines = [line("S1", 4, 99.2)]
        self.shop.sold_rows = [promo_row("S1", 4, 3.2)]
        self.press()
        (name,) = self.shop.inserts
        c = self.shop.claims[name]
        self.assertEqual((c["units"], c["returned_units"], c["claim_amount"]), (13.0, 2.0, 26.0))
        # 0.4: a return of a sale the claim does not count (an earlier run of the promotion, say) takes nothing off
        self.shop.sold_lines[0]["day"] = "2026-11-20"
        self.press()
        self.assertEqual(self.shop.claims[name]["units"], 15.0)

    def test_s10_the_promotions_rows_are_the_tills_in_its_dates_returns_left_out(self):
        self.press()
        rows = [c for c in self.shop.calls if c[0] == "rows" and "as n\"" in c[2]]
        self.assertEqual([c[1] for c in rows], ["POS Invoice"])     # the customers' release has none on Sales Invoice
        f = json.loads(rows[0][3])
        self.assertIn([app.ROW, "promotion_name", "=", "P-MILK"], f)
        self.assertIn(["is_return", "=", 0], f)
        self.assertIn(["posting_date", "between", ["2026-12-01", "2026-12-07"]], f)     # one filter: the date index serves no "to" of its own
        self.assertIn(["transaction_mode", "not in", ["Delivery", "Quotation"]], f)     # 0.4: an order is the sale
        lines = [c for c in self.shop.calls if c[0] == "rows" and "base_net_amount" in c[2]]
        self.assertEqual({c[1] for c in lines}, {"POS Invoice", "Sales Invoice"})     # the results: till and online
        self.assertTrue(all(json.dumps(["POS Invoice Item" if c[1] == "POS Invoice" else "Sales Invoice Item",
                                        "warehouse", "in", [A, B]]) in c[3] for c in lines))
        self.assertTrue(all(("is_consolidated" in c[3]) == (c[1] == "Sales Invoice") for c in lines))   # no till sale twice
        self.assertTrue(all(('["is_opening", "!=", "Yes"]' in c[3]) == (c[1] == "Sales Invoice") for c in lines))   # nor an old balance
        self.assertTrue(all(("transaction_mode" in c[3]) == (c[1] == "POS Invoice") for c in lines))    # nor a delivery
        counts = [c for c in self.shop.calls if c[0] == "rows" and "count(distinct" in c[2]]
        self.assertTrue(counts and all(("transaction_mode" in c[3]) == (c[1] == "POS Invoice") for c in counts))

    # 0.4: each order once (measured on a 26.12.0-line bench, 20 Dec: an order handed over was claimed twice)
    def funding(self):
        f = self.shop.fundings["SPF-1"]
        return f["units"], f["sales"], f["discount"], f["funding"], f["transactions"]

    def test_s17_the_invoice_of_a_tills_delivery_is_not_a_second_sale(self):
        self.shop.online.append({"item": MILK, "store": A, "units": 2, "sales": 180, "sales_order": "SO-TILL"})
        self.shop.online.append({"item": MILK, "store": A, "units": 3, "sales": 270, "sales_order": "SO-WEB"})
        self.shop.till_orders = [{"sales_order": "SO-TILL"}]
        self.press()
        self.assertEqual(self.funding(), (19.0, 1710.0, 12.0, 30.0, 14))     # the web order's 3 count, the till's 2 do not

    def test_s18_a_changed_order_counts_once_as_it_was_last_changed(self):
        # ORD-1 (2 units) was changed to ORD-2 in the promotion's days: both are in the sums, ORD-1 is taken out
        self.shop.changes = [{"name": "ORD-2", "previous": "ORD-1", "day": "2026-12-04"}]
        self.shop.sold_lines = [line("ORD-1", 2, 99.2, sales=180)]
        self.shop.sold_rows = [promo_row("ORD-1", 2, 1.6)]
        self.press()
        self.assertEqual(self.funding(), (14.0, 1260.0, 10.4, 26.0, 12))
        # only where the sums had it: an order of the days before comes out of the days before
        self.shop.sold_lines[0]["day"] = "2026-11-28"
        self.press()
        self.assertEqual(self.funding(), (16.0, 1440.0, 12.0, 30.0, 13))
        self.assertEqual(self.shop.fundings["SPF-1"]["units_before"], 8.0)

    def test_s18b_an_order_changed_after_the_promotion_ended_counts_where_it_was_placed(self):
        self.shop.changes = [{"name": "ORD-2", "previous": "ORD-1", "day": "2026-12-09"}]
        self.shop.placed = [{"name": "ORD-1", "day": "2026-12-03"}]
        self.shop.sold_lines = [line("ORD-1", 2, 99.2, sales=180), line("ORD-2", 4, 99.2, day="2026-12-09", sales=360)]
        self.shop.sold_rows = [promo_row("ORD-1", 2, 1.6), promo_row("ORD-2", 4, 3.2)]
        self.press()
        self.assertEqual(self.funding(), (18.0, 1620.0, 13.6, 34.0, 13))
        # placed in the days before: it counts there
        self.shop.placed = [{"name": "ORD-1", "day": "2026-11-28"}]
        self.shop.sold_lines[0]["day"] = "2026-11-28"
        self.press()
        self.assertEqual(self.funding(), (16.0, 1440.0, 12.0, 30.0, 13))
        self.assertEqual(self.shop.fundings["SPF-1"]["units_before"], 12.0)          # 10, less 2, and 4

    def test_s18c_an_order_made_from_a_quotation_after_the_end_is_not_the_promotions(self):
        # an order made from a quotation names the quotation in the same field; the quotation sold nothing
        self.shop.changes = [{"name": "ORD-9", "previous": "QUOTE-1", "day": "2026-12-09"}]
        self.shop.sold_lines = [line("ORD-9", 2, 100, day="2026-12-09")]
        self.press()
        self.assertEqual(self.funding(), (16.0, 1440.0, 12.0, 30.0, 13))

    def test_s18d_only_orders_replace_orders_and_only_since_the_days_before(self):
        self.press()
        (f,) = [json.loads(c[3]) for c in self.shop.calls if c[0] == "rows" and " as previous" in c[2]]
        for want in (["transaction_mode", "=", "Order"], ["is_return", "=", 0], ["posting_date", ">=", "2026-11-24"]):
            self.assertIn(want, f)
        (f,) = [json.loads(c[3]) for c in self.shop.calls if c[0] == "rows" and "return_against as sale" in c[2]]
        for want in (["transaction_mode", "=", "Order"], ["is_return", "=", 1]):     # a return of a sale is no cancel
            self.assertIn(want, f)
        invoices = [c for c in self.shop.calls if c[0] == "rows" and c[1] == "Sales Invoice"]
        self.assertTrue(invoices and all("`tabSales Invoice Item`.sales_order" in c[4] for c in invoices))

    def test_s19_a_cancelled_order_drops_out_with_its_return(self):
        self.shop.cancels = [{"name": "CXL-1", "sale": "ORD-1", "item": MILK, "units": -2}]
        self.shop.returns = [{"name": "CXL-1", "return_against": "ORD-1", "source_line": "L1", "qty": -2}]
        self.shop.sold_lines = [line("ORD-1", 2, 99.2), line("CXL-1", -2, 99.2, name="L9")]
        self.shop.sold_rows = [promo_row("ORD-1", 2, 1.6), promo_row("CXL-1", 2, 1.6)]      # a return copies its sale's rows
        self.press()
        self.assertEqual(self.funding(), (16.0, 1440.0, 10.4, 26.0, 12))
        (name,) = self.shop.inserts
        self.assertEqual(self.shop.claims[name]["returned_units"], 0.0)       # taken out once, never again as a return

    def test_s20_a_line_sold_below_the_promotions_price_claims_nothing(self):
        self.shop.rows_sold.append(shape(A, 2, 20, rate=85))                  # the staff rate: 85, not the promotion's 90
        self.shop.rows_sold.append(shape(A, 2, 20, line=1, idx=2))            # another line of the same sale
        self.press()
        self.assertEqual(self.funding(), (16.0, 1440.0, 12.0, 30.0, 13))

    def test_s21_every_address_stays_under_the_sites_limit(self):
        # a site refuses a request line over 4,094 bytes: the press would then fail every time. A promotion on 200 items
        # at 120 stores, 150 changed and 60 cancelled orders, 300 returns
        items = [f"60012345{i:05d}" for i in range(200)]
        self.shop.masters["P-MILK"].update(
            name="P-MILK", table_buy_items=[{"source_type": "Item", "source_key": i} for i in items],
            table_applicable_source=[{"source_type": "Warehouse", "source": f"Store {i:03d} Main Street - ABC"} for i in range(120)])
        self.shop.changes = [{"name": f"ACC-PSINV-2026-{i + 1:05d}", "previous": f"ACC-PSINV-2026-{i:05d}", "day": "2026-12-09"}
                             for i in range(150)]
        self.shop.placed = [{"name": "ACC-PSINV-2026-00000", "day": "2026-12-03"}]
        self.shop.cancels = [{"name": f"CXL-{i}", "sale": f"ACC-PSINV-2026-{i:05d}", "item": items[0], "units": -1} for i in range(60)]
        self.shop.returns = [{"name": f"R{i}", "return_against": f"ACC-PSINV-2025-{i:05d}", "source_line": "x", "qty": -1}
                             for i in range(300)]
        self.shop.online = [{"item": items[0], "store": A, "units": 1, "sales": 9, "sales_order": f"SAL-ORD-2026-{i:05d}"}
                            for i in range(400)]
        real, addresses = app.Tenant("https://a-long-retailer-name.staging.example.com", "k", "s"), []
        real._open = lambda method, url, *a: addresses.append(url) or {"data": []}
        fake = self.shop.rows

        def rows(doctype, fields, filters, timeout=None, group_by=""):
            real.rows(doctype, fields, filters, group_by=group_by)
            return fake(doctype, fields, filters, group_by=group_by)
        self.shop.rows = rows
        code, _a = self.press()
        self.assertEqual(code, 200)
        line_of = [len("GET  HTTP/1.1\r\n") + len(u.split(".com", 1)[1]) for u in addresses]
        self.assertGreater(len(addresses), 40)
        self.assertLess(max(line_of), 4094)

    def test_s22_a_long_list_of_stores_is_cut_from_the_answer(self):
        far = "Elsewhere - R1"
        self.shop.masters["P-MILK"]["table_applicable_source"] += [
            {"source_type": "Warehouse", "source": f"Store {i:03d} Main Street - ABC"} for i in range(120)]
        for part in ("during", "before"):
            self.shop.till[part].append({"item": MILK, "store": far, "units": 50, "sales": 5000})
        self.shop.count_by_store = [{"transactions": 12, "store": A}, {"transactions": 7, "store": far}]
        self.shop.online[0]["store"] = B
        self.press()
        self.assertEqual(self.funding(), (16.0, 1440.0, 12.0, 30.0, 13))
        self.assertFalse([c for c in self.shop.calls if c[0] == "rows" and '"warehouse", "in"' in c[3]])

    def test_s10b_the_returns_are_the_tills(self):
        self.press()
        rets = [(c[1], json.loads(c[3])) for c in self.shop.calls if c[0] == "rows" and '"return_against"' in c[2]]
        self.assertEqual([d for d, _ in rets], ["POS Invoice"])
        self.assertNotIn(["is_consolidated", "=", 0], rets[0][1])         # POS Invoice has no such field: a 417
        self.assertIn(["is_return", "=", 1], rets[0][1])

    def test_s10c_stores_in_two_currencies_make_no_figures(self):
        self.shop.companies = [{"name": "KE", "default_currency": "KES"}, {"name": "UG", "default_currency": "UGX"}]
        self.shop.warehouses = {A: "KE", B: "UG"}
        code, a = self.press()
        self.assertIn("keep more than one currency", self.words(a))
        self.assertEqual((self.shop.writes, self.shop.inserts), ([], []))
        self.shop.warehouses = {A: "KE", B: "KE"}                        # both of the promotion's stores in Kenya
        code, a = self.press()
        self.assertEqual(self.shop.claims[self.shop.inserts[0]]["currency"], "KES")

    def test_s11_the_funded_items_narrow_the_claim(self):
        self.shop.masters["P-MILK"]["table_buy_items"].append({"source_type": "Item", "source_key": BREAD})
        self.shop.rows_sold.append(shape(A, 7, 3.5, item=BREAD))
        self.shop.fundings["SPF-1"]["items"] = [{"item": MILK}]
        self.press()
        (name,) = self.shop.inserts
        self.assertEqual({x["item"] for x in self.shop.claims[name]["lines"]}, {MILK})

    def test_s12_none_of_the_funded_items_on_the_promotion_says_so(self):
        self.shop.fundings["SPF-1"]["items"] = [{"item": BREAD}]
        code, a = self.press()
        self.assertIn("none of the funding's items is on the promotion P-MILK", self.words(a))
        self.assertEqual(self.shop.writes, [])

    def test_s13_a_promotion_with_no_dates_says_so_and_writes_nothing(self):
        self.shop.masters["P-MILK"]["has_valid_date"] = 0
        code, a = self.press()
        self.assertIn("has no start and end dates", self.words(a))
        self.assertEqual(self.shop.writes, [])

    def test_s14_the_retailer_refusing_the_app_says_so(self):
        self.shop.refuse = 403
        code, a = self.press()
        self.assertEqual((code, self.words(a)), (200, app.REFUSED))

    def test_s15_out_of_time_writes_nothing(self):
        self.shop.masters["P-MILK"]["end_date"] = "2026-12-31"         # no claim: the funding's own save is the last step
        self.shop.slow["Company"] = lambda: setattr(self.clock, "t", self.clock.t + app.BUDGET_S - 1)
        code, a = self.press()
        self.assertEqual(self.words(a), app.LATE)
        self.assertEqual((self.shop.writes, self.shop.inserts), ([], []))

    def test_s15b_a_claim_made_with_no_time_left_for_the_funding_says_press_again(self):
        def late():
            self.clock.t += app.BUDGET_S - 1
        self.shop.after_insert = late
        code, a = self.press()
        (name,) = self.shop.inserts
        self.assertTrue(self.words(a).startswith(f"Claim {name} made") and "Press again in a minute" in self.words(a),
                        self.words(a))
        self.assertEqual([w for w in self.shop.writes if w[0] == spf.FUNDING], [])
        self.shop.after_insert = None
        code, a = self.press()                       # the next press finishes the funding, and makes no second claim
        self.assertEqual(len(self.shop.inserts), 1)
        self.assertEqual(self.shop.fundings["SPF-1"]["status"], spf.ENDED)

    def test_s15c_the_outcome_survives_the_280_character_cut(self):
        self.shop.rows_sold[0] = shape(A, 1234567, 12345670)
        self.shop.others += [{"name": f"P-LONG-{i}", "description": "x" * 60, "has_valid_date": 0} for i in range(3)]
        self.shop.other_rows["Promotion Buy Side"] += [{"name": f"P-LONG-{i}", "source_type": "Item", "source_key": MILK}
                                                       for i in range(3)]
        code, a = self.press()
        self.assertTrue(self.words(a).startswith("Claim SPF-CLM-1 made"), self.words(a))
        self.assertLessEqual(len(self.words(a)), 280)

    def test_s16_the_cap_holds(self):
        self.shop.fundings["SPF-1"]["cap"] = 25
        self.press()
        (name,) = self.shop.inserts
        c = self.shop.claims[name]
        self.assertEqual((c["amount_before_cap"], c["claim_amount"], c["capped"]), (30.0, 25.0, 1))


    # 0.5: a claim is worked out again before it is sent (measured on the listed version, 21 Dec: 9 of 15 kinds of change
    # between Work out and Send went out on the old figures)
    def test_s23_a_claim_that_did_not_move_is_sent_at_one_press(self):
        self.press()
        n = len(self.shop.writes)
        code, a = self.send()
        self.assertEqual((code, self.claim()), (200, (spf.SENT, 30.0, None)))
        self.assertEqual(self.words(a), "Checked: SPF-CLM-1 is still right at 30.00 KES. It is now Sent: print it and give it to "
                                        "the supplier.")
        self.assertEqual((a["message"]["title"], a["message"]["level"]), ("Supplier claim", "success"))
        self.assertEqual([w[0] for w in self.shop.writes[n:]], [spf.CLAIM] * 2)      # the mark, the step; the funding is right

    def test_s24_a_claim_that_moved_stays_in_draft_with_the_new_figures_and_the_next_press_sends_it(self):
        self.press()
        self.shop.returns = [{"name": "R1", "return_against": "S1", "source_line": "L1", "qty": -2}]
        self.shop.sold_lines, self.shop.sold_rows = [line("S1", 4, 99.2)], [promo_row("S1", 4, 3.2)]
        code, a = self.send()
        self.assertEqual((code, self.claim()), (200, (spf.DRAFT, 26.0, None)))
        self.assertEqual(self.words(a), "Not sent yet: this claim now comes to 26.00 KES, and it was 30.00 KES. Its figures are up "
                                        "to date. Look them over, then press Check and send again.")
        self.assertEqual(a["message"]["level"], "warning")
        self.assertEqual(self.shop.claims["SPF-CLM-1"]["returned_units"], 2.0)
        self.assertEqual(self.shop.fundings["SPF-1"]["funding"], 26.0)                # the funding's results follow it
        self.send()
        self.assertEqual(self.claim(), (spf.SENT, 26.0, None))

    def test_s24b_new_terms_move_the_claim_too(self):
        self.press()
        self.shop.fundings["SPF-1"]["per_unit"] = 1
        self.assertIn("now comes to 15.00 KES, and it was 30.00 KES", self.words(self.send()[1]))
        self.shop.fundings["SPF-1"]["cap"] = 9
        self.assertIn("now comes to 9.00 KES, and it was 15.00 KES", self.words(self.send()[1]))
        self.send()
        self.assertEqual(self.claim(), (spf.SENT, 9.0, None))

    def test_s25_a_claim_at_its_cap_is_sent_with_its_lines_brought_up_to_date(self):
        self.shop.fundings["SPF-1"]["cap"] = 20
        self.press()
        self.shop.rows_sold[1] = shape(B, 4, 3.2)
        code, a = self.send()
        self.assertEqual(self.words(a), "Checked: SPF-CLM-1 is still right at 20.00 KES, with its lines brought up to date. It is now "
                                        "Sent: print it and give it to the supplier.")
        c = self.shop.claims["SPF-CLM-1"]
        self.assertEqual((self.claim(), c["units"], c["amount_before_cap"]), ((spf.SENT, 20.0, None), 14.0, 28.0))
        self.assertEqual(self.shop.fundings["SPF-1"]["promo_units"], 14.0)

    def test_s26_pressed_twice_the_second_says_nothing_changed(self):
        self.press()
        self.send()
        writes = len(self.shop.writes)
        code, a = self.send()
        self.assertEqual((code, len(self.shop.writes)), (200, writes))
        self.assertEqual(self.words(a), "SPF-CLM-1 was sent already, so it stays as sent. Nothing changed.")

    def test_s27_a_press_cut_off_half_way_leaves_no_mark_and_the_next_one_sends(self):
        self.press()

        def cut(body):                  # the mark is written; the step's save never reaches the site
            self.shop.after_update = None
            real = self.shop.update

            def lost(doctype, name, b, timeout=None):
                self.shop.update = real
                raise app.TenantError("PUT -> timeout")
            self.shop.update = lost
        self.shop.after_update = cut
        code, _a = self.send()
        self.assertEqual((code, self.claim()), (502, (spf.DRAFT, 30.0, None)))
        self.send()
        self.assertEqual(self.claim(), (spf.SENT, 30.0, None))

    def test_s27b_a_send_whose_answer_was_lost_is_left_as_sent(self):
        self.press()

        def lost(body):
            if body.get("workflow_state"):
                raise app.TenantError("PUT -> timeout")
        self.shop.after_update = lost
        self.assertEqual(self.send()[0], 502)
        self.assertEqual(self.claim(), (spf.SENT, 30.0, None))

    def test_s27c_a_mark_left_behind_is_cleared_by_the_next_press_of_either_button(self):
        self.press()
        self.shop.claims["SPF-CLM-1"]["checked_move"] = "Send"
        self.press()                                                     # Work out, with nothing else changed
        self.assertEqual(self.claim(), (spf.DRAFT, 30.0, None))
        self.shop.claims["SPF-CLM-1"]["checked_move"] = "Send"
        self.shop.fundings["SPF-1"]["per_unit"] = 1
        self.send()                                                      # a claim that moved
        self.assertEqual(self.claim(), (spf.DRAFT, 15.0, None))

    def test_s28_someone_saving_the_claim_meanwhile_stops_the_send(self):
        self.press()

        def person(body):
            self.shop.after_update = None
            self.shop.claims["SPF-CLM-1"].update(modified="99", modified_by="buyer@x", credit_note="CN-1")
        self.shop.after_update = person
        code, a = self.send()
        self.assertEqual((code, self.words(a)), (200, app.CHANGED))
        self.assertEqual(self.shop.claims["SPF-CLM-1"]["workflow_state"], spf.DRAFT)

    def test_s28a_a_double_click_never_says_the_claim_was_not_sent(self):
        # the walk of 21 Dec: two presses at once, the claim sent by one, and the other said "it was not sent"
        for seen in ({"checked_move": "Send"}, {"workflow_state": spf.SENT}):      # the other press's mark, then its step
            self.setUp()
            self.press()
            self.shop.slow["Company"] = lambda: self.shop.claims["SPF-CLM-1"].update(modified="1", **seen)
            a = self.send()[1]
            self.assertEqual((self.words(a), a["message"]["level"]), (app.TWICE, "info"))

    def test_s28b_a_save_while_the_press_reads_stops_it_moved_or_not(self):
        # a press that read 30.00 must never write over what another press found meanwhile
        for rate in (2, 1):
            self.setUp()
            self.press()
            self.shop.fundings["SPF-1"]["per_unit"] = rate
            self.shop.slow["Company"] = lambda: self.shop.claims["SPF-CLM-1"].update(modified="99", claim_amount=26.0)
            self.assertEqual(self.words(self.send()[1]), app.CHANGED)
            self.assertEqual(self.claim(), (spf.DRAFT, 26.0, None))

    def test_s28c_a_work_out_that_lands_between_the_mark_and_the_step_writes_nothing(self):
        self.shop.fundings["SPF-1"]["cap"] = 20
        self.press()
        self.shop.rows_sold[1] = shape(B, 4, 3.2)
        real, late = self.shop.doc, []

        def doc(doctype, name, timeout=None):       # Work out read the claim before the mark, and saves after it
            got = real(doctype, name, timeout)
            return {**got, "checked_move": None, "modified": "0"} if doctype == spf.CLAIM and late else got

        def work_out(body):
            self.shop.after_update = None
            late.append(1)
            self.shop.rows_sold[1] = shape(B, 3, 2.4)
            self.assertEqual(self.words(self.press()[1]), app.MEANWHILE)
            late.clear()
        self.shop.doc, self.shop.after_update = doc, work_out
        self.assertTrue(self.words(self.send()[1]).startswith("Checked: "))
        self.assertEqual(self.claim(), (spf.SENT, 20.0, None))

    def test_s29_no_claim_to_send_says_why_and_writes_nothing(self):
        self.press()
        f = self.shop.fundings["SPF-1"]
        n = len(self.shop.writes)
        f["status"] = spf.PROPOSED
        again = "Press Check and send again once the promotion has ended and the funding is Agreed."
        self.assertEqual(self.words(self.send()[1]), "Not sent: its funding is not Agreed. " + again)
        f.update(status=spf.ENDED, basis=spf.OWN)
        self.assertEqual(self.words(self.send()[1]), "Not sent. No supplier pays for this promotion now, so there is no claim to send.")
        f["basis"] = spf.PER_UNIT
        self.shop.masters["P-MILK"]["end_date"] = "2026-12-31"
        self.assertEqual(self.words(self.send()[1]), "Not sent: its promotion runs to 2026-12-31. " + again)
        self.shop.masters.clear()
        self.assertIn("so nothing was sent", self.words(self.send()[1]))
        self.assertEqual((len(self.shop.writes), self.claim()[0]), (n, spf.DRAFT))

    def test_s30_a_retailers_own_workflow_keeps_its_step(self):
        self.press()
        self.shop.flow = []
        code, a = self.send()
        self.assertEqual((code, self.claim()), (200, (spf.DRAFT, 30.0, None)))
        self.assertEqual(self.words(a), "Not sent yet: the claim is right at 30.00 KES, and your own workflow has a step before Sent. "
                                        "Have it taken under Actions, then press Check and send again.")

    def test_s31_each_button_has_its_own_secret_and_record(self):
        self.press()
        n = len(self.shop.calls)
        raw = body_for("SPF-CLM-1", spf.CLAIM)
        self.assertEqual(self.send(headers=signed(raw, SECRET), raw=raw)[0], 401)
        raw = body_for("SPF-1")
        self.assertEqual(self.send(headers=signed(raw, SEND_SECRET), raw=raw)[0], 400)
        bare = app.Service({k: v for k, v in CONF.items() if k != "IVN_SEND_SECRET"}, tenant=self.shop)
        raw = body_for("SPF-CLM-1", spf.CLAIM)
        for secret in ("", SECRET):             # a service not given the new secret refuses; an empty one signs nothing
            self.assertEqual(bare.handle("POST", "/spf/send", signed(raw, secret), raw)[0], 401)
        self.assertEqual(len(self.shop.calls), n)

    def test_s32_out_of_time_sends_nothing(self):
        self.press()
        n = len(self.shop.writes)
        self.shop.slow["Company"] = lambda: setattr(self.clock, "t", self.clock.t + app.BUDGET_S - 1)
        self.assertEqual(self.words(self.send()[1]), app.LATE)
        self.assertEqual((len(self.shop.writes), self.claim()[0]), (n, spf.DRAFT))

    def test_s33_a_claim_of_nothing_can_be_closed(self):
        self.shop.rows_sold = []
        self.press()
        self.assertEqual(self.claim(), (spf.DRAFT, 0.0, None))
        self.assertTrue(self.words(self.send()[1]).endswith("It is now Sent, with nothing to claim."))
        self.assertEqual(self.claim(), (spf.SENT, 0.0, None))

    def test_s34_a_funding_that_will_not_save_never_hides_that_the_claim_was_sent(self):
        self.shop.fundings["SPF-1"]["cap"] = 20
        self.press()
        self.shop.rows_sold[1] = shape(B, 4, 3.2)
        real = self.shop.update

        def update(doctype, name, body, timeout=None):
            if doctype == spf.FUNDING:
                raise app.TenantError("PUT -> timeout")
            return real(doctype, name, body, timeout)
        self.shop.update = update
        code, a = self.send()
        self.assertEqual((code, self.claim()), (200, (spf.SENT, 20.0, None)))
        self.assertTrue(self.words(a).startswith("Checked: SPF-CLM-1 is still right"))


class ManyRetailers(unittest.TestCase):
    def test_the_library_prefix_is_required(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_spf", "IVN_SHOPS_FILE": os.path.join(tempfile.mkdtemp(), "s.json")})

    def test_a_press_before_the_key_arrives_is_answered_in_words_and_reads_nothing(self):
        d = tempfile.mkdtemp()
        conf = {"IVN_LIBRARY_APP": "ivendnext_spf", "IVN_SHOPS_FILE": os.path.join(d, "s.json"), "SPF_PREFIX": "IVENDNEXT SPF"}
        svc = app.Service(conf)
        svc.store.put(SITE, {"url": URL, "secrets": {"ivendnext_spf:sub:work": SECRET}})
        raw = body_for(doctype="IVENDNEXT SPF Funding")
        code, body, _ = svc.handle("POST", "/spf/work", signed(raw, site=SITE), raw)
        self.assertEqual((code, json.loads(body)["message"]["body"]), (200, app.NOT_SET_UP))
        raw = body_for("C", "IVENDNEXT SPF Claim")          # Check and send answers to the secret its own service was given
        self.assertEqual(svc.handle("POST", "/spf/send", signed(raw, site=SITE), raw)[0], 401)
        svc.store.put(SITE, {"url": URL, "secrets": {"ivendnext_spf:sub:work": SECRET, "ivendnext_spf:sub:send": SEND_SECRET}})
        self.assertEqual(svc.handle("POST", "/spf/send", signed(raw, SEND_SECRET, site=SITE), raw)[0], 200)
        spf.use_prefix("PP SPF")


class TestCall(unittest.TestCase):
    def setUp(self):
        self.shop = FakeTenant()
        self.svc = app.Service(CONF, tenant=self.shop)

    def test_a_signed_test_call_is_answered_ok_without_the_handler(self):
        raw = b"{}"
        h = dict(signed(raw), **{"X-iVendNext-Test": "1"})
        code, _, _ = self.svc.handle("POST", "/spf/work", h, raw)
        self.assertEqual(code, 200)
        self.assertEqual(self.shop.calls, [])

    def test_health_and_an_unknown_route(self):
        code, body, _ = self.svc.handle("GET", "/health", {}, None)
        self.assertEqual((code, json.loads(body)), (200, {"ok": 1, "zones": True}))
        self.assertEqual(self.svc.handle("GET", "/", {}, None)[0], 404)


class Chunks(unittest.TestCase):
    def test_a_long_list_is_cut_by_bytes(self):
        names = [f"ITEM-{i:05d}" for i in range(1000)]
        parts = app.chunks(names)
        self.assertEqual(sum(parts, []), names)
        self.assertTrue(all(app.sent(p) <= app.CHUNK_BYTES for p in parts))
        self.assertEqual(app.chunks([]), [[]])


if __name__ == "__main__":
    unittest.main()
