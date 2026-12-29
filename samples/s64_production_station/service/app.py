#!/usr/bin/env python3
"""S64 — *Production station*: the service behind a processing room's station screens and the retailer's two Desk
buttons (standard library only).

    POST /pst/link      the retailer's signed press of *Make link* on a station (``desk_action/1``): a new number and
                        its signed link                                          →  200 {"message": …, "refresh": true}
    POST /pst/work      the retailer's signed press of *Work out* on a production report (``desk_action/1``)
    POST /pst/day       the retailer's signed press of *Work out the day* or *Raise requisition* on a production day
    GET  /              the station's page (its address carries #s=<the retailer's site>&t=<station>.<number>.<signature>)
    GET  /page.js · /code128.js · /page.css · /ivn-kit.css · /ivn-kit.js   (the kit's own two files, pinned beside the page)
    POST /pst/board     {"s", "t"}                                 →  200 {"state": "open", "colour", "workers", …}
    POST /pst/tag       {"s", "t", "worker", "category", "price"}  →  200 {"state": "tagged", "tag": {…}} | refused
    POST /pst/undo      {"s", "t", "tag"}                          →  200 {"state": "undone", "tag": {…}} | refused
    POST /pst/tags      {"s", "t"}                                 →  200 {"state": "open", "tags": […], "more": n} (0.3.0)
    POST /pst/cart      {"s", "t", "warehouse"}                    →  200 {"state": "sent", "cart", "pieces", …} | refused
    A FRESH COUNTER's station (0.2.0: its *Fresh counter* names a counter of its settings) reads its own board, and:
    POST /pst/make      {"s", "t", "worker", "item", "qty", "req"}           →  200 {"state": "posted", "entry", …} | refused
    POST /pst/waste     {"s", "t", "worker", "item", "qty", "reason", "req"} →  200 {"state": "posted", …} | refused
    POST /pst/cut       {"s", "t", "worker", "bom", "used", "weights", "req"} → 200 {"state": "posted", …} | refused
    A counter whose settings tick *Shows orders* lists its customers' orders due, by day (0.7.0; the rules are in orders.py):
    POST /pst/orders    {"s", "t", "find"?}                      →  200 {"state": "open", "today", "read", "cards": […]}
    POST /pst/ready     {"s", "t", "worker", "line", "order", "v", "ready"}  →  200 {"state": "marked", "card"?} | refused
    POST /pst/words     {"s", "t", "worker", "line", "order", "v", "words"}  →  200 {"state": "marked", "card"} | refused
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below).

**The screen is never trusted with a choice the shop makes.** The page holds no secret. Each call carries the link's
``s`` and ``t``; the service checks ``t``'s signature before it reads anything, then reads the station and its settings
as the app's own user, and refuses a link whose number moved on. The worker, the category and the price a tap names
must be the settings' own: the price written on a tag is the settings' price point, never the page's figure. The colour
comes from the site's own date. Before a price is printed the first time, the engine reads the barcode it made back, and
the tag is refused unless it reads as the same item at the same price.

**A fresh counter posts stock and its cost** (Tier S): a batch is the engine's own Manufacture from the item's default
recipe, valued by the engine at its ingredients' stock value; waste is a Material Issue whose type is the reason the
retailer named; a carcass broken into cuts is, on v16, the engine's Manufacture from the carcass recipe (the engine
splits the cost by the recipe's cost shares) and, on v15, a Repack whose cut rates are each cut's share of weight x
selling price of the cost the engine read off the draft, so the cuts add up to the carcass exactly. Each entry names
the station and the tap: a tap sent again finds its entry and never posts twice.

**Orders post nothing** (0.7.0): the list is read live from the retailer's own records, by the named fields of ``SO_LINE`` and
the till's own lines, never a customer or an amount; a record of the app's own is kept only when someone taps Ready or types
new words. *Ready* is not *Made*: it moves no stock, and neither the plan nor the requisition takes an order in.

**Cart full posts stock** (Tier S): a Material Receipt of the cart's tags into the processing room at no value, then a
Material Transfer of the same lines to the place chosen, both naming the cart. Before each entry it looks for a
submitted one naming the cart and takes it, so a second tap or a lost answer never posts twice; a station's unfinished
cart is always the one continued; two calls at once on one cart are told the cart is busy.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the app's user), IVN_LINK_SECRET and IVN_WORK_SECRET (handed
    back at install as pp_pst:sub:link and pp_pst:sub:work), IVN_DAY_SECRET (0.2.0, pp_pst:sub:day: blank, the production
    day's two buttons are refused), PST_PAGE_URL (where this service's page is reached), PORT
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_pst), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
PST_PREFIX (default PP PST; IVENDNEXT PST for the library's app)

    python3 service/app.py service/.env.local

The door (``Tenant``) is S59's (``samples/s59_kitchen_screen/service/app.py``) with S45's ``rows_in``: a defect here is a
defect there.
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import json
import os
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zoneinfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path[:0] = [HERE, SAMPLE]
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import oneshop  # noqa: E402
import orders  # noqa: E402
import pst  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402
import without_till  # noqa: E402

SUBS = {"/pst/link": "link", "/pst/work": "work", "/pst/day": "day"}   # the manifest's extension_subscriptions[].key
# (0.2.0: the production day's two buttons have a service of their own, so the listed Work out service keeps its consent:
# a new button naming an existing service clears that service's consent on every site that updates)
DOOR = "/api/method/ivendnext_mpos.api.v1."         # the till's partner API (get_count, bulk_update)
LABEL = "/api/method/ivendnext_pos.api.label_printing.get_item_barcode_for_label"   # the engine's own label encoder
RESOLVE = "/api/method/ivendnext_pos.api.barcode_mask.resolve_barcode"              # the engine's own barcode reader
TILL, TILL_LINE = "POS Invoice", "POS Invoice Item"  # a till sale and its lines
UNITS = f"sum(`tab{TILL_LINE}`.stock_qty) as units"  # its lines' units, in each item's stock unit (a box of six is six)
SALES_ORDER, ORDER_LINE = "Sales Order", "Sales Order Item"
PLAN, DETAIL = "Fulfillment Plan Details", "POS Invoice Sale Attribute"     # the days a till order's lines are due; its sale details
# all the service ever reads of a Sales Order: its number, and each line's own name, item, quantity (ordered, delivered, returned, in the
# stock unit) with its unit, day and words. Never the customer, a price or an amount (tests/test_orders.py holds it to this list)
SO_LINE = ["name as order", "items.name as line", "items.item_code as item", "items.qty as qty", "items.delivered_qty as delivered",
           "items.returned_qty as returned", "items.stock_qty as units", "items.uom as uom", "items.delivery_date as day", "items.description as words"]
ORDER_KEEP_S = 30                    # a counter's orders, shared by its tablets (the crew's own marks are read each time)
FIND_LEAST, FIND_MOST = 3, 20        # an order found by the end of its number: the fewest letters, the most cards
MOST_BYTES = 3900                    # a read's address: a site refuses a request line over 4,094 bytes
STALE = "TimestampMismatchError"     # the shop's refusal of a write whose ``modified`` is not the row's own
TWICE = ("UniqueValidationError", "DuplicateEntryError")   # the shop's refusal of a second value of a unique field
                                     # (a second open cart for one station, a second tag for one tap)
BUDGET_S = 7.0                       # a press: the shop waits 10 seconds for it
READ_S = 4.0                         # one read
POST_S = 20.0                        # a stock entry's submit (a long cart's lines)
READERS = 8                          # reads at once
STATION_KEEP_S = 15                  # a verified station and its settings (a link made again stops within this time)
ITEM_KEEP_S = 60                     # a category's item of a colour; a fresh counter's items
BOM_KEEP_S = 600                     # a submitted recipe (a new recipe is a new name)
BARCODE_KEEP_S = 600                 # a barcode the engine read back as its item and price
ZONE_KEEP_S = 3600                   # the site's time zone
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)
LEASE_S = 60                         # a cart written this recently is being posted by another call
CACHE_MAX = 2000
TAGS_MAX = 5000                      # tags one cart, or one read of a report, takes
TAGS_SHOWN = 100                     # 0.3.0: this cart's tags listed on the station, newest first
GROUP_PAGE, RAW_PAGE, RAW_PAGES = 5000, 1000, 20   # a grouped read; else rows read a page at a time
STATIC = {"/": ("page.html", "text/html; charset=utf-8"), "/page.js": ("page.js", "text/javascript; charset=utf-8"),
          "/code128.js": ("code128.js", "text/javascript; charset=utf-8"),
          "/page.css": ("page.css", "text/css; charset=utf-8"),
          "/ivn-kit.css": ("ivn-kit.css", "text/css; charset=utf-8"),    # the kit's own files, copied beside the page and
          "/ivn-kit.js": ("ivn-kit.js", "text/javascript; charset=utf-8")}   # pinned (kit/design/README.md §1)
SET_UP = ("PermissionError", "DeviceRequiredError")
SHORT = ("NegativeStockError",)      # the shop's refusal of an entry for stock its store does not hold
WHOLE = "UOMMustBeIntegerError"      # its refusal of a part of an item counted whole
NOT_SET_UP = ("Production station is not set up yet: no key from this site has reached it. Ask your manager to check "
              "that the app's user has its key and, if the site could not reach the app, or a key was lost or changed, "
              "to press Connect again on the app.")
REFUSED = ("Production station may not read or write what it needs. Ask your manager to check the app's user, its role "
           "and its API key.")
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way
LATE = "The tags took the press's time, so nothing was written. Name fewer days and press again."
LATE_DAY = "The press took its time and did not finish. Press again."
CHANGED_DAY = "The day was changed while this was worked out. Reload it, then press again."
# a recipe is read by these fields, never its costs: a cut's own is read for a row whose rate the recipe sets by hand (MANUAL)
RECIPE = ["name", "item", "item_name", "uom", "quantity", "docstatus", "is_active", "process_loss_percentage"]
PART = ["idx", "item_code", "item_name", "qty", "stock_qty", "uom", "stock_uom", "bom_no"]
OUTPUT = ["idx", "name", "item_code", "item_name", "uom", "stock_uom", "stock_qty", "secondary_item_type", "valuation_type", "cost_allocation_per"]
MANUAL = ["base_cost", "cost"]
SCRAP = ["idx", "item_code", "item_name", "stock_uom", "stock_qty"]
GENERAL = [["customer", "is", "not set"], ["supplier", "is", "not set"], ["batch_no", "is", "not set"]]     # S72's: a price
# for one customer, one supplier or one lot is not the item's, and never leaves the retailer's site
OTHER_CUTS = " A carcass is asked for by its main cut alone: check the other cuts' lines."


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type), never its message

    @property
    def refused(self) -> bool:
        """The retailer answered and refused: nothing was written (never a lost answer or a fault of the shop's)."""
        return self.code is not None and 400 <= self.code < 500


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _kind(e: urllib.error.HTTPError) -> str:
    try:
        kind = json.loads(e.read(64 * 1024) or b"{}").get("exc_type")
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return ""
    return kind if isinstance(kind, str) and kind.isidentifier() else ""


class Tenant:
    """The service's only door into iVendNext, as the app's own user (token key:secret): the record API, the till's
    partner API and the engine's label encoder and barcode reader."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"
        self._turn = threading.BoundedSemaphore(READERS)     # list reads at once on one site, whatever pools ask for them

    def _open(self, method: str, url: str, body: bytes | None, what: str, ctype: str = "application/json",
              timeout: float | None = None):
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": ctype})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None   # the outcome is unknown

    def _url(self, path: str, query: dict | None = None) -> str:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        return url

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict,
              timeout: float | None = None):
        url = self._url(path, query)
        what = path.split("/")[0]
        raw = json.dumps(body).encode() if body is not None else None
        try:
            data = self._open(method, url, raw, what, timeout=timeout)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {what} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        return self._data("GET", f"{doctype}/{name}")

    def rows(self, doctype: str, fields: list, filters: list, limit: int = 500, start: int = 0, order_by: str = "",
             group_by: str = "", or_filters: list = ()) -> list:
        q = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if start:
            q["limit_start"] = start
        if order_by:
            q["order_by"] = order_by
        if group_by:
            q["group_by"] = group_by
        if or_filters:
            q["or_filters"] = list(or_filters)
        with self._turn:
            return [r for r in self._data("GET", doctype, query=q, kind=list) if isinstance(r, dict)]

    def rows_in(self, doctype: str, fields: list, field: list, names, filters: list = (), group_by: str = "",
                or_filters: list = ()) -> list:
        """``rows`` whose ``field`` ([its name], or [the child record type, its name]) is one of ``names``, however many:
        as many names a read as a site's request line holds, the reads side by side. A grouped read answers a name once
        (once a day, where the filters name days), since one name is in one read."""
        names, parts = sorted(set(names)), [[]]
        empty = len(self._url(doctype, {"fields": fields, "filters": [*filters, [*field, "in", []]],
                                        "limit_page_length": TAGS_MAX, **({"group_by": group_by} if group_by else {}),
                                        **({"or_filters": or_filters} if or_filters else {})}))
        size = empty
        for n in names:
            more = len(urllib.parse.quote_plus(json.dumps(n) + ", "))
            if parts[-1] and size + more > MOST_BYTES:
                parts.append([])
                size = empty
            parts[-1].append(n)
            size += more

        # the till's few days are asked one by one, side by side: a read of them together goes through every line ever sold of a popular
        # item (10 seconds where a day takes half of one, in a chain of 19,000 sales a day). An item then has a row a day in a sum.
        days = next((f for f in filters if f[:2] == ["posting_date", "in"]), None) if doctype == TILL else None
        rest = [f for f in filters if f is not days]
        reads = [(part, [["posting_date", "=", d]] if days else []) for part in parts for d in (days[2] if days else [""])]

        def one(read):
            part, day = read
            return whole(self.rows(doctype, fields, [*rest, *day, [*field, "in", part]], limit=TAGS_MAX, group_by=group_by,
                                   **({"or_filters": or_filters} if or_filters else {})))
        if not names:
            return []
        if len(reads) == 1:
            return one(reads[0])
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(READERS, len(reads))) as pool:
            return [r for got in pool.map(one, reads) for r in got]

    def insert(self, doctype: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("POST", doctype, body, timeout=timeout)

    def update(self, doctype: str, name: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=timeout)

    def delete(self, doctype: str, name: str) -> None:
        """A record deleted (a v15 cut's draft the shop refused to submit: never left for someone to submit later)."""
        self._open("DELETE", f"{self.base}/api/resource/{urllib.parse.quote(doctype, safe='')}/"
                             f"{urllib.parse.quote(name, safe='')}", None, doctype)

    def call(self, verb: str, body: dict | None = None, query: dict | None = None, timeout: float | None = None):
        """One of the till's partner calls; its answer (``message``)."""
        url = self.base + DOOR + verb + ("?" + urllib.parse.urlencode(query) if query else "")
        raw = json.dumps(body).encode() if body is not None else None
        out = self._open("POST" if body is not None else "GET", url, raw, verb, timeout=timeout)
        return out.get("message") if isinstance(out, dict) else None

    def engine(self, path: str, query: dict):
        """One of the engine's own label calls (``LABEL``, ``RESOLVE``); its answer (``message``)."""
        out = self._open("GET", self.base + path + "?" + urllib.parse.urlencode(query), None, path.rsplit(".", 1)[-1])
        return out.get("message") if isinstance(out, dict) else None


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def _host(url: str) -> str:
    return (urllib.parse.urlsplit(url).netloc or "").lower()


def user_key(record: dict | None) -> str | None:
    """The key ("<api key>:<api secret>") of the app's own user the retailer's site handed over, or None."""
    secrets = (record or {}).get("secrets") or {}
    users = sorted(k for k in secrets if k.startswith("user:"))
    return secrets[users[0]] if users else None


class _Answer(Exception):
    def __init__(self, code: int, body: dict):
        super().__init__(code)
        self.code, self.body = code, body


def zone_of(name: str):
    """The zone of a name; a blank or unknown one is the site's own default zone, as the site itself reads it."""
    for n in (name, SITE_DEFAULT_ZONE):
        try:
            return zoneinfo.ZoneInfo(n)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, TypeError):
            continue
    return datetime.timezone.utc       # no zone data at all in this runtime: /health says so (``zones``)


def zones_ok() -> bool:
    """Whether this runtime carries zone data (the hosting's /health shows it)."""
    try:
        zoneinfo.ZoneInfo("America/New_York")
        return True
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return False


def whole(rows: list) -> list:
    """The rows of one read, or no answer at all: a full page may have left rows out, and a figure would be too low."""
    if len(rows) >= TAGS_MAX:
        raise TenantError("more rows than one read takes")
    return rows


def _refused(why: str, **more) -> dict:
    if why == "whole":      # a station's page opened before 0.5.0 knows no such word: it reads the engine's
        why, more = "engine", dict(more, whole=1)
    return dict({"state": "refused", "why": why}, **more)


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("PST_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but PST_PREFIX is not (IVENDNEXT PST for the App library's app)")
        pst.use_prefix(prefix or "PP PST")
        self.page = (conf.get("PST_PAGE_URL") or "").strip()
        if not self.page.startswith(("https://", "http://")):
            raise SystemExit("set PST_PAGE_URL, where stations reach this service's page (each link points there)")
        self.tenants, self.now, self.clock = tenants, now, clock
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_LINK_SECRET", "IVN_WORK_SECRET"])
            self.site = _host(one["IVN_SHOP_URL"])
            self.secrets = {"link": one["IVN_LINK_SECRET"], "work": one["IVN_WORK_SECRET"],
                            "day": oneshop.value(conf, "IVN_DAY_SECRET") or ""}   # 0.2.0: blank, no day press is taken
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])
        self._stations: dict = {}
        self._items: dict = {}
        self._barcodes: dict = {}
        self._zones: dict = {}
        self._boms: dict = {}
        self._due: dict = {}
        self._posting: set = set()      # taps being posted by this copy now: the same tap again is told busy
        self._lock = threading.Lock()
        self.last_read = ""             # how the last report read the tags: "grouped" or "pages" (the log says it)

    def retailer(self, site, sub: str) -> tuple[str, list[bytes], object | None]:
        """(the retailer's site, the secrets ``sub``'s press and the links may be signed with, newest first, its door:
        None until it handed over a user's key). A site the service does not know has no secrets."""
        if not self.app:
            ok = site == self.site and self.secrets[sub]
            return (self.site, [self.secrets[sub].encode()], self.tenant) if ok else ("", [], None)
        site = shops.site_of(site)
        record = self.store.get(site) if site else None
        secrets = shops.secrets_for(record, f"{self.app}:sub:{sub}")
        key = user_key(record)
        door = self.tenants(record["url"], key) if key else None
        return site or "", secrets, door

    def _kept(self, cache: dict, key, most: float):
        kept = cache.get(key)
        return kept[1] if kept and self.clock() - kept[0] < most else None

    def _keep(self, cache: dict, key, value):
        with self._lock:
            if len(cache) >= CACHE_MAX:
                cache.clear()
            cache[key] = (self.clock(), value)

    # ── the site's own day ──
    def _site(self, door, site: str) -> tuple:
        """(the site's time zone, its date format), from System Settings, which the install lets the app's role read
        (a blank zone is the site's own default zone; a blank format, yyyy-mm-dd); read once an hour."""
        kept = self._kept(self._zones, site, ZONE_KEEP_S)
        if kept is None:
            ss = door.doc("System Settings", "System Settings") or {}
            kept = (zone_of(ss.get("time_zone") or SITE_DEFAULT_ZONE), pst.text(ss.get("date_format"), 20))
            self._keep(self._zones, site, kept)
        return kept

    def site_now(self, door, site: str) -> datetime.datetime:
        """The site's own date and hour, from its time zone."""
        return datetime.datetime.fromtimestamp(self.now(), self._site(door, site)[0])

    def site_day(self, door, site: str, d: datetime.date) -> str:
        """A date written as the site writes dates (its Date Format), for the words a person reads."""
        return pst.day_text(d, self._site(door, site)[1])

    # ── the presses ──
    def press(self, sub: str, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site, sub)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(pst.verify(ts, sig, raw, s.decode(), self.now()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(sub)
        try:
            body = json.loads(raw)
            kind = {"link": "Station", "work": "Report", "day": "Production Day"}[sub]
            names = pst.records_of(body, pst.dt(kind), 50 if sub == "link" else 1)
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, pst.message(NOT_SET_UP, "warning")
        try:
            if sub == "link":
                return 200, self.make_links(door, names, site, secrets[0])
            if sub == "day":
                needed_by = ((body.get("context") or {}).get("inputs") or {}).get("needed_by")
                if needed_by is not None:
                    return 200, self.requisition(door, site, names[0], needed_by)
                return 200, self.plan_day(door, site, names[0])
            return 200, self.work(door, site, names[0])
        except pst.RecipeError as e:
            return 200, pst.message(f"{e}: fix the recipe, then press again.", "warning")
        except TenantError as e:
            if e.code in (401, 403):    # the retailer refused the app's user: say so
                return 200, pst.message(REFUSED + (CONNECT_AGAIN if self.app else ""), "warning")
            if e.code == 404:
                return 200, pst.message(f"{names[0]} or its settings were not found.", "warning")
            if str(e).endswith("ran out of time"):
                return 200, pst.message(LATE_DAY if sub == "day" else LATE, "warning")
            return 502, {"error": str(e)}

    def make_links(self, door, names: list[str], site: str, secret: bytes) -> dict:
        t0, done, problems = self.clock(), [], []
        for name in names:
            if self.clock() - t0 > BUDGET_S - 2:
                problems.append(f"{len(names) - len(done) - len(problems)} more were not made: press again for them.")
                break
            try:
                s = door.doc(pst.dt("Station"), name)
            except TenantError as e:
                if e.code != 404:
                    raise
                problems.append(f"{name} was not found.")
                continue
            title = pst.text(s.get("title"), 80) or name
            if not s.get("settings"):
                problems.append(f"{title}: choose its settings, save, then press Make link.")
                continue
            number = pst.num(s.get("number")) + 1
            link = pst.link_of(self.page, site, name, number, secret)
            try:
                door.update(pst.dt("Station"), name, {"number": number, "link": link, "made_for": pst.made_for(s),
                                                      "modified": s.get("modified")})
            except TenantError as e:
                if e.kind != STALE:
                    raise
                problems.append(f"{title} was changed a moment ago: press again.")
                continue
            done.append(title)
        if not done:
            return pst.message(" ".join(problems) or "No link was made.", "warning")
        made = f"{done[0]}'s link is made" if len(done) == 1 else f"{len(done)} links are made"
        return pst.message(made + ". Open the link on the station's browser. Any earlier link of the same station stops "
                           "working within 15 seconds." + (" " + " ".join(problems) if problems else ""),
                           "warning" if problems else "success")

    # ── the station's calls ──
    def opened(self, body: dict) -> tuple[str, object, dict, dict]:
        """(the site, the door, the station record, its settings) a station's call names, or an answer to give back at
        once (raised as ``_Answer``)."""
        try:
            site, secrets, door = self.retailer(body.get("s"), "link")
        except Exception:               # noqa: BLE001 — the shops store did not answer
            raise _Answer(503, {"state": "unavailable"}) from None
        found = pst.code_of(site, body.get("t"), secrets) if site else None
        if not found:                   # the same answer for a retailer the app does not know and a bad signature
            raise _Answer(404, {"state": "unknown"})
        if door is None:
            raise _Answer(503, {"state": "unavailable"})
        key = (site, *found)
        kept = self._kept(self._stations, key, STATION_KEEP_S)
        if kept is None:
            try:
                s = door.doc(pst.dt("Station"), found[0])
            except TenantError as e:
                if e.code != 404:
                    raise
                s = None
            if s is not None and (pst.num(s.get("number")) != found[1] or s.get("made_for") != pst.made_for(s)):
                s = None                # made again since, or moved to other settings since it was made
            settings = door.doc(pst.dt("Settings"), s["settings"]) if s else None
            kept = (s, settings)
            self._keep(self._stations, key, kept)
        s, settings = kept
        if s is None:
            raise _Answer(404, {"state": "unknown"})
        return site, door, s, settings

    def unsent(self, station: str) -> list:
        return [["station", "=", station], ["cart", "is", "not set"], ["void", "=", 0]]

    def board(self, door, site: str, s: dict, settings: dict, body: dict | None = None) -> dict:
        counter = pst.counter_of(settings, s)
        if counter is not None or pst.text(s.get("counter"), 80):
            return self.fresh_board(door, site, s, settings, counter)
        today = self.site_now(door, site).date()
        worker = pst.text((body or {}).get("worker"), 80)
        mine = None                     # 0.3.0: the worker's own tags today, at every station, beside her name
        if worker and worker in pst.workers(settings):
            mine = pst.num(door.call("get_count", query={"doctype": pst.dt("Tag"), "filters": json.dumps(
                [["worker", "=", worker], ["tagged_on", "=", today.isoformat()], ["void", "=", 0]])}))
        colour = pst.colour_of(settings, today)
        points = pst.price_points(settings)
        count = door.call("get_count", query={"doctype": pst.dt("Tag"), "filters": json.dumps(self.unsent(s["name"]))})
        # 0.3.0: a cart whose tags are stamped but which is not sent (a place refused, an answer lost): Send cart continues it
        open_cart = bool(door.rows(pst.dt("Cart"), ["name"], [["open_for", "=", s["name"]]], limit=1))
        one_day = bool(colour) and colour[1] == today and pst.day_of(settings.get("day_colour_on")) == today \
            and pst.text(settings.get("day_colour"), 40) == colour[0]       # the lead's colour for today alone
        return {"state": "open", "title": (s.get("title") or s["name"])[:80], "colour": colour[0] if colour else "",
                "one_day": one_day,
                "workers": pst.workers(settings), "categories": [{"name": c, "prices": p} for c, p in points.items()],
                "places": pst.places(settings), "cart": pst.num(count), "tag": pst.tag_size(settings),
                "currency": pst.text(settings.get("currency"), 3), "today": mine, "open_cart": open_cart}

    def tags(self, door, s: dict) -> dict:
        """0.3.0: this cart's tags, newest first (the last ``TAGS_SHOWN``), so a worker takes back the wrong one, not only
        the last. Taking one back is ``undo`` with its name: refused once the cart has it."""
        rows = door.rows(pst.dt("Tag"), ["name", "price", "category", "worker"], self.unsent(s["name"]),
                         limit=TAGS_SHOWN + 1, order_by="creation desc")
        return {"state": "open", "tags": [{"name": r["name"], "price": r.get("price"), "category": r.get("category"),
                                           "worker": r.get("worker")} for r in rows[:TAGS_SHOWN]],
                "more": len(rows) > TAGS_SHOWN}

    def item(self, door, site: str, category: str, colour: str) -> dict | None:
        key = (site, category, colour.lower())
        kept = self._kept(self._items, key, ITEM_KEEP_S)
        if kept is None:
            rows = door.rows("Item", ["name", pst.FIELD_COLOUR, "custom_barcode_mask", "barcodes.barcode as barcode"],
                             [["item_group", "=", category], [pst.FIELD_COLOUR, "=", colour], ["disabled", "=", 0]],
                             limit=100)
            kept = (pst.item_for(rows, colour),)
            self._keep(self._items, key, kept)
        return kept[0]

    def barcode(self, door, site: str, item: dict, price: float) -> tuple[str, str]:
        """(the tag's barcode, "") or ("", why not): the engine's own encoder, read back by the engine's own reader as
        the same item at the same price before it is printed the first time."""
        key = (site, item["name"], item["mask"], tuple(item["barcodes"]), price)
        kept = self._kept(self._barcodes, key, BARCODE_KEEP_S)
        if kept:
            return kept, ""
        code = door.engine(LABEL, {"item_code": item["name"], "price": f"{price:.2f}"})
        if not isinstance(code, str) or not code.strip():
            return "", "no_label"
        resolved = door.engine(RESOLVE, {"barcode": code})
        if not pst.read_back(resolved, item, price):
            return "", "too_old"
        self._keep(self._barcodes, key, code)
        return code, ""

    def tag(self, door, site: str, s: dict, settings: dict, body: dict) -> dict:
        worker, category = pst.text(body.get("worker"), 80), pst.text(body.get("category"))
        if worker not in pst.workers(settings):
            return _refused("no_worker")
        price = pst.price_of(pst.price_points(settings), category, body.get("price"))
        if price is None:
            return _refused("no_price")
        now = self.site_now(door, site)
        colour = pst.colour_of(settings, now.date())
        if not colour:
            return _refused("no_colour")
        item = self.item(door, site, category, colour[0])
        if item is None:
            return _refused("no_item", colour=colour[0], category=category)
        if not item["mask"]:
            return _refused("no_mask", item=item["name"])
        code, why = self.barcode(door, site, item, price)
        if why:
            return _refused(why, item=item["name"])
        req = pst.req_of(body.get("req"))
        try:
            row = door.insert(pst.dt("Tag"), {"station": s["name"], "worker": worker, "category": category,
                                              "item": item["name"], "colour": colour[0],
                                              "week_start": colour[1].isoformat(), "price": price, "quantity": 1,
                                              "barcode": code, "tagged_on": now.date().isoformat(), "hour": now.hour,
                                              "void": 0, "req": req})
        except TenantError as e:
            if e.kind not in TWICE or not req:
                raise
            # the same tap again (its answer was lost): the tag it made is the answer, printed once and counted once
            got = door.rows(pst.dt("Tag"), ["name", "station", "price", "category", "colour", "barcode"],
                            [["req", "=", req]], limit=1)
            if not got or got[0].get("station") != s["name"]:
                raise
            row = got[0]
            price, category, code = float(row.get("price") or 0), row.get("category"), row.get("barcode")
            colour = (row.get("colour"), colour[1])
        return {"state": "tagged", "tag": {"name": row.get("name"), "price": price, "category": category,
                                           "colour": colour[0], "barcode": code}}

    def undo(self, door, s: dict, body: dict) -> dict:
        """The tag the page names (its last tag), else the station's last unsent one, taken back. A tag already taken
        back answers as taken back (an earlier answer was lost); a tag written since it was read is not taken back."""
        fields = ["name", "price", "category", "colour", "void", "cart", "station", "modified", "worker"]
        named = pst.text(body.get("tag"))
        if named:
            rows = door.rows(pst.dt("Tag"), fields, [["name", "=", named], ["station", "=", s["name"]]], limit=1)
        else:
            rows = door.rows(pst.dt("Tag"), fields, self.unsent(s["name"]), limit=1, order_by="creation desc")
        if not rows or rows[0].get("cart"):
            return _refused("no_undo")
        r = rows[0]
        if not pst.num(r.get("void")):
            try:
                door.update(pst.dt("Tag"), r["name"], {"void": 1, "modified": r.get("modified")})
            except TenantError as e:
                if e.kind == STALE:
                    return _refused("no_undo")
                raise
        return {"state": "undone", "tag": {"name": r["name"], "price": r.get("price"), "category": r.get("category"),
                                           "colour": r.get("colour"), "worker": r.get("worker")}}

    # ── Cart full: the stock (Tier S) ──
    def _posted(self, door, cart: str, purpose: str) -> str | None:
        """A submitted stock entry of ``purpose`` that already names the cart (a lost answer's, a second tap's)."""
        got = door.rows("Stock Entry", ["name"], [[pst.FIELD_CART, "=", cart], ["purpose", "=", purpose],
                                                  ["docstatus", "=", 1]], limit=1, order_by="creation asc")
        return got[0]["name"] if got else None

    @staticmethod
    def moved(door, entry: str) -> list:
        """A stock entry's lines, by named fields: opened whole it brings each item's cost."""
        return sorted(whole(door.rows("Stock Entry", [f"items.{f} as {f}" for f in ("idx", "item_code", "qty", "stock_uom", "t_warehouse")],
                                      [["name", "=", entry]], limit=TAGS_MAX)), key=lambda r: r["idx"])

    def _written(self, door, cart: str, body: dict) -> dict | None:
        """The cart written with its own ``modified``: None when another call wrote it since (that call is posting it)."""
        try:
            return door.update(pst.dt("Cart"), cart, body)
        except TenantError as e:
            if e.kind == STALE:
                return None
            raise

    def _fresh(self, door, site: str, cart: dict) -> bool:
        """Whether the cart was written in the last ``LEASE_S`` seconds: a call is posting it now (or one died a moment
        ago), so this one waits. The site writes ``modified`` in its own time."""
        try:
            at = datetime.datetime.fromisoformat(pst.text(cart.get("modified"), 40))
        except ValueError:
            return False
        now = self.site_now(door, site).replace(tzinfo=None)
        return abs((now - at).total_seconds()) < LEASE_S

    def cart(self, door, site: str, s: dict, settings: dict, body: dict) -> dict:
        room, company = pst.text(settings.get("room")), pst.text(settings.get("company"))
        named = {p["warehouse"]: p["label"] for p in pst.places(settings)}
        if not room or not company:
            return _refused("no_room")
        carts = door.rows(pst.dt("Cart"), ["name", "state", "destination", "modified", "open_for", "transfer"],
                          [["station", "=", s["name"]]], limit=20, order_by="creation desc")
        mine = [c for c in carts if not pst.finished(c)]
        to = pst.text(body.get("warehouse"))
        if mine:                        # a station's unfinished cart is continued, never a second one
            c = mine[-1]
            if self._fresh(door, site, c):
                return {"state": "busy"}
            change = {"modified": c["modified"]}            # this call holds it now
            if not c.get("transfer") and to in named and to != c.get("destination"):
                change["destination"] = to                  # another place picked (the first one refused the cart)
            cart = self._written(door, c["name"], change)
            if cart is None:
                return {"state": "busy"}
        else:
            if to not in named:
                return _refused("no_place")
            if not pst.num(door.call("get_count", query={"doctype": pst.dt("Tag"),
                                                          "filters": json.dumps(self.unsent(s["name"]))})):
                if carts and self._fresh(door, site, carts[0]) and pst.finished(carts[0]):
                    cart = door.doc(pst.dt("Cart"), carts[0]["name"])    # a second tap of a cart just sent: its answer
                    return self._answer(cart, named, room)
                return _refused("empty")
            try:
                cart = door.insert(pst.dt("Cart"), {"station": s["name"], "destination": to, "state": "Open",
                                                    "closed_on": self.site_now(door, site).date().isoformat(),
                                                    "pieces": 0, "open_for": s["name"]})
            except TenantError as e:
                if e.kind in TWICE:     # another tap made this station's cart a moment ago: it is posting now
                    return {"state": "busy"}
                raise
        if cart.get("state") == "Open":
            cart = self._receive(door, s, cart, room, company)
            if "name" not in cart:
                return cart
        if cart.get("state") == "Received" and not pst.finished(cart):
            cart = self._send(door, cart, company, named)
            if "name" not in cart:
                return cart
        return self._answer(cart, named, room)

    def _answer(self, cart: dict, named: dict, room: str) -> dict:
        to = cart.get("destination") or ""
        kept = cart.get("state") == "Received" and not cart.get("transfer")
        return {"state": "sent", "cart": cart["name"], "pieces": pst.num(cart.get("pieces")), "place": named.get(to, to),
                "kept": kept, "receipt": cart.get("receipt") or "", "transfer": cart.get("transfer") or ""}

    def _receive(self, door, s: dict, cart: dict, room: str, company: str) -> dict:
        """The cart's tags stamped with it, then its one Material Receipt into the processing room at no value. A receipt
        already naming the cart (an earlier call's answer was lost) is taken, and no tag is added to the cart."""
        name = cart["name"]
        se = self._posted(door, name, "Material Receipt")
        if se:
            pieces = sum(pst.num(r.get("qty")) for r in self.moved(door, se))
        else:
            todo = door.rows(pst.dt("Tag"), ["name"], self.unsent(s["name"]), limit=TAGS_MAX)
            for i in range(0, len(todo), 500):
                docs = [{"doctype": pst.dt("Tag"), "docname": t["name"], "cart": name} for t in todo[i:i + 500]]
                got = door.call("bulk_update", {"docs": json.dumps(docs)}, timeout=POST_S)
                if (got or {}).get("failed_docs"):
                    raise TenantError(f"bulk_update -> {len(got['failed_docs'])} tags not stamped")
            tags = door.rows(pst.dt("Tag"), ["item", "quantity", "void"], [["cart", "=", name]], limit=TAGS_MAX)
            lines = pst.cart_lines(tags)
            if not lines:
                return _refused("empty")
            uoms = {r["name"]: r.get("stock_uom") for r in door.rows("Item", ["name", "stock_uom"],
                                                                     [["name", "in", [i for i, _ in lines]]],
                                                                     limit=TAGS_MAX)}
            if any(not uoms.get(i) for i, _ in lines):
                raise TenantError("Item -> a cart's item has no stock unit")
            se = door.insert("Stock Entry", pst.receipt(company, room, name, lines, uoms), timeout=POST_S)["name"]
            pieces = sum(q for _, q in lines)
        done = {"state": "Received", "receipt": se, "pieces": pieces, "modified": cart.get("modified")}
        if cart.get("destination") == room:
            done["open_for"] = None     # kept in the room: the cart is done, and the station may start another
        return self._written(door, name, done) or {"state": "busy"}

    def _send(self, door, cart: dict, company: str, named: dict) -> dict:
        """The receipt's own lines moved from where the receipt put them (never today's settings) to the cart's place: its
        one Material Transfer. The place being where the lines already are keeps the cart there. A place the engine
        refuses for good tells the worker to pick another."""
        name, to = cart["name"], cart.get("destination")
        se = self._posted(door, name, "Material Transfer")
        if not se:
            items = self.moved(door, cart["receipt"])
            src = next((r.get("t_warehouse") for r in items if r.get("t_warehouse")), "")
            if to == src:               # kept where it was received: done, nothing moves
                return self._written(door, name, {"open_for": None, "modified": cart.get("modified")}) or {"state": "busy"}
            lines = [(r["item_code"], r["qty"]) for r in items]
            uoms = {r["item_code"]: r["stock_uom"] for r in items}
            try:
                se = door.insert("Stock Entry", pst.transfer(company, src, to, name, lines, uoms), timeout=POST_S)["name"]
            except TenantError as e:
                if e.refused and e.code not in (401, 403):
                    return _refused("no_move", place=named.get(to, to))
                raise
        return self._written(door, name, {"state": "Sent", "transfer": se, "open_for": None,
                                          "modified": cart.get("modified")}) or {"state": "busy"}

    # ── a fresh counter (0.2.0): stock and its cost (Tier S) ──
    def fresh_items(self, door, site: str, counter: dict) -> tuple[list, list]:
        """(the counter's items, the waste reasons the retailer named), read once a minute: the items of its item group
        that are not disabled, and the Stock Entry Types whose purpose is Material Issue (the plain one left out)."""
        key = (site, "fresh", counter["item_group"])
        kept = self._kept(self._items, key, ITEM_KEEP_S)
        if kept is None:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                rows = pool.submit(door.rows, "Item", ["name", "item_name", "stock_uom", "default_bom", "is_stock_item"],
                                   [["item_group", "=", counter["item_group"]], ["disabled", "=", 0]], limit=500,
                                   order_by="item_name asc")
                types = pool.submit(door.rows, "Stock Entry Type", ["name"], [["purpose", "=", "Material Issue"]], limit=100,
                                    order_by="name asc")
                rows, types = rows.result(), types.result()
            reasons = [r["name"] for r in types if isinstance(r.get("name"), str) and r["name"] != "Material Issue"]
            kept = (rows, reasons)
            self._keep(self._items, key, kept)
        return kept

    def entry_types(self, door, site: str) -> dict:
        """{purpose: the site's own Stock Entry Type for it}, read once a minute: the standard name when the site has it,
        else the first of that purpose (a site set up on v16 names its Manufacture type *Kitting*)."""
        kept = self._kept(self._items, (site, "types"), ITEM_KEEP_S)
        if kept is None:
            out: dict = {}
            for r in door.rows("Stock Entry Type", ["name", "purpose"],
                               [["purpose", "in", ["Manufacture", "Repack", "Material Issue"]]], limit=100,
                               order_by="name asc"):
                p, n = r.get("purpose"), r.get("name")
                if isinstance(p, str) and isinstance(n, str) and (n == p or p not in out):
                    out[p] = n
            kept = (out,)
            self._keep(self._items, (site, "types"), kept)
        return kept[0]

    def boms(self, door, site: str, names) -> dict:
        """{recipe: it, or None when the site has none}, kept ten minutes (a submitted recipe does not change; a new one is a
        new name). By named fields: a recipe opened whole brings every ingredient's cost."""
        out = {n: self._kept(self._boms, (site, n), BOM_KEEP_S) for n in {n for n in names if isinstance(n, str) and n}}
        cold = [n for n, kept in out.items() if kept is None]
        if cold:
            def table(field, columns, names=cold, only=()):
                rows: dict = {}
                for r in door.rows_in("BOM", ["name", *(f"{field}.{c} as {c}" for c in columns if c != "name"), f"{field}.name as row"], ["name"], names, only):
                    if r.get("row"):
                        rows.setdefault(r["name"], []).append(dict(r, name=r["row"]))
                return {n: sorted(some, key=lambda r: r.get("idx") or 0) for n, some in rows.items()}

            def others():
                try:
                    rows = table("secondary_items", OUTPUT)
                except TenantError as e:
                    if e.code != 417 and e.kind != "AttributeError":          # v15 has no such table: its list read fails so
                        raise
                    return "scrap_items", table("scrap_items", SCRAP)
                by_hand = [n for n, some in rows.items() if any(r["valuation_type"] == "Manual" for r in some)]
                if by_hand:
                    rates = {r["name"]: r for some in table("secondary_items", MANUAL, by_hand, [["BOM Secondary Item", "valuation_type", "=", "Manual"]]).values() for r in some}
                    rows.update({n: [{**rates.get(r["name"], {}), **r} for r in rows[n]] for n in by_hand})
                return "secondary_items", rows
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                heads, parts, more = (pool.submit(door.rows_in, "BOM", RECIPE, ["name"], cold), pool.submit(table, "items", PART), pool.submit(others))
                heads, parts, (field, more) = {r["name"]: r for r in heads.result()}, parts.result(), more.result()
            for n in cold:
                out[n] = (dict(heads[n], items=parts.get(n, []), **{field: more.get(n, [])}) if n in heads else None,)
                self._keep(self._boms, (site, n), out[n])
        return {n: kept[0] for n, kept in out.items()}

    def parts(self, door, site: str, made) -> tuple[dict, dict]:
        """({item: its row}, {recipe: it}) for the items ``made`` and all that goes into them: their recipes and their parts, a level at
        a time, as ``pst.parts_of`` opens them (a part that is not stocked has a recipe of its own, or none)."""
        items, boms, todo = {}, {}, set(made)
        for _ in range(pst.DEPTH + 1):
            todo -= set(items)
            if not todo:
                break
            got = door.rows_in("Item", ["name", "item_name", "is_stock_item", "default_bom", "stock_uom"], ["name"], todo)
            items.update({r["name"]: r for r in got if isinstance(r.get("name"), str)})
            mine = self.boms(door, site, [pst.text(r.get("default_bom")) for r in got if r.get("name") in made or not pst.num(r.get("is_stock_item"))])
            rows = [row for b in mine.values() for row in (b or {}).get("items") or []]
            mine.update(self.boms(door, site, {pst.text(row.get("bom_no")) for row in rows} - {""} - set(boms)))
            boms.update({n: b or {} for n, b in mine.items()})
            todo = {pst.text(row.get("item_code")) for b in mine.values() for row in (b or {}).get("items") or []} - {""}
        return items, boms

    def recipes(self, door, site: str, counter: dict) -> tuple[dict, dict, dict, list]:
        """({item: its row}, {item: its recipe to make}, {recipe: carcass recipe}, reasons) for a counter."""
        rows, reasons = self.fresh_items(door, site, counter)
        stocked = {r["name"]: r for r in rows if isinstance(r.get("name"), str) and pst.num(r.get("is_stock_item"))}
        make, cut = {}, {}
        boms = self.boms(door, site, [r.get("default_bom") for r in stocked.values()])
        for code, r in stocked.items():
            b = boms.get(r.get("default_bom"))
            kind = pst.recipe_kind(b)
            if kind and pst.text(b.get("item")) == code:
                if kind == "make":
                    make[code] = b
                else:
                    cut[b["name"]] = b
        return stocked, make, cut, reasons

    def fresh_board(self, door, site: str, s: dict, settings: dict, counter: dict | None) -> dict:
        out = {"state": "open", "fresh": True, "title": (s.get("title") or s["name"])[:80], "counter": "",
               "workers": [], "made": [], "cuts": [], "waste": [], "reasons": []}
        if counter is not None and counter["orders"]:
            out["orders"] = True        # 0.7.0: only where the settings tick it, so any other counter's screen stays as it was
        if counter is None:             # a counter the settings no longer name: the page says so
            return out
        stocked, make, cut, reasons = self.recipes(door, site, counter)

        def label(code, name, uom):
            return {"item": code, "name": pst.text(name, 80) or code, "uom": pst.text(uom, 20)}
        out.update(counter=counter["name"], workers=pst.crew(settings, counter), reasons=reasons,
                   made=[label(c, stocked[c].get("item_name"), stocked[c].get("stock_uom")) for c in make],
                   waste=[label(c, r.get("item_name"), r.get("stock_uom")) for c, r in stocked.items()])
        for b in cut.values():
            part = (b.get("items") or [{}])[0]
            rows = {pst.text(r.get("item_code")): r for r in pst._table(b)}
            outs = []
            for o in pst.outputs_of(b):
                r = rows.get(o["item"]) or {}
                outs.append(label(o["item"], r.get("item_name") or (b.get("item_name") if not r else ""),
                                  r.get("stock_uom") or r.get("uom") or (b.get("uom") if not r else "")))
            out["cuts"].append({"bom": b["name"], "carcass": label(pst.carcass_of(b), part.get("item_name"),
                                                                   part.get("stock_uom") or part.get("uom")),
                                "outputs": outs})
        return out

    def _crew_member(self, settings: dict, counter: dict, body: dict) -> str:
        w = pst.text(body.get("worker"), 80)
        return w if w and w in pst.crew(settings, counter) else ""

    def _again(self, door, site: str, s: dict, req: str | None) -> dict | None:
        """The entry a tap already posted (its answer was lost), or None. A v15 cut's draft, waiting for its rates, comes whole: its
        lines are sent back with them."""
        if not req:
            return None
        since = (self.site_now(door, site).date() - datetime.timedelta(days=1)).isoformat()
        got = door.rows("Stock Entry", ["name", "docstatus"],
                        [["posting_date", ">=", since], [pst.FIELD_REQ, "=", req], [pst.FIELD_STATION, "=", s["name"]],
                         ["docstatus", "in", [0, 1]]], limit=1)
        return (got[0] if pst.num(got[0].get("docstatus")) else door.doc("Stock Entry", got[0]["name"])) if got else None

    def _once(self, req: str | None) -> bool:
        """Hold a tap while it posts: False when this copy is posting the same tap already (a slow answer tapped
        again), so it is never posted twice side by side."""
        if not req:
            return True
        with self._lock:
            if req in self._posting:
                return False
            self._posting.add(req)
            return True

    def _done(self, req: str | None) -> None:
        with self._lock:
            self._posting.discard(req)

    def _post(self, door, body: dict, name: str = "", modified: str = "", site: str = "") -> tuple[dict | None, str]:
        """(the entry, "") or (None, why the shop refused it: ``short`` for stock the counter does not hold; ``no_type``
        when the site has no Stock Entry Type of the entry's purpose; ``whole`` for a part of an item counted whole). A
        Manufacture or a Repack takes the site's own type of that purpose (a waste keeps its reason)."""
        purpose = body.get("purpose")
        if site and purpose and body.get("stock_entry_type") == purpose:
            kind = self.entry_types(door, site).get(purpose)
            if not kind:
                return None, "no_type"
            body = dict(body, stock_entry_type=kind)
        try:
            if name:
                return door.update("Stock Entry", name, dict(body, modified=modified), timeout=POST_S), ""
            return door.insert("Stock Entry", body, timeout=POST_S), ""
        except TenantError as e:
            if e.refused and e.code not in (401, 403) and e.kind != STALE:
                if e.kind in SHORT:
                    return None, "short"
                if e.kind == WHOLE:
                    return None, "whole"
                return None, "lots" if ("Batch" in e.kind or "Serial" in e.kind) else "engine"
            raise

    @staticmethod
    def _posted_answer(se: dict, what: str, **more) -> dict:
        return dict({"state": "posted", "what": what, "entry": se.get("name")}, **more)

    def make(self, door, site: str, s: dict, settings: dict, counter: dict, body: dict) -> dict:
        """A batch made at the counter: the engine's own Manufacture from the item's default recipe."""
        worker = self._crew_member(settings, counter, body)
        if not worker:
            return _refused("no_worker")
        qty = pst.amount(body.get("qty"))
        if qty is None:
            return _refused("no_qty")
        stocked, make, _, _ = self.recipes(door, site, counter)
        item = pst.text(body.get("item"))
        if item not in make:
            return _refused("no_recipe")
        req = pst.req_of(body.get("req"))
        se = self._again(door, site, s, req)
        if se is None or pst.num(se.get("docstatus")) != 1:
            kept = self._kept(self._boms, (site, "parts", make[item]["name"]), BOM_KEEP_S)
            if kept is None:                # which ingredients are stocked, and what goes into one that is not
                kept = self.parts(door, site, {item})
                self._keep(self._boms, (site, "parts", make[item]["name"]), kept)
            try:
                entry = pst.manufacture(pst.text(settings.get("company")), counter["warehouse"], s["name"], req or "", worker, make[item], qty,
                                        pst.text(stocked[item].get("stock_uom")), *kept)
            except pst.RecipeError:         # unstocked parts nested too deep: iVendNext would refuse the entry too
                return _refused("engine", item=stocked[item].get("item_name") or item)
            se, why = self._post(door, entry, site=site)
            if why == "short":              # name the ingredient the counter is short of
                part = self._short_part(door, counter["warehouse"], make[item], qty, *kept)
                if part:
                    return _refused("short_part", item=part)
            if why:
                more = {"n": f"{float(make[item]['quantity']):g}"} if why == "whole" else {}
                return _refused(why, item=stocked[item].get("item_name") or item, **more)
        return self._posted_answer(se, "made", item=stocked[item].get("item_name") or item, qty=qty)

    def _short_part(self, door, wh: str, bom: dict, made: float, items: dict, boms: dict) -> str:
        """The first ingredient the counter's store holds less of than the batch draws, by its name, or ""."""
        lines = pst.made_lines(bom, pst.batch_of(made, bom.get("process_loss_percentage"))[0], items, boms)
        have = {r.get("item_code"): float(r.get("actual_qty") or 0) for r in door.rows(
            "Bin", ["item_code", "actual_qty"], [["warehouse", "=", wh], ["item_code", "in", [c for c, _, _ in lines]]],
            limit=100)}
        for code, q, _ in lines:
            if have.get(code, 0.0) + 1e-9 < q:
                return pst.text((items.get(code) or {}).get("item_name"), 80) or code
        return ""

    def waste_tap(self, door, site: str, s: dict, settings: dict, counter: dict, body: dict) -> dict:
        """What the counter threw away, and why: a Material Issue whose type is the reason."""
        worker = self._crew_member(settings, counter, body)
        if not worker:
            return _refused("no_worker")
        qty = pst.amount(body.get("qty"))
        if qty is None:
            return _refused("no_qty")
        rows, reasons = self.fresh_items(door, site, counter)      # no recipe is needed to throw something away
        stocked = {r["name"]: r for r in rows if isinstance(r.get("name"), str) and pst.num(r.get("is_stock_item"))}
        item, reason = pst.text(body.get("item")), pst.text(body.get("reason"))
        if item not in stocked:
            return _refused("no_item_here")
        if reason not in reasons:
            return _refused("no_reason")
        req = pst.req_of(body.get("req"))
        se = self._again(door, site, s, req)
        if se is None or pst.num(se.get("docstatus")) != 1:
            se, why = self._post(door, pst.waste(pst.text(settings.get("company")), counter["warehouse"], s["name"],
                                                 req or "", worker, item, qty,
                                                 pst.text(stocked[item].get("stock_uom")), reason), site=site)
            if why:
                return _refused(why, item=stocked[item].get("item_name") or item)
        return self._posted_answer(se, "wasted", item=stocked[item].get("item_name") or item, qty=qty, reason=reason)

    def prices(self, door, items: list) -> dict:
        """{item: its selling price} on the site's default selling price list (Selling Settings), for the v15 split."""
        listed = pst.text((door.doc("Selling Settings", "Selling Settings") or {}).get("selling_price_list"))
        if not listed or not items:
            return {}
        out: dict = {}
        for r in door.rows("Item Price", ["item_code", "price_list_rate"],
                           [["price_list", "=", listed], ["item_code", "in", items], *GENERAL], limit=500,
                           order_by="valid_from desc"):
            code = r.get("item_code")
            if isinstance(code, str) and code not in out:
                try:
                    out[code] = float(r.get("price_list_rate") or 0)
                except (TypeError, ValueError):
                    pass
        return out

    def cut(self, door, site: str, s: dict, settings: dict, counter: dict, body: dict) -> dict:
        """A carcass broken into cuts. v16: the engine's Manufacture from the carcass recipe (the engine splits the
        cost by the recipe's cost shares). v15: a Repack, made as a draft so the engine reads the carcass's cost, then
        each cut's rate set to its share of weight x selling price of that cost and the entry submitted."""
        worker = self._crew_member(settings, counter, body)
        if not worker:
            return _refused("no_worker")
        _, _, cuts, _ = self.recipes(door, site, counter)
        b = cuts.get(pst.text(body.get("bom")))
        if b is None:
            return _refused("no_recipe")
        used = pst.amount(body.get("used"))
        if used is None:
            return _refused("no_qty")
        sent = body.get("weights") if isinstance(body.get("weights"), dict) else {}
        outs = pst.outputs_of(b)
        weights = {o["item"]: pst.amount(sent.get(o["item"])) or 0.0 for o in outs}
        rows = {pst.text(r.get("item_code")): r for r in pst._table(b)}
        part = (b.get("items") or [{}])[0]
        names = {o["item"]: pst.text((rows.get(o["item"]) or {}).get("item_name") or
                                     (b.get("item_name") if o["item"] not in rows else ""), 80) or o["item"] for o in outs}
        carcass = pst.text(part.get("item_name"), 80) or pst.carcass_of(b)
        if not weights[outs[0]["item"]]:
            return _refused("no_main", item=names[outs[0]["item"]])
        if sum(weights.values()) > used + 0.0005:
            return _refused("too_much")
        uoms = {o["item"]: pst.text((rows.get(o["item"]) or {}).get("stock_uom") or (rows.get(o["item"]) or {}).get("uom")
                                   or (b.get("uom") if o["item"] not in rows else "")) for o in outs}
        uoms[pst.carcass_of(b)] = pst.text(part.get("stock_uom") or part.get("uom"))
        company, wh, req = pst.text(settings.get("company")), counter["warehouse"], pst.req_of(body.get("req"))
        se = self._again(door, site, s, req)
        if se is not None and pst.num(se.get("docstatus")) == 1:
            return self._posted_answer(se, "cut", item=carcass, qty=used)
        if pst.v16(b):
            se, why = self._post(door, pst.cut_by_recipe(company, wh, s["name"], req or "", worker, b, used, weights,
                                                         uoms), site=site)
            if why:
                return _refused(why, item=carcass)
            return self._posted_answer(se, "cut", item=carcass, qty=used)
        cuts_in = [(o["item"], weights[o["item"]], uoms[o["item"]]) for o in outs if weights[o["item"]] > 0]
        price = self.prices(door, [i for i, _, _ in cuts_in])
        if se is None:                  # the draft, every cut at no value: the engine reads the carcass's cost onto it
            se, why = self._post(door, pst.repack(company, wh, s["name"], req or "", worker,
                                                  (pst.carcass_of(b), used, uoms[pst.carcass_of(b)]), cuts_in, {}), site=site)
            if why:
                return _refused(why, item=carcass)
        cost = sum(float(r.get("basic_amount") or 0) for r in se.get("items") or [] if r.get("s_warehouse"))
        amounts = pst.cut_amounts(cost, [(i, w, price.get(i)) for i, w, _ in cuts_in])
        # submitted at the draft's own date and time, so the carcass is valued as it was when the rates were worked out
        submit = {"items": pst.with_rates(se, amounts), "docstatus": 1, "set_posting_time": 1}
        try:
            done, why = self._post(door, submit, se["name"], se.get("modified") or "")
        except TenantError as e:        # a site that refuses back-dated entries: submitted now, at today's cost
            if e.kind != "BackDatedStockTransaction":
                raise
            fresh = door.doc("Stock Entry", se["name"])
            done, why = self._post(door, dict(submit, set_posting_time=0), se["name"], fresh.get("modified") or "")
        if why:
            try:                        # never left for someone to submit later: the next tap makes its own
                door.delete("Stock Entry", se["name"])
            except TenantError:
                pass
            return _refused(why, item=carcass)
        priced = any(price.get(i) for i, _, _ in cuts_in)
        return self._posted_answer(done, "cut", item=carcass, qty=used, by_weight=not priced,
                                   no_value=[names[i] for i, _, _ in cuts_in if not amounts.get(i)])

    # ── a production day (Desk): the plan, and the requisition from the main store ──
    def _day_of(self, door, name: str) -> tuple[dict, dict | None, dict | None, str]:
        """(the production day, its settings, its counter, why not) for a press."""
        doc = door.doc(pst.dt("Production Day"), name)
        which = pst.text(doc.get("settings"))
        if not which:
            some = door.rows(pst.dt("Settings"), ["name"], [], limit=2)
            if len(some) != 1:
                return doc, None, None, f"{name}: choose the settings (the company), then press again."
            which = some[0]["name"]
        settings = door.doc(pst.dt("Settings"), which)
        counter = pst.counters(settings).get(pst.text(doc.get("counter"), 80))
        if counter is None:
            names = sorted(pst.counters(settings))
            return doc, settings, None, (f"{name}: type one of the settings' fresh counters in Fresh counter, save, then press "
                                         f"again: {', '.join(names[:5]) or 'none is set yet'}"
                                         f"{f' and {len(names) - 5} more' if len(names) > 5 else ''}.")
        return doc, settings, dict(counter, name=pst.text(doc.get("counter"), 80)), ""

    def left_store(self, door, when: list, stores: list, items, t0: float, notes: bool = True) -> dict:
        """{item: units that left ``stores`` on the days ``when`` filters, in the item's stock unit, returns taken off}:
        the till's own lines, and what the back office or a Handheld delivered of its orders (``no_till``). Each line
        counts on the day its goods left: an order, a changed order and a sale paid now and handed over later count at
        their hand-over, once, whatever its sale's header says (``pst.STILL_HERE``). ``notes`` False: the till's lines alone."""
        here = [["docstatus", "=", 1], *when, [TILL_LINE, "warehouse", "in", stores]]
        mode, of = [TILL_LINE, "transaction_mode"], [TILL_LINE, "custom_original_transaction_mode"]
        still = list(pst.STILL_HERE)
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            left = pool.submit(door.rows_in, TILL, ["items.item_code as item", UNITS], [TILL_LINE, "item_code"], items,
                               [*here, [*mode, "not in", still]], group_by=f"`tab{TILL_LINE}`.item_code")
            back = pool.submit(door.rows_in, TILL, ["items.item_code as item", "items.stock_qty as units",
                                                    "items.pos_invoice_item as row", "return_against as sale"],
                               [TILL_LINE, "item_code"], items,
                               [*here, [*mode, "=", "Sale Return"], [*of, "in", still]])
            rest = pool.submit(self.no_till, door, when, stores, items) if notes else None
            left, back, rest = left.result(), back.result(), rest.result() if notes else []
        if back:                        # a return of goods never handed over: they never left, so nothing came back
            sales = {r["name"]: r.get("consolidated_invoice") for r in door.rows_in(
                TILL, ["name", "consolidated_invoice"], [TILL_LINE, "name"], {r["row"] for r in back if r.get("row")})}
            went = {r.get("row") for r in door.rows_in(     # by the sale that holds the row: a site keeps no index on the row itself
                TILL, ["items.pos_invoice_item as row"], ["custom_deliver_against"], sales, [["docstatus", "=", 1], [*mode, "=", "Delivery"]])}
            back = [dict(r, units=-float(r.get("units") or 0)) for r in back if r.get("row") and r["row"] not in went]
            left += self.never_left(door, back, sales) if notes and back else back
        self.left(t0)
        out: dict = {}
        for r in left + rest:
            if isinstance(r.get("item"), str):
                out[r["item"]] = out.get(r["item"], 0.0) + float(r.get("units") or 0)
        return out

    def never_left(self, door, back: list, sales: dict) -> list:
        """The rows of ``back`` (returns, their units above 0, of goods no till handed over), less what a delivery note took
        out of the store before: a sale paid in full, delivered by the back office, and brought back to the till. ``sales``: {the
        sale that holds the row given back: its invoice}."""
        invoice = {name: inv for name, inv in sales.items() if inv}
        try:
            noted = self.delivered(door, {without_till.KINDS[1][0]: set(invoice.values())}, sales=[{"name": k, "key": v} for k, v in invoice.items()])
        except TenantError as e:
            if e.code != 403:           # a site that has not updated: its app may read no delivery note
                raise
            return back
        gone: dict = {}
        for n in noted:
            at = (n["sales_order"], n["item_code"])
            gone[at] = gone.get(at, 0.0) + float(n["left"])
        out = []
        for r in back:
            at = (invoice.get(r.get("sale")), r["item"])
            took = min(r["units"], max(0.0, gone.get(at, 0.0)))
            gone[at] = gone.get(at, 0.0) - took
            out.append(dict(r, units=r["units"] - took))
        return out

    @staticmethod
    def delivered(door, named: dict, **more) -> list:
        return without_till.delivered(lambda doctype, fields, filters: whole(door.rows(doctype, fields, filters, limit=TAGS_MAX)), named, **more)

    def no_till(self, door, when: list, stores: list, items) -> list:
        """[{item, units}] of the till's orders, and of its sales paid in full, that left ``stores`` on the days ``when``
        filters on a delivery note no till made: in Desk, or on a Handheld (``without_till``); goods returned to the back
        office come off on their own day. An order the till handed over whole needs two reads, side by side. A site that
        has not updated lets the app read no delivery note: its plan stays what it was."""
        line = [["docstatus", "=", 1], *when]
        note, kinds = without_till.NOTE_LINE, without_till.KINDS
        hand = ["custom_sale_order_reference_number", "consolidated_invoice", "custom_deliver_against"]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            notes = pool.submit(door.rows_in, without_till.NOTE, [
                "name", "items.name as line", "items.item_code as item", "items.stock_qty as units",
                *(f"items.{by} as {by}" for by, *_ in kinds)], [note, "item_code"], items,
                [*line, [note, "warehouse", "in", stores]])
            hands = pool.submit(door.rows_in, TILL, ["name", *hand, "items.name as line", "items.item_code as item", "items.stock_qty as units"],
                                [TILL_LINE, "item_code"], items,
                                [*line, [TILL_LINE, "warehouse", "in", stores], [TILL_LINE, "transaction_mode", "=", "Delivery"]])
            try:
                notes = notes.result()
            except TenantError as e:
                if e.code != 403:
                    raise
                print(json.dumps({"note": "delivery notes not read: the site has not updated the app"}), flush=True)
                return []
            hands = hands.result()
        moved: dict = {}                # (order or invoice, item) -> units on the notes, less the till's own hand-overs
        kind: dict = {}
        for n in notes:
            by = next((by for by, *_ in kinds if n.get(by)), None)
            if by:                      # a return counts as a move too, or it would hide the delivery it gives back
                kind[n[by]] = by
                moved[n[by], n["item"]] = moved.get((n[by], n["item"]), 0.0) + abs(float(n.get("units") or 0))
        if not kind:
            return []
        bare = {h[hand[2]] for h in hands if h.get(hand[2]) and not (h.get(hand[0]) or h.get(hand[1]))}
        orders = {o["name"]: o for o in door.rows_in(TILL, ["name", *hand[:2]], ["name"], bare)}     # rung on a till that writes
        for h in hands:                                                                              # neither: its order says which
            by = orders.get(h.get(hand[2])) or h
            at = (by.get(hand[0]) or by.get(hand[1]), h["item"])
            if at in moved:
                moved[at] -= float(h.get("units") or 0)
        paid = {key for (key, _item), units in moved.items() if kind[key] == kinds[1][0] and abs(units) > 1e-6}
        for g in door.rows_in(TILL, ["consolidated_invoice", "items.name as line", "items.item_code as item", "items.stock_qty as units"],
                              ["consolidated_invoice"], paid, [*line, [TILL_LINE, "transaction_mode", "=", "Sale"]]) if paid else []:
            if (g["consolidated_invoice"], g["item"]) in moved:         # a sale's item taken now, beside one paid for and
                moved[g["consolidated_invoice"], g["item"]] -= float(g.get("units") or 0)       # collected later: the till's own note
        named: dict = {}
        for (key, _item), units in moved.items():
            if abs(units) > 1e-6:
                named.setdefault(kind[key], set()).add(key)
        if not named:
            return []
        seen = {n["line"] for n in notes}
        return [{"item": n["item_code"], "units": float(n["left"])} for n in self.delivered(door, named) if n["line"] in seen]

    def done_on(self, door, settings: dict, counter: dict, day: datetime.date) -> tuple[dict, dict]:
        """({item: made}, {item: wasted}) at the counter's stations on ``day``."""
        stations = [r["name"] for r in door.rows(pst.dt("Station"), ["name"],
                                                  [["settings", "=", settings["name"]],
                                                   ["counter", "=", counter["name"]]], limit=500)]
        rows = []
        if stations:
            rows = door.rows("Stock Entry", ["purpose", "items.item_code as item", "items.qty as qty",
                                             "items.s_warehouse as s", "items.t_warehouse as t"],
                             [["posting_date", "=", day.isoformat()], [pst.FIELD_STATION, "in", stations],
                              ["docstatus", "=", 1]], limit=TAGS_MAX)
        return pst.done_of(rows, counter["warehouse"])

    def sold_on(self, door, store: str, days: list) -> set:
        """Which of ``days`` goods left ``store``, whatever they were: handed over at a till, or on a delivery note. An order taken, a
        quotation and a return are not a day's trade. A site that has not updated lets the app read no delivery note. One read a day,
        for its first such sale and no more: a site keeps no index on a line's store, so a read of the eight days together goes through
        every sale of the chain on them (6 seconds at 19,000 a day). The order is the day's own: any other sorts the whole day first."""
        def asked(doctype, day, *line):
            return door.rows(doctype, ["posting_date as day"], [["docstatus", "=", 1], ["is_return", "=", 0], ["posting_date", "=", day.isoformat()], *line],
                             limit=1, order_by="posting_date asc")

        def left(day):
            if asked(TILL, day, [TILL_LINE, "warehouse", "=", store], [TILL_LINE, "transaction_mode", "not in", list(pst.STILL_HERE)]):
                return True
            try:
                return bool(asked(without_till.NOTE, day, [without_till.NOTE_LINE, "warehouse", "=", store]))
            except TenantError as e:
                if e.code != 403:
                    raise
                return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(days)) as pool:
            return {d for d, there in zip(days, pool.map(left, days)) if there}

    def work_day(self, door, site: str, doc: dict, settings: dict, counter: dict, t0: float, stop=None) -> tuple[list, str] | None:
        """(the day's lines, its summary) worked out now and written to the day: what to make (the average of what left
        the counter's store on the last four same weekdays that are over and on which that store sold anything), and what its stations
        made and wasted that day. None when
        someone changed the day meanwhile, or when ``stop`` (asked just before the write) answers something."""
        day = pst.day_of(doc.get("day")) or self.site_now(door, site).date()
        back = pst.same_weekdays(day, self.site_now(door, site).date())
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            opened = pool.submit(self.sold_on, door, counter["warehouse"], back)
            _, make, cuts, _ = self.recipes(door, site, counter)
            days, shut = pst.open_days(back, opened.result())
            days = days or back[:pst.WEEKS]             # nothing sold in all of them: the summary says so
            mine = set(make) | {o["item"] for b in cuts.values() for o in pst.outputs_of(b)}
            sold = pool.submit(self.left_store, door, [["posting_date", "in", [d.isoformat() for d in days]]], [counter["warehouse"]], mine, t0)
            done = pool.submit(self.done_on, door, settings, counter, day)
            due = pool.submit(self.promised, door, site, counter, day, t0) if counter["orders"] else None
            sold, (made, wasted), due = sold.result(), done.result(), due.result() if due else None
        lines = pst.day_lines(pst.plan_of(sold, len(days)), made, wasted, due)
        self.left(t0)
        summary = (f"{self.site_day(door, site, day)} at {counter['name']}: {len(lines)} item{'' if len(lines) == 1 else 's'}; "
                   f"the plan is the average sold or handed over on the last {f'{len(days)} ' if len(days) > 1 else ''}{day.strftime('%A')}"
                   f"{'s' if len(days) > 1 else ''}{' the store was open' if shut or len(days) < pst.WEEKS else ''}.")
        if not mine and counter["orders"]:
            summary += " No item of this counter has a recipe, so nothing is planned."
        elif not mine:
            summary += " No item of this counter has a recipe yet: give each a default BOM."
        elif not sold:
            summary += (f" No sales of these items were found at {counter['warehouse']}: check that the tills sell from "
                        "the counter's store.")
        elif not counter["orders"]:
            summary += " Customers' orders still waiting are not in it."
        if counter["orders"]:
            summary += (" The day's orders could not be read: press again to see them." if due is None else
                        " Ordered is what customers have ordered for this day. The requisition does not add it."
                        + (" A usual day's orders are already in the plan." if sold else ""))
        if shut:                        # last: a press answer is cut at 280 characters, and the day keeps the whole
            named = [self.site_day(door, site, d) for d in reversed(shut)]
            summary += (f" Nothing was sold there on {', '.join(named[:-1])}{' and ' if named[1:] else ''}{named[-1]}, so "
                        f"{'that day is' if not named[1:] else 'those days are'} passed over.")
        if stop and stop():
            return None
        try:
            door.update(pst.dt("Production Day"), doc["name"], {"lines": lines, "summary": summary, "day": day.isoformat(),
                                                                "modified": doc.get("modified"),
                                                                **({"requisition": ""} if stop else {})})   # a canceled one named till now
        except TenantError as e:
            if e.kind == STALE:
                return None
            raise
        return lines, summary

    def plan_day(self, door, site: str, name: str) -> dict:
        """*Work out the day* (``work_day``)."""
        t0 = self.clock()
        doc, settings, counter, why = self._day_of(door, name)
        if why:
            return pst.message(why, "warning")
        got = self.work_day(door, site, doc, settings, counter, t0)
        return pst.message(got[1]) if got else pst.message(CHANGED_DAY, "warning")

    def requisition(self, door, site: str, name: str, needed_by) -> dict:
        """*Raise requisition*: the day worked out again (goods were made since, or an order handed over), then the parts
        of what is still to make (planned less made) from the main store, less what the counter's store holds, as one
        submitted Material Request into the counter's store."""
        t0 = self.clock()
        doc, settings, counter, why = self._day_of(door, name)
        if why:
            return pst.message(why, "warning")
        need_day = pst.day_of(needed_by)
        if need_day is None:
            return pst.message("Choose the day the counter needs it by.", "warning")
        if not counter.get("main_store"):
            return pst.message(f"Set the main store on the counter {counter['name']} in the settings, then press again.",
                               "warning")
        title = f"Production day {name}"[:140]     # the day's own requisition, found by its title as well as its link

        def raised():
            got = door.rows("Material Request", ["name"], [["title", "=", title], ["docstatus", "in", [0, 1]]], limit=1)
            return got[0]["name"] if got else ""
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:      # asked beside the day's reads: a press of a
            first = pool.submit(raised)                                         # far site has seconds, one read after another
            worked = self.work_day(door, site, doc, settings, counter, t0, stop=first.result)
        had = first.result()
        if had:
            if pst.text(doc.get("requisition")) != had:
                door.update(pst.dt("Production Day"), name, {"requisition": had})
            return pst.message(f"{had} is already raised for this day. To ask again, cancel it first.", "warning", refresh=False)
        if worked is None:              # two presses at once: the other one raises it
            return pst.message(CHANGED_DAY, "warning")
        lines, summary = worked
        short = pst.short_of(lines)
        if not short:
            return pst.message("Nothing is left to make: " + ("the day's plan is made." if any(r["planned"] or r["made"] or r["wasted"] for r in lines) else summary), "warning")
        items, boms = self.parts(door, site, short)
        others = OTHER_CUTS if any(not pst.text((items.get(i) or {}).get("default_bom")) for i in short) else ""
        want = pst.need_of(short, items, boms, {})
        if not want:
            return pst.message("No requisition raised: nothing left to make has a recipe of its own." + others, "warning")
        uoms = {i: pst.text((items.get(i) or {}).get("stock_uom")) for i in want}
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            held = pool.submit(door.rows_in, "Bin", ["item_code", "actual_qty"], ["item_code"], want,
                               [["warehouse", "=", counter["warehouse"]]])
            units = pool.submit(door.rows, "UOM", ["name"], [["name", "in", sorted(set(uoms.values()))],
                                                             ["must_be_whole_number", "=", 1]], limit=500)
            again = pool.submit(raised)     # another person's press may have raised it while this one worked
            on_hand = {r.get("item_code"): r.get("actual_qty") for r in held.result()}
            units, had = {r["name"] for r in units.result()}, again.result()
        if had:
            return pst.message(f"{had} is already raised for this day. To ask again, cancel it first.", "warning")
        need = pst.need_of(short, items, boms, on_hand, frozenset(i for i, u in uoms.items() if u in units))
        if not need:
            return pst.message("The counter's store already holds what is left to make. No requisition raised." + others)
        self.left(t0)
        by = self.site_day(door, site, need_day)        # read before the requisition, so a failed read raises none
        try:
            mr = door.insert("Material Request", pst.requisition(pst.text(settings.get("company")),
                                                                   counter["main_store"], counter["warehouse"],
                                                                   need_day.isoformat(), name, need, uoms),
                             timeout=POST_S)
        except TenantError as e:
            if not e.refused or e.code in (401, 403):
                raise
            return pst.message("Nothing was raised: iVendNext did not take the requisition. Check that the day it is "
                               "needed by is today or later, that the main store may send each item, and each item's "
                               "most the counter may hold; then press again.", "warning")
        door.update(pst.dt("Production Day"), name, {"requisition": mr["name"]})
        return pst.message(f"{mr['name']} raised: {len(need)} item{'' if len(need) == 1 else 's'} from "
                           f"{counter['main_store']} to {counter['warehouse']}, needed by {by}." + others)

    # ── the orders due, by day (0.7.0; the rules are in orders.py) ──
    def group_items(self, door, site: str, counter: dict) -> list:
        """The codes of the counter's item group, read once a minute: a disabled item too, since an order placed before still waits."""
        key = (site, "group", counter["item_group"])
        kept = self._kept(self._items, key, ITEM_KEEP_S)
        if kept is None:
            kept = [r["name"] for r in whole(door.rows("Item", ["name"], [["item_group", "=", counter["item_group"]]], limit=TAGS_MAX))]
            self._keep(self._items, key, kept)
        return kept

    def item_words(self, door, site: str, codes) -> dict:
        """{item: its name, its own text, its stock unit}, kept ten minutes: a line's words are the ones that are not its item's."""
        out = {c: self._kept(self._items, (site, "words", c), BOM_KEEP_S) for c in set(codes)}
        for r in door.rows_in("Item", ["name", "item_name", "description", "stock_uom"], ["name"], [c for c, kept in out.items() if kept is None]):
            out[r["name"]] = r
            self._keep(self._items, (site, "words", r["name"]), r)
        return {c: kept or {} for c, kept in out.items()}

    def due(self, door, site: str, counter: dict, frm: str = "", to: str = "", names=lambda: (), t0: float | None = None) -> list:
        """The lines of customers' orders for the counter's items at its store that are due from ``frm`` to ``to`` on the Sales Order or
        on a till order (a line moved at the till has its new day there alone), and every such line of the orders and sales ``names``
        answers; each with its one right day, quantity and words (``orders``). Three rounds of reads, each round side by side. ``t0``:
        a press's clock; no round begins that could outlast it."""
        def round_(calls: list) -> list:
            if t0 is not None and self.clock() - t0 > BUDGET_S - READ_S:
                raise TenantError("the press ran out of time")
            with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(calls))) as pool:
                return [f.result() for f in [pool.submit(c) for c in calls]]
        store, codes = counter["warehouse"], self.group_items(door, site, counter)
        mine = [["docstatus", "=", 1], ["status", "not in", list(orders.HIDDEN)], [ORDER_LINE, "warehouse", "=", store]]
        till = [["docstatus", "=", 1], ["is_return", "=", 0]]
        there = [[TILL_LINE, "target_warehouse", "=", store], [TILL_LINE, "warehouse", "=", store]]
        ref, day, waits = "custom_sale_order_reference_number", "custom_fulfillment_plan_details.delivery_date", [TILL_LINE, "transaction_mode", "=", "FulFillment"]
        lines, sos, sales = [], set(), set()
        if frm:
            when = [[PLAN, "delivery_date", ">=", frm], [PLAN, "delivery_date", "<=", to]]
            lines, moved, paid = round_([
                lambda: door.rows_in(SALES_ORDER, SO_LINE, [ORDER_LINE, "item_code"], codes, [*mine, [ORDER_LINE, "delivery_date", ">=", frm], [ORDER_LINE, "delivery_date", "<=", to]]),
                lambda: door.rows_in(TILL, [f"{ref} as so"], [TILL_LINE, "item_code"], codes, [*till, ["transaction_mode", "=", "Order"], [ref, "is", "set"], *when], ref, there),
                lambda: door.rows_in(TILL, ["name"], [TILL_LINE, "item_code"], codes, [*till, waits, *when], f"`tab{TILL}`.name", there)])
            sos, sales = {r["so"] for r in moved}, {r["name"] for r in paid}
        extra = {n for n in names() if n}
        every = {r["order"] for r in lines} | sos | extra

        def copies(fields, table, *more):
            return lambda: door.rows_in(TILL, [f"{ref} as so", "name", *(f"{table}.{f} as {a}" for f, a in fields)], [ref], every, [*till, ["transaction_mode", "=", "Order"], *more])

        def waiting(fields, table, *more):
            return lambda: door.rows_in(TILL, ["name", *(f"{table}.{f} as {a}" for f, a in fields)], ["name"], sales | extra, [*till, *more])
        plan = [("row_no", "row_no"), ("item", "item"), ("delivery_date", "day")], "custom_fulfillment_plan_details", [PLAN, "row_no", ">", 0]
        text = [("name", "line"), ("idx", "idx"), ("item_code", "item"), ("description", "words")]
        time_ = [("attribute_value", "time")], "custom_pos_invoice_sale_attribute", [DETAIL, "sale_attribute", "=", pst.dt("Collection time")]
        more, heads, texts, plans, times, stext, splans, stimes = round_([
            lambda: door.rows_in(SALES_ORDER, SO_LINE, ["name"], sos | extra, mine),
            lambda: door.rows_in(TILL, [f"{ref} as so", "name", "custom_pos_recall_reference as recall", "creation as made"], [ref], every, [*till, ["transaction_mode", "=", "Order"]]),
            copies([*text, ("so_detail", "so_detail")], "items"), copies(*plan), copies(*time_),
            waiting([*text, ("qty", "qty"), ("stock_qty", "units"), ("uom", "uom"), ("warehouse", "wh"), ("target_warehouse", "to"),
                     ("custom_is_fulfillment_delivered", "done"), ("custom_is_fulfillment_returned", "back")], "items", waits),
            waiting(*plan), waiting(*time_)])
        lines = list({r["line"]: r for r in [*lines, *more] if r.get("item") in set(codes)}.values())
        made: dict = {}
        for r in heads:
            made.setdefault(r["so"], {})[r["name"]] = dict(r, lines=[], plans=[])
        for k, rows in (("lines", texts), ("plans", plans), ("time", times)):
            for r in rows:
                copy = made.get(r["so"], {}).get(r["name"])     # none: a change booked between two of these reads; the next list has it
                if copy and k == "time":
                    copy["time"] = pst.text(r.get("time"))
                elif copy:
                    copy[k].append(r)
        chains = {so: orders.chain(list(by.values())) for so, by in made.items()}
        held: dict = {}
        for r in stext:
            held.setdefault(r["name"], {"name": r["name"], "lines": [], "plans": []})["lines"].append(dict(r, order=r["name"]))
        for r in splans:
            if r["name"] in held:
                held[r["name"]]["plans"].append(r)
        for r in stimes:
            if r["name"] in held:
                held[r["name"]]["time"] = pst.text(r.get("time"))
        paid = [(r, s) for s in held.values() for r in s["lines"] if (r.get("to") or r.get("wh")) == store and r.get("item") in set(codes)]
        asks: dict = {}                 # who added a line that no till order had at first: the till, or head office?
        for r in lines:
            first = orders.unsure(r, chains.get(r["order"]) or [])
            if first:
                asks.setdefault(first["made"], []).append(r["line"])
        items, *added = round_([lambda: self.item_words(door, site, {r["item"] for r in lines} | {r["item"] for r, _ in paid}),
                                *(lambda since=since, rows=rows: door.rows_in(SALES_ORDER, ["items.name as line"], [ORDER_LINE, "name"], rows, [[ORDER_LINE, "creation", ">=", since]])
                                  for since, rows in asks.items())])
        by_till = frozenset(r["line"] for got in added for r in got)
        return [orders.order_line(r, chains.get(r["order"]) or [], items.get(r["item"]) or {}, by_till) for r in lines] + [
            orders.sale_line(r, s, items.get(r["item"]) or {}) for r, s in paid]

    def promised(self, door, site: str, counter: dict, day: datetime.date, t0: float) -> dict | None:
        """{item: units} ordered for the day, or None when they could not be read in time: the plan and its requisition go on without them."""
        try:
            return orders.ordered(self.due(door, site, counter, day.isoformat(), day.isoformat(), t0=t0), day)
        except TenantError as e:
            print(json.dumps({"note": "the day's orders not read", "error": str(e)}), flush=True)
            return None

    NOTE = ["name", "modified", "line", "order_no", "item", "day", "quantity", "ready", "ready_by", "ready_on", "ready_words", "new_words",
            "old_words", "changed_by", "changed_on"]

    def order_list(self, door, site: str, settings: dict, counter: dict, body: dict) -> dict:
        """The counter's list: what was due yesterday and is still here, today, and the seven days after; or the orders whose number ends
        with what was typed, whatever their day."""
        now = self.site_now(door, site)
        frm, to = ((now.date() + datetime.timedelta(days=n)).isoformat() for n in (-1, orders.AHEAD))
        out = {"state": "open", "today": now.date().isoformat(), "read": now.strftime("%H:%M"), "group": counter["item_group"], "store": counter["warehouse"]}
        find = pst.text(body.get("find"), 60).replace("%", "").replace("\\", "")
        if pst.text(body.get("find"), 60):
            if len(find) < FIND_LEAST:
                return _refused("find_more")
            lines = self.found(door, site, counter, find, frm)
            notes = self.notes(door, lines)
            cards = [c for c in orders.cards(lines, notes, "", "9999", {}) if not c.get("gone")]
            return dict(out, cards=[orders.answer(c) for c in cards[:FIND_MOST]], more=len(cards) > FIND_MOST)
        key = (site, settings["name"], counter["name"], frm)

        def of_the_days():
            return whole(door.rows(pst.dt("Order Note"), self.NOTE, [["settings", "=", settings["name"]], ["counter", "=", counter["name"]], ["day", ">=", frm], ["day", "<=", to]], limit=TAGS_MAX))
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            days = pool.submit(of_the_days)
            lines = None if body.get("again") else self._kept(self._due, key, ORDER_KEEP_S)      # again: a tap was refused as out of date
            if lines is None:
                lines = self.due(door, site, counter, frm, to, names=lambda: {n["order_no"] for n in days.result()})
                self._keep(self._due, key, lines)
            notes = {n["name"]: n for n in [*days.result(), *self.notes(door, lines)]}
        gone = [n for n in orders.notes_on(lines, list(notes.values()))[1] if pst.num(n.get("ready"))]
        collected = frozenset(r["line"] for r in door.rows_in(SALES_ORDER, ["items.name as line"], [ORDER_LINE, "name"], {n["line"] for n in gone},
                                                              [[ORDER_LINE, "delivered_qty", ">", 0]])) if gone else frozenset()
        names = {c: i.get("item_name") for c, i in self.item_words(door, site, {n["item"] for n in gone}).items()} if gone else {}
        return dict(out, cards=[orders.answer(c) for c in orders.cards(lines, list(notes.values()), frm, to, names, collected)])

    def notes(self, door, lines: list) -> list:
        return door.rows_in(pst.dt("Order Note"), self.NOTE, ["line"], {ln["line"] for ln in lines})

    def found(self, door, site: str, counter: dict, find: str, frm: str) -> list:
        """The lines still to hand over of the orders whose number is, or ends with, ``find``: a till order's (a changed order's earlier
        numbers too: they are on the customer's receipt), a paid sale's or a Sales Order's."""
        end = "%" + find.replace("_", "\\_")
        store, codes, ref = counter["warehouse"], self.group_items(door, site, counter), "custom_sale_order_reference_number"
        since = (datetime.date.fromisoformat(frm) - datetime.timedelta(days=92)).isoformat()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            tills = pool.submit(door.rows_in, TILL, ["name", f"{ref} as so"], [TILL_LINE, "item_code"], codes,
                                [["docstatus", "=", 1], ["is_return", "=", 0], ["name", "like", end], [PLAN, "delivery_date", ">=", since]], f"`tab{TILL}`.name",
                                [[TILL_LINE, "target_warehouse", "=", store], [TILL_LINE, "warehouse", "=", store]])
            sos = pool.submit(door.rows_in, SALES_ORDER, ["name"], [ORDER_LINE, "item_code"], codes,
                              [["docstatus", "=", 1], ["name", "like", end], [ORDER_LINE, "warehouse", "=", store], [ORDER_LINE, "delivery_date", ">=", since]], f"`tab{SALES_ORDER}`.name")
            names = {r.get("so") or r["name"] for r in tills.result()} | {r["name"] for r in sos.result()}
        return [ln for ln in self.due(door, site, counter, names=lambda: names) if ln["left"] > 0] if names else []

    def _order_line(self, door, site: str, counter: dict, body: dict) -> tuple[dict | None, dict | None, list]:
        """(the line a tap names as it is now, its note, the order's notes: by the order alone, whatever the counter was called then)."""
        line, order = pst.text(body.get("line")), pst.text(body.get("order"))
        lines = [ln for ln in self.due(door, site, counter, names=lambda: {order}) if ln["order"] == order] if order else []
        notes = whole(door.rows(pst.dt("Order Note"), self.NOTE, [["order_no", "=", order]], limit=TAGS_MAX))
        on, _ = orders.notes_on(lines, notes)
        ln = next((x for x in lines if x["line"] == line and x["left"] > 0), None)
        named = pst.text(body.get("note"))          # a canceled or moved cake's card: its own note, whatever took its row since
        note = next((n for n in notes if n["name"] == named), None) if named else on.get(line)
        return ln, note, notes

    def mark(self, door, site: str, s: dict, settings: dict, counter: dict, body: dict, write) -> dict:
        """One tap on an order's card. ``write(card, note, worker, now)`` answers what its note holds from now on, or why not. Two tablets on
        one card: the second one reads again and finds what the first one wrote."""
        worker = self._crew_member(settings, counter, body)
        if not counter["orders"] or not worker:
            return _refused("no_worker" if counter["orders"] else "no_counter")
        for again in (False, True):
            line, note, notes = self._order_line(door, site, counter, body)
            change = write(orders.with_note(line, note or {}) if line else None, note, worker, self.site_now(door, site).replace(tzinfo=None, microsecond=0).isoformat(sep=" "))
            if isinstance(change, str):
                return _refused(change)
            if note and any(n["name"] != note["name"] and n.get("line") == change.get("line") for n in notes):
                change.pop("line", None)        # the row is on another note still: this one is found by its words
            try:
                if change and note:
                    note = dict(note, **door.update(pst.dt("Order Note"), note["name"], dict(change, modified=note.get("modified"))))
                elif change:
                    note = door.insert(pst.dt("Order Note"), dict(change, settings=settings["name"], counter=counter["name"]))
                break
            except TenantError as e:
                if again or e.kind not in (STALE, *TWICE):
                    raise
        if not line or body.get("note"):        # a canceled or moved cake's card cleared: its row may be another cake's now
            return {"state": "marked"}
        return {"state": "marked", "card": orders.answer(orders.with_note(line, note or {}))}

    def ready(self, door, site: str, s: dict, settings: dict, counter: dict, body: dict) -> dict:
        """*Ready*, and the same button taken back. It is the worker's own mark: it posts no stock and tells nobody."""
        want = bool(body.get("ready"))

        def write(card, note, worker, now):
            if not want:                # taken back, or a canceled order's card cleared
                return {"ready": 0} if note and pst.num(note.get("ready")) else {}
            if not card:
                return "order_gone"
            if card["ready"]:
                return {}               # another tablet marked it: its name stays
            if card["v"] != body.get("v"):
                return "order_changed"
            return {"line": card["line"], "order_no": card["order"], "item": card["item"], "day": card["day"], "quantity": card["qty"], "ready": 1,
                    "ready_by": worker, "ready_on": now, "ready_words": card["shown"]}
        return self.mark(door, site, s, settings, counter, body, write)

    def words(self, door, site: str, s: dict, settings: dict, counter: dict, body: dict) -> dict:
        """*Change words*: the customer called. The new words show with the order's own beside them, struck through; the order and its
        receipt keep the first ones. The order's own words typed again take the change back."""
        new = pst.text(body.get("words"), orders.WORDS_MAX + 1)

        def write(card, note, worker, now):
            if not card:
                return "order_gone"
            if len(new) > orders.WORDS_MAX:
                return "words_long"
            if card["v"] != body.get("v"):
                return "order_changed"
            own = card["words"]
            back = new == own
            return {"line": card["line"], "order_no": card["order"], "item": card["item"], **({} if note and pst.num(note.get("ready")) else {"day": card["day"], "quantity": card["qty"]}),
                    "new_words": "" if back else new, "old_words": "" if back else own, "changed_by": worker, "changed_on": now}
        return self.mark(door, site, s, settings, counter, body, write)

    # ── Work out (S54's shape) ──
    def left(self, t0: float) -> float:
        rest = BUDGET_S - (self.clock() - t0)
        if rest <= 0:
            raise TenantError("the press ran out of time")
        return min(READ_S, rest)

    def groups(self, door, keys: list, filters: list, t0: float) -> list:
        """The non-void tags' pieces by ``keys``: one grouped read where the record API allows it, else every row a page
        at a time (``last_read`` says which)."""
        try:
            got = door.rows(pst.dt("Tag"), keys + ["sum(quantity) as pieces"], filters, limit=GROUP_PAGE,
                            group_by=", ".join(keys))
            if all("pieces" in r for r in got) and len(got) < GROUP_PAGE:
                self.last_read = "grouped"
                return got
        except TenantError as e:
            if not e.refused or e.code in (401, 403):
                raise
        rows: list = []
        for page in range(RAW_PAGES):
            self.left(t0)
            got = door.rows(pst.dt("Tag"), keys + ["quantity"], filters, limit=RAW_PAGE, start=page * RAW_PAGE,
                            order_by="name asc")
            rows += got
            if len(got) < RAW_PAGE:
                break
        else:
            raise TenantError("the press ran out of time")   # more tags than one press reads
        self.last_read = "pages"
        out: dict = {}
        for r in rows:
            k = tuple(r.get(x) for x in keys)
            out[k] = out.get(k, 0) + pst.num(r.get("quantity"))
        return [dict(zip(keys, k), pieces=v) for k, v in out.items()]

    def work(self, door, site: str, name: str) -> dict:
        t0 = self.clock()
        doc = door.doc(pst.dt("Report"), name)
        frm, to = pst.day_of(doc.get("from_date")), pst.day_of(doc.get("to_date"))
        if frm is None or to is None or frm > to:
            return pst.message(f"{name}: fill From and To (From first), then press again.", "warning")
        if (to - frm).days >= pst.DAYS_MAX:
            return pst.message(f"{name}: at most {pst.DAYS_MAX} days a report; make a second one for the rest.", "warning")
        which = pst.text(doc.get("settings"))
        if not which:
            some = door.rows(pst.dt("Settings"), ["name"], [], limit=2)
            if len(some) != 1:
                return pst.message(f"{name}: choose the settings (the company) to read, then press again.", "warning")
            which = some[0]["name"]
        settings = door.doc(pst.dt("Settings"), which)
        stations = [r["name"] for r in door.rows(pst.dt("Station"), ["name"], [["settings", "=", which]], limit=500)]
        today = self.site_now(door, site).date()
        weeks = pst.weeks_between(settings, frm, to)
        rows, crows = [], []
        if stations:
            groups = self.groups(door, ["tagged_on", "station", "worker", "hour"],
                                 [["station", "in", stations], ["void", "=", 0], ["tagged_on", ">=", frm.isoformat()],
                                  ["tagged_on", "<=", to.isoformat()]], t0)
            rows = pst.worker_rows(groups)
        if weeks:
            tagged: dict = {}
            if stations:
                for g in self.groups(door, ["colour", "week_start"],
                                     [["station", "in", stations], ["void", "=", 0],
                                      ["week_start", "in", sorted({w.isoformat() for _, w in weeks})]], t0):
                    k = (pst.text(g.get("colour"), 40), pst.text(g.get("week_start"))[:10])
                    tagged[k] = tagged.get(k, 0) + pst.num(g.get("pieces"))
            crows = pst.colour_rows(weeks, tagged, self.sold(door, settings, weeks, today, t0))
        self.left(t0)
        summary = pst.summary_of(rows, crows, frm, to, self._site(door, site)[1])
        door.update(pst.dt("Report"), name, {"worker_rows": rows, "colour_rows": crows, "summary": summary})
        return pst.message(f"{len(rows)} worker row{'' if len(rows) == 1 else 's'} and {len(crows)} colour "
                           f"row{'' if len(crows) == 1 else 's'} written. " + summary)

    def sold(self, door, settings: dict, weeks: list, today: datetime.date, t0: float) -> dict:
        """{(colour, week start): units the till sold of that colour's items in the week's window}, across the places a
        cart can go that are stores (``left_store``)."""
        cats = list(pst.price_points(settings))
        names = sorted({c for c, _ in weeks})
        here = [p["warehouse"] for p in pst.places(settings)]
        if not cats or not here:
            return {}
        items = door.rows("Item", ["name", pst.FIELD_COLOUR], [[pst.FIELD_COLOUR, "in", names],
                                                               ["item_group", "in", cats]], limit=TAGS_MAX)
        colour_of = {r["name"]: pst.text(r.get(pst.FIELD_COLOUR), 40).lower() for r in items}
        stores = [r["name"] for r in door.rows_in("Warehouse", ["name"], ["name"], here, [["custom_is_retail_store", "=", 1]])]
        n = len(pst.colours(settings))
        windows = {(c, w.isoformat()): pst.sold_window(w, n, today) for c, w in weeks}
        ranges = sorted({r for r in windows.values() if r[0] <= r[1]})
        if not ranges or not stores or not colour_of:
            return {}
        def one(r):
            return self.left_store(door, [["posting_date", ">=", r[0].isoformat()], ["posting_date", "<=", r[1].isoformat()]],
                                   stores, colour_of, t0, notes=False)      # a tagged piece leaves by a till; eight weeks' notes would cost the press its time
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(READERS, len(ranges))) as pool:
            by_range = dict(zip(ranges, pool.map(one, ranges)))
        out = {}
        for (colour, start), rng in windows.items():
            per = by_range.get(rng, {})
            out[(colour, start)] = sum(q for item, q in per.items() if colour_of.get(item) == colour.lower())
        return out

    def station_call(self, path: str, raw: bytes) -> tuple[int, dict]:
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if not isinstance(body, dict) or not isinstance(body.get("s"), str):
            return 400, {"state": "unknown"}
        try:
            site, door, s, settings = self.opened(body)
            if path == "/pst/board":
                return 200, self.board(door, site, s, settings, body)
            if path == "/pst/tags":
                return 200, self.tags(door, s)
            if path == "/pst/tag":
                return 200, self.tag(door, site, s, settings, body)
            if path == "/pst/undo":
                return 200, self.undo(door, s, body)
            if path == "/pst/orders":
                counter = pst.counter_of(settings, s)
                return 200, self.order_list(door, site, settings, counter, body) if counter and counter["orders"] else _refused("no_counter")
            if path in FRESH:
                counter = pst.counter_of(settings, s)
                if counter is None:
                    return 200, _refused("no_counter")
                if path in ("/pst/ready", "/pst/words"):
                    return 200, FRESH[path](self, door, site, s, settings, counter, body)
                req = pst.req_of(body.get("req"))
                if not self._once(req):
                    return 200, {"state": "busy_post"}
                try:
                    return 200, FRESH[path](self, door, site, s, settings, counter, body)
                finally:
                    self._done(req)
            if pst.text(s.get("counter"), 80):
                return 200, _refused("no_cart")
            return 200, self.cart(door, site, s, settings, body)
        except _Answer as a:
            return a.code, a.body
        except TenantError as e:
            if e.code == 404:
                return 404, {"state": "unknown"}
            if e.kind in SET_UP or e.code in (401, 403):
                return 200, {"state": "not_set_up"}
            return 503, {"state": "unavailable"}

    # ── every call ──
    def csp(self) -> str:
        return ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'none'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET":
            if path == "/health":
                return _json(200, {"ok": 1, "zones": zones_ok()})
            if path in STATIC:
                fname, ctype = STATIC[path]
                with open(os.path.join(HERE, fname), "rb") as f:
                    data = f.read()
                return 200, data, {"Content-Type": ctype, "Content-Security-Policy": self.csp(),
                                   "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
                                   "Cache-Control": "no-cache"}
            return _json(404, {"error": "not found"})
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path in SUBS:
            return _json(*self.press(SUBS[path], headers, raw))
        if path in ("/pst/board", "/pst/tag", "/pst/undo", "/pst/tags", "/pst/cart", "/pst/orders") or path in FRESH:
            return _json(*self.station_call(path, raw))
        return _json(404, {"error": "not found"})


