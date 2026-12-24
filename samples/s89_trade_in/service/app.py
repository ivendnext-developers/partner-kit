#!/usr/bin/env python3
"""S89 — *Trade-in*: the service behind the till's **Trade-in** key (standard library only).

    GET  /trd/                       the page (the till opens it as a sheet over the sale, with #ctx=<payload>.<signature>)
    GET  /trd/page.js · page.css · ivn-kit.css · ivn-kit.js
    POST /trd/api/open    {"ctx"}                                            → {"state": "open", "at"}
    POST /trd/api/scan    {"ctx", "at", "serial"}                            → the model or models and their values, or this store's own trade-in
    POST /trd/api/take    {"ctx", "at", "serial", "row", "grade", "value"}   → a new trade-in, taken in or waiting for a manager
    POST /trd/api/look    {"ctx", "at", "trade"}                             → where it is; an approved one is taken in now
    POST /trd/api/cancel  {"ctx", "at", "trade"}                             → given up at the counter
    POST /trd/setup       the retailer's signed press of *Check setup* (``desk_action/1``)
    GET  /health          200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)
    a schedule ``pass`` (every minute): finishes what a call left half done, takes up **Undo**, clears the day before's

**Who starts a take-in.** Only a cashier's page: the device is in their hand whenever stock and credit are made for it. The
pass never starts one; it only finishes one whose stock receipt is booked.

**One winner.** A caller claims a trade-in by two writes: its step's name on the record as it was read (``modified`` goes
with it, so a second writer is refused), then the workflow's own step, which the site gives to one caller. The one that
holds the claim then makes, in this order and each looked for first: the stock receipt, the card's number on the trade-in,
the card, its balance. ⛔ No card is made before the receipt is read as booked.

**What it reads,** as the app's own user, is in the README, each record by named fields. ⛔ No customer is read.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the app's user), IVN_PAGE_SECRET and IVN_SETUP_SECRET (handed
    back at install as pp_trd:sub:page and pp_trd:sub:setup), PORT
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP, TRD_PREFIX, and the shops store's own settings

    python3 service/app.py service/.env.local            # the web server
    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it

The door (``Tenant``) and the page's files are S86's (``samples/s86_compare_items/service/app.py``), the pass and its claims
S83's (``samples/s83_tip_sharing/service/app.py``), kit ``main`` b821af05, 2026-12-24: a defect here is a defect there; report
it on the kit's issues (``feedback/README.md``).
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402
import trd  # noqa: E402

PAGE, SUB, SETUP = "/trd", "page", "setup"        # SUB and SETUP: extension_subscriptions[].key
# the page runs in the till's frame: its own files and its own service, nothing else
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'none'; base-uri 'none'; form-action 'none'; "
       "frame-ancestors https: http://localhost:* http://*.localhost:*")
STATIC = {"": ("page.html", "text/html; charset=utf-8"), "page.js": ("page.js", "text/javascript; charset=utf-8"),
          "page.css": ("page.css", "text/css; charset=utf-8"),
          "ivn-kit.css": ("ivn-kit.css", "text/css; charset=utf-8"),     # the kit's own files, copied beside the page
          "ivn-kit.js": ("ivn-kit.js", "text/javascript; charset=utf-8")}  # and pinned (kit/design/README.md §1)
API = ("open", "scan", "take", "look", "cancel")
STEP = "ivendnext_mpos.api.v1.apply_workflow"
CARD_STATUS = "ivendnext_mpos.api.v1.get_gift_card_status"
SUBMIT = "/api/method/ivendnext_mpos.api.page.submit"
GIFT = "Gift Certificate"             # the type of a gift card payment method
READ_S, SAVE_S = 6.0, 20.0
READERS = 8
NAMES_BYTES = 2000                    # of names in one read: a site refuses a request line over 4,094 bytes
BODY_MAX = 96 * 1024
RETURN_DAYS = "last 7 days"           # the days of returns read once a day: a week, so an outage misses none
STALE_KIND = "TimestampMismatchError"
TAKEN_KINDS = ("UniqueValidationError", "DuplicateEntryError")
NO_STEP = ("WorkflowTransitionError", "WorkflowPermissionError", "WorkflowStateError")
FIELDS = ["name", "store", "serial", "item", "stock_item", "own_item", "grade", "list_value", "agreed_value", "currency", "location", "needs_manager", "workflow_state", "finished_as",
          "cancelled", "approved_by", "stock_receipt", "card_number", "sale_ref", "open_serial", "touched", "problem", "creation", "modified", "modified_by"]
ITEM = ["name", "item_name", "disabled", "end_of_life", "is_stock_item", "has_serial_no", "valuation_method", "use_serial_no_wise_valuation"]
CARD_ITEM = ["name", "item_name", "disabled", "custom_is_gift_card", "custom_allow_multiple_redemptions", "custom_expiry_days", "custom_recharge", "custom_cashback", "custom_use_as_store_credit"]

NOT_CONNECTED = "Trade-in is not set up yet: no key from this site has reached the app. Ask whoever looks after iVendNext to press Connect again on the app."
NOT_SET_UP = "Trade-in isn't set up at this store. Ask your manager to run Check setup."
REFUSED = "The app may not read or write what it needs. Ask whoever looks after iVendNext to check the app's user."
LATE = "This page has been open for a while. Close it, press Trade-in again and scan the same device: it goes on where it was."
UNKNOWN = "Close this page and press Trade-in again. If this stays, ask whoever looks after iVendNext to check the app."
UNREACHABLE = "Trade-in can't be taken in right now. Try again in a minute."
BAD_SERIAL = "Scan or type one device's number: letters and digits, at least three."
NOT_LISTED = "This model is not on your trade-in price list. Ask the buying team, or hand the device back."
NO_MODELS = "No model on your trade-in price list can be taken in. Ask the buying team."
OTHER_STORE = "Another store has started a trade-in for this device. Ask a manager at that store to drop it."
IN_STOCK = "Your stock shows this device in {0}. Check the number, or ask a manager."
BEING_UNDONE = "The trade-in of this device is being undone. Scan it again in a minute."
BEING_CANCELLED = "The earlier trade-in for this device is being cancelled. Scan it again in a minute."
STUCK_CANCELLED = "The earlier trade-in for this device is still at {0}. Ask a manager to drop it."
NO_GRADE = "This condition has no value on the price list any more. Scan the device again."
BAD_VALUE = "Type a value above 0{0}."
HAND_BACK = "Not approved. Hand the device back."
CANCELLED = "Cancelled. Hand the device back."
NOT_FINISHED = "The last try did not finish, so nothing was taken in. Scan the device again."
NOT_BOOKED = "The stock receipt was not booked."
TRY_OR_BACK = "Not taken in: {0} Scan the device again, or hand it back."
TWO_COMPANIES = "Stores of {0} name a Trade-in location. A credit can be spent at every store, so keep trade-ins to the stores of one company."
USED = "A sale has used this credit."
MOVED = "The device is no longer in the trade-in location."
RACED = "A sale used this credit while it was being undone. Check the card's balance with the customer."
MISSING_NOTHING = "Nothing is missing."


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # its error type (exc_type)
        self.words = words          # what it would have shown a person

    @property
    def said_no(self) -> bool:
        """The site answered and refused, so nothing was saved. Anything else leaves the outcome unknown."""
        return self.code is not None and 400 <= self.code < 500


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _refusal(e: urllib.error.HTTPError) -> tuple[str, str]:
    """(the error's type, the site's own words) of a refusal."""
    try:
        body = json.loads(e.read(256 * 1024) or b"{}")
        kind = body.get("exc_type")
        said = [json.loads(m) if isinstance(m, str) else m for m in json.loads(body.get("_server_messages") or "[]")]
    except (OSError, ValueError, http.client.HTTPException, AttributeError, TypeError):
        return "", ""
    text = next((str(m.get("message") or "") for m in reversed(said) if isinstance(m, dict)), "")
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", text)).strip()
    return (kind if isinstance(kind, str) and kind.isidentifier() else ""), text[:300]


class Tenant:
    """The service's only door into iVendNext, as the app's own user (token key:secret): the record API and the POS app's v1
    names."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _open(self, method: str, url: str, body: bytes | None, what: str, timeout: float | None = None, more: dict | None = None):
        head = {"Accept": "application/json", "Content-Type": "application/json", **(more or {"Authorization": self._auth})}
        req = urllib.request.Request(url, data=body, method=method, headers=head)
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind, words = _refusal(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code} {kind}".strip(), e.code, kind, words) from None
        except (OSError, ValueError, http.client.HTTPException) as e:
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict, timeout: float | None = None):
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v for k, v in query.items()})
        what = path.split("/")[0]
        try:
            data = self._open(method, url, json.dumps(body).encode() if body is not None else None, what, timeout)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {what} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        return self._data("GET", f"{doctype}/{name}")

    def rows(self, doctype: str, fields: list, filters: list, limit: int = 0, order_by: str = "", timeout: float | None = None) -> list:
        q = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            q["order_by"] = order_by
        return [r for r in self._data("GET", doctype, query=q, kind=list, timeout=timeout) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body, timeout=SAVE_S)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=SAVE_S)

    def method(self, name: str, body: dict):
        """A whitelisted name (``ivendnext_mpos.api.v1.<name>``), POSTed: its ``message``."""
        got = self._open("POST", f"{self.base}/api/method/{name}", json.dumps(body).encode(), name.rsplit(".", 1)[-1], SAVE_S)
        return got.get("message") if isinstance(got, dict) else None

    def answer(self, body: bytes, timestamp: str, signature: str) -> None:
        """The page's one answer to the till: the signature is the caller's proof, no key is sent."""
        self._open("POST", self.base + SUBMIT, body, "answer", more={"X-iVendNext-Timestamp": timestamp, "X-iVendNext-Signature": signature})


