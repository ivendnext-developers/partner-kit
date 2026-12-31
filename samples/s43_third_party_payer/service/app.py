#!/usr/bin/env python3
"""S43 — *Third-party payer*: the payer service the POS app's payer door calls (``payer/1``), and seven Desk buttons
for the claims clerk (standard library only).

    POST /icp/payer            the payer door's two calls, ``covers`` and ``coverage`` (``payer/1``: the POS app's
                               docs/extending/payer.md and its contract, contracts/extension_contracts/payer.v1.schema.json)
    POST /icp/press/claims     Desk button *Build claims* on the Payer list (``desk_action/1``): reads the event feed's
                               booked sales and returns once, and makes or reduces each sale's claim
    POST /icp/press/file       Desk button *Make the claims file* on a Payer (``desk_action/1``): every Ready claim of
                               that payer into one Claim Batch (a CSV, also attached to the batch as a private file),
                               each then Submitted (Resubmitted if corrected)
    POST /icp/press/remit      Desk button *Match* on a Remittance (``desk_action/1``): each line against its claim, once
    POST /icp/press/ready      Desk button *Mark ready* on a Claim: Ready once complete (a corrected rejection goes again)
    POST /icp/press/settle     Desk button *Settle as it stands* on a short-paid Claim: Paid, the shortfall left
    POST /icp/press/billback   Desk button *Bill to the customer* on a rejected or short-paid Claim (``desk_action/1``):
                               the payer door's ``payer_bill_back`` moves what the payer did not pay back to the
                               customer, on their own sale (payer.md §4c)
    POST /icp/press/report     Desk button *Make a sponsor report* on a Plan (``desk_action/1``): its claims of twelve months
                               as patients, units, free units and amount by month (a CSV, also a private file)
    GET  /health               200 {"status": "ok"}
    python3 service/app.py --pass [env file]    the timed pass, every 15 minutes (hosted: app.json ``schedule``): an insurer that was
                               asked through a plan's *Insurer link* (insurers.py) is told of each cancel, return and sale never finished
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

It runs as a FUNCTION (app.json ``"runs": "function"``): it only answers calls and presses and keeps nothing between
them. Every payer, plan, formulary, member, approval and claim is a record in the shop, read and written with the app's
integration key. ⚠ Members and claims are health data for a pharmacy: run it in the shop's own region (Pharmacy
``PH-D21``), and never send a claims file anywhere but to the payer.

Each route is checked with ITS OWN secret, the one the install made for that subscription (``<app>:sub:<key>``).

ONE SHOP (env or an env file):
    IVN_SECRET_<KEY>   each subscription's secret, for the keys PAYER, CLAIMS, FILE, REMIT, READY, SETTLE, BILLBACK, REPORT (a route
                       without its secret refuses every call)
    IVN_SHOP_URL       the shop's address · IVN_SHOP_KEY  the app's integration user's key, "<api key>:<api secret>"
MANY SHOPS: IVN_LIBRARY_APP (ivendnext_icp) with IVN_SHOPS_TABLE or IVN_SHOPS_FILE (tools/app_template/service/shops.py)
ICP_PREFIX (default PP ICP; IVENDNEXT ICP for the library's app) · PORT (default 8080)

    python3 service/app.py [--pass] [service/.env.local]
"""

from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import hmac
import http.client
import io
import json
import os
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path[:0] = [HERE, SAMPLE]
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
sys.path.append(os.path.join(KIT, "tools", "feed_client"))
import asked  # noqa: E402
import claims as K  # noqa: E402
import copay as C  # noqa: E402
import function  # noqa: E402
import insurers as I  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402
import words  # noqa: E402
from words import say  # noqa: E402

REFUSAL_MAX = 250       # the door's words in a press's answer, whose body the door takes up to 280 characters
SKEW_S = 300
READ_TIMEOUT = 2.0      # the door waits at most 5 s for an answer; each read here waits at most this
ANSWER_BY = 4.0         # past it the service answers 503 (the door says the payer cannot be reached) rather than late
FEED_PAGE = 500         # events read at a time by *Build claims* (the feed's most); a press past PRESS_BY seconds stops
PRESS_BY = 8.0          # and says so (a Desk button waits 10 s, and the hosted function stops then)
MATCH_BY = 6.0          # *Match* starts no claim after this many seconds, less one for every 1,000 lines: the remittance's
SAVE_BY = 9.0           # own save comes last, writes every line (2.2 s for 1,500 on a busy site) and has until this
AT_ONCE = 4             # claims matched or marked sent, and reads of many names, side by side
FILE_MOST = 300         # claims in one file: what a press can read and write before the Desk stops waiting, on a store far away
BILLED = ", already billed to the customer: check it"     # said first: only a person can put that right
UNMATCHED = "Unmatched"
SAID_MAX = 230          # *Match*'s answer, which the door cuts at 280 characters
WRITTEN = ("status", "received", "rejection_reason", "returns", "resubmissions")    # what *Match* writes on a claim, in one save
NAMES_BYTES = 2800      # names asked for in one list read, as they travel in the address, or fewer where the rest of
ADDRESS_MOST = 3900     # the address leaves less room: a store refuses a line over 4,094 bytes
LINES_MAX = 200
# an insurer asked through a plan's link: it has what is left of the call, at most ASK_MOST and never under ASK_LEAST; the approval is
# written after it, and the whole is answered by SAID_BY of the door's 5 seconds
ASK_BY, ASK_MOST, ASK_LEAST, SAID_BY = 3.9, 2.8, 0.6, 4.7
TELL_S = 10             # and to be told of a cancel or a return, from the timed pass
HOUR = 3600
KEEP_S, WAIT_S = HOUR, 24 * HOUR        # an approval with no booked sale is closed so long after the till last asked; one still waiting, a day
TOUCH_S = 600           # the till books on an answer up to ten minutes old, so an approval used again is noted as asked once it is older
TELL_DAYS, TRY_DAYS = 3, 30     # how far back the pass looks for cancels and returns; how long it goes on trying to close one
TELL_MOST = 2000         # approvals of one insurer looked at in one pass
SILENT_MOST = 3         # calls in a row that an insurer leaves unanswered before the pass leaves the rest of its own for the next
#        route                   (secret key, point)
ROUTES = {"/icp/payer": ("payer", "payer"),
          "/icp/press/claims": ("claims", "desk_action"),
          "/icp/press/file": ("file", "desk_action"),
          "/icp/press/remit": ("remit", "desk_action"),
          "/icp/press/ready": ("ready", "desk_action"),
          "/icp/press/settle": ("settle", "desk_action"),
          "/icp/press/billback": ("billback", "desk_action"),
          "/icp/press/report": ("report", "desk_action")}
NOW = ("payer", "claims", "file", "remit", "ready", "settle", "billback", "report")      # the subscriptions this version installs
DOOR_METHOD = "/api/method/ivendnext_mpos.api.v1.payer_bill_back"
SAVE_METHOD = "/api/method/ivendnext_mpos.api.v1.bulk_update"
DETAILS_METHOD = "/api/method/ivendnext_mpos.api.v1.get_item_details"
# What the payer door stores for a sale and its lines (payer.md §4b; a return's give-back, §4c): on the sale's payer
# record, which the sale names in LINK; each record line names its sale line by position (``line``, the line's idx).
# A payer service reads the sale through the event feed, then its record.
RECORD = "Retail Payer Record"
LINK = "custom_mpos_payer_record"
DOOR = {"payer": "payer_code", "plan": "plan", "member": "member", "claim_ref": "claim_ref",
        "prescription": "prescription", "prescriber": "prescriber", "prescriber_licence": "prescriber_licence",
        "line_payer": "payer_share", "line_patient": "patient_share", "line_qty": "covered_qty", "line_gtin": "gtin",
        "line_back": "back", "journal": "journal", "payer_customer": "payer_customer", "member_label": "member_label",
        "service": "subscription"}
# the till's line details on a sale (one row per detail, naming its line by position): the counter-rules app's *Dose*,
# typed on the line for the dispensing label, and a *Frequency* where the store made one
LINE_DETAILS, DOSE, FREQUENCY = "custom_pos_invoice_transaction_item_attribute", "Dose", "Frequency"
LINE_DETAIL = "POS Invoice Transaction Item Attribute"     # that table's record type
# all that a claim takes from a sale; nothing else of it leaves the store (its customer's phone, e-mail and address)
SALE_FIELDS = ["name", LINK, "is_return", "posting_date", "set_warehouse", "customer"]
ITEM_FIELDS = ["idx", "name", "item_code", "barcode", "qty", "uom", "conversion_factor", "warehouse", "pos_invoice_item"]
DETAIL_FIELDS = ["row_no_ref", "transaction_item_attribute", "attribute_value"]
# and of the records behind it: each is asked for by its fields, so who made it (a person's sign-in name) stays in the store
PAYER_FIELDS = ["name", "title", "customer", "active", "valid_from", "valid_to", "needs_member_number", "needs_card_serial",
                "needs_prescription", "needs_gtin", "needs_dose_frequency"]
FIELDS_OF_PLAN = ["name", "title", "payer", "active", "valid_from", "valid_to", "price_list", "covers", "formulary", "copay_percent",
               "invoice_upper_limit", "max_patient_amount", "discount_order", "copay_order", "no_partial_refund", "promotions_apply"]
COVER_FIELDS = ["name", "customer", "plan", "active", "valid_from", "valid_to"]         # a member, as a press of *Payer* reads it
MEMBER_FIELDS = [*COVER_FIELDS, "payer", "member_number", "card_serial", "policy_number"]       # and as a claim does
FORMULARY_FIELDS = ["idx", "item_code", "item_group", "covered", "extra_pay", "max_qty", "copay_percent", "no_copay"]
PROGRAM_FIELDS = ["name", "buy_units", "free_units", "patient_units", "patient_days"]      # a plan's patient program
# what a program's count reads of this customer's sales of the items on the sale (beside a Desk invoice's own marks)
BOUGHT_SALES, BOUGHT_ITEMS = ["name", "posting_date", LINK], ["name", "idx", "item_code", "qty", "conversion_factor", "amount"]
BOUGHT_RECORDS = ["name", "sale_doctype", "sale", DOOR["plan"], DOOR["journal"]]
# a till order is never the sale: each delivery of it is (the store's own sales figure counts so). An order's line, a quotation's,
# and the hand-over of goods sold before are no purchase
MODE, MODE_WAS, ORDER_OF = "transaction_mode", "custom_original_transaction_mode", "custom_sale_order_reference_number"
SOLD_MODES = ("", "Sale", "FulFillment")
RECORD_FIELDS = [DOOR[k] for k in ("payer", "plan", "member", "claim_ref", "prescription", "prescriber", "prescriber_licence", "journal", "payer_customer", "member_label", "service")]
RECORD_LINES = ["idx", "line"] + [DOOR[k] for k in ("line_payer", "line_patient", "line_qty", "line_gtin", "line_back")]
# the app's own records that this service writes back, by every field it uses. A save clears a line's field that is sent without
# its value, so a field you add to a claim's or a remittance's lines goes here too (test_manifest.py holds both lists).
ASKING, WAITING, APPROVED, REFUSED, USED, TO_CLOSE, CLOSED, MOVED = APPROVAL_STATUSES = (
    "Asking", "Waiting", "Approved", "Refused", "Used", "To close", "Closed", "Moved")
LINK_FIELDS = ["name", "kind", "insurer_code", "address", "service_key"]
APPROVAL_FIELDS = ["name", "status", "link", "asked_as", "approval_number", "request", "ask", "basis", "asked_at", "answer", "digits", "told", "modified"]
CLAIM_FIELDS = [*K.FILE_HEAD, "incomplete_reason", "rejection_reason", "billed_back"]
CLAIM_LINES = ["idx", "name", *K.LINE_FIELDS, "returned_qty", "payer_back"]
SINCE_090, SINCE_080, SINCE_054 = {"approval", "held"}, {"units", "free_units", "copay_percent", "no_copay"}, {"line_no"}     # fields an older store does not have
REPORT_LINES = ["idx", "qty", "units", "free_units", "payer_share", "payer_back"]        # what the sponsor's report reads of a claim's lines
REPORT_MONTHS = 12
REMIT_FIELDS = ["name", "payer", "status", "creation"]
REMIT_LINES = ["idx", "name", "claim_ref", "paid", "rejected", "reason", "expected", "result"]
# what the month's count reads of a payer sale and of its payer record
USED_SALES = ["name", "posting_date", "is_return", LINK]
USED_RECORDS = ["name", "sale_doctype", "sale", *(DOOR[k] for k in ("payer", "claim_ref", "line_payer", "line_back", "journal")), "back_billed"]
LANGUAGE_S, LANGUAGE_WAIT, LANGUAGE_AGAIN = HOUR, 0.8, 60      # a site's own language is read again after so long; a sale waits for the read this
                                                             # long at most, and after a read that failed none is made for a minute
