"""S97 — *Stamp cards*: the service's only door into iVendNext. It reads and writes as the app's own user, and names every field it asks for: the reads below
are the whole list, and ``tests/test_manifest.py`` fails when one names a field that is not in ``READS``.

    the campaigns     Stamp campaign: its own fields and its steps
    one customer      their submitted POS Invoices of one company from the campaign's first day on (``DOC``), those documents' coupon rows (``COUPON_ROW``) and,
                      only where the campaign lists goods or counts units, or a sale has a return, their lines (``LINE``)
    a walk-in         whether a customer is a till's own (POS Profile) or a store's *Cash Customer* (Warehouse), asked by that customer's name
    the trees         Customer Group and Item Group, names and places alone, and only where the campaign lists a group
    the coupons       Coupon: name, code and whether it is active
    the card          Stamp card, less its contact fields; written with ``bulk_update`` and ``insert_many``, which answer without sending a record back
"""

from __future__ import annotations

import http.client
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

import stc

IN_BYTES = 2000            # a long "in" list is cut by its bytes in the address: a site refuses a request line over 4,094 bytes
CAMPAIGN_ROW = ["name", "title", "company", "giving", "collect_from", "collect_until", "swap_until", "steps.coupon as coupon"]
DOC = ["name", "company", "pos_profile", "posting_date", "posting_time", "base_grand_total", "base_rounded_total", "base_net_total", "base_discount_amount",
       "apply_discount_on", "total_qty", "is_return", "return_against", "transaction_mode", stc.PREVIOUS, "custom_deliver_against", "custom_mpos_sale_ref"]
COUPON_ROW = ["name", "custom_coupons.coupon_name as coupon", "custom_coupons.item_row_reference as on_line"]
LINE = ["name", "items.name as line", "items.idx as idx", "items.item_code as item_code", "items.item_group as item_group", "items.qty as qty",
        "items.base_amount as base_amount", "items.pos_invoice_item as of_line"]
CARD = ["name", "card_number", "campaign", "customer", "customer_group", "stamps_held", "page_link", "in_use", "modified"]
READS = {"POS Invoice": {*DOC, "customer", "docstatus", *(x.split(" as ")[0] for x in COUPON_ROW + LINE)}, "Coupon": {"name", "coupon_code", "active"},
         "POS Profile": {"name", "customer"}, "Warehouse": {"name", "custom_cash_customer"}, "Customer Group": {"name", "lft", "rgt"},
         "Item Group": {"name", "lft", "rgt"}}


class SiteError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code, self.kind = code, kind          # the site's HTTP status when it answered one, and its error's type, never its message


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):           # a key never travels to another host
        return None


def chunks(names: list[str], size: int = IN_BYTES) -> list[list[str]]:
    """``names`` cut into lists that each take at most ``size`` bytes in an address."""
    out, cur, n = [], [], 0
    for v in names:
        w = len(urllib.parse.quote_plus(json.dumps(v))) + 4
        if cur and n + w > size:
            out.append(cur)
            cur, n = [], 0
        cur.append(v)
        n += w
    return out + [cur] if cur else out


