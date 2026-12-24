"""S35 1.4.0: what the service asks for of an order, and that the order goes back whole. The site is stood in on a local port with the rules
that matter here: a list read gives the fields it is asked for and stops at 20 rows unless told; a record opened by its name, and a PUT, answer
with everything; a save replaces a table with the rows it is sent, and leaves blank every field a row comes without.

    python3 -m unittest discover -s samples/s35_call_centre_orders/tests -p 'test_*.py'"""

import json
import os
import sys
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402

TABLE = {"Sales Order Item": "items", "Packed Item": "packed_items", "Sales Taxes and Charges": "taxes"}
WHO = {"customer": "C-9", "customer_name": "Nadia Farouk", "tax_id": "TX-4471", "contact_mobile": "+15550001", "contact_email": "nadia@example.com",
       "customer_address": "Nadia-Billing", "address_display": "86 Marker Street", "shipping_address": "12 Shipmark Lane"}
TAX = json.dumps({"VAT - S": 10.0})


def order(lines=3):
    items = [{"name": f"r{97 * i % 100:02d}", "idx": i, "item_code": f"I{i}", "description": f"words {i}", "qty": i, "stock_qty": i, "rate": 10.0, "net_rate": 10.0, "amount": 10.0 * i,
              "warehouse": "Call Centre - S", "valuation_rate": 4.1, "gross_profit": 5.9, "supplier": "Marker Supplier" if i == 1 else None, "is_stock_item": None if i == 2 else 1, "owner": "agent@example.com",
              "item_tax_template": "T", "item_tax_rate": TAX, "delivered_by_supplier": 0} for i in range(1, lines + 1)]
    return {"name": "SO-1", "docstatus": 0, "modified": "2026-12-23 10:00:00.000001", "company": "Shop", "territory": "Maadi", "set_warehouse": "Call Centre - S",
            "transaction_date": "2026-12-23", "currency": "EGP", "grand_total": 100.0, "rounded_total": 100.0, "tax_category": None, **WHO, "items": items,
            "packed_items": [{"name": "p2", "idx": 1, "item_code": "P2", "qty": 1, "warehouse": "Call Centre - S", "incoming_rate": 4.1},
                             {"name": "p1", "idx": 2, "item_code": "P1", "qty": 1, "warehouse": "Call Centre - S", "incoming_rate": 4.1}],
            "taxes": [{"name": "t1", "idx": 1, "charge_type": "On Net Total", "account_head": "VAT - S", "rate": 0.0, "description": "VAT"}]}