NO_END = "9999-12-31"   # a cover with no end date: the door takes a date
SALES = {"sale.booked": "POS Invoice", "return.booked": "POS Invoice", "invoice.booked": "Sales Invoice"}


class ShopUnreadable(Exception):
    pass


class KeyRefused(ShopUnreadable):
    """No key of the app's reached the service yet, or the site answered 401 or 403 to it: *Test connection* then says to press *Connect again*."""


class NoSuchField(ShopUnreadable):
    """The shop refused a read because its record type has no such field: its install is older than this service."""


class InsurerSilent(ShopUnreadable):
    """The insurer a plan is asked through gave no clear answer in time: no cover, in the words the till has for a payer that is down."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _q(name: str) -> str:
    return urllib.parse.quote(name, safe="")


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the request is the shop's, else why not: base64 HMAC-SHA256 of ``<timestamp>.<raw body>``."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    return "" if hmac.compare_digest(want, sig.encode()) else "the signature does not match"


def parts(names, room=NAMES_BYTES) -> list[list[str]]:
    """The names, in lists that each fit one read's address (``room`` bytes as sent)."""
    out, size = [], room + 1
    for n in sorted(names):
        b = len(urllib.parse.quote_plus(json.dumps(n) + ", "))
        if size + b > room:
            out, size = out + [[]], 0
        out[-1].append(n)
        size += b
    return out


def _message(body: str, level: str = "info") -> dict:
    return {"message": {"title": say("Third-party payer"), "body": body, "level": level}, "refresh": True}


