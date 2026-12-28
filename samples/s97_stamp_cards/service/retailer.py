"""S97 — *Stamp cards*: the service's only door into iVendNext. It reads and writes as the app's own user, and names every field it asks for: the reads below
are the whole list, and ``tests/test_manifest.py`` fails when one names a field that is not in ``READS``.

    the campaigns     Stamp campaign: its own fields and its steps
    one customer      their submitted POS Invoices from the campaign's first day on, of its company unless it lists its tills (``DOC``), those documents' coupon rows (``COUPON_ROW``) and,
                      only where the campaign lists goods or counts units, or a sale has a return, their lines (``LINE``)
    a walk-in         whether a customer is a till's own (POS Profile) or a store's *Cash Customer* (Warehouse), asked by that customer's name
    the trees         Customer Group and Item Group, names and places alone, and only where the campaign lists a group
    the tills         POS Profile: company, currency, store and discount limit, for the customer's page and *Check campaign* in Desk
    the coupons       Coupon: name, code, whether it is active, and what it takes off; for *Check campaign* also its last day and the stores it is for
    the card          Stamp card, less its contact fields; written with ``bulk_update`` and ``insert_many``, which answer without sending a record back
"""

from __future__ import annotations

import http.client
import json
import re
import ssl
import sys
import threading
import time
import urllib.parse

import stc

IN_BYTES = 2000            # a long "in" list is cut by its bytes in the address: a site refuses a request line over 4,094 bytes
CAMPAIGN_ROW = ["name", "title", "company", "giving", "collect_from", "collect_until", "swap_until", "steps.coupon as coupon"]
DOC = ["name", "company", "pos_profile", "posting_date", "posting_time", "base_grand_total", "base_rounded_total", "base_net_total", "base_discount_amount",
       "apply_discount_on", "total_qty", "is_return", "return_against", "transaction_mode", stc.PREVIOUS, "custom_deliver_against", "custom_mpos_sale_ref"]
COUPON_ROW = ["name", "custom_coupons.coupon_name as coupon", "custom_coupons.item_row_reference as on_line", "custom_coupons.discount_amount as off"]
TERMS = ["name", "coupon_code", "active", "discount_type", "discount_percent"]
ITS_DAYS = ["has_valid_date", "end_date"]
STORES_OF = "Coupon Applicability Detail"
COUPON_STORE = ["name", f"`tab{STORES_OF}`.source as at"]     # by the table's whole name: the site cuts "tab" off the field's own, table_applicable_source
TILL_ROW = ["name", "company", "currency", "disabled", "warehouse", "warehouse.warehouse_name as store"]
OWN_LIMIT = "custom_mpos_aggregate_discount_threshold as own_limit"
LINE = ["name", "items.name as line", "items.idx as idx", "items.item_code as item_code", "items.item_group as item_group", "items.qty as qty",
        "items.base_amount as base_amount", "items.pos_invoice_item as of_line"]
CARD = ["name", "card_number", "campaign", "customer", "customer_group", "stamps_held", "page_link", "in_use", "modified"]
TLS = ssl.create_default_context()      # made once: it reads every certificate authority, which a small function would do again for each connection
AHEAD = 5                               # opened beside the first read, once: six reads side by side are the most
READS = {"POS Invoice": {*DOC, "customer", "docstatus", *(x.split(" as ")[0] for x in COUPON_ROW + LINE)}, "Coupon": {*TERMS, *ITS_DAYS, *(x.split(" as ")[0] for x in COUPON_STORE), f"{STORES_OF}.source_type"},
         "POS Profile": {"customer", *(x.split(" as ")[0] for x in (*TILL_ROW, OWN_LIMIT))}, "Warehouse": {"name", "custom_cash_customer"}, "Customer Group": {"name", "lft", "rgt"},
         "Item Group": {"name", "lft", "rgt"}}


class SiteError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code, self.kind = code, kind          # the site's HTTP status when it answered one, and its error's type, never its message