class Site:
    """``left``: the seconds a call may still take, asked before each one, so one deadline holds for the whole answer."""

    def __init__(self, url: str, key: str):
        self.url, self.key = url.rstrip("/"), key

    def _call(self, path: str, timeout: float, query: dict | None = None, body: dict | None = None):
        url = f"{self.url}{path}" + ("?" + urllib.parse.urlencode(query) if query else "")
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method="POST" if body is not None else "GET",
                                     headers={"Authorization": f"token {self.key}", "Accept": "application/json", "Content-Type": "application/json"})
        what = path.rsplit("/", 1)[-1][:40]
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as r:
                return json.loads(r.read() or b"{}") or {}
        except urllib.error.HTTPError as e:
            try:
                kind = json.loads(e.read(64 * 1024) or b"{}").get("exc_type")
            except (OSError, ValueError, http.client.HTTPException, AttributeError):
                kind = ""
            e.close()
            raise SiteError(f"{what} -> HTTP {e.code}", e.code, kind if isinstance(kind, str) else "") from None
        except (OSError, http.client.HTTPException, ValueError) as e:       # OSError holds URLError, timeouts and TLS
            raise SiteError(f"{what} -> {type(e).__name__}") from None

    def rows(self, doctype: str, fields: list, filters: list, left, order_by: str = "", limit: int = 0) -> list[dict]:
        q = {"fields": json.dumps(fields), "filters": json.dumps(filters), "limit_page_length": limit}
        if order_by:
            q["order_by"] = order_by
        got = self._call("/api/resource/" + urllib.parse.quote(doctype), left(), q)
        got = got.get("data") if isinstance(got, dict) else None
        if not isinstance(got, list) or not all(isinstance(r, dict) for r in got):
            raise SiteError(f"{doctype} -> an answer with no data")
        return got

    # ---------- what the service asks ----------

    def campaigns(self, left) -> list[dict]:
        """Every campaign with a row for each of its steps' coupons."""
        return self.rows(stc.CAMPAIGN, CAMPAIGN_ROW, [], left)

    def campaign(self, name: str, left) -> dict:
        got = self._call(f"/api/resource/{urllib.parse.quote(stc.CAMPAIGN)}/{urllib.parse.quote(name, safe='')}", left())
        if not isinstance(got, dict) or not isinstance(got.get("data"), dict):
            raise SiteError("a campaign -> an answer with no data")
        return got["data"]

    def _mine(self, c: stc.Campaign, customer: str) -> list:
        return [["customer", "=", customer], ["company", "=", c.company], ["docstatus", "=", 1], ["posting_date", ">=", c.start.isoformat()]]

    def docs(self, c: stc.Campaign, customer: str, left) -> list[dict]:
        return self.rows("POS Invoice", DOC, self._mine(c, customer), left)

    def coupon_rows(self, c: stc.Campaign, customer: str, left) -> list[dict]:
        return self.rows("POS Invoice", COUPON_ROW, [*self._mine(c, customer), ["Transaction Coupon", "coupon_name", "is", "set"]], left)

    def coupons_on(self, invoice: str, left) -> set[str]:
        return {r["coupon"] for r in self.rows("POS Invoice", COUPON_ROW, [["name", "=", invoice], ["Transaction Coupon", "coupon_name", "is", "set"]], left)}

    def lines_of_customer(self, c: stc.Campaign, customer: str, left) -> list[dict]:
        return self.rows("POS Invoice", LINE, self._mine(c, customer), left)

    def lines_of(self, names: list[str], left) -> list[dict]:
        return [r for part in chunks(names) for r in self.rows("POS Invoice", LINE, [["name", "in", part]], left)]

    def orders_among(self, names: list[str], left) -> set[str]:
        return {r["name"] for part in chunks(names)
                for r in self.rows("POS Invoice", ["name"], [["name", "in", part], ["transaction_mode", "=", "Order"]], left)}

    def coupons(self, names: list[str], left) -> list[dict]:
        return [r for part in chunks(names) for r in self.rows("Coupon", ["name", "coupon_code", "active"], [["name", "in", part]], left)]

    def is_till_walk_in(self, customer: str, left) -> bool:
        return bool(self.rows("POS Profile", ["name"], [["customer", "=", customer]], left, limit=1))

    def is_store_walk_in(self, customer: str, left) -> bool:
        return bool(self.rows("Warehouse", ["name"], [["custom_cash_customer", "=", customer]], left, limit=1))

    def tree(self, doctype: str, left) -> list[dict]:
        return self.rows(doctype, ["name", "lft", "rgt"], [], left)

    def find_card(self, campaign: str | None, customer: str, left) -> dict | None:
        """The customer's card in the campaign, or with None any of theirs."""
        got = self.rows(stc.CARD, CARD, [*([["campaign", "=", campaign]] if campaign else []), ["customer", "=", customer]], left, order_by="creation asc", limit=1)
        return got[0] if got else None

    def card(self, number: str, left) -> dict | None:
        got = self.rows(stc.CARD, CARD, [["name", "=", number]], left, limit=1)
        return got[0] if got else None

    def new_card(self, body: dict, left) -> bool:
        """False when a card already has this number."""
        try:
            self._call("/api/method/ivendnext_mpos.api.v1.insert_many", left(), body={"docs": json.dumps([{**body, "doctype": stc.CARD}])})
        except SiteError as e:
            if e.code == 409 or e.kind in ("DuplicateEntryError", "UniqueValidationError"):
                return False
            raise
        return True

    def show_on_card(self, name: str, body: dict, left):
        """A save nothing is decided from, so a refused one costs no answer: when another call saves the same card at that moment its figures stand, and any
        other refusal goes to the service's log."""
        try:
            self.save_card(name, body, left)
        except SiteError as e:
            if e.code != 417:
                raise
            if e.kind != "TimestampMismatchError":
                print(json.dumps({"error": str(e)[:120]}), file=sys.stderr, flush=True)

    def save_card(self, name: str, body: dict, left):
        """The answer holds only what the site refused, and why: it says 200 to a refusal."""
        got = self._call("/api/method/ivendnext_mpos.api.v1.bulk_update", left(), body={"docs": json.dumps([{**body, "doctype": stc.CARD, "docname": name}])})
        failed = (got.get("message") or {}).get("failed_docs") if isinstance(got, dict) else None
        if not isinstance(failed, list):
            raise SiteError("a card's save -> an answer with no data")
        if failed:
            kinds = re.findall(r"^(?:\w+\.)*(\w+Error)\b", str(failed[0].get("exc") or ""), re.M)
            kind = kinds[-1] if kinds else ""
            raise SiteError(f"a card's save -> refused {kind}".strip(), 417, kind)