class ShopApi:
    """The shop's record API with the app's own key. Swapped for a stand-in in the tests."""

    def _call(self, url, key, method, path, query=None, body=None, missing=False, refusal=False, wait=READ_TIMEOUT):
        q = f"?{urllib.parse.urlencode(query)}" if query else ""
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"{url.rstrip('/')}{path}{q}", data=data, method=method,
                                     headers={"Authorization": f"token {key}", "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=wait) as r:
                return json.loads(r.read() or b"{}") or {}
        except urllib.error.HTTPError as e:
            code = e.code
            if code == 417 and method == "GET":
                raise _refused_read(e) from None
            if not (refusal and code == 417):
                e.close()
            if missing and code == 404:
                return None
            if method == "POST" and code == 409:
                return {"duplicate": True}
            if refusal and code == 417:
                return {"refused": _refusal(e)}
            raise (KeyRefused if code in (401, 403) else ShopUnreadable)(f"the shop answered {code}") from None
        except (OSError, http.client.HTTPException, ValueError) as e:
            raise ShopUnreadable(f"{type(e).__name__}: {e}"[:200]) from None

    def get_list(self, url, key, doctype, fields, filters=None, limit=0, order=None) -> list:
        query = {"fields": json.dumps(fields), "limit_page_length": limit} | ({"order_by": order} if order else {})
        if filters:
            query["filters"] = json.dumps(filters)
        out = self._call(url, key, "GET", "/api/resource/" + _q(doctype), query)
        if not isinstance(out.get("data"), list):
            raise ShopUnreadable("the shop's answer is not records")
        if gone := asked.left_out(out["data"], fields):     # never "no stock unit": a line sold by the box would not be covered
            raise KeyRefused(f"the shop shows no {gone[0]} of {doctype}: the app's role may not read it")
        return out["data"]

    def get_one(self, url, key, doctype, name) -> dict:
        """The site's settings, for its language: a short wait, since a sale stands behind it."""
        out = self._call(url, key, "GET", "/api/resource/" + _q(doctype) + "/" + _q(name), wait=LANGUAGE_WAIT).get("data")
        return out if isinstance(out, dict) else {}

    def insert(self, url, key, doctype, doc):
        return self._call(url, key, "POST", "/api/resource/" + _q(doctype), body=doc)

    def update(self, url, key, doctype, name, values, wait=READ_TIMEOUT) -> None:
        """Save these fields of a record and receive nothing of it: a ``PUT`` is answered with the whole record, the sign-in
        name of who made and last changed it too. The shop answers 200 to a refusal, and names it in ``failed_docs``."""
        out = self._call(url, key, "POST", SAVE_METHOD, body={"docs": json.dumps([dict(values, doctype=doctype, docname=name)])}, wait=wait)
        if (out.get("message") or {}).get("failed_docs") != []:
            raise ShopUnreadable("the shop refused a save")

    def feed(self, url, key, call, body):
        """The event feed's door (tools/feed_client's DoorFeed: events · done · failed, each a POST)."""
        return (self._call(url, key, "POST", f"/api/method/ivendnext_mpos.api.feed.{call}", body=body) or {}).get(
            "message") or {}

    def line_price(self, url, key, ask):
        """iVendNext's own price of one line on a price list: its *item details*, the read Desk's form makes as a line is
        entered. It writes nothing; sent as a POST, so the customer it names is in no address."""
        out = self._call(url, key, "POST", DETAILS_METHOD, body={"args": ask}).get("message")
        if not isinstance(out, dict):
            raise ShopUnreadable("the shop's answer is not a line's details")
        return out.get("price_list_rate")

    def bill_back(self, url, key, body):
        """The payer door's bill-back (payer.md §4c). None when the shop's POS app has no such door yet."""
        out = self._call(url, key, "POST", DOOR_METHOD, body=body, missing=True, refusal=True)
        return None if out is None else out if "refused" in out else (out.get("message") or {})


def _refused_read(err) -> ShopUnreadable:
    """A list read the shop refused (417): ``NoSuchField`` for a field its record type does not have. Told by the kind of the
    refusal, never by its words: they are in the store's own language."""
    try:
        missing = json.loads(err.read() or b"{}").get("exc_type") == "DataError"
    except (ValueError, AttributeError, OSError, http.client.HTTPException):
        missing = False
    finally:
        err.close()
    return (NoSuchField if missing else ShopUnreadable)("the shop answered 417")


def _refusal(err) -> str:
    """The door's own words when it refuses a bill-back (a 417 whose body carries the shop's messages)."""
    try:
        raw = json.loads(err.read() or b"{}")
        msgs = json.loads(raw.get("_server_messages") or "[]")
        text = json.loads(msgs[0]).get("message") if msgs else raw.get("exception")
    except (ValueError, TypeError, AttributeError, IndexError, OSError, http.client.HTTPException):
        text = None
    finally:
        err.close()
    return str(text or say("The payer door refused it."))[:REFUSAL_MAX]


def picks(rows, line, stock_unit) -> tuple:
    """The price the engine takes for a line of an item's ``rows`` in force, or None: up to release 26.12.0, and from
    release 27.1.0. Both take the line's own unit before the stock unit (its price times the line's conversion factor), this
    customer's own before everyone's, then the newest *Valid From*, and pass over a price whose *Packing Unit* the quantity does
    not fit. From 27.1.0 this customer's own price in the stock unit also comes before everyone's in the line's.
    The order is made here, not by one on the read: a store keeps an empty *Customer* in two ways, which its order tells
    apart and the engine does not."""
    rows = sorted(rows, key=lambda r: (bool(r.get("customer")), r.get("valid_from") or "", r.get("uom") or ""), reverse=True)
    unit, qty, factor = line.get("uom"), C.D(line.get("qty")) or C.Decimal(1), C.D(line.get("conversion_factor")) or C.Decimal(1)

    def first(some, q):
        return next((r for r in some if not C.D(r.get("packing_unit")) or q % C.D(r["packing_unit"]) == 0), None)

    def rate(r):
        return None if r is None else C.D(r.get("price_list_rate")) * (1 if not unit or r.get("uom") == unit else factor)
    in_unit = [r for r in rows if not unit or r.get("uom") in (None, "", unit)]
    in_stock = [r for r in rows if r.get("uom") in (None, "", stock_unit)]
    was = now = first(in_unit, qty) if in_unit else next(iter(in_stock), None)     # with none in its unit, packing is not asked
    if in_unit and unit != stock_unit and not (was or {}).get("customer"):
        own = first(in_stock, round(qty * factor, 3))           # as the engine keeps a stock quantity: 30 x 0.033333333 is 1
        now = own if own and own.get("customer") else was
    return rate(was), rate(now)


class Service:
    def __init__(self, conf: dict, store=None, api=None, now=time.time, sides=I.of):
        self.prefix = (conf.get("ICP_PREFIX") or "PP ICP").strip()
        self.fp = self.prefix.lower().replace(" ", "_") + "_"
        self.app = oneshop.value(conf, oneshop.MANY)
        self.api, self.now, self.sides, self.local = api or ShopApi(), now, sides, threading.local()
        self.languages = {}
        if self.app:
            self.store = store or shops.open_store(conf)
        else:
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY"],
                                   [f"IVN_SECRET_{k.upper()}" for k, _ in ROUTES.values()])     # a route with none refuses
            self.secrets = {k: one[f"IVN_SECRET_{k.upper()}"] for k, _ in ROUTES.values()}
            self.shop = {"url": one["IVN_SHOP_URL"].rstrip("/"), "key": one["IVN_SHOP_KEY"]}

    def dt(self, suffix: str) -> str:
        return f"{self.prefix} {suffix}"

    def caller(self, route_key, headers):
        if not self.app:
            return [s for s in [self.secrets[route_key]] if s], dict(self.shop)        # one call's own: ``_newest`` notes on it
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{route_key}")]
        return secrets, self.shop_of(record)

    @staticmethod
    def shop_of(record) -> dict | None:
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return {"url": record["url"], "key": record["secrets"][users[0]]} if record and users else None

    def _late(self):
        t0 = getattr(self.local, "t0", None)       # per call: the web server answers calls on threads
        if t0 is not None and time.monotonic() - t0 > ANSWER_BY:
            raise ShopUnreadable("too slow")

    def _list(self, shop, *a, **k):
        self._late()
        return self.api.get_list(shop["url"], shop["key"], *a, **k)

    def _among(self, shop, doctype, fields, field, names, *more) -> list:
        """``_list`` where ``field`` (or a child table's: (its record type, its field)) is one of ``names``, in as many reads as
        their length needs."""
        self._late()
        at = [field] if isinstance(field, str) else [*field]
        rest = len(urllib.parse.urlencode({"fields": json.dumps(fields), "filters": json.dumps([[*at, "in", []], *more])}))
        with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            got = list(pool.map(lambda some: self._list(shop, doctype, fields, [[*at, "in", some], *more]),
                                parts(names, min(NAMES_BYTES, ADDRESS_MOST - rest))))
        return [r for rows in got for r in rows]

    def _fields(self, shop, doctype, name, fields, table="", of=()) -> dict | None:
        """The named fields of one record, and of its rows in ``table`` in their order, or None. An empty field is left out, as
        in a record read on its own."""
        rows = self._list(shop, doctype, [*fields, *(f"{table}.{f} as line_{f}" for f in of)], [["name", "=", name]]) if name else []
        if not rows:
            return None
        out = {f: rows[0][f] for f in fields if rows[0].get(f) is not None}
        if table:
            out[table] = sorted(({f: r.get(f"line_{f}") for f in of} for r in rows if r.get("line_idx")), key=lambda r: r["idx"])
        return out

    @staticmethod
    def _newest(shop, read, fields):
        """``read`` with these fields, or without those that a store on an older manifest does not have. The call keeps what it
        learned, and no other call does: the store may take the update meanwhile."""
        for i, without in enumerate((set(), SINCE_090, SINCE_090 | SINCE_080, SINCE_090 | SINCE_080 | SINCE_054)):
            if i >= shop.get("older", 0):
                try:
                    return read([f for f in fields if f not in without])
                except NoSuchField:
                    if i == 3:
                        raise
                    shop["older"] = i + 1

    def payer(self, shop, name):
        return self._fields(shop, self.dt("Payer"), name, PAYER_FIELDS)

    def plan(self, shop, name):
        return self._fields(shop, self.dt("Plan"), name, FIELDS_OF_PLAN)

    def member(self, shop, name, fields=MEMBER_FIELDS):
        return self._fields(shop, self.dt("Member"), name, fields)

    def claim(self, shop, name):
        return self._newest(shop, lambda some: self._fields(shop, self.dt("Claim"), name, [f for f in CLAIM_FIELDS if f in some], "lines",
                                                            [f for f in CLAIM_LINES if f in some]), [*CLAIM_FIELDS, *CLAIM_LINES])

    def remittance(self, shop, name):
        return self._fields(shop, self.dt("Remittance"), name, REMIT_FIELDS, "lines", REMIT_LINES)

    def language(self, shop) -> str:
        """The site's own language (its System Settings), for the till's ask, which names none (``payer/1``). Kept an hour a site.
        English where the site has not taken the update, which gives this app the read; a read that fails otherwise changes nothing."""
        at, lang = self.languages.get(shop["url"], (0, ""))
        if self.now() - at > LANGUAGE_S:
            try:
                lang = self.api.get_one(shop["url"], shop["key"], "System Settings", "System Settings").get("language") or ""
            except KeyRefused:
                lang = ""
            except ShopUnreadable:
                self.languages[shop["url"]] = (self.now() - LANGUAGE_S + LANGUAGE_AGAIN, lang)
                return lang
            self.languages[shop["url"]] = (self.now(), lang)
        return lang

    def today(self) -> str:
        return datetime.date.fromtimestamp(self.now()).isoformat()

    # ── payer/1 ──────────────────────────────────────────────────────────────

    def barred(self, shop, customer) -> bool:
        rows = self._list(shop, "Customer", ["name", f"{self.fp}insurance_barred"], [["name", "=", customer]])
        return bool(rows and int(rows[0].get(f"{self.fp}insurance_barred") or 0))

    def covers(self, shop, body) -> dict:
        """Every cover the customer holds today, in the shape the door takes (a cover the door could not book, with no
        payer customer or the sale's own customer as the payer, is left out)."""
        customer, today = str(body.get("customer") or ""), str(body.get("date") or self.today())
        if not customer:
            raise ValueError("no customer")
        if self.barred(shop, customer):
            return {"covers": [], "refused": {"code": "barred",
                                              "message": say(C.WORDS["barred"], customer=customer, payer=say("a payer"))}}
        members = self._list(shop, self.dt("Member"), ["name", "plan", "payer", "member_number", "valid_from",
                                                         "valid_to", "active"], [["customer", "=", customer]])
        out = []
        for m in members:
            plan = self.plan(shop, m.get("plan"))
            payer = self.payer(shop, (plan or {}).get("payer"))
            if not (plan and payer and all(C._in_force(r, today) for r in (m, plan, payer))) or \
                    not payer.get("customer") or payer["customer"] == customer or \
                    not self.billable(shop, payer["customer"]):
                continue
            num = str(m.get("member_number") or "")
            ends = [str(r["valid_to"]) for r in (m, plan, payer) if r.get("valid_to")]
            out.append({"member": m["name"], "payer": payer["name"],
                        "payer_title": C.plain(payer.get("title")) or payer["name"],
                        "payer_customer": payer["customer"], "plan": plan["name"],
                        "plan_title": C.plain(plan.get("title")) or plan["name"], "member_label": "…" + num[-4:],
                        "valid_to": min(ends) if ends else NO_END, "price_list": plan.get("price_list") or None,
                        "promotions_apply": bool(int(plan.get("promotions_apply", 1) or 0))})
        return {"covers": out[:10], "refused": None}

    def billable(self, shop, name) -> bool:
        """The payer's own Customer record exists and is in use: the door refuses the WHOLE covers answer otherwise."""
        rows = self._list(shop, "Customer", ["name", "disabled"], [["name", "=", name]])
        return bool(rows) and not int(rows[0].get("disabled") or 0)

    def coverage(self, shop, body) -> dict:
        lines = body.get("lines")
        if not isinstance(lines, list) or not 1 <= len(lines) <= LINES_MAX:
            raise ValueError("one to 200 lines")
        customer = str(body.get("customer") or "")
        if not isinstance(body.get("currency_exponent"), int) or not all(
                isinstance(body.get(k), int) and not isinstance(body.get(k), bool) for k in ("total_minor",
                                                                                         "rounding_minor")):
            raise ValueError("the sale's money is whole minor units")
        for l in lines:
            if not isinstance(l, dict) or not all(isinstance(l.get(k), int) and not isinstance(l.get(k), bool)
                                                  for k in ("amount_minor", "discount_minor", "rate_minor")):
                raise ValueError("each line's money is whole minor units")
            if "net_minor" in l and (not isinstance(l["net_minor"], int) or isinstance(l["net_minor"], bool)):
                raise ValueError("each line's money is whole minor units")
        if len({l.get("line_id") for l in lines}) != len(lines):
            raise ValueError("each line has its own line_id")
        if sum(l["amount_minor"] for l in lines) != body["total_minor"]:
            raise ValueError("the lines do not add up to the sale's total")
        body = dict(body, date=body.get("date") or self.today())
        member = self.member(shop, body.get("member"), COVER_FIELDS)
        if member and member.get("customer") != customer:
            member = None                                   # a member reference of another customer is no cover
        plan = self.plan(shop, (member or {}).get("plan"))
        t0, terms, held = getattr(self.local, "t0", None), {}, None
        with ThreadPoolExecutor(max_workers=3) as pool:             # beside the reads of the split, which take longer
            left = pool.submit(self.left, shop, plan, customer, body["date"], t0) if plan else None
            program = pool.submit(self.program, shop, plan, customer, lines, body["date"], t0) if plan else None
            insurer = pool.submit(self.insurer, shop, plan, member["name"], body.get("sale_ref"), t0) if plan else None
            split = self.to_split(shop, body, plan, customer)
            if program:
                terms, held = program.result()
        answer = C.door_coverage(body, dict(split[0], **terms) if plan else None, member, *split[1:], left=left.result() if left else None,
                                 program=held)
        asked = insurer.result() if insurer else None
        return self.approve(shop, body, answer, split[-1], *asked) if asked and answer["answer"] == "cover" else answer

    # ── a plan whose insurer is asked ────────────────────────────────────────

    def insurer(self, shop, plan, member, sale_ref, t0=None) -> tuple | None:
        """(the plan's insurer link, the member as the insurer knows them, the approval this sale has or None), or None for a plan that
        names no link, which reads nothing more. Read apart from the plan's other fields, as its allowance is (``allowance``)."""
        self.local.t0 = t0
        try:
            rows = self._list(shop, self.dt("Plan"), ["name", "link"], [["name", "=", plan["name"]]])
        except NoSuchField:
            return None
        if not rows or "link" not in rows[0]:
            raise ShopUnreadable("the plan's insurer link did not come")
        if not rows[0]["link"]:
            return None

        def read(one):
            self.local.t0 = t0
            return self._fields(shop, *one)
        with ThreadPoolExecutor(max_workers=3) as pool:
            link, member, held = pool.map(read, [(self.dt("Insurer Link"), rows[0]["link"], LINK_FIELDS), (self.dt("Member"), member, MEMBER_FIELDS),
                                                 (self.dt("Approval"), C.claim_ref(sale_ref, plan["payer"]), APPROVAL_FIELDS)])
        if not link or not member:
            raise ShopUnreadable("the plan's insurer link did not come")
        return link, member, held

    def side(self, shop, link):
        return self.sides(link, urllib.parse.urlsplit(shop["url"]).hostname or "", not self.app, self.now)

    def approve(self, shop, body, answer, payer, link, member, held) -> dict:
        """The cover with the shares the insurer approves. It is asked only of the lines the plan pays part of, and only when they, the
        member or the prescription changed since it approved them: the same sale never has a second approval. What is asked is
        written on the sale's *Approval* first, so that one whose answer was lost is closed with a sale never finished."""
        title = C.plain((payer or {}).get("title")) or answer["payer"]
        asked = {r["line_id"]: r for r in answer["lines"] if r["payer_share_minor"]}
        q = {"member": {k: member.get(f) or None for k, f in (("number", "member_number"), ("card_serial", "card_serial"), ("policy_number", "policy_number"))},
             "plan": answer["plan"], "prescription": body.get("prescription"), "currency": body.get("currency"), "currency_exponent": body["currency_exponent"],
             "lines": [{"line": l["line_id"], **{k: l.get(k) for k in ("item_code", "gtin", "uom", "conversion_factor", "amount_minor")}, "qty": asked[l["line_id"]]["covered_qty"],
                        "payer_share_minor": asked[l["line_id"]]["payer_share_minor"]} for l in body["lines"] if l["line_id"] in asked]}
        basis = hashlib.sha256(json.dumps([link["name"], q], sort_keys=True, default=str).encode()).hexdigest()
        now, name = int(self.now()), self.dt("Approval")
        who = {"claim_ref": answer["claim_ref"], "payer": answer["payer"], "plan": answer["plan"], "customer": body["customer"], "link": link["name"], "basis": basis}
        held = held or self.taken_over(shop, who)
        state, same = (held or {}).get("status"), (held or {}).get("basis") == basis
        if same and state == APPROVED:
            if now - int(held["asked_at"]) > TOUCH_S:
                self._write(shop, held, asked_at=now)
            return C.approved(answer, body, held["approval_number"], json.loads(held["answer"]), title)
        again = same and state in (ASKING, WAITING)         # the same question: its first answer was lost, or it is still being decided
        ask = int((held or {}).get("ask") or 0) + (0 if again else 1)
        live = held if state in (ASKING, WAITING, APPROVED) else {}        # what the insurer may still hold of this sale
        # one that another sale took over is asked about afresh, by a name of its own: the other goes on with the old one
        known = f"{answer['claim_ref']}-{ask}"[:140] if state == MOVED else (held or {}).get("asked_as") or answer["claim_ref"]
        if ASK_BY - self._gone() < ASK_LEAST + 0.2:            # nothing is written for a question there is no time to ask
            raise ShopUnreadable("too slow")
        first = {"status": ASKING, "asked_as": known, "ask": ask, "basis": basis, "asked_at": now, "digits": body["currency_exponent"], "request": "", "said": "",
                 "approval_number": live.get("approval_number") or ""}
        if held and not again:
            self._write(shop, held, **first, **{k: v for k, v in who.items() if k not in ("claim_ref", "basis")})     # the cashier may have picked another customer
        elif not held and self.api.insert(shop["url"], shop["key"], name, first | who).get("duplicate"):
            raise ShopUnreadable("this sale is being asked about already")
        said = self.side(shop, link).ask({"sale": known, "ask": ask, "date": body["date"], "store": body.get("store"),
                                          "approval": live.get("approval_number") or None, "request": live.get("request") or None if again else None, **q}, min(ASK_MOST, ASK_BY - self._gone()))
        if said is None:
            raise InsurerSilent("the insurer gave no clear answer")
        out, new = None, {"asked_at": now}
        if isinstance(said, I.Waiting):
            new |= {"status": WAITING, "request": said.request, "said": ""}
            out = {"answer": "no_cover", "code": "waiting", "message": C.plain(say(C.WORDS["waiting"], payer=title))}
        elif isinstance(said, I.Refused):
            new |= {"status": REFUSED, "approval_number": "", "said": said.sentence}
            out = {"answer": "no_cover", "code": "refused", "message": C.plain(say(C.WORDS["refused"], payer=title, sentence=said.sentence))}
        else:
            out = C.approved(answer, body, said.approval, said.lines, title)
            booked = {r["line_id"]: r["payer_share_minor"] for r in out.get("lines") or []}        # as the till books them: less its rounding
            items = {l["line"]: l["item_code"] for l in q["lines"]}
            new |= {"status": APPROVED if out["answer"] == "cover" else REFUSED, "approval_number": said.approval,
                    "answer": json.dumps({k: l._replace(share=booked.get(k, l.share)) for k, l in said.lines.items()}),
                    "said": "; ".join(f"{items[k]}: {l.sentence}" for k, l in said.lines.items() if l.sentence)}
        self.api.update(shop["url"], shop["key"], name, answer["claim_ref"], new, wait=max(SAID_BY - self._gone(), 0.4))
        return out

    def taken_over(self, shop, who) -> dict | None:
        """This very question (the same customer, lines, member and prescription), asked before and used by no booked sale, now this
        sale's own; or None. The till gives a sale a new reference when it is taken up from hold, or sent to another till: without
        this, the insurer would be asked afresh, and have two approvals for it. Another basket of the same customer is another
        question. The insurer goes on knowing this one by the reference it was first asked with (``asked_as``)."""
        kind = self.dt("Approval")
        last = next(iter(self._list(shop, kind, APPROVAL_FIELDS, [["customer", "=", who["customer"]], ["link", "=", who["link"]], ["basis", "=", who["basis"]]], 1, "creation desc")), None)
        if not last or last["status"] not in (ASKING, WAITING, APPROVED, MOVED) or self.sales_of(shop, [last["name"]]):
            return None
        if last["status"] != MOVED:         # a moved one that is the last was cut off here: it is taken over again
            self._write(shop, last, status=MOVED)
        mine = {k: v for k, v in last.items() if k not in ("name", "modified", "told")} | who | {"status": last["status"] if last["status"] != MOVED else ASKING}
        got = self.api.insert(shop["url"], shop["key"], kind, mine).get("data")
        if not got:
            raise ShopUnreadable("this sale is being asked about already")
        return {**mine, "name": got["name"], "modified": got["modified"]}

    def _gone(self) -> float:
        t0 = getattr(self.local, "t0", None)
        return time.monotonic() - t0 if t0 is not None else 0.0

    def _write(self, shop, held, **values) -> None:
        """An approval's figures, refused by the store when it was saved since it was read."""
        self.api.update(shop["url"], shop["key"], self.dt("Approval"), held["name"], values | {"modified": held["modified"]})

    def tell(self, shop, until=None) -> dict:
        """The timed pass on one store: each approval whose sale was booked is noted *Used*; one whose sale was never finished, or was
        cancelled, is closed with the insurer; and each return of an approved sale is told to it. Each once: an approval is marked
        *To close* before the insurer is told, so the till never uses one being closed, and stays so until the insurer has answered."""
        links = {l["name"]: l for l in self._list(shop, self.dt("Insurer Link"), LINK_FIELDS)}
        did = {"used": 0, "closed": 0, "returns": 0, "left": 0}
        if not links:
            return did
        now, kind = int(self.now()), self.dt("Approval")
        rows = [a for link in links for a in self._list(shop, kind, APPROVAL_FIELDS, [
            ["link", "=", link], ["status", "in", [ASKING, WAITING, APPROVED, TO_CLOSE]], ["asked_at", "<", now - KEEP_S],
            ["asked_at", ">=", now - TRY_DAYS * 24 * HOUR]], TELL_MOST, "asked_at asc")]
        sales = self.sales_of(shop, [a["name"] for a in rows])
        since = (datetime.date.fromisoformat(self.today()) - datetime.timedelta(days=TELL_DAYS)).isoformat()
        events = []
        for doctype in sorted(set(SALES.values())):
            for more in ([["docstatus", "=", 2], ["is_return", "=", 0]], [["docstatus", "=", 1], ["is_return", "=", 1]]):
                events += [(doctype, d) for d in self._list(shop, doctype, ["name", "docstatus", LINK], [["modified", ">=", since], [LINK, "is", "set"], *more])]
        recs = {r["name"]: r for r in self._among(shop, RECORD, ["name", "sale", DOOR["claim_ref"]], "name", {d[LINK] for _, d in events})}
        named = [(recs[d[LINK]][DOOR["claim_ref"]], doctype, d) for doctype, d in events if (recs.get(d[LINK]) or {}).get("sale") == d["name"]]
        held = {a["name"]: a for a in self._among(shop, kind, APPROVAL_FIELDS, "name", {ref for ref, _, _ in named})}

        silent = dict.fromkeys(links, 0)

        def each(a, todo, count):
            if until is not None and time.monotonic() > until or count != "used" and silent.get(a["link"], 0) >= SILENT_MOST:
                did["left"] += 1
                return
            try:
                did[count] += bool(todo())
                silent[a["link"]] = 0 if count != "used" else silent.get(a["link"], 0)
            except (ShopUnreadable, KeyError, ValueError) as e:
                silent[a["link"]] = silent.get(a["link"], 0) + isinstance(e, InsurerSilent)
                did["left"] += 1
                sys.stderr.write(json.dumps({"error": f"{type(e).__name__}: {e}"[:200]}) + "\n")
        for ref, doctype, d in named:
            a = held.get(ref)
            if a and int(d["docstatus"]) == 1 and a["status"] in (APPROVED, USED) and d["name"] not in (a.get("told") or "").split("\n"):
                each(a, lambda a=a, doctype=doctype, d=d: self.tell_return(shop, links, a, doctype, d["name"]), "returns")
        gone = {ref: held[ref] for ref, _, d in named if ref in held and int(d["docstatus"]) == 2 and held[ref]["status"] in (APPROVED, USED)}
        for a in gone.values():
            each(a, lambda a=a: self.close(shop, links, a), "closed")
        for a in (held.get(a["name"], a) for a in rows if a["name"] not in gone):          # as its returns left it
            sale = sales.get(a["name"])
            if a["status"] != TO_CLOSE and sale:
                each(a, lambda a=a, sale=sale: self._write(shop, a, status=USED, sale_doctype=sale[0], sale=sale[1]) or True, "used")
            elif not (a["status"] == WAITING and now - int(a["asked_at"]) < WAIT_S):
                each(a, lambda a=a: self.close(shop, links, a), "closed")
        return did

    def sales_of(self, shop, refs) -> dict:
        """{claim reference: (record type, name)} of the sale booked on each, where it still stands with its payer journal."""
        out, recs = {}, self._among(shop, RECORD, ["sale_doctype", "sale", DOOR["claim_ref"], DOOR["journal"]], DOOR["claim_ref"], refs)
        for doctype in sorted({r["sale_doctype"] for r in recs if r.get("sale")}):
            mine = {r["sale"]: r for r in recs if r["sale_doctype"] == doctype and r.get(DOOR["journal"])}
            for d in self._among(shop, doctype, ["name", "docstatus", "is_return"], "name", mine):
                if int(d.get("docstatus") or 0) == 1 and not int(d.get("is_return") or 0):
                    out[mine[d["name"]][DOOR["claim_ref"]]] = (doctype, d["name"])
        return out

    def close(self, shop, links, a) -> bool:
        """This approval, or a question whose answer was lost, closed with the insurer."""
        if a["status"] != TO_CLOSE:
            self._write(shop, a, status=TO_CLOSE)
        link = links.get(a.get("link"))
        if not link or not self.side(shop, link).cancel(seconds=TELL_S, sale=a["asked_as"], ask=int(a["ask"]), approval=a.get("approval_number") or None):
            raise InsurerSilent("the insurer was not told of a sale not used")
        now = self._fields(shop, self.dt("Approval"), a["name"], ["name", "status", "ask", "modified"])
        if now and (now["status"], int(now["ask"])) == (TO_CLOSE, int(a["ask"])):       # else the till has asked again since
            self._write(shop, now, status=CLOSED)
        return True

    def tell_return(self, shop, links, a, doctype, name) -> bool:
        """One return of an approved sale: which lines, how much of each, and what is left of the insurer's share."""
        doc = self.sale(shop, doctype, name)
        sale = self.payer_sale(doc, doctype, self.record(shop, doc))
        if not sale:
            return False
        digits = int(a.get("digits") or 0)

        def minor(v):
            return int(abs(C.D(v)).scaleb(digits).to_integral_value())
        at = {r["line_name"]: r["line_idx"] for r in self._among(shop, doctype, ["name", "items.idx as line_idx", "items.name as line_name"], (f"{doctype} Item", "name"),
                                                                  {l["returned_line"] for l in sale["lines"] if l["returned_line"]}) if r.get("line_idx")}
        lines = [{"line": f"L{at[l['returned_line']]}", "qty": float(l["back_qty"]), "back_minor": minor(l["payer_back"])}
                 for l in sale["lines"] if C.D(l["payer_back"]) and l["returned_line"] in at]
        paid = sum(l[0] for l in json.loads(a.get("answer") or "{}").values())
        back = sum(minor(r.get(DOOR["line_back"])) for r in self._list(shop, RECORD, ["name", DOOR["line_back"]], [[DOOR["claim_ref"], "=", a["name"]]]))
        link = links.get(a.get("link"))
        if lines and (not link or not self.side(shop, link).returned(seconds=TELL_S, sale=a["asked_as"], ask=int(a["ask"]), approval=a["approval_number"], **{"return": name},
                                                                    lines=lines, back_minor=sum(l["back_minor"] for l in lines), left_minor=max(paid - back, 0))):
            raise InsurerSilent("the insurer was not told of a return")
        self._write(shop, a, told="\n".join(filter(None, [a.get("told"), name])))
        a.update(self._fields(shop, self.dt("Approval"), a["name"], APPROVAL_FIELDS) or {})        # its next return is told from here
        return True

    def run(self, seconds: float = 900) -> dict:
        """The timed pass over every connected store, side by side. Each is claimed, so two copies never work one at once."""
        out, until = {}, time.monotonic() + max(seconds - 2 * TELL_S, 5)
        claimed = function.Claimed(self.store, seconds) if self.app else None

        def turn(site):
            try:
                shop = self.shop_of(claimed.get(site)) if claimed else dict(self.shop)
                out[site] = self.tell(shop, until) if shop else {"state": "not set up"}
            except Exception as e:      # noqa: BLE001 — one store's trouble never stops another's pass
                out[site] = {"error": type(e).__name__}
            finally:
                if claimed:
                    claimed.release(site)
        with ThreadPoolExecutor(max_workers=AT_ONCE * 2) as pool:
            list(pool.map(turn, claimed.sites() if claimed else ["one"]))
        print(json.dumps({"pass": out}), flush=True)
        return out

    def to_split(self, shop, body, plan, customer) -> tuple:
        """What the split needs beside the sale and the member: the plan with its formulary, whether the customer is barred,
        the plan's prices and the payer."""
        lines = body["lines"]
        payer = self.payer(shop, (plan or {}).get("payer"))
        if plan:
            form = self._newest(shop, lambda rows: self._fields(shop, self.dt("Formulary"), plan.get("formulary"), ["name"], "rows", rows),
                                FORMULARY_FIELDS)
            plan = dict(plan, formulary=(form or {}).get("rows") or [])
            if plan.get("price_list"):
                plan["currency"] = (self._fields(shop, "Price List", plan["price_list"], ["currency"]) or {}).get("currency")
            codes = sorted({str(l.get("item_code")) for l in lines if l.get("item_code")})
            missing_groups = [c for c in codes if not any(l.get("item_code") == c and l.get("item_group")
                                                          for l in lines)]
            if missing_groups:
                groups = {r["name"]: r["item_group"] for r in self._among(
                    shop, "Item", ["name", "item_group"], "name", missing_groups)}
                for l in lines:
                    if not l.get("item_group"):        # the door sends an empty group as ""
                        l["item_group"] = groups.get(l.get("item_code"))
        prices = self.list_prices(shop, plan, lines, body["date"], customer) if plan and plan.get("price_list") else None
        return plan, self.barred(shop, customer), prices, payer

    def allowance(self, shop, plan) -> C.Decimal:
        """The plan's *Monthly allowance per customer*, 0 when it has none. Read apart from the plan's other fields: a store that
        has not taken the update has no such field, and keeps its payer. Only that answer means none: a slow or a failed read,
        or any other refusal, is no answer (the door says the payer cannot be reached), never a cover without its limit."""
        try:
            rows = self._list(shop, self.dt("Plan"), ["name", "allowance"], [["name", "=", plan["name"]]])
        except NoSuchField:
            return C.ZERO
        if not rows or "allowance" not in rows[0]:          # the store leaves out a field that this user may not read
            raise ShopUnreadable("the plan's allowance did not come")
        return C.D(rows[0]["allowance"])

    def left(self, shop, plan, customer, day, t0=None) -> C.Decimal | None:
        """What is left of the plan's allowance for this customer in the sale's calendar month, or None when it has none."""
        self.local.t0 = t0                                          # a thread of its own keeps the call's own time
        most = self.allowance(shop, plan)
        return most - self.used(shop, plan["payer"], customer, day) if most > 0 else None

    def used(self, shop, payer, customer, day) -> C.Decimal:
        """What this payer has paid for this customer in the calendar month of ``day``, over all its plans, less what returns of
        those sales gave back. Counted from the customer's own booked sales (submitted: a cancelled one is not read) and the payer
        record each names. A sale without its journal had its day's closing cancelled, and the payer owes nothing for it. A return
        gives back to its own sale, whatever its own day: the return of last month's sale gives nothing to this month. A return
        without its journal gives back what had been billed to the customer before it (all of it, or its closing was cancelled)."""
        first = datetime.date.fromisoformat(day).replace(day=1)
        after = (first + datetime.timedelta(days=32)).replace(day=1).isoformat()
        with ThreadPoolExecutor(max_workers=2) as pool:
            got = pool.map(lambda dt: [(dt, r) for r in self._list(shop, dt, USED_SALES, [
                ["customer", "=", customer], ["docstatus", "=", 1], ["posting_date", ">=", first.isoformat()], [LINK, "is", "set"]])],
                           sorted(set(SALES.values())))
            sales = [s for some in got for s in some]
        recs = {r["name"]: r for r in self._among(shop, RECORD, USED_RECORDS, "name", {s[LINK] for _, s in sales})}
        share, back = {}, {}
        for doctype, s in sales:
            rec = recs.get(s[LINK])
            if not rec:                                             # never counted on part of the sales
                raise ShopUnreadable("a sale's payer record did not come")
            if (rec.get("sale_doctype"), rec.get("sale")) != (doctype, s["name"]) or rec.get(DOOR["payer"]) != payer:
                continue                # another payer's, or an amended invoice that still names the cancelled one's record
            ref = rec.get(DOOR["claim_ref"])
            if int(s.get("is_return") or 0):
                back[ref] = back.get(ref, C.ZERO) + abs(C.D(rec.get(DOOR["line_back"] if rec.get(DOOR["journal"]) else "back_billed")))
            elif str(s["posting_date"]) < after and rec.get(DOOR["journal"]):
                share[ref] = share.get(ref, C.ZERO) + C.D(rec.get(DOOR["line_payer"]))
        return sum((max(v - back.get(ref, C.ZERO), C.ZERO) for ref, v in share.items()), C.ZERO)

    def program(self, shop, plan, customer, lines, day, t0=None) -> tuple[dict, dict | None]:
        """The plan's patient program, and what this customer holds of each item on the sale; ({}, None) when the plan has none,
        and no sale is read. Read apart from the plan's other fields, as its allowance is (``allowance``)."""
        self.local.t0 = t0
        try:
            rows = self._list(shop, self.dt("Plan"), PROGRAM_FIELDS, [["name", "=", plan["name"]]])
        except NoSuchField:
            return {}, None
        if not rows or not set(PROGRAM_FIELDS) <= set(rows[0]):
            raise ShopUnreadable("the plan's program did not come")
        terms = {f: rows[0][f] for f in PROGRAM_FIELDS[1:]}
        if not (C.D(terms["buy_units"]) > 0 and C.D(terms["free_units"]) > 0 or C.D(terms["patient_units"]) > 0):
            return {}, None
        codes = {str(l["item_code"]) for l in lines if l.get("item_code")}
        return terms, self.held(shop, plan["name"], customer, codes, day, int(C.D(terms["patient_days"])))

    def held(self, shop, plan, customer, codes, day, days) -> dict:
        """{item: {bought, free, used}} in stock units, from this customer's own booked sales of these items, less what came back.
        ``bought``: on this plan, or on a sale no payer paid part of since the customer joined (a pack paid in full has no payer
        to name it). ``free``: what this plan gave, as its answer said, so terms changed since never count again. ``used``: what
        this plan paid for in the last ``days`` days, today with them (0: ever). A sale on another plan counts nowhere."""
        t0 = getattr(self.local, "t0", None)

        def sales(doctype):
            self.local.t0 = t0
            desk = doctype == "Sales Invoice"
            own, of = [*BOUGHT_SALES, "is_consolidated" if desk else ORDER_OF], [*BOUGHT_ITEMS, *(["sales_invoice_item", "sales_order"] if desk else ["pos_invoice_item", MODE, MODE_WAS])]
            got = self._among(shop, doctype, [*own, *(f"items.{f} as line_{f}" for f in of)], (f"{doctype} Item", "item_code"), codes,
                              ["customer", "=", customer], ["docstatus", "=", 1])
            return [dict(r, doctype=doctype, sold=r.get("line_sales_invoice_item" if desk else "line_pos_invoice_item")) for r in got
                    if r.get("line_name") and not int(r.get("is_consolidated") or 0)]       # a till sale's own posting

        def joined():
            self.local.t0 = t0
            return self._list(shop, self.dt("Member"), ["name", "valid_from", "creation"], [["customer", "=", customer], ["plan", "=", plan]])
        with ThreadPoolExecutor(max_workers=3) as pool:
            members, *got = [pool.submit(joined), *(pool.submit(sales, dt) for dt in sorted(set(SALES.values())))]
            rows = [r for some in got for r in some.result()]
            # a renewal is a new member: the first of them says when the customer joined
            since = min((str(m.get("valid_from") or m["creation"])[:10] for m in members.result()), default=day)
        # and what the site posts when a till order is delivered
        orders = {r[ORDER_OF] for r in rows if r.get(ORDER_OF)}
        rows = [r for r in rows if not (r["doctype"] == "Sales Invoice" and r.get("line_sales_order") in orders)]
        links = {r[LINK] for r in rows if r.get(LINK)}
        with ThreadPoolExecutor(max_workers=2) as pool:             # another plan's answers stay in the store
            given_ = pool.submit(self._among, shop, RECORD, ["name", "answer"], "name", links, [DOOR["plan"], "=", plan])
            recs = {r["name"]: r for r in self._among(shop, RECORD, BOUGHT_RECORDS, "name", links)}
            answers = {r["name"]: json.loads(r.get("answer") or "{}") for r in given_.result()}
        after = (datetime.date.fromisoformat(day) - datetime.timedelta(days=min(days, 36500))).isoformat() if days > 0 else ""
        out, sold = {c: {"bought": C.ZERO, "free": C.ZERO, "used": C.ZERO} for c in codes}, {}
        units = {r["line_name"]: C.D(r["line_qty"]) * (C.D(r.get("line_conversion_factor")) or 1) for r in rows}
        for r in rows:
            n, date = units[r["line_name"]], str(r["posting_date"])
            if n <= 0 or C.D(r.get("line_amount")) <= 0:            # a return's line, or a gift of the store's
                continue
            mode, was = r.get(f"line_{MODE}") or "", r.get(f"line_{MODE_WAS}")
            delivered = mode == "Delivery" and was == "Order"
            if not delivered and mode not in SOLD_MODES and r["doctype"] == "POS Invoice":
                continue
            free = paid = C.ZERO
            # a delivered order comes back on the order's own line, however many deliveries it had
            key = r["sold"] if delivered and r["sold"] else r["line_name"]
            if r.get(LINK):
                rec = recs.get(r[LINK])
                if not rec:                                         # never counted on part of the sales
                    raise ShopUnreadable("a sale's payer record did not come")
                if (rec.get("sale_doctype"), rec.get("sale")) != (r["doctype"], r["name"]) or rec.get(DOOR["plan"]) != plan or not rec.get(DOOR["journal"]):
                    continue                                        # as ``used`` reads them; and another plan's
                if r[LINK] not in answers:
                    raise ShopUnreadable("a sale's payer answer did not come")
                said = answers[r[LINK]]
                free = C.free_of(said.get("code")).get(r["line_idx"], C.ZERO)
                line = next((l for l in said.get("lines") or [] if l.get("line_id") == f"L{r['line_idx']}"), {})
                paid = round(C.D(line.get("covered_qty")) * (C.D(r.get("line_conversion_factor")) or 1), 6)
            elif date < since:
                continue
            _, had, *_ = sold.get(key, ("", C.ZERO))
            sold[key] = (r["line_item_code"], had + n, free, paid if date > after else C.ZERO)
        back = {}
        for r in rows:
            if units[r["line_name"]] < 0:
                if r["sold"] in sold:
                    back[r["sold"]] = back.get(r["sold"], C.ZERO) - units[r["line_name"]]
                elif not r["sold"] and str(r["posting_date"]) >= since:         # returned without its receipt: a unit bought less
                    out[r["line_item_code"]]["bought"] += units[r["line_name"]]
        for name, (item, n, free, paid) in sold.items():
            came = min(back.get(name, C.ZERO), n)
            given = C.give_back(free, n, came)
            out[item]["free"] += free - given
            out[item]["bought"] += n - free - (came - given)
            out[item]["used"] += paid - C.give_back(paid, n, came)
        return {c: {k: max(v, C.ZERO) for k, v in h.items()} for c, h in out.items()}

    def list_prices(self, shop, plan, lines, today, customer) -> dict:
        """{line_id: that line's price on the plan's list today, or None}: read from the list itself, never from the
        line. The plan pays a line whose price is above 0. Of an item's prices in force the engine takes one (``picks``), and
        from release 27.1.0 not always the one it took before: where one of the two is above 0 and the other is not,
        iVendNext is asked for its own price of the line, so the answer is right on the release the store runs. The list is
        read only for the rows for everyone and this sale's own customer's: a price for another customer, a supplier or a
        batch (a batch's own price is not the list's) never leaves the store."""
        codes = sorted({str(l.get("item_code")) for l in lines if l.get("item_code")})
        stock = {r["name"]: r.get("stock_uom") for r in self._among(shop, "Item", ["name", "stock_uom"], "name", codes)}
        rows = self._among(shop, "Item Price", ["item_code", "uom", "customer", "price_list_rate", "packing_unit", "valid_from", "valid_upto"],
                           "item_code", codes, ["price_list", "=", plan["price_list"]], ["customer", "in", ["", customer]],
                           ["supplier", "is", "not set"], ["batch_no", "is", "not set"])
        rows = [r for r in rows if (r.get("valid_from") or "") <= today and (not r.get("valid_upto") or r["valid_upto"] >= today)]
        out, apart = {}, []
        for l in lines:
            unit = stock.get(l.get("item_code"))
            was, now = picks([r for r in rows if r["item_code"] == l.get("item_code")], l, unit)
            out[l.get("line_id")] = now
            if ((was or 0) > 0) != ((now or 0) > 0):
                apart.append((l, unit, was, now))
        t0 = getattr(self.local, "t0", None)

        def settle(one):
            (l, unit, was, now), self.local.t0 = one, t0            # each thread keeps the call's own time
            self._late()
            got = self.api.line_price(shop["url"], shop["key"], {       # no real company or store: with one, stock and lots answer too
                "doctype": "POS Invoice", "company": "-", "customer": customer, "item_code": l["item_code"], "qty": l.get("qty") or 1,
                "uom": l.get("uom"), "stock_uom": unit, "conversion_factor": l.get("conversion_factor") or 1, "transaction_date": today,
                "price_list": plan["price_list"], "selling_price_list": plan["price_list"], "currency": plan.get("currency"),
                "price_list_currency": plan.get("currency"), "plc_conversion_rate": 1, "conversion_rate": 1,
                "ignore_conversion_rate": 1, "price_list_uom_dependant": 0, "ignore_pricing_rule": 1})
            # compared with the price above 0, not with 0: a store may have an item at 0 answered from its default list
            pays, not_paid = (now, was) if (now or 0) > 0 else (was, now)
            return l.get("line_id"), pays if abs(C.D(got) - pays) * 1000 < pays else not_paid
        with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            out.update(pool.map(settle, apart))
        return out

    # ── claims from booked sales (the event feed) ────────────────────────────

    def record(self, shop, doc: dict | None) -> dict:
        """The payer record a sale names (payer.md §4b), or {} for a sale no payer pays."""
        return self._fields(shop, RECORD, (doc or {}).get(LINK), RECORD_FIELDS, "lines", RECORD_LINES) or {}

    def payer_sale(self, doc: dict, doctype: str, rec: dict, free=None, approval=None) -> dict | None:
        """The door's record of a sale (payer.md §4b), from the sale and its payer record, or None when no payer leg
        was booked on it. ``free``: {a line's position: its free units}, a program's; ``approval``: the insurer's number."""
        if not rec.get(DOOR["claim_ref"]) or not rec.get(DOOR["payer"]):
            return None
        if not int(doc.get("is_return") or 0) and not rec.get(DOOR["journal"]):
            return None         # its booking was cancelled with its day's closing: no claim, nothing owed (payer.md §4b)
        if doctype == "Sales Invoice" and (doc.get("is_consolidated") or any(
                it.get("pos_invoice") for it in doc.get("items") or [])):
            return None         # the till sale's own posting: its claim is the POS sale's, made from that record
        by_line = {ln.get("line"): ln for ln in rec.get("lines") or []}
        said = {}
        for x in doc.get(LINE_DETAILS) or []:
            said.setdefault(str(x.get("row_no_ref")), {})[x.get("transaction_item_attribute")] = x.get("attribute_value")
        rows = [(it, by_line.get(it.get("idx") or i) or {}) for i, it in enumerate(doc.get("items") or [], 1)]
        lines = [{"line_id": it.get("name"), "line_no": it.get("idx") or i, "item_code": it.get("item_code"), "gtin": ln.get(DOOR["line_gtin"]) or it.get("barcode") or None,
                  "qty": ln.get(DOOR["line_qty"]) or it.get("qty"), "uom": it.get("uom"),
                  "units": str(round(C.D(ln.get(DOOR["line_qty"]) or it.get("qty")) * (C.D(it.get("conversion_factor")) or 1), 6)),
                  "free_units": str((free or {}).get(it.get("idx") or i, C.ZERO)),
                  "amount": str(C.D(ln.get(DOOR["line_payer"])) + C.D(ln.get(DOOR["line_patient"]))),
                  "payer_share": ln.get(DOOR["line_payer"]), "patient_share": ln.get(DOOR["line_patient"]),
                  "payer_back": ln.get(DOOR["line_back"]), "returned_line": it.get("pos_invoice_item")
                  or it.get("sales_invoice_item"), "back_qty": abs(C.D(it.get("qty"))),
                  "dose": said.get(str(it.get("idx") or i), {}).get(DOSE) or None,
                  "frequency": said.get(str(it.get("idx") or i), {}).get(FREQUENCY) or None}
                 for i, (it, ln) in enumerate(rows, 1)]
        return {"doctype": doctype, "name": doc["name"], "posting_date": doc.get("posting_date"),
                "store": doc.get("set_warehouse") or (doc.get("items") or [{}])[0].get("warehouse"),
                "customer": doc.get("customer"), "is_return": int(doc.get("is_return") or 0),
                "lines": lines, "approval": approval,
                **{k: rec.get(DOOR[k]) for k in ("payer", "plan", "member", "claim_ref", "prescription", "prescriber",
                                                 "prescriber_licence", "payer_customer", "member_label", "service")}}

    def build_claims(self, shop) -> dict:
        """One press: the feed's events, each handled once (a claim's name is its reference, so a second insert is a
        duplicate the shop refuses), then marked done."""
        t0, made, reduced, skipped, failed, bare = time.monotonic(), 0, 0, 0, [], []
        ours = {r["name"]: r["customer"] for r in self._list(shop, self.dt("Payer"), ["name", "customer"])}
        page, more, seen = None, False, {}
        while True:
            got = self.api.feed(shop["url"], shop["key"], "events", {"limit": FEED_PAGE} | ({"page": page} if page
                                                                                              else {}))
            events, page = got.get("events") or [], got.get("page")
            if not events:
                break
            done, payer_legs = [], self.payer_legs(shop, events, seen)
            for ev in events:
                if time.monotonic() - t0 >= PRESS_BY:   # the Desk waits 10 s: what is not done waits for the next press
                    more = True
                    break
                doctype = SALES.get(ev.get("event"))
                try:
                    if doctype and ev.get("doc_type") == doctype and (doctype, ev.get("doc_name")) in payer_legs:
                        r = self.handle_sale(shop, doctype, ev.get("doc_name"), ours, seen)
                        made, reduced, skipped = made + (r in ("made", "bare")), reduced + (r == "reduced"), skipped + (r == "-")
                        bare += [ev.get("doc_name")] * (r == "bare")
                    done.append(ev["id"])
                except (ShopUnreadable, KeyError, ValueError) as e:
                    failed.append(str(ev.get("doc_name")))
                    self.api.feed(shop["url"], shop["key"], "failed", {"id": ev.get("id"), "error": type(e).__name__})
            if done:                                    # the feed refuses an empty list, and the press with it
                self.api.feed(shop["url"], shop["key"], "done", {"ids": done})
            more = more or bool(page and time.monotonic() - t0 >= PRESS_BY)
            if more or not page:
                break

        def some(names):                                # two at most: the Desk's window takes 280 characters
            names = [*dict.fromkeys(names)]
            return ", ".join(names[:2]) + (say(" and {n} more", n=len(names) - 2) if len(names) > 2 else "")
        return {"made": made, "reduced": reduced, "not_ours": skipped, "failed": len(failed), "more": more,
                "text": (say("{made} claims made, {reduced} reduced by returns, {failed} failed.", made=made, reduced=reduced, failed=len(failed))
                        + (say(" More sales are waiting: press again.") if more else "")
                        + (say(" Will be tried again: {sales}.", sales=some(failed)) if failed else "")
                        + (say(" Plan member gone, so no member number on the claim of {sales}.", sales=some(bare)) if bare else ""))[:280]}

    def payer_legs(self, shop, events, seen=None) -> set:
        """The page's sales that carry a payer leg (they name their payer record), in one read per record type: a
        chain's day is hundreds of sales and a handful on a payer, and only those are read further. ``seen["free"]`` takes
        the free units of those that a program gave some, by payer record, and ``seen["approval"]`` the insurer's approval numbers."""
        out, recs = set(), set()
        for doctype in sorted(set(SALES.values())):
            names = {ev.get("doc_name") for ev in events if SALES.get(ev.get("event")) == doctype
                     and ev.get("doc_type") == doctype and ev.get("doc_name")}
            legs = [r for r in self._among(shop, doctype, ["name", LINK], "name", names) if r.get(LINK)]
            out |= {(doctype, r.get("name")) for r in legs}
            recs |= {r[LINK] for r in legs}
        for key, mark, of in (("free", C.FREE, C.free_of), ("approval", C.APPROVAL, C.approval_of)):
            ({} if seen is None else seen)[key] = {r["name"]: of(json.loads(r["answer"]).get("code")) for r in self._among(
                shop, RECORD, ["name", "answer"], "name", recs, ["answer", "like", f"%{mark}%"])}
        return out

    def sale(self, shop, doctype, name) -> dict:
        """What ``payer_sale`` uses of a sale, each field asked for by name, or {}. Its items and its line details are two
        reads, side by side: in one, every item would come once for each detail."""
        def rows(table, fields, own, *more):
            got = self._list(shop, doctype, [*own, *(f"{table}.{f} as line_{f}" for f in fields)], [["name", "=", name], *more])
            return got, [{f: r.get(f"line_{f}") for f in fields} for r in got]
        desk = doctype == "Sales Invoice"           # an invoice made in Desk has no line details
        with ThreadPoolExecutor(max_workers=2) as pool:
            details = None if desk else pool.submit(rows, LINE_DETAILS, DETAIL_FIELDS, ["name"], [
                LINE_DETAIL, "transaction_item_attribute", "in", [DOSE, FREQUENCY]])
            got, items = rows("items", ITEM_FIELDS + ["sales_invoice_item", "pos_invoice"] * desk, SALE_FIELDS + ["is_consolidated"] * desk)
            said = details.result()[1] if details else []
        return dict({f: got[0].get(f) for f in SALE_FIELDS + ["is_consolidated"] * desk}, **{LINE_DETAILS: said},
                    items=sorted((i for i in items if i["idx"]), key=lambda i: i["idx"])) if got else {}

    def our_service(self, shop, seen) -> str:
        """The payer service that answers for this app, as the site names it on the newest claim's sale, or "" before the first claim.
        ``seen`` keeps it for one press."""
        if not seen.get("service"):
            for c in self._list(shop, self.dt("Claim"), ["sale_doctype", "sale"], limit=1, order="creation desc"):
                got = self._list(shop, RECORD, [DOOR["service"]], [["sale_doctype", "=", c["sale_doctype"]], ["sale", "=", c["sale"]]])
                seen["service"] = got[0][DOOR["service"]] if got else ""
        return seen.get("service") or ""

    def our_payer(self, shop, sale, ours, member, seen) -> str:
        """The sale's payer by its code today, or "" for another service's sale. Another service on the site may bill the same insurer, by
        the same code too, so a sale is this app's when its member is, or when this app's payer service answered it. A payer whose code
        was changed since is found by its customer record. What cannot be told is an error: the sale waits, and the press names it."""
        service = "" if member else self.our_service(shop, seen)
        here = bool(member) or bool(service) and sale["service"] == service
        if sale["payer"] in ours:
            if service and not here:
                raise ValueError("another payer service answered this sale")
            return sale["payer"]
        if not here:
            return ""
        same = [name for name, customer in ours.items() if customer == sale["payer_customer"]]
        same = [name for name in same if name == member.get("payer")] or same
        if len(same) != 1:
            raise ValueError("a payer whose code was changed since the sale")
        return same[0]

    def same_cover(self, shop, sale) -> dict:
        """The member that stands for one deleted, renamed or merged since the sale: this customer's on the same plan whose number ends
        as the sale noted, on the sale's day. {} when there is none: the claim is made all the same."""
        same = [m for m in self._list(shop, self.dt("Member"), MEMBER_FIELDS, [["customer", "=", sale["customer"]], ["plan", "=", sale["plan"]]])
                if "…" + str(m.get("member_number") or "")[-4:] == sale["member_label"] and C._in_force(dict(m, active=1), str(sale["posting_date"]))]
        return same[0] if len(same) == 1 else {}

    def handle_sale(self, shop, doctype, name, ours, seen=None) -> str:
        """One sale or return on its claim: *made* (*bare* with no member number), *reduced*, or *-*. ``ours``: each payer to bill, and its
        customer record; ``seen``: what one press reads once."""
        doc = self.sale(shop, doctype, name)
        sale = self.payer_sale(doc, doctype, self.record(shop, doc), *(((seen or {}).get(k) or {}).get(doc.get(LINK)) for k in ("free", "approval")))
        if not sale:
            return "-"
        claim = self.claim(shop, sale["claim_ref"]) if sale["is_return"] else None
        member = {} if claim else self.member(shop, sale["member"]) or {}
        sale["payer"] = claim["payer"] if claim else self.our_payer(shop, sale, ours, member, {} if seen is None else seen)
        if sale["payer"] not in ours:
            return "-"
        if sale["is_return"]:
            if not claim:                                   # its sale's claim is not made yet: the feed tries again
                raise ValueError("the return's claim is not made yet")
            if name in (claim.get("returns") or "").split("\n"):
                return "-"                                  # handled before: a return reduces its claim once
            held = {l.get("line_id") for l in claim.get("lines") or []}
            if any(l.get("returned_line") not in held and C.D(l.get("payer_back")) for l in sale["lines"]):
                raise ValueError("a returned line is not on its claim")
            split = {"lines": [{"line_id": l["returned_line"], "qty": str(l["back_qty"]),
                                "payer_back": str(abs(C.D(l["payer_back"])))} for l in sale["lines"]
                               if l.get("returned_line")]}
            claim["lines"] = [dict(l, line_id=l.get("line_id")) for l in claim.get("lines") or []]
            K.apply_return(claim, split)
            self.api.update(shop["url"], shop["key"], self.dt("Claim"), claim["name"], {
                "payer_share": claim["payer_share"], "status": claim["status"], "modified": claim.get("modified"),
                "returns": "\n".join(filter(None, [claim.get("returns"), name])),
                "lines": K.rows(claim["lines"])})
            return "reduced"
        payer = self.payer(shop, sale["payer"]) or {}
        member = member or self.same_cover(shop, sale)
        if member.get("plan") != sale["plan"] and not self._fields(shop, self.dt("Plan"), sale["plan"], ["name"]):
            sale["plan"] = None                             # renamed or deleted since: the site takes no claim that names it
        claim = K.build_claim(sale, payer, member)
        doc = {k: v for k, v in claim.items() if k != "name"}
        doc["lines"] = [{k: l.get(k) for k in K.LINE_FIELDS} for l in claim["lines"]]
        out = self.api.insert(shop["url"], shop["key"], self.dt("Claim"), doc)
        if out.get("duplicate"):
            held = self.claim(shop, claim["claim_ref"]) or {}
            if held.get("sale") != name:      # two sales, one reference: never filed silently under the first
                raise ValueError("a claim reference another sale already holds")
            return "-"
        return "made" if claim["member_number"] else "bare"

    # ── the claims file, and a remittance ────────────────────────────────────

    def make_file(self, shop, payer_name) -> dict:
        """The Ready claims of a payer in one file (``FILE_MOST`` at most), then each marked sent. The sales' returns are put on their claims
        first, so the file never asks for goods that came back. A press that ends before every claim is marked leaves
        Ready claims the file already holds: the next press finds them by the file itself and marks them, and makes no
        second file of them."""
        t0, claim = time.monotonic(), self.dt("Claim")
        payer = self.payer(shop, payer_name)
        if not payer:
            raise ValueError("no such payer")
        own = self.own_columns(shop, payer_name)
        more_of = sorted({K.SHOWS[c["shows"]] for c in own["columns"] if c.get("shows") in K.SHOWS} & {"customer", "plan"})
        claims = self.not_sent(shop, payer_name, more_of)
        last = next(iter(self._newest(shop, lambda some: self._list(shop, self.dt("Claim Batch"), some, [["payer", "=", payer_name]], limit=1,
                                                                    order="creation desc"), ["name", "csv", "held"])), {})
        # the claims the last file holds: named on the batch, since a payer's own columns may not name them; before 0.9.0, by the file itself
        held = set(filter(None, (last.get("held") or "").split("\n")))
        sent = set() if held else {r.get("claim_ref") for r in csv.DictReader(io.StringIO(last.get("csv") or ""))}
        cut = [c for c in claims if c["status"] == K.READY and (c["name"] in held or K.file_ref(c) in sent) and c.get("batch") != last["name"]]
        if cut:
            left = self.mark_sent(shop, cut, last["name"], t0)
            more = any(c["status"] == K.READY for c in claims if c not in cut)
            return {"text": self.unmarked(left, last["name"]) if left else
                    say("{batch} is complete: its last {n} claims are marked sent. If you have not sent it, download {batch}.csv from its attachments, "
                        "or copy The file (CSV), and send it.", batch=last["name"], n=len(cut)) + (say(" More claims are ready: press again.") if more else ""),
                    "batch": last["name"]}
        waiting = sum(c["status"] == K.READY for c in claims) > FILE_MOST
        claims = sorted(claims, key=lambda c: c["status"] != K.READY)[:FILE_MOST]
        taken = {c["name"] for c in claims}
        stands, back = self.booked(shop, claims)
        gone = [c["name"] for c in claims if c["name"] not in stands]
        for n in gone:          # its sale was cancelled since the claim was built: nothing is owed (payer.md §4b)
            c = self.claim(shop, n)
            K.move(c, K.RETURNED)
            for l in c.get("lines") or []:
                l["payer_back"], l["payer_share"] = l.get("payer_share"), "0"
            self.api.update(shop["url"], shop["key"], claim, n,
                            {"status": c["status"], "payer_share": "0", "lines": K.rows(c.get("lines") or [])})
        back = [b for b in back if b[0] in stands]
        for i, (_, doctype, name) in enumerate(back):
            if i and time.monotonic() - t0 >= PRESS_BY / 2:       # one at least, so every press goes on
                return {"text": say("No file yet: {n} returns were put on their claims and {left} are left. Press again.", n=i, left=len(back) - i)}
            self.handle_sale(shop, doctype, name, {payer_name: None})
        if gone or back:
            claims = [c for c in self.not_sent(shop, payer_name, more_of) if c["name"] in taken]
        claims = [c for c in claims if c["status"] == K.READY]
        paid = [c for c in claims if C.D(c.get("received")) >= C.D(c["payer_share"])]     # the payer paid it before it was sent again
        claims = [c for c in claims if c not in paid]
        for c in paid:                      # one never sent stays Ready: its payment may be another claim's, keyed by mistake
            if int(c.get("resubmissions") or 0):
                self.save(shop, dict(c, status=K.PAID), ("status",))
        out_text = (say(" {n} taken out: their sale was cancelled.", n=len(gone)) if gone else "") + \
            (say(" {n} left out: the payer has paid them.", n=len(paid)) if paid else "") + \
            (say(" Returns put on their claims first: {n}.", n=len(back)) if back else "")
        if not claims:
            return {"text": say("No claim of {payer} is ready.", payer=payer.get("title") or payer_name) + out_text}
        text = K.claims_file(claims, {"code": payer_name, **own})
        total = sum((C.D(c["payer_share"]) for c in claims), C.ZERO)
        batch = self.api.insert(shop["url"], shop["key"], self.dt("Claim Batch"), {
            "payer": payer_name, "made_on": self.today(), "claims": len(claims), "payer_share": str(total),
            "csv": text, "held": "\n".join(c["name"] for c in claims)})
        bname = (batch.get("data") or {}).get("name")
        send = say("Download {batch}.csv from its attachments and send it to the payer.", batch=bname)
        if not self.attach(shop, "Claim Batch", bname, f"{bname}.csv", text):       # the batch's own field still holds it
            send = say("Copy its file from The file (CSV) and send it to the payer.")
        left = self.mark_sent(shop, claims, bname, t0)
        out_text += say(" More claims are ready: press again for the next file.") if waiting and not left else ""
        return {"text": say("{n} claims in {batch}, {total} to claim. ", n=len(claims), batch=bname, total=K.money(total)) + (self.unmarked(left, bname) if left else send) + out_text,
                "batch": bname}

    def own_columns(self, shop, payer_name) -> dict:
        """The payer's own columns for its claims file and how it writes a date, or none: the standard file (``claims.claims_file``)."""
        try:
            got = self._fields(shop, self.dt("Payer"), payer_name, ["name", "date_format"], "file_columns", ["idx", "shows", "heading", "text"]) or {}
        except NoSuchField:
            got = {}
        return {"columns": got.get("file_columns") or [], "date_format": got.get("date_format")}

    def attach(self, shop, kind, name, file, text) -> bool:
        """The text as a private file on a record, so the clerk downloads it instead of copying it out; False where the store
        refuses it (its allowed file types leave out csv)."""
        try:
            self.api.insert(shop["url"], shop["key"], "File", {"file_name": file, "attached_to_doctype": self.dt(kind),
                                                               "attached_to_name": name, "is_private": 1, "content": text})
        except ShopUnreadable:
            return False
        return True

    def sponsor_report(self, shop, plan_name) -> dict:
        """A plan's claims of the last twelve months, this one with them, by month: how many patients, units, free units and the
        payer's amount, less what came back. No patient is named, unless the plan's own tick says the sponsor may see who they
        are: a second file then has a row for each."""
        plan = next(iter(self._list(shop, self.dt("Plan"), ["name", "payer", "name_patients"], [["name", "=", plan_name]])), None)
        if not plan:
            raise ValueError("no such plan")
        year, month = map(int, self.today().split("-")[:2])
        firsts = [datetime.date(year + (month - 1 - i) // 12, (month - 1 - i) % 12 + 1, 1).isoformat() for i in range(REPORT_MONTHS - 1, -2, -1)]

        def read(span):
            return self._list(shop, self.dt("Claim"), ["name", "sale_date", "customer", "member_number", "status", "received", *(f"lines.{f} as l_{f}" for f in REPORT_LINES)],
                              [["plan", "=", plan_name], ["sale_date", ">=", span[0]], ["sale_date", "<", span[1]]])
        with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            rows = [r for some in pool.map(read, zip(firsts, firsts[1:])) for r in some]
        # one that the payer refused, or that was billed to the customer since, is nothing the sponsor owes
        rows = [r for r in rows if r.get("status") not in (K.REJECTED, K.BILLED) or C.D(r.get("received"))]
        found = K.by_month([r | {f: r.get(f"l_{f}") for f in REPORT_LINES} for r in rows])
        if not found:
            return {"text": say("No claim of {plan} in the last {n} months. Press Build claims first.", plan=plan_name, n=REPORT_MONTHS), "level": "warning"}
        months = [f[:7] for f in firsts[:-1]]
        text = K.sponsor_report(found, months)
        name = (self.api.insert(shop["url"], shop["key"], self.dt("Sponsor Report"), {
            "plan": plan_name, "payer": plan.get("payer"), "made_on": self.today(), "csv": text}).get("data") or {}).get("name")
        sent = self.attach(shop, "Sponsor Report", name, f"{name}.csv", text)
        if int(plan.get("name_patients") or 0):
            sent = self.attach(shop, "Sponsor Report", name, f"{name}-patients.csv", K.sponsor_report(found, months, True)) and sent
        return {"text": say("{report} is made: {n} months of {plan}. ", report=name, n=REPORT_MONTHS, plan=plan_name) + (
            say("Open it under Sponsor reports to download its file.") if sent else say("Copy its file from The report (CSV)."))
            + say(" A sale counts once Build claims has made its claim.")}

    @staticmethod
    def unmarked(left, batch) -> str:
        return say("{n} claims of {batch} are not marked sent yet: press Make the claims file again before you send it.", n=left, batch=batch)

    def mark_sent(self, shop, claims, batch, t0) -> int:
        """Each claim of a file marked sent, side by side; how many are left for the next press."""
        def one(c):
            if time.monotonic() - t0 >= PRESS_BY:
                return 1
            try:
                self.save(shop, dict(c, status=K.filed_as(c), batch=batch, submitted_on=self.today()),
                          ("status", "batch", "submitted_on"))
            except ShopUnreadable as e:
                sys.stderr.write(json.dumps({"error": str(e)}) + "\n")
                return 1
            return 0
        with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            return sum(pool.map(one, claims))

    def not_sent(self, shop, payer_name, more=()) -> list:
        """The payer's claims not sent yet, each with its lines, in one read (a row a line): a month is hundreds of claims.
        ``more``: what the payer's own columns show of a claim besides."""
        head, lines = [*K.FILE_HEAD, *more], ["idx", *(f for f in K.LINE_FIELDS if f not in ("units", "free_units")), "payer_back"]       # what the file takes
        rows = self._newest(shop, lambda some: self._list(shop, self.dt("Claim"), [*(f for f in head if f in some), *(f"lines.{f} as l_{f}" for f in lines if f in some)],
                                                          [["payer", "=", payer_name], ["status", "in", [K.READY, K.INCOMPLETE]]]), [*head, *lines])
        out = {}
        for r in sorted(rows, key=lambda r: (str(r.get("creation")), r["name"], r.get("l_idx") or 0)):
            c = out.setdefault(r["name"], {f: r.get(f) for f in head} | {"lines": []})
            if r.get("l_idx"):
                c["lines"].append({f: r[f"l_{f}"] for f in lines if f"l_{f}" in r})
        return list(out.values())

    def booked(self, shop, claims) -> tuple[set, list]:
        """The claims' sales as they stand now: (the claims whose sale is still booked with its payer journal: cancelled
        since, it owes the payer nothing; and each return booked on one that its claim has not counted, as (the claim,
        the return's record type, its name)). Found by the claim's reference, which the sale's payer record and each
        return's carry."""
        stands, back, by_ref = set(), [], {c["claim_ref"]: c for c in claims}
        recs = self._among(shop, RECORD, ["sale_doctype", "sale", DOOR["claim_ref"], DOOR["journal"]], DOOR["claim_ref"], by_ref)
        for doctype in sorted({r["sale_doctype"] for r in recs}):
            mine = {r["sale"]: r for r in recs if r["sale_doctype"] == doctype}
            for d in self._among(shop, doctype, ["name", "docstatus", "is_return"], "name", mine):
                r = mine[d["name"]]
                c = by_ref.get(r[DOOR["claim_ref"]])
                if not c or int(d.get("docstatus") or 0) != 1:
                    continue
                if d["name"] == c.get("sale"):
                    stands |= {c["name"]} if r.get(DOOR["journal"]) else set()
                elif int(d.get("is_return") or 0) and d["name"] not in (c.get("returns") or "").split("\n"):
                    back.append((c["name"], doctype, d["name"]))
        return stands, sorted(back)

    def match(self, shop, remit_name) -> dict:
        """A payer's remittance against its claims, each line counted once however often this is pressed. A claim keeps
        what it counted from each remittance beside its *Received*, in one save (claims.count), so a press cut off half
        way is finished by the next, and a corrected line takes the place of what it counted before: the claim it named
        first is found by its note and loses that alone. The press stops before the Desk stops waiting."""
        t0, claim, remittance = time.monotonic(), self.dt("Claim"), self.dt("Remittance")
        remit = self.remittance(shop, remit_name)
        if not remit:
            raise ValueError("no such remittance")
        rows, per = remit.get("lines") or [], {}
        for r in rows:
            per.setdefault(r.get("claim_ref"), []).append(r)
        # the claims that counted this remittance, in one read (each was saved after the remittance was made)
        held = {c["name"]: K.counted(c)[remit_name] for c in self._list(
            shop, claim, ["name", "returns"], [["returns", "like", f"%{remit_name}: %"],
                                               ["modified", ">=", remit.get("creation")]])
                if remit_name in K.counted(c)}
        # matched before, and no line has moved to another claim since: a rejection its claim does not note is an earlier
        # version's
        before = remit.get("status") in ("Matched", "Partly matched") and not set(held) - set(per)

        def one(ref):
            """(how many of its lines are matched, a word for the clerk), or None when it waits for the next press."""
            mine = per.get(ref) or []
            if mine and held.get(ref) == K.said(mine) and all(r.get("result") for r in mine):
                return len(mine), ""                    # counted, and its lines say so
            if time.monotonic() - t0 >= MATCH_BY - len(rows) / 1000:
                return None
            c = self.claim(shop, ref)
            ours = bool(mine and c) and c.get("payer") == remit.get("payer")
            if not ours and ref not in held:            # an unknown reference, or another payer's claim
                for r in mine:
                    r.update(expected="0", result=say(UNMATCHED))
                return 0, ""
            was, says = dict(c), {"expected": "0", "result": say(UNMATCHED)}
            if ours:
                changed = self.put_right(shop, c, before and K.said(mine) == K.REFUSED, remit_name)
                others = K.paid_by({n: w for n, w in K.counted(c).items() if n != remit_name})
                result = K.count(c, remit_name, mine) or K.standing(c)
                says = {"expected": str(C.D(c["payer_share"]) - others), "result": result}
            else:                                       # a corrected line names it no more
                changed = bool(K.take_back(c, remit_name))
            if any(c.get(k) != was.get(k) for k in WRITTEN):
                self.save(shop, c)
            for r in mine:
                r.update(says)
            return len(mine) if ours else 0, self.told(was, c) if changed or c["status"] == K.BILLED else ""

        def safe(ref):
            """``one``, or None when this claim waits for the next press: no time left, or the store refused its save
            (another person's save came between the read and this one). The others go on."""
            out = None
            try:
                out = one(ref)
            except ShopUnreadable as e:
                sys.stderr.write(json.dumps({"error": str(e)}) + "\n")
            for r in per.get(ref) or [] if out is None and not before else []:
                r["result"] = None
            return out

        # the claims not counted yet first, so every press goes on even where the remittance's own save fails
        refs = sorted([*per, *(ref for ref in held if ref not in per)], key=lambda ref: ref in per and ref in held)
        with ThreadPoolExecutor(max_workers=AT_ONCE, initializer=words.speak, initargs=(words.spoken(),)) as pool:       # each claim is two round trips to the store
            got = list(pool.map(safe, refs))
        matched, notes = sum(g[0] for g in got if g), sorted((g[1] for g in got if g and g[1]), key=lambda w: say(BILLED) not in w)
        left, astray = sum(g is None for g in got), sum(r.get("result") in words.every(UNMATCHED) for r in rows)
        self.api.update(shop["url"], shop["key"], remittance, remit_name, {
            "status": "Matched" if matched == len(rows) and not left else "Partly matched", "lines": K.rows(rows)},
            wait=max(READ_TIMEOUT, SAVE_BY - (time.monotonic() - t0)))
        text = say("{matched} of {n} lines matched.", matched=matched, n=len(rows))
        if left:
            text += say(" 1 claim left: press Match again." if left == 1 else " {n} claims left: press Match again.", n=left)
        if astray:
            text += say(" 1 line names no claim of this payer: correct, save and press Match again." if astray == 1 else
                        " {n} lines name no claim of this payer: correct, save and press Match again.", n=astray)
        for i, w in enumerate(notes):
            if len(text) + len(w) > SAID_MAX:
                text += say(" {n} more claims changed.", n=len(notes) - i)
                break
            text += f" {w}."
        return {"text": text}

    def save(self, shop, c, fields=WRITTEN) -> None:
        """A claim's figures, worked out from the copy read: the store refuses them when the claim was saved since."""
        self.api.update(shop["url"], shop["key"], self.dt("Claim"), c["name"],
                        {k: c.get(k) for k in fields} | {"modified": c.get("modified")})

    def put_right(self, shop, c, unnoted, but=None) -> bool:
        """Before a claim's *Received* is used: what an earlier version counted, and kept no note of, is noted once
        (``unnoted``: a rejection too), and what a remittance deleted since had paid is taken off. True when that changed
        the claim. ``but`` is the remittance being matched."""
        was = (C.D(c.get("received")), c["status"])
        if was[0] != K.paid_by(K.counted(c)) or unnoted and not K.counted(c):
            K.recount(c, self.seen(shop, c["name"]))
        for name in self.deleted(shop, [n for n in K.counted(c) if n != but]):
            K.take_back(c, name)
        return was != (C.D(c.get("received")), c["status"])

    @staticmethod
    def told(was, c) -> str:
        """A claim that was put right, in words; nothing when it ends as it was."""
        moved = [say("{what} was {had}, now {now}", what=say(word), had=K.money(had), now=K.money(now)) for word, had, now in (
            (word, C.D(was.get(f)), C.D(c.get(f))) for word, f in (("the payer's share", "payer_share"), ("Received", "received")))
            if had != now]
        if not moved and was["status"] == c["status"]:
            return ""
        text = f"{K.file_ref(c)}: {say(' and ').join(moved)}" if moved else say("{claim} is {status}", claim=K.file_ref(c), status=say(c["status"]))
        return text + (say(BILLED) if c["status"] == K.BILLED else "")

    def seen(self, shop, ref) -> dict:
        """The matched remittances that name a claim, {remittance: its lines for the claim}: what an earlier version
        counted on it, once or more."""
        line = self.dt("Remittance Line")
        names = {r["name"] for r in self._list(shop, self.dt("Remittance"), ["name"], [
            [line, "claim_ref", "=", ref], ["status", "!=", "Open"]])}
        out = {}
        for r in filter(None, (self.remittance(shop, n) for n in sorted(names))):
            mine = [l for l in r.get("lines") or [] if l.get("claim_ref") == ref and l.get("result")
                    and l["result"] not in words.every(UNMATCHED)]
            if mine:
                out[r["name"]] = mine
        return out

    def deleted(self, shop, names) -> list:
        """Of the remittances a claim has counted, those the clerk has deleted since (and keyed again, as a rule)."""
        if not names:
            return []
        have = {r["name"] for r in self._list(shop, self.dt("Remittance"), ["name"], [["name", "in", names]])}
        return [n for n in names if n not in have]

    def not_matched(self, shop, c) -> list:
        """The remittances whose lines for this claim, as they stand now, are not what the claim has counted from them:
        a line corrected, added or taken out since the last **Match**."""
        line, now = self.dt("Remittance Line"), {}
        for r in self._list(shop, self.dt("Remittance"), ["name", "payer", "lines.paid as paid", "lines.rejected as rejected"],
                            [[line, "claim_ref", "=", c["name"]]]):
            if r.get("payer") == c.get("payer"):            # another payer's remittance is never counted
                now.setdefault(r["name"], []).append(r)
        have = K.counted(c)
        return sorted(n for n in {*now, *have} if (K.said(now[n]) if n in now else None) != have.get(n))

    def as_it_stands(self, shop, c, billing: bool) -> dict | None:
        """The check before a claim is billed or settled: never from a payment counted twice or taken off since, a
        remittance line saved and not matched, or a sale whose goods came back since the last *Build claims*. None when
        all of it is right; else nothing is done, what can be put right on the claim is, and the answer says what to do."""
        was = dict(c)
        for _, doctype, name in self.booked(shop, [c])[1]:
            self.handle_sale(shop, doctype, name, {c.get("payer"): None})
            c.update(self.claim(shop, c["name"]))
        if self.put_right(shop, c, c["status"] == K.REJECTED):
            self.save(shop, c)
        said = self.told(was, c)
        if said:
            return {"text": say("Nothing was billed: {why}. Check the claim, then press again if it is still to bill." if billing else
                                "Nothing was settled: {why}. Check the claim, then press again if it is still to settle.", why=said), "level": "warning"}
        late = self.not_matched(shop, c)
        if late:
            return {"text": say("Nothing was billed: {remittance} has a line for this claim that is not matched as it stands now. Open "
                                "{remittance}, press Match, then press again if it is still to bill." if billing else
                                "Nothing was settled: {remittance} has a line for this claim that is not matched as it stands now. Open "
                                "{remittance}, press Match, then press again if it is still to settle.", remittance=late[0]), "level": "warning"}
        return None

    def move_claim(self, shop, claim_name, to) -> dict:
        """The clerk's two moves (a claim's status is never typed): Ready once complete (a rejected one corrected goes
        again as Resubmitted), or a short-paid claim settled as it stands."""
        c = self.claim(shop, claim_name)
        if not c:
            raise ValueError("no such claim")
        wrong = self.as_it_stands(shop, c, billing=False) if to == K.PAID else None
        if wrong:
            return wrong
        if to == K.PAID and c["status"] != K.SHORT:
            return {"text": say("Only a short-paid claim is settled as it stands."), "level": "warning"}
        payer = self.payer(shop, c.get("payer")) or {}
        try:
            K.move(c, to, payer=payer)
        except ValueError as e:
            return {"text": str(e), "level": "warning"}
        self.api.update(shop["url"], shop["key"], self.dt("Claim"), c["name"],
                        {k: c.get(k) for k in ("status", "resubmissions", "incomplete_reason")} |
                        ({"incomplete_reason": ""} if to == K.READY else {}))
        return {"text": say("{claim} is {status}", claim=K.file_ref(c), status=say(c["status"])) + "."}

    def bill_back(self, shop, claim_name) -> dict:
        """What the payer did not pay, owed by the customer again (FR-K4-05): the door books it, then the claim says so."""
        c = self.claim(shop, claim_name)
        if not c:
            raise ValueError("no such claim")
        wrong = self.as_it_stands(shop, c, billing=True)
        if wrong:
            return wrong
        try:
            K.move(c, K.BILLED)                             # refuses a claim the flow does not allow, or nothing due
        except ValueError as e:
            return {"text": str(e), "level": "warning"}
        got = self.api.bill_back(shop["url"], shop["key"], {"sale": c.get("sale"), "claim_ref": c["claim_ref"],
                                                           "amount": c["billed_back"], "reason": say("claim not paid")})
        if got is None:
            return {"text": say("Your POS app has no payer door yet: nothing was billed."), "level": "warning"}
        if got.get("refused"):                              # the door's own words: e.g. bill it back after the day's close
            return {"text": say("Nothing was billed: {why}", why=got["refused"]), "level": "warning"}
        if not got.get("journal"):                          # the door names the journal it booked, or nothing was
            return {"text": say("The payer door booked nothing: the claim is unchanged."), "level": "warning"}
        self.api.update(shop["url"], shop["key"], self.dt("Claim"), c["name"],
                        {"status": c["status"], "billed_back": c["billed_back"]})
        return {"text": say("{amount} is owed by the customer again, on their own sale.", amount=K.money(c["billed_back"]))}

    # ── the calls ────────────────────────────────────────────────────────────

    def readable(self, shop, point: str):
        """Raises unless a call of ``point`` could be answered now: the record types it reads, asked for a record that is not there."""
        if shop is None:
            raise KeyRefused("the shop has not handed over its integration user's key")
        kinds = [RECORD, *sorted(set(SALES.values())), *(self.dt(x) for x in ("Payer", "Member")), *(
            [self.dt("Plan"), self.dt("Formulary"), "Customer", "Item Price", "Price List"] if point == "payer" else
            [self.dt("Claim"), self.dt("Claim Batch"), self.dt("Remittance")])]
        with ThreadPoolExecutor(max_workers=len(kinds) + 1) as pool:
            item = pool.submit(self._list, shop, "Item", ["name", "stock_uom"], limit=1) if point == "payer" else None      # any one: without the right it comes back with no unit
            list(pool.map(lambda kind: self._list(shop, kind, ["name"], [["name", "=", "-"]]), kinds))
            if item:
                item.result()

    def answer(self, path, headers, raw) -> tuple[int, dict]:
        if path not in ROUTES:
            return 404, {"error": "not found"}
        route_key, point = ROUTES[path]
        try:
            secrets, shop = self.caller(route_key, headers)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}
        if testcall.is_test(headers):               # checked as a real call; nothing is done, only whether it could be
            return testcall.answer(route_key, lambda: self.readable(shop, point), KeyRefused)
        try:
            body = json.loads(raw)
            words.listen(body)
            if not isinstance(body, dict):
                raise ValueError("not an object")
            if point == "desk_action":
                ctx = body.get("context") if body.get("point") == "desk_action/1" else None
                recs = (ctx or {}).get("records")
                if not isinstance(recs, list) or not recs or not isinstance(recs[0], dict):
                    raise ValueError("no records")
            else:
                ctx = body.get("context") if body.get("point") == C.CONTRACT else None
                if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("point") != "payer" or \
                        ctx.get("call") not in ("covers", "coverage"):
                    raise ValueError("not a payer/1 call")
        except ValueError as e:
            return 400, {"error": str(e)}
        if shop is None:
            return (200, _message(say("No key from this shop has reached this app yet. Check that the app's user has its key and, if the site could not reach the app, or a key was lost or changed, press Connect again."), "warning")) \
                if point == "desk_action" else (503, {"error": "not set up"})
        try:
            self.local.t0 = time.monotonic() if point == "payer" else None
            if point == "payer":
                with ThreadPoolExecutor(max_workers=1) as pool:         # beside the answer's own reads: a sale never waits for it alone
                    words.speak(pool.submit(self.language, shop).result)
                    return 200, (self.covers(shop, ctx) if ctx["call"] == "covers" else self.coverage(shop, ctx))
            name = recs[0].get("name") or ""
            if route_key == "claims":
                return 200, _message(self.build_claims(shop)["text"])
            if route_key == "file":
                return 200, _message(self.make_file(shop, name)["text"])
            if route_key in ("ready", "settle"):
                out = self.move_claim(shop, name, K.READY if route_key == "ready" else K.PAID)
                return 200, _message(out["text"], out.get("level", "info"))
            if route_key == "report":
                out = self.sponsor_report(shop, name)
                return 200, _message(out["text"], out.get("level", "info"))
            if route_key == "billback":
                out = self.bill_back(shop, name)
                return 200, _message(out["text"], out.get("level", "info"))
            return 200, _message(self.match(shop, name)["text"])
        except ValueError as e:
            return 400, {"error": str(e)}
        except ShopUnreadable as e:
            print(json.dumps({"error": str(e)}), file=sys.stderr, flush=True)   # why the shop was not read: a status or a network reason, never a record
            return 503, {"error": "the shop cannot be read"}

    def handle(self, method, path, headers, raw) -> tuple[int, dict]:
        if method == "GET":
            return (200, {"status": "ok"}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        return self.answer(path, headers, raw)


def _log(log, rid, path, code, t0):
    """One line per call: never the body, a member number, a secret or a signature."""
    log.write(json.dumps({"request": rid, "route": path[:40], "status": code,
                          "ms": int((time.monotonic() - t0) * 1000)}) + "\n")
    log.flush()


def make_server(svc: Service, port: int, log=sys.stdout):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _send(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            t0, rid, code = time.monotonic(), (self.headers.get("X-iVendNext-Request-Id") or "-")[:40], 500
            try:
                n = int(self.headers.get("Content-Length") or 0)
                code, out = svc.handle("POST", self.path, self.headers, self.rfile.read(n))
                return self._send(code, out)
            finally:
                _log(log, rid, self.path, code, t0)

        def do_GET(self):
            self._send(*svc.handle("GET", self.path, self.headers, b""))

        def log_message(self, fmt, *args):
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def handle(svc: Service, method, path, headers, raw):
    t0 = time.monotonic()
    code, out = svc.handle(method, path, headers, raw)
    _log(sys.stdout, (headers.get("X-iVendNext-Request-Id") or "-")[:40], path, code, t0)
    return code, out


lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle, lambda svc, name, seconds: svc.run(seconds))


def env_file(path):
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    args = [a for a in sys.argv[1:] if a != "--pass"]
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    # a server updated before its store has no secret for the newest button: that button is refused, and the payer still answers
    one = [f"IVN_SECRET_{k.upper()}" for k in NOW if k != "report"] + ["IVN_SHOP_URL", "IVN_SHOP_KEY"]
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in one)):
        raise SystemExit("set " + ", ".join(one) + " (one shop), or IVN_LIBRARY_APP with a store (many shops)")
    if "--pass" in sys.argv:
        Service(conf).run()
        return
    srv = make_server(Service(conf), int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1]}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