class Site:
    """The site: one order, its answers kept as they were sent."""

    def __init__(self, o, drop_tax=False, edit=None):
        self.o, self.answers, self.saves, self.drop_tax, self.edit = o, [], [], drop_tax, edit
        site = self

        class H(BaseHTTPRequestHandler):
            def _answer(self, data, code=200):
                raw = json.dumps(data).encode()
                site.answers.append((self.command, urllib.parse.unquote(self.path.split("?")[0]), raw.decode()))
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                path, _, query = self.path.partition("?")
                kind = [urllib.parse.unquote(p) for p in path.split("/")[3:]]
                if len(kind) == 2:
                    return self._answer({"data": {"Territory": {"name": "Maadi", "parent_territory": "", "pp_cco_store": "Maadi Store - S"},
                                                  "Warehouse": {"name": "Maadi Store - S", "company": "Shop"}, "Sales Order": site.o}[kind[0]]})
                q = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
                fields, most = json.loads(q["fields"]), int(q.get("limit_page_length", 20))
                if kind[0] == "Territory":      # a site not yet updated: no Delivery fee rule on Territory (FIELD_403 in test_fee.py)
                    return self._answer({"exc_type": "PermissionError"}, 403)
                if kind[0] == "Sales Order":
                    rows = [site.o]
                else:
                    if site.edit:               # someone saves the order after its header was read
                        site.o["items"][0]["qty"], site.o["modified"], site.edit = 7, "2026-12-23 10:00:01.000001", None
                    rows = site.o[TABLE[kind[0]]]
                    if [q.get("parent"), dict((f, v) for f, _, v in json.loads(q["filters"]))] != [
                            "Sales Order", {"parent": "SO-1", "parenttype": "Sales Order", "parentfield": TABLE[kind[0]]}]:
                        return self._answer({"exc_type": "PermissionError"}, 403)
                    rows = sorted(rows, key=lambda r: r["idx"] if q.get("order_by") == "idx asc" else r["name"])
                self._answer({"data": [{k: v for k, v in r.items() if not isinstance(v, list) and (fields == ["*"] or k in fields)} for r in rows][:most or None]})

            def _saved(self, body):
                if body.get("modified") != site.o["modified"]:
                    return "site.exceptions.TimestampMismatchError: changed"
                site.saves.append(json.loads(json.dumps(body)))
                was = {t: {r["name"]: r for r in site.o[t]} for t in TABLE.values()}
                for k, v in body.items():
                    if k in TABLE.values():
                        site.o[k] = [{**{f: None for f in was[k].get(r.get("name"), {})}, "name": f"new{i}", "idx": i, **r, "idx": i} for i, r in enumerate(v, 1)]
                    elif k not in ("doctype", "docname"):
                        site.o[k] = v
                site.o["modified"] = "2026-12-23 10:00:02.000001"
                if site.drop_tax:                       # the store's template names another account: the total is short of its tax
                    site.o["items"][0]["item_tax_rate"] = json.dumps({"City tax - S": 2.0})
                return ""

            def do_POST(self):
                sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path.endswith("get_item_details"):
                    return self._answer({"message": {"item_tax_template": "T", "item_tax_rate": TAX}})
                doc = json.loads(sent["docs"])[0]
                exc = self._saved(doc)
                self._answer({"message": {"failed_docs": [{"doc": doc, "exc": exc}] if exc else []}, **({"_server_messages": '["x"]'} if exc else {})})

            def do_PUT(self):
                self._saved(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self._answer({"data": site.o})

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.door = app.Tenant(f"http://127.0.0.1:{self.srv.server_address[1]}", "k", "s")

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class WhatArrives(unittest.TestCase):
    def press(self, o=None, **k):
        self.site = Site(o or order(), **k)
        self.addCleanup(self.site.close)
        return app.Service({"PP_POINT_SECRET": "x"}, self.site.door).route_order(self.site.door, "SO-1")["message"]

    def test_nothing_of_the_customer_arrives(self):
        self.assertEqual(self.press()["title"], "Sent to store")
        for method, path, raw in self.site.answers:
            for what, value in WHO.items():
                self.assertNotIn(value, raw, f"{what} in the answer to {method} {path}")

    def test_the_save_is_answered_without_the_order_and_a_lines_cost_comes_once(self):
        self.press()
        self.assertEqual([raw for m, p, raw in self.site.answers if p.endswith("bulk_update")], ['{"message": {"failed_docs": []}}'])
        self.assertEqual(sorted(p for m, p, raw in self.site.answers if "4.1" in raw), ["/api/resource/Packed Item", "/api/resource/Sales Order Item"])

    def test_every_row_goes_back_whole_and_in_its_order(self):
        o = order(lines=33)                                 # more than the page a list read stops at
        was = json.loads(json.dumps(o))
        self.press(o)
        (sent,) = self.site.saves
        for table in ("items", "packed_items"):
            self.assertEqual([r["name"] for r in sent[table]], [r["name"] for r in was[table]])
            for a, b in zip(was[table], sent[table]):
                self.assertEqual({k: v for k, v in b.items() if k != "warehouse"}, {k: v for k, v in a.items() if k != "warehouse" and v is not None})
                self.assertEqual(b["warehouse"], "Maadi Store - S")
        for table in ("items", "packed_items", "taxes"):    # and as it stands after: nothing blank that was filled
            self.assertEqual([{k: v for k, v in r.items() if k != "warehouse"} for r in self.site.o[table]], [{k: v for k, v in r.items() if k != "warehouse"} for r in was[table]])

    def test_an_edit_between_the_header_and_the_lines_is_never_written_over(self):
        got = self.press(edit=True)
        self.assertEqual((got["body"], self.site.saves), (app.CHANGED, []))
        self.assertEqual(self.site.o["items"][0]["qty"], 7)

    def test_an_order_short_of_its_tax_after_the_save_is_never_called_sent(self):
        got = self.press(drop_tax=True)
        self.assertEqual(got["title"], "Check the sales tax")
        self.assertIn("Its sales tax is not complete", got["body"])

    def test_an_empty_field_is_left_out_as_a_record_read_leaves_it(self):
        self.press()
        items = self.site.door.order("SO-1")["items"]
        self.assertNotIn("is_stock_item", items[1])         # read as *not a stock item*, the line would need no stock anywhere
        self.assertEqual(app.route.need_of({"items": items}), {"I1": 1.0, "I2": 2.0, "I3": 3.0})


if __name__ == "__main__":
    unittest.main()