def tenant_of(url: str, key: str) -> Tenant:
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def user_key(record: dict | None) -> str | None:
    secrets = (record or {}).get("secrets") or {}
    users = sorted(k for k in secrets if k.startswith("user:"))
    return secrets[users[0]] if users else None


def _host(url: str) -> str:
    return (urllib.parse.urlsplit(url).netloc or "").lower()


class _Answer(Exception):
    """What the page shows instead of going on."""

    def __init__(self, state: str, why: str, **more):
        super().__init__(why)
        self.body = {"state": state, "why": why, **more}


class Lost(Exception):
    """Another caller changed the trade-in first: read it again and show where it is."""


def chunks(values: list, size: int = NAMES_BYTES) -> list:
    """``values`` cut into lists whose names come to at most ``size`` bytes in an address."""
    out, room = [], 0
    for v in values:
        n = len(urllib.parse.quote(json.dumps(v))) + 6
        if not out or n > room:
            out.append([])
            room = size
        out[-1].append(v)
        room -= n
    return out


def together(*calls) -> list:
    """The calls' answers, asked for side by side; the first failure is raised."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(READERS, len(calls)))) as pool:
        return list(pool.map(lambda f: f(), calls))


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("TRD_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but TRD_PREFIX is not (IVENDNEXT TRD for the App library's app)")
        trd.use_prefix(prefix or "PP TRD")
        self.tenants, self.now, self.flagged_on = tenants, now, {}
        if self.app:
            self.store = store or shops.open_store(conf)
        else:
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_PAGE_SECRET", "IVN_SETUP_SECRET"])
            self.site, self.url = _host(one["IVN_SHOP_URL"]), one["IVN_SHOP_URL"].rstrip("/")
            self.secrets = {SUB: one["IVN_PAGE_SECRET"], SETUP: one["IVN_SETUP_SECRET"]}
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    # ── which retailer ──
    def retailer(self, site, sub: str = SUB, store=None) -> tuple[list[bytes], object | None]:
        """(the secrets a call may be signed with, newest first; the retailer's door, None until its user's key was handed
        over). A site the service does not know has no secrets."""
        if not self.app:                                  # ⛔ an unset secret signs nothing: never an empty key
            return ([self.secrets[sub].encode()] if self.secrets[sub] else [], self.tenant) if site == self.site else ([], None)
        site = shops.site_of(site) if site else None
        record = (store or self.store).get(site) if site else None
        key = user_key(record)
        return shops.secrets_for(record, f"{self.app}:sub:{sub}"), self.tenants(record["url"], key) if key else None

    def _at(self, ctx, site: str):
        secrets, door = self.retailer(site)
        late = False
        for secret in secrets:
            payload, why = trd.read_context(ctx, secret.decode(), self.now())
            if payload:
                return (site, door, payload, secret.decode()), False
            late = late or why == "late"
        return None, late

    def opened(self, body: dict):
        """(site, door, the context's payload, its secret) of a page's call, its signature and its time checked."""
        ctx, first = body.get("ctx"), body.get("at")
        found, late = self._at(ctx, first) if isinstance(first, str) and first else (None, False)
        if not found and not late:
            for site in self.store.sites() if self.app else [self.site]:
                found, old = self._at(ctx, site)
                late = late or old
                if found or old:                          # an old context names its site as surely as a new one
                    break
        if not found:
            raise _Answer("late", LATE) if late else _Answer("unknown", UNKNOWN)
        sale = found[2].get("sale")
        if not isinstance(sale, dict) or not all(isinstance(sale.get(k), str) and sale[k] for k in ("store", "pos_profile", "company", "sale_ref")):
            raise _Answer("unknown", UNKNOWN)
        if found[1] is None:
            raise _Answer("no", NOT_CONNECTED)
        return found

    # ── what a take-in needs, read again at every scan and every press ──
    @staticmethod
    def methods(door) -> list[dict]:
        return door.rows("Mode of Payment", ["name", "accounts.company as company", "accounts.default_account as account"], [["type", "=", GIFT], ["enabled", "=", 1]])

    @staticmethod
    def offered(door, profile: dict) -> set:
        """The payment methods a till offers: its Payment Template's where its POS Profile names one, else its own rows."""
        if profile.get("custom_payment_template"):
            got = door.rows("Payment Template", ["name", "payment_details.mode_of_payment as method"], [["name", "=", profile["custom_payment_template"]]])
        else:
            got = door.rows("POS Profile", ["name", "payments.mode_of_payment as method"], [["name", "=", profile["name"]]])
        return {r.get("method") for r in got}

    @staticmethod
    def one(door, doctype: str, name, fields: list) -> dict | None:
        got = door.rows(doctype, fields, [["name", "=", name]], limit=1) if name else []
        return got[0] if got else None

    def setup(self, door, store: str, profile: str, company: str) -> dict:
        """The store's setup, whole, or the one line the cashier reads. *Check setup* names which of these it is."""
        settings, shop, till, firm, methods, stock = together(
            lambda: door.doc(trd.SETTINGS, trd.THE_ONE), lambda: self.one(door, "Warehouse", store, ["name", "company", trd.LOCATION, trd.LIMIT]),
            lambda: self.one(door, "POS Profile", profile, ["name", "custom_payment_template"]),
            lambda: self.one(door, "Company", company, ["name", "default_currency", "enable_perpetual_inventory"]),
            lambda: self.methods(door), lambda: door.doc("Stock Settings", "Stock Settings"))
        if not shop or not till or not firm:
            raise _Answer("no", NOT_SET_UP)
        place = shop.get(trd.LOCATION)
        account, wrong = trd.account_of(methods, company)
        item, location, sells, book, offered = together(
            lambda: self.one(door, "Item", settings.get("card_item"), CARD_ITEM),
            lambda: self.one(door, "Warehouse", place, ["name", "company", "is_group", "disabled"]),
            lambda: door.rows("POS Profile", ["warehouse"], [["warehouse", "=", place], ["disabled", "=", 0]], limit=1) if place else [],
            lambda: self.one(door, "Account", account, ["name", "account_type", "is_group", "disabled"]), lambda: self.offered(door, till))
        why = self.common_problems(settings, item, stock) or wrong or self.books_problem(firm, book)
        why = why or trd.location_problem(shop, location, {r["warehouse"] for r in sells})
        if not why and not offered & {m["name"] for m in methods}:
            why = "its till offers no gift card payment"
        if why:                                           # which it is, *Check setup* says on the retailer's own site
            raise _Answer("no", NOT_SET_UP)
        return {"card_item": item["name"], "location": place, "limit": shop.get(trd.LIMIT), "account": account, "currency": firm.get("default_currency") or "", "company": company, "store": store}

    @staticmethod
    def common_problems(settings: dict, item: dict | None, stock: dict) -> str:
        if not int(trd.number(settings.get("enabled"))):
            return "Trade-in is switched off in Trade-in settings."
        if not int(trd.number(stock.get("allow_existing_serial_no"))):
            return "In Stock Settings, tick Allow existing Serial No to be Manufactured/Received again."
        return trd.card_item_problem(item)

    @staticmethod
    def books_problem(firm: dict, book: dict | None) -> str:
        if not int(trd.number(firm.get("enable_perpetual_inventory"))):
            return f"Switch perpetual inventory on for {firm['name']}: without it a trade-in's stock is not in the accounts."
        if not book or book.get("disabled") or book.get("is_group") or book.get("account_type") == "Stock":
            return f"The gift card payment methods of {firm['name']} need a liability account, not {(book or {}).get('name') or 'one that is gone'}."
        return ""

    # ── the device ──
    @staticmethod
    def items(door, names, fields: list) -> dict:
        names = sorted({n for n in names if n})
        return {r["name"]: r for part in together(*(lambda c=c: door.rows("Item", fields, [["name", "in", c]]) for c in chunks(names))) for r in part} if names else {}

    def models(self, door, known: str = "") -> list[dict]:
        """The price rows a device may be taken in on: for one iVendNext knows (``known``, its item) the rows of that item, or,
        for a used phone sold before under its *Enters stock as* item, the rows that lead there; else every row."""
        fields = ["name", "item", "stock_item", *(f for f, _, _ in trd.GRADES)]
        on = ["enabled", "=", 1]
        if known:
            rows = door.rows(trd.PRICE, fields, [on, ["item", "=", known]]) or door.rows(trd.PRICE, fields, [on, ["stock_item", "=", known]])
        else:
            rows = door.rows(trd.PRICE, fields, [on])
        rows = [dict(r, stock_item=known or r.get("stock_item")) for r in rows if trd.grades(r)]
        items = self.items(door, [n for r in rows for n in (r["item"], r["stock_item"])], ITEM)
        today = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date().isoformat()
        out = []
        for r in rows:
            why = trd.model_problem(items.get(r["stock_item"]), today)
            out.append(dict(r, model=(items.get(r["item"]) or {}).get("item_name") or r["item"], why=why, stock_name=(items.get(r["stock_item"]) or {}).get("item_name") or r["stock_item"]))
        return sorted(out, key=lambda r: str(r["model"]).lower())

    def mine(self, door, serial: str, store: str) -> dict | None:
        """This store's own trade-in of the device: one still open, or one taken in today. ⛔ Another store's open one stops here."""
        found, today = together(
            lambda: door.rows(trd.TRADE, FIELDS, [["serial", "=", serial]], limit=20, order_by="creation desc"),
            lambda: {r["name"] for r in door.rows(trd.TRADE, ["name"], [["serial", "=", serial], ["finished_as", "=", trd.TAKEN], ["creation", "Timespan", "today"]])})
        for t in found:
            if t.get("finished_as") and t.get("open_serial"):           # a manager's Drop leaves it: the next trade-in may start now
                self.quiet(lambda t=t: door.update(trd.TRADE, t["name"], {"open_serial": None, "modified": t["modified"]}))
        for t in found:
            if not t.get("finished_as"):
                if t.get("store") != store:
                    raise _Answer("no", OTHER_STORE)
                return t
        return next((t for t in found if t["name"] in today and t.get("store") == store), None)

    def first_look(self, door, sale: dict, serial: str) -> list:
        """What every scan and every press reads first: the store's setup, its own trade-in of the device, the serial's record."""
        return together(lambda: self.setup(door, sale["store"], sale["pos_profile"], sale["company"]), lambda: self.mine(door, serial, sale["store"]),
                        lambda: self.one(door, "Serial No", serial, ["name", "item_code", "warehouse"]))

    def device(self, door, known: dict | None) -> tuple[list[dict], bool]:
        """(the price rows it may be taken in on, whether iVendNext knows it), or the refusal in words."""
        if known and known.get("warehouse"):
            raise _Answer("no", IN_STOCK.format(known["warehouse"]))
        rows = self.models(door, (known or {}).get("item_code") or "")
        good = [r for r in rows if not r["why"]]
        if not good:
            raise _Answer("no", f"{rows[0]['stock_name']} {rows[0]['why']}." if known and rows else NOT_LISTED if known else NO_MODELS)
        return good, bool(known)

    @staticmethod
    def quiet(f) -> None:
        try:
            f()
        except TenantError as e:
            if e.kind != STALE_KIND:
                print(json.dumps({"left_for_the_pass": str(e)[:200]}), flush=True)

    # ── the page's calls ──
    def scan(self, door, sale: dict, body: dict, now_on: tuple) -> dict:
        serial = trd.serial_of(body.get("serial"))
        if not serial:
            raise _Answer("no", BAD_SERIAL)
        setup, mine, known = self.first_look(door, sale, serial)
        if mine:
            return self.go_on(door, sale, mine, now_on, setup)
        rows, known = self.device(door, known)
        return {"state": "value", "serial": serial, "known": known, "currency": setup["currency"], "decimals": trd.decimals(setup["currency"]),
                "models": [{"row": r["name"], "model": r["model"], "grades": trd.grades(r)} for r in rows]}

    def take(self, door, sale: dict, body: dict, now_on: tuple) -> dict:
        serial = trd.serial_of(body.get("serial"))
        if not serial:
            raise _Answer("no", BAD_SERIAL)
        setup, mine, known = self.first_look(door, sale, serial)
        if mine:                                          # a second press, or the first one's answer was lost
            return self.go_on(door, sale, mine, now_on, setup)
        rows, known = self.device(door, known)
        row = next((r for r in rows if r["name"] == body.get("row")), None)
        on_list = trd.listed(row, body.get("grade")) if row else 0
        if not on_list:
            raise _Answer("no", NO_GRADE)
        agreed, places = trd.value(body.get("value"), setup["currency"]), trd.decimals(setup["currency"])
        if agreed is None:
            raise _Answer("no", BAD_VALUE.format(f", with at most {places} decimals" if places else ", with no decimals"))
        asks = trd.needs_manager(agreed, on_list, setup["limit"])
        try:
            t = door.insert(trd.TRADE, {
                "store": sale["store"], "location": setup["location"], "serial": serial, "open_serial": serial, "item": row["item"], "stock_item": row["stock_item"], "own_item": int(known),
                "grade": body["grade"], "list_value": float(on_list), "agreed_value": float(agreed), "currency": setup["currency"], "needs_manager": int(asks), "customer": sale.get("customer") or None,
                "sale_ref": sale["sale_ref"], "taken_by": sale.get("operator"), "touched": int(self.now()), "checked_move": "Ask a manager" if asks else "Take in"})
        except TenantError as e:
            if e.kind not in TAKEN_KINDS:
                raise
            mine = self.mine(door, serial, sale["store"])        # another press won: its trade-in is the one
            if not mine:
                raise
            return self.shown(door, sale, mine, now_on)
        return self.go_on(door, sale, t, now_on, setup, marked=True)

    def look(self, door, sale: dict, body: dict, now_on: tuple) -> dict:
        t = self.its(door, sale, body)
        if t.get("workflow_state") == trd.named("Approved") and not t.get("finished_as") and not int(trd.number(t.get("cancelled"))):
            return self.go_on(door, sale, t, now_on, self.setup(door, sale["store"], sale["pos_profile"], sale["company"]))
        return self.shown(door, sale, t, now_on)

    def cancel(self, door, sale: dict, body: dict, now_on: tuple) -> dict:
        for _ in range(3):                                # a manager's Approve may land in between: the cashier's word still counts
            t = self.its(door, sale, body)
            state = trd.own(t.get("workflow_state"))
            if t.get("finished_as") or state in ("Taking in", "Undo asked", "Undoing"):
                return self.shown(door, sale, t, now_on)
            try:
                if state in ("Valued", "Waiting for a manager", "Approved"):
                    t = self.move(door, t, "Refuse" if state == "Valued" else "Cancel", cancelled=1, open_serial=None)
                    return {"state": "ended", "why": CANCELLED}
                door.update(trd.TRADE, t["name"], {"cancelled": 1, "modified": t["modified"]})      # a step of the retailer's own: the pass drops it later
                return {"state": "ended", "why": CANCELLED}
            except Lost:
                continue
            except TenantError as e:
                if e.kind != STALE_KIND:
                    raise
        raise _Answer("no", UNREACHABLE)

    def its(self, door, sale: dict, body: dict) -> dict:
        """The trade-in a page names, of the store the SERVER named: a page never sees another store's credit number."""
        t = self.one(door, trd.TRADE, body.get("trade") if isinstance(body.get("trade"), str) else "", FIELDS)
        if not t or t.get("store") != sale["store"]:
            raise _Answer("unknown", UNKNOWN)
        return t

    # ── the take-in ──
    def move(self, door, t: dict, action: str, marked: bool = False, **more) -> dict:
        """One of the service's own steps: its name on the record as it was READ, then the step itself. Of two callers, the site
        takes one write and refuses the other, and gives the step once. ⛔ Never a write of the state."""
        try:
            if not marked:
                t = {**t, **door.update(trd.TRADE, t["name"], {**more, "checked_move": action, "touched": int(self.now()), "modified": t["modified"]})}
            return {**t, **(door.method(STEP, {"doc": {"doctype": trd.TRADE, "name": t["name"]}, "action": trd.named(action)}) or {})}
        except TenantError as e:
            if e.kind == STALE_KIND or e.kind in NO_STEP or (e.said_no and "Workflow" in e.words):
                raise Lost(str(e)) from None
            raise

    def go_on(self, door, sale: dict, t: dict, now_on: tuple, setup: dict, marked: bool = False) -> dict:
        """A cashier's page is open with the device scanned: take the trade-in as far as it goes now."""
        state = trd.own(t.get("workflow_state"))
        if t.get("finished_as") or state not in ("Valued", "Approved") or int(trd.number(t.get("cancelled"))):
            return self.shown(door, sale, t, now_on)
        try:
            # worked out again from the store's limit as it is now; only an Approved one is past a manager
            if state == "Valued" and (int(trd.number(t.get("needs_manager"))) or trd.needs_manager(t["agreed_value"], t["list_value"], setup["limit"])):
                return self.shown(door, sale, self.move(door, t, "Ask a manager", marked), now_on)
            by = {"approved_by": t.get("modified_by")} if state == "Approved" and not t.get("approved_by") else {}
            t = self.move(door, t, "Take in", marked, **by)
        except Lost:
            return self.shown(door, sale, self.its(door, sale, {"trade": t["name"]}), now_on)
        try:
            t = self.finish(door, t, setup)
        except Lost:
            t = self.its(door, sale, {"trade": t["name"]})
        except TenantError as e:                          # the outcome is unknown: the pass finishes it, or says it was not taken in
            print(json.dumps({"left_for_the_pass": str(e)[:200]}), flush=True)
        return self.shown(door, sale, t, now_on)

    def receipt(self, door, t: dict) -> dict | None:
        """The trade-in's own stock receipt, found by its link: booked, or None."""
        got = door.rows("Stock Entry", ["name", "docstatus"], [[trd.LINK, "=", t["name"]], ["docstatus", "=", 1]])
        return got[0] if got else None

    def finish(self, door, t: dict, setup: dict | None = None) -> dict:
        """What the holder of the claim does, each part looked for first, so a run that stopped anywhere is taken up again. The
        agreed value on the trade-in is every figure."""
        name, agreed = t["name"], float(trd.number(t["agreed_value"]))
        booked = None if setup else self.receipt(door, t)      # a page holds a claim it has just taken: there is none yet
        if setup:                                         # ⛔ without a cashier's page (the pass) no receipt is ever made
            try:
                booked = door.insert("Stock Entry", {
                    "stock_entry_type": "Material Receipt", "company": setup["company"], "docstatus": 1, trd.LINK: name,
                    "items": [{"item_code": t["stock_item"], "t_warehouse": t["location"], "qty": 1, "conversion_factor": 1, "basic_rate": agreed, "expense_account": setup["account"],
                               "use_serial_batch_fields": 1, "serial_no": t["serial"]}]})
            except TenantError as e:
                if not e.said_no:
                    raise
                return self.move(door, t, "Refuse", problem=e.words or NOT_BOOKED, open_serial=None)
            if booked.get("docstatus") != 1:              # ⛔ no card before the receipt is read as booked
                raise TenantError("the receipt is not booked yet")
        if not booked:
            return self.move(door, t, "Refuse", problem=NOT_BOOKED, open_serial=None)
        fresh = not t.get("card_number")                  # a number written this moment has no card yet; once written, the card is looked for by it
        if fresh:
            try:
                t = {**t, **door.update(trd.TRADE, name, {"stock_receipt": booked["name"], "card_number": trd.card_number(), "touched": int(self.now()), "modified": t["modified"]})}
            except TenantError as e:
                if e.kind == STALE_KIND:
                    raise Lost(str(e)) from None
                raise
        card = t["card_number"]
        if fresh or not self.one(door, "Gift Card", card, ["name"]):
            item = (setup or {}).get("card_item") or door.doc(trd.SETTINGS, trd.THE_ONE).get("card_item")
            door.insert("Gift Card", {"serial_number": card, "item_code": item, "total": agreed, "balance": 0, "warehouse": t["store"], trd.LINK: name})
        # the card's one opening balance, only on a card that never had one. ⛔ A balance record SETS the balance
        if fresh or not door.rows("Gift Card Balance", ["name"], [["gift_card", "=", card], ["docstatus", "=", 1]], limit=1):
            door.insert("Gift Card Balance", {"gift_card": card, "balance": agreed, "docstatus": 1})
        return self.move(door, t, "Finish", open_serial=None, problem=None)

    # ── what the page shows ──
    def shown(self, door, sale: dict, t: dict, now_on: tuple) -> dict:
        state, ended = trd.own(t.get("workflow_state")), t.get("finished_as")
        more = {"trade": t["name"], "serial": t.get("serial"), "value": str(trd.number(t.get("agreed_value"))), "currency": t.get("currency") or "", "decimals": trd.decimals(t.get("currency"))}
        if ended == trd.TAKEN and state in ("Undo asked", "Undoing"):
            return {"state": "ended", "why": BEING_UNDONE}
        if ended == trd.TAKEN:
            return {"state": "ready", "card": t["card_number"], "on_sale": self.tell_the_till(door, sale, t, now_on), **more}
        if ended == trd.DROPPED:
            return {"state": "ended", "why": CANCELLED if int(trd.number(t.get("cancelled"))) else HAND_BACK}
        if ended:
            return {"state": "ended", "why": CANCELLED if int(trd.number(t.get("cancelled"))) else TRY_OR_BACK.format(t["problem"].rstrip(".") + ".") if t.get("problem") and t["problem"] != NOT_FINISHED else NOT_FINISHED}
        if int(trd.number(t.get("cancelled"))):
            return {"state": "ended", "why": BEING_CANCELLED if state else STUCK_CANCELLED.format(trd.words_of(t.get("workflow_state")))}
        if state in ("Valued", "Taking in"):
            return {"state": "working", **more}
        return {"state": "waiting", "at_step": trd.words_of(t.get("workflow_state")), "own_step": int(not state), **more}

    def tell_the_till(self, door, sale: dict, t: dict, now_on: tuple) -> bool:
        """The page's one answer, server to server: every trade-in of this sale, so a second device keeps the first one's number."""
        payload, secret = now_on
        try:
            others = door.rows(trd.TRADE, ["name", "card_number"], [["sale_ref", "=", sale["sale_ref"]], ["store", "=", sale["store"]], ["finished_as", "=", trd.TAKEN]], order_by="creation asc")
            all_ = [o for o in others if o["name"] != t["name"] and o.get("card_number")] + [t]
            raw = json.dumps({"ctx_nonce": payload["nonce"], "result": {"sale_attributes": trd.on_the_sale(all_)}}, separators=(",", ":")).encode()
            ts = str(int(self.now()))
            door.answer(raw, ts, trd.sign(secret, ts, raw))
            return True
        except TenantError as e:
            if e.kind == "DuplicateEntryError":           # this page has answered already: the first answer stands
                return True
            print(json.dumps({"not_on_the_sale": str(e)[:200]}), flush=True)
            return False

    def page(self, verb: str, raw: bytes) -> dict:
        try:
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return {"state": "unknown", "why": UNKNOWN}
        try:
            site, door, payload, secret = self.opened(body)
            if verb == "open":
                return {"state": "open", "at": site}
            return getattr(self, verb)(door, payload["sale"], body, (payload, secret))
        except _Answer as a:
            return a.body
        except TenantError as e:
            print(json.dumps({"page_failed": verb, "error": str(e)[:200]}), flush=True)      # which call, never a key or a body
            return {"state": "no", "why": REFUSED if e.code in (401, 403) else UNREACHABLE}

    def page_test(self, headers, raw: bytes) -> tuple[int, dict]:
        """The test call to the page's own address, signed like any call to it."""
        secrets, _ = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site)
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(trd.verify(ts, sig, raw, s.decode(), self.now()) for s in secrets):
            return 401, {"error": "the signature does not match"}
        return testcall.answer(SUB)

    # ── Check setup ──
    def check_setup(self, door) -> list[str]:
        """Everything a store's take-in would refuse for, in words that say what to do, store by store."""
        settings, stores, tills, firms, methods, stock, rows = together(
            lambda: door.doc(trd.SETTINGS, trd.THE_ONE), lambda: door.rows("Warehouse", ["name", "company", trd.LOCATION, trd.LIMIT], [[trd.LOCATION, "is", "set"]]),
            lambda: door.rows("POS Profile", ["name", "warehouse", "company", "currency", "custom_payment_template"], [["disabled", "=", 0]]),
            lambda: door.rows("Company", ["name", "default_currency", "enable_perpetual_inventory"], []), lambda: self.methods(door),
            lambda: door.doc("Stock Settings", "Stock Settings"), lambda: door.rows(trd.PRICE, ["name", "item", "stock_item", *(f for f, _, _ in trd.GRADES)], [["enabled", "=", 1]]))
        firms, gift = {f["name"]: f for f in firms}, {m["name"] for m in methods}
        accounts = {c: trd.account_of(methods, c) for c in sorted({s["company"] for s in stores})}
        places, books, items, item, own, templates = together(
            lambda: {r["name"]: r for c in chunks(sorted({s[trd.LOCATION] for s in stores})) for r in door.rows("Warehouse", ["name", "company", "is_group", "disabled"], [["name", "in", c]])},
            lambda: {r["name"]: r for c in chunks(sorted({a for a, _ in accounts.values() if a})) for r in door.rows("Account", ["name", "account_type", "is_group", "disabled"], [["name", "in", c]])},
            lambda: self.items(door, [n for r in rows for n in (r["item"], r["stock_item"])], ITEM), lambda: self.one(door, "Item", settings.get("card_item"), CARD_ITEM),
            lambda: door.rows("POS Profile", ["name", "payments.mode_of_payment as method"], [["disabled", "=", 0]]),
            lambda: door.rows("Payment Template", ["name", "payment_details.mode_of_payment as method"], []))
        out = [w for w in [self.common_problems(settings, item, stock), TWO_COMPANIES.format(" and ".join(accounts)) if len(accounts) > 1 else ""] if w]
        for company, (account, wrong) in accounts.items():
            why = wrong or self.books_problem(firms[company], books.get(account))
            out += [why] if why else []
        sells = {t["warehouse"] for t in tills}
        for s in sorted(stores, key=lambda s: s["name"]):
            why = trd.location_problem(s, places.get(s[trd.LOCATION]), sells)
            out += [f"{s['name']}: {why}."] if why else []
            for t in (t for t in tills if t["warehouse"] == s["name"]):
                its = {r["method"] for r in (templates if t.get("custom_payment_template") else own) if r["name"] == (t.get("custom_payment_template") or t["name"])}
                if not its & gift:
                    out.append(f"{s['name']}: the till {t['name']} offers no gift card payment, so the credit cannot be spent there.")
                if t.get("currency") and t["currency"] != firms[s["company"]].get("default_currency"):
                    out.append(f"{s['name']}: the till {t['name']} sells in {t['currency']}: there a credit buys its figure in {t['currency']}, as every gift card does.")
        today = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date().isoformat()
        name = lambda n: (items.get(n) or {}).get("item_name") or n                              # noqa: E731
        for r in rows:
            why = trd.model_problem(items.get(r["stock_item"]), today)
            if why:
                out.append(f"Trade-in price {name(r['item'])}: {name(r['stock_item'])} {why}.")
            elif not trd.grades(r):
                out.append(f"Trade-in price {name(r['item'])}: no condition has a value.")
            loose = [n for n in dict.fromkeys((r["item"], r["stock_item"])) if int(trd.number((items.get(n) or {}).get("has_serial_no"))) and not int(trd.number(items[n].get("use_serial_no_wise_valuation", 1)))]
            out += [f"{name(n)}: serial-wise valuation is off, so its devices leave stock at the location's average cost." for n in loose]
        if not rows:
            out.append("The trade-in price list is empty.")
        if not stores:
            out.append("No store names a Trade-in location (on the store's Warehouse), so no store takes trade-ins yet.")
        left = len(sells - {s["name"] for s in stores}) if stores else 0
        return list(dict.fromkeys(out)) + ([f"{left} more {'store sells' if left == 1 else 'stores sell'} at a till and {'names' if left == 1 else 'name'} no Trade-in location: no trade-ins there."] if left else [])

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site, SETUP)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(trd.verify(ts, sig, raw, s.decode(), self.now()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):
            return testcall.answer(SETUP)
        try:
            trd.check_press(json.loads(raw))
        except ValueError as e:
            return 400, {"error": str(e)}
        if door is None:
            return 200, trd.message(NOT_CONNECTED, "warning")
        try:
            found = self.check_setup(door)
            stops = [w for w in found if not w.endswith(("no trade-ins there.", "average cost.", "as every gift card does."))]
            door.update(trd.SETTINGS, trd.THE_ONE, {"missing": "\n".join(found) or MISSING_NOTHING})
        except TenantError as e:
            print(json.dumps({"press_failed": str(e)[:200]}), flush=True)
            return (200, trd.message(REFUSED, "warning")) if e.code in (401, 403) else (502, {"error": str(e)})
        if stops:
            return 200, trd.message(f"{len(stops)} {'thing' if len(stops) == 1 else 'things'} to put right: read What is missing.", "warning")
        return 200, trd.message("Trade-in is ready." + (" Read What is missing for what else to know." if found else ""), "success")

    # ── the scheduled pass ──
    def pass_site(self, door, site: str, once=None) -> dict:
        out = {"finished": 0, "refused": 0, "dropped": 0, "undone": 0, "kept": 0, "flagged": 0, "failed": 0}
        open_, undo = together(lambda: door.rows(trd.TRADE, FIELDS, [["finished_as", "is", "not set"]]),
                               lambda: door.rows(trd.TRADE, FIELDS, [["workflow_state", "in", [trd.named("Undo asked"), trd.named("Undoing")]]]))
        parked = [t for t in open_ if trd.own(t["workflow_state"]) in ("Waiting for a manager", "Approved")]
        today = {r["name"] for r in door.rows(trd.TRADE, ["name"], [["finished_as", "is", "not set"], ["creation", "Timespan", "today"]])} if parked else set()
        old = lambda t: self.now() - int(trd.number(t.get("touched"))) > trd.STALE_S               # noqa: E731

        def work(t):
            state = trd.own(t["workflow_state"])
            if state == "Undo asked" or state == "Undoing" and old(t):
                out[self.undo(door, t)] += 1
            elif state == "Taking in" and old(t):         # a page still at work is never joined: its claim is younger
                out["finished" if self.finish(door, t).get("finished_as") == trd.TAKEN else "refused"] += 1
            elif state == "Valued" and old(t):
                self.move(door, t, "Refuse", problem=NOT_FINISHED, open_serial=None)
                out["refused"] += 1
            elif t in parked and (int(trd.number(t.get("cancelled"))) or t["name"] not in today):
                self.move(door, t, "Cancel", open_serial=None)
                out["dropped"] += 1

        for t in open_ + undo:                            # one record the site refuses never stops the ones after it
            try:
                work(t)
            except Lost:
                continue
            except TenantError as e:
                if e.kind == STALE_KIND:
                    continue
                out["failed"] += 1
                print(json.dumps({"pass_failed": site, "trade": t["name"], "error": str(e)[:200]}), flush=True)
                if not t.get("finished_as"):              # for the administrator, on the trade-in itself
                    self.quiet(lambda t=t, e=e: door.update(trd.TRADE, t["name"], {"problem": e.words or str(e)[:140]}))
        day = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date().isoformat()
        once = self.flagged_on if once is None else once
        if once.get(site) != day:
            out["flagged"] = self.flag(door)
            if once is self.flagged_on:               # many retailers: the claim taken at ``get`` is the record
                once[site] = day
        return out

    def undo(self, door, t: dict) -> str:
        """A manager's **Undo**: the card to 0, then the receipt cancelled LAST. ⛔ Value is given back only when the receipt is read
        as still booked and no sale has used the card."""
        card, agreed = t["card_number"], trd.number(t["agreed_value"])
        used = lambda: bool((door.method(CARD_STATUS, {"gift_card_no": card}) or {}).get("redeemed"))                       # noqa: E731
        balance = lambda: trd.number((self.one(door, "Gift Card", card, ["name", "balance"]) or {}).get("balance"))         # noqa: E731
        if trd.own(t["workflow_state"]) == "Undo asked":
            if balance() != agreed:
                self.move(door, t, "Keep", undo_problem=USED)
                return "kept"
            place = self.one(door, "Serial No", t["serial"], ["name", "warehouse"]) or {}
            if place.get("warehouse") != t["location"]:
                self.move(door, t, "Keep", undo_problem=MOVED)
                return "kept"
            t = self.move(door, t, "Start undo", undo_problem=None)
        booked = self.receipt(door, t)
        if booked:
            if used():
                self.move(door, t, "Keep", undo_problem=RACED if not balance() else USED)
                return "kept"
            if balance():
                door.insert("Gift Card Balance", {"gift_card": card, "balance": 0, "docstatus": 1})
                if used():
                    self.move(door, t, "Keep", undo_problem=RACED)
                    return "kept"
            try:
                door.update("Stock Entry", booked["name"], {"docstatus": 2})
            except TenantError as e:
                if not e.said_no:
                    raise
                if self.receipt(door, t):
                    if used():
                        self.move(door, t, "Keep", undo_problem=RACED)
                        return "kept"
                    door.insert("Gift Card Balance", {"gift_card": card, "balance": float(agreed), "docstatus": 1})
                    self.move(door, t, "Keep", undo_problem=e.words or "The stock receipt could not be cancelled.")
                    return "kept"
        self.move(door, t, "Finish undo")
        return "undone"

    def flag(self, door) -> int:
        """Once a day: a device whose first sale was returned after it was taken in. That return refunded the first sale's price and
        took the device into stock a second time; the list says so."""
        trades = door.rows(trd.TRADE, ["name", "serial", "creation"], [["finished_as", "=", trd.TAKEN], ["own_item", "=", 1], ["sold_return", "=", 0]])
        if not trades:
            return 0
        mine = {t["serial"] for t in trades}
        got = door.rows("POS Invoice", ["name", "return_against as against", "creation as at", "items.serial_no as serial_no"],
                        [["is_return", "=", 1], ["docstatus", "=", 1], ["posting_date", "Timespan", RETURN_DAYS]], timeout=60)      # a chain's week of returns, once a day, where nobody waits
        got = [r for r in got if r.get("against") and mine & trd.serials_in(r.get("serial_no"))]
        sold = {r["name"]: r["creation"] for c in chunks(sorted({r["against"] for r in got})) for r in door.rows("POS Invoice", ["name", "creation"], [["name", "in", c]])}
        found = trd.flagged(trades, got, sold)
        for name, return_no in found.items():
            door.update(trd.TRADE, name, {"sold_return": 1, "sold_return_no": return_no})
        return len(found)

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        claimed = function.Claimed(self.store, seconds) if self.app else None
        once = function.OncePerDay(self.store, datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc)) if self.app else None

        def one(site):
            try:
                _, door = self.retailer(site, store=claimed) if self.app else self.retailer(site)
                out[site] = self.pass_site(door, site, once) if door else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)[:200]}
            finally:
                if claimed:
                    claimed.release(site)

        sites = claimed.sites() if claimed else [self.site]
        if sites:                                         # side by side: a slow site never holds another store's undo
            together(*(lambda s=s: one(s) for s in sites))
        worked = {s: r for s, r in out.items() if r.get("error") or any(r.values())}
        print(json.dumps({"pass": worked, "sites": len(out)}), flush=True)
        return out

    # ── every call ──
    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        path = path.split("?", 1)[0]
        if method == "GET":
            if path == "/health":
                return _json(200, {"ok": 1})
            if path == PAGE:
                return 301, b"", {"Location": PAGE + "/"}
            name = path[len(PAGE) + 1:] if path.startswith(PAGE + "/") else None
            if name in STATIC:
                file, kind = STATIC[name]
                with open(os.path.join(HERE, file), "rb") as fh:
                    return 200, fh.read(), {"Content-Type": kind, "Content-Security-Policy": CSP, "Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
            return _json(404, {"error": "not found"})
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path.rstrip("/") == PAGE and testcall.is_test(headers):
            return _json(*self.page_test(headers, raw))
        if path == PAGE + "/setup":
            return _json(*self.press(headers, raw))
        verb = path[len(PAGE) + 5:] if path.startswith(PAGE + "/api/") else ""
        if verb in API:
            return _json(200, self.page(verb, raw)) if len(raw) <= BODY_MAX else _json(413, {"error": "too large"})
        return _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status and the time; never the body or a key)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    print(json.dumps({"request": (headers.get("X-iVendNext-Request-Id") or "-")[:40], "route": path.split("?", 1)[0][:24], "status": code, "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def _answer(self, method: str):
            raw = None
            if method == "POST":
                raw = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), BODY_MAX + 1))
            code, body, hdrs = handle(svc, method, self.path, self.headers, raw)
            self.send_response(code)
            for k, v in hdrs.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._answer("GET")

        def do_POST(self):
            self._answer("POST")

        def log_message(self, fmt, *args):     # the server's own access line carries the path; keep it off
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