FRESH = {"/pst/make": Service.make, "/pst/waste": Service.waste_tap, "/pst/cut": Service.cut, "/pst/ready": Service.ready,
         "/pst/words": Service.words}


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status and the time; never the body, a link or a key)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    line = {"request": (headers.get("X-iVendNext-Request-Id") or "-")[:40], "route": path.split("?", 1)[0][:20],
            "status": code, "ms": int((time.monotonic() - t0) * 1000)}
    if path.startswith("/pst/work") and svc.last_read:
        line["tags_read"] = svc.last_read
    print(json.dumps(line), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def _answer(self, method: str):
            raw = None
            if method == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(min(n, 64 * 1024))
            self._send(*handle(svc, method, self.path, self.headers, raw))

        def _send(self, code: int, body: bytes, hdrs: dict):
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
    """As a function on CitiXsys hosting (app.json "runs": "function"; guide chapter 1a). The template's ``function``
    reads the load balancer's call; the answer carries its own content type, because this app also serves a page."""
    if "svc" not in _KEPT:
        _KEPT["svc"] = Service(dict(os.environ))
    method, path, headers, raw = function.request(event)
    code, body, hdrs = handle(_KEPT["svc"], method, path, headers, raw)
    return {"statusCode": code, "statusDescription": f"{code} {'OK' if code == 200 else 'Error'}",
            "isBase64Encoded": False, "headers": hdrs, "body": body.decode("utf-8")}


def env_file(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    conf = dict(os.environ, **(env_file(sys.argv[1]) if len(sys.argv) > 1 else {}))
    one = ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_LINK_SECRET", "IVN_WORK_SECRET")
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in one)):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY, IVN_LINK_SECRET and IVN_WORK_SECRET (one retailer), or "
                         "IVN_LIBRARY_APP with a store (many retailers): the app does not start without a way to check a press")
    svc = Service(conf)
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": pst.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