class KeyRefused(SiteError):
    """No key of the app's reached the service yet, or the site answered 401 or 403 to it: *Test connection* then says to press *Connect again*."""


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
    """``left``: the seconds a call may still take, asked before each one, so one deadline holds for the whole answer.

    One ``Site`` answers one call of the till, and keeps its connections open while it does. A new one costs two or three round trips before the first read, and a
    check makes a dozen reads in five rounds: from another continent that alone was most of the till's four seconds. So the first read opens the others' beside it."""

    def __init__(self, url: str, key: str):
        self.url, self.key = url.rstrip("/"), key
        at = urllib.parse.urlsplit(self.url)
        self._host, self._path, self._tls = at.netloc, at.path, at.scheme == "https"
        self._idle: list[http.client.HTTPConnection] = []               # append and pop are safe between the threads that read side by side
        self._first = threading.Lock()                                  # taken once, by the first read

    def _new(self, timeout: float) -> http.client.HTTPConnection:
        return http.client.HTTPSConnection(self._host, timeout=timeout, context=TLS) if self._tls else http.client.HTTPConnection(self._host, timeout=timeout)

    def _open_ahead(self, timeout: float):
        line = self._new(timeout)
        try:
            line.connect()
        except (OSError, ValueError):                                   # the read that needs one opens its own, and says what went wrong
            line.close()
        else:
            self._idle.append(line)

    def _call(self, path: str, timeout: float, query: dict | None = None, body: dict | None = None):
        """One call, on a kept connection when there is one. When the site has closed it meanwhile, the call is made once more on a new one, in the time that is left.
        That is safe for this app's saves too: the same figures, a card's number that can be taken once, or a hold with the card's ``modified`` as read.
        No redirect is followed: a key never travels to another host."""
        what, end = path.rsplit("/", 1)[-1][:40], time.monotonic() + timeout
        url = self._path + path + ("?" + urllib.parse.urlencode(query) if query else "")
        send = ("GET", url) if body is None else ("POST", url, json.dumps(body).encode())
        try:
            line = kept = self._idle.pop()
            line.sock.settimeout(timeout)
        except IndexError:
            line, kept = self._new(timeout), None
        if self._tls and self._first.acquire(blocking=False):           # an http address is a bench beside the service: nothing to gain
            for _ in range(AHEAD):
                threading.Thread(target=self._open_ahead, args=(timeout,), daemon=True).start()
        while True:
            try:
                line.request(*send, headers={"Authorization": f"token {self.key}", "Accept": "application/json", "Content-Type": "application/json",
                                              "User-Agent": "stamp-cards"})           # some firewalls refuse a call that names none
                r = line.getresponse()
                raw, code = r.read(), r.status
                break
            except (OSError, ValueError, http.client.HTTPException) as e:       # OSError holds timeouts and TLS
                line.close()
                left = end - time.monotonic()
                if not kept or isinstance(e, TimeoutError) or left <= 0:
                    raise SiteError(f"{what} -> {type(e).__name__}") from None
                line, kept = self._new(left), None
        if r.will_close:
            line.close()
        else:
            self._idle.append(line)
        try:
            got = json.loads(raw or b"{}") or {}
        except ValueError as e:
            if 200 <= code < 300:
                raise SiteError(f"{what} -> {type(e).__name__}") from None
            got = {}
        if not 200 <= code < 300:
            kind = got.get("exc_type") if isinstance(got, dict) else ""
            raise (KeyRefused if code in (401, 403) else SiteError)(f"{what} -> HTTP {code}", code, kind if isinstance(kind, str) else "")
        return got

    def rows(self, doctype: str, fields: list, filters: list, left, order_by: str = "", limit: int = 0, group_by: str = "") -> list[dict]:
        q = {"fields": json.dumps(fields), "filters": json.dumps(filters), "limit_page_length": limit}
        if order_by:
            q["order_by"] = order_by
        if group_by:
            q["group_by"] = group_by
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
        """With tills listed they alone say what counts, whatever company stands on the campaign."""
        return [["customer", "=", customer], *([] if c.tills else [["company", "=", c.company]]), ["docstatus", "=", 1], ["posting_date", ">=", c.start.isoformat()]]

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
        return [r for part in chunks(names) for r in self.rows("Coupon", TERMS, [["name", "in", part]], left)]

    def coupons_whole(self, names: list[str], left) -> list[dict]:
        return [r for part in chunks(names) for r in self.rows("Coupon", TERMS + ITS_DAYS, [["name", "in", part]], left)]

    def coupon_stores(self, names: list[str], left) -> list[dict]:
        """The stores each coupon is for, a line for each."""
        return [r for part in chunks(names) for r in self.rows("Coupon", COUPON_STORE, [["name", "in", part], [STORES_OF, "source_type", "=", "Warehouse"]], left)]

    def tills(self, c: stc.Campaign, names: list[str], left, limits: bool = False) -> list[dict]:
        """Tills that take part, each with its store, its company and its currency: ``names`` of the ones listed; with none listed, one of the company's, or for their own
        discount ``limits`` all of them."""
        at = [["name", "in", names]] if names else [["company", "=", c.company], ["disabled", "=", 0]]
        return self.rows("POS Profile", [*TILL_ROW, *([OWN_LIMIT] if limits else [])], at, left, limit=0 if names or limits else 1)

    def sums(self, campaign: str, left) -> list[dict]:
        """What each till gave and took in a campaign, added up by the site from the customers' cards. A sum over a table's rows names the table whole."""
        at = f"`tab{stc.CARD_TILL}`"
        return self.rows(stc.CARD, [f"{at}.till as till", *(f"sum({at}.{f}) as {a}" for f, a in (("stamps_given", "given"), ("rewards_used", "used"), ("taken_off", "off")))],
                         [["campaign", "=", campaign], [stc.CARD_TILL, "till", "is", "set"]], left, group_by=f"{at}.till")

    def is_till_walk_in(self, customer: str, left) -> bool:
        return bool(self.rows("POS Profile", ["name"], [["customer", "=", customer]], left, limit=1))

    def is_store_walk_in(self, customer: str, left) -> bool:
        return bool(self.rows("Warehouse", ["name"], [["custom_cash_customer", "=", customer]], left, limit=1))

    def earned(self, campaign: str, left) -> float:
        """The stamps on every card of a campaign, those last worked out before the cards had a line for each till included."""
        got = self.rows(stc.CARD, [f"sum(`tab{stc.CARD}`.stamps_earned) as earned"], [["campaign", "=", campaign]], left)
        return got[0].get("earned") or 0 if got else 0

    def stores_limit(self, left) -> tuple | None:
        """The stores' limit on a sale's discounts, and the day the site copied it onto the card written last; None before the first card. The app has no right on the
        setting itself."""
        got = self.rows(stc.CARD, [f"`tab{stc.CARD_TILL}`.stores_limit as own", "modified"], [[stc.CARD_TILL, "till", "is", "set"]], left, order_by="modified desc", limit=1)
        return (got[0].get("own") or 0, stc.date_of(got[0]["modified"])) if got else None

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