_KEPT: dict = {}   # the function's settings, opened on the first call of each copy and kept while it lives


def lambda_handler(event, context=None):
    """As a function on CitiXsys hosting (app.json "runs": "function", "schedule"). A scheduled call carries
    ``{"ivn_schedule": "pass"}``; every other call is the load balancer's."""
    if "svc" not in _KEPT:
        _KEPT["svc"] = Service(dict(os.environ))
    if isinstance(event, dict) and "ivn_schedule" in event:
        left = context.get_remaining_time_in_millis() / 1000 if hasattr(context, "get_remaining_time_in_millis") else 900
        return {"schedule": str(event["ivn_schedule"]), "shops": len(_KEPT["svc"].pass_all(left))}
    method, path, headers, raw = function.request(event)
    code, body, hdrs = handle(_KEPT["svc"], method, path, headers, raw)
    return {"statusCode": code, "statusDescription": f"{code} {'OK' if code == 200 else 'Error'}", "isBase64Encoded": False, "headers": hdrs, "body": body.decode("utf-8")}


def env_file(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    args = sys.argv[1:]
    once = bool(args) and args[0] == "--pass"
    args = args[1:] if once else args
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_PAGE_SECRET", "IVN_SETUP_SECRET"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY, IVN_PAGE_SECRET and IVN_SETUP_SECRET (one retailer), or IVN_LIBRARY_APP with a store (many retailers)")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": trd.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
