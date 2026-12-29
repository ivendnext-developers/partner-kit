#!/usr/bin/env python3
"""S23 — *Checkout limits*: the service behind the shop's check before payment and its capture on scan (standard
library only).

    POST /tgr/check   the shop's signed check (``check/1``)   →  200 {"verdict": "allow" | "refuse" | "approve" | "ask", ...}
    POST /tgr/scan    the shop's signed scan (``capture/1``)  →  200 {"verdict": "confirm", "question": ...}, or, with the
                      shop's *Warn of a shorter-dated batch* on, {"verdict": "notice" | "allow", ...}
    GET  /health      200 {"status": "ok"}
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only
answers presses.

Each route is checked with ITS OWN secret, the one the install made for that service: ``<app>:sub:guard`` for the check,
``<app>:sub:on_scan`` for the scan. The rules are the shop's own: its settings record ``<prefix> Settings`` / ``Default``,
read with the app's integration key and kept one minute (``SETTINGS_TTL``). When the shop cannot be read, the last
rules read are used for up to ten minutes (``SETTINGS_STALE``); after that the service answers 503 and the till applies
the subscription's down answer (``allow_and_flag`` in this manifest: the sale goes on and is flagged). No record yet =
every rule off. The service writes nothing to the shop.

*Question to ask at Pay for a walk-in sale* (a question in the settings record; blank = off) asks that question at the
check of a sale that every other rule allows, when its customer is the store's walk-in: the warehouse's cash customer or the
POS Profile's customer, each read by that one field's name (Warehouse and POS Profile, kept one minute). When those cannot be read the sale is
allowed: it is a reminder, not a gate. A named customer is never asked.

*Limit per customer* (records of their own, ``<prefix> Customer Limit``, read with the settings and kept as long) judges a sale
that sells a listed item, after the refusals above and before the approvals. For a named customer it reads that customer's
submitted till sales of the listed items since the limit's first day, and the numbers and dates of their till orders
(``read_sales``, ``read_orders``: the customer's name goes in the request's body, never in its address), the units of the sale's items, and the site's own
day (``read_day``). It asks for no payment, no price and no other item, and keeps nothing of what a customer bought. A walk-in is
judged on the sale alone. With no listed item on the sale nothing more is read. When something cannot be read, the other
rules still answer, a large sale's approval says that the limit was not checked, and any other sale gets 503. A site that
has not updated to this version has no such record type: that means no limits (``NotUpdated``), never *cannot be read*.
The integration user needs read on POS Invoice and Item (the manifest's ``role_rights``).

*Lowest prices* (the settings record names one of the retailer's price lists) reads the shop at a check that sells a
priced line and is not refused: that list's Item Price rows of the basket's items in the sale's currency that name no
customer, supplier or batch (a price by the pack counts for whole packs, and dates are the store's: ``dated``), about ``PRICE_CHUNK`` bytes of item codes a call, none started once less than ``READ_LEAST`` is left of
``CHECK_BUDGET`` (counted from the call's arrival, the settings read included, inside the check's 3 s); each
item's rows kept one minute and standing in for ten while the shop cannot be read, as the settings are. After that a large
sale is still sent to its approval, saying its lowest prices could not be checked; any other sale gets 503, and the till
applies the down answer. The refusals are worked out first, so a price list that cannot be read never stops one. The integration user
needs read on Item Price (the manifest's ``role_rights`` give it, as for Batch).

*Warn of a shorter-dated batch* reads the shop at each scan: one call to ``ivendnext_mpos.api.v1.get_batch_qty`` for the
store's batches of the item with stock, and each batch's expiry date, by that field's name, kept a day (a batch's expiry
does not change). The answer aims at SCAN_BUDGET (1 s, inside the scan's 1.5 s): each read is given only the time left, a
read is not started once it has run out, and then the answer is a plain allow — a warning missed, never a late one. Bound:
a timeout limits each step of a read (the connection, each piece of the answer), not the read as a whole, so a shop that
answers a byte at a time can hold one read past it; past 1.5 s the till applies the down answer (the item goes on, flagged).

ONE SHOP (env or an env file):
    IVN_CHECK_SECRET   the check's secret (handed back at install as pp_tgr:sub:guard)
    IVN_SCAN_SECRET    the scan's secret (pp_tgr:sub:on_scan)
    IVN_SHOP_URL       the shop's address, e.g. https://shop.example.com
    IVN_SHOP_KEY       the app's integration user's key, "<api key>:<api secret>"
MANY SHOPS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_tgr), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
                       Each shop connects itself after its install and hands over the two secrets and its integration
                       user's key ("user:<email>": "<api key>:<api secret>"); every call names its shop (X-iVendNext-Site).
TGR_PREFIX (default PP TGR; IVENDNEXT TGR for the library's app) · PORT (default 8080)

    python3 service/app.py [service/.env.local]
"""

from __future__ import annotations

import copy
import datetime
import json
import os
import signal
import sys
import threading
import time
import urllib.parse
import zoneinfo
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as TooLate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import guard  # noqa: E402
import keepopen  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

SETTINGS_TTL, SETTINGS_STALE, READ_TIMEOUT = 60, 600, 1.0   # each step of the read inside the scan's 1.5 s (per step, not a wall clock)
WALK_TTL = 60                                 # the store's walk-in names, kept a minute
SCAN_BUDGET, EXPIRY_TTL, EXPIRY_MAX = 1.0, 86400, 5000       # the shelf-life answer's whole time; a batch's expiry, kept a day
NAME_BUDGET = 0.7                             # how long a scan's question waits for its item's name, from the call's arrival
PRICE_FIELDS = ["item_code", "uom", "price_list_rate", "currency", "valid_from", "valid_upto", "packing_unit"]
ZONE = "custom_mpos_time_zone"                # the store's time zone on its Warehouse (*Time Zone*); blank: a price's dates are read in UTC
PRICE_CHUNK = 2000                            # the item codes' bytes per read, as sent (a request line stays under 4 KB)
CHECK_BUDGET, READ_LEAST = 2.2, 0.2           # a check's own time, from its arrival, inside the till's 3 s; the least a read is given
SALE_FIELDS = ["name", "posting_date", "transaction_mode", "custom_deliver_against", "return_against", "items.name as line_name",
               "items.item_code as line_item_code", "items.stock_qty as line_stock_qty"]
ORDER_FIELDS = ["name", "posting_date", "custom_pos_recall_reference", "custom_pos_recall_reference.transaction_mode as from_mode"]
#        route          (secret key, read the context,     answer)
ROUTES = {"/tgr/check": ("guard", guard.check_context, guard.on_check),
          "/tgr/scan": ("on_scan", guard.scan_context, guard.on_scan)}


class ShopUnreadable(Exception):
    pass


class KeyRefused(ShopUnreadable):
    """The shop has handed over no key yet, or answered 401 or 403 to it: judged as the shop unreadable, but named apart:
    *Test connection* then says to press *Connect again*."""


class NotUpdated(ShopUnreadable):
    """The shop refused a read naming a field its record type lacks: a site that has not taken this version yet."""


def _object(raw: bytes) -> dict:
    """The answer's JSON object; anything else (a list, a proxy's page) is unreadable, never a crash."""
    data = json.loads(raw)                      # an empty body is not an answer either
    if not isinstance(data, dict):
        raise ValueError("the answer is not an object")
    return data


def _send(url: str, key: str, path: str, timeout: float, body: dict | None = None) -> tuple[int, bytes]:
    """One read of the shop, ``(status, the answer's bytes)``, on a connection this call of the till already has open when there is
    one (``caller`` gives each call a ``keepopen.Site``). No redirect is followed: a key never travels to another host."""
    try:
        return keepopen.send(url, "GET", path, {"Authorization": f"token {key}", "Accept": "application/json",
                                                **({"Content-Type": "application/json"} if body else {})},
                             json.dumps(body).encode() if body else None, timeout)
    except keepopen.ERRORS as e:                # a cut answer or TLS too
        raise ShopUnreadable(type(e).__name__) from None


def _refused(status: int) -> ShopUnreadable:
    return (KeyRefused if status in (401, 403) else ShopUnreadable)(f"the shop answered {status}")


def _no_such_field(status: int, raw: bytes) -> bool:
    """A refusal of a field that is not there, told by its kind: its words are in the site's own language."""
    try:
        return status == 417 and json.loads(raw or b"{}").get("exc_type") == "DataError"
    except (ValueError, AttributeError):
        return False


def read_settings(url: str, key: str, prefix: str, timeout: float = READ_TIMEOUT) -> dict | None:
    """The shop's ``<prefix> Settings`` record ``Default`` over the record API; ``None`` when the shop says that record does
    not exist yet. Any other 404 (no such record type: a wrong prefix; a wrong address) is unreadable, never "rules off"."""
    path = "/api/resource/" + urllib.parse.quote(f"{prefix} Settings") + "/Default"
    status, raw = _send(url, key, path, timeout)
    if status == 404 and b"DoesNotExistError" in raw and b"Default" in raw:     # the record's own name: the shop says the record type's in its own words
        return None
    if not 200 <= status < 300:
        raise _refused(status)
    try:
        data = _object(raw).get("data")
    except ValueError as e:
        raise ShopUnreadable(type(e).__name__) from None
    if not isinstance(data, dict) or not data:
        raise ShopUnreadable("the answer carries no record")        # a missing record is the 404 above, never a 200
    return data


def _get(url: str, key: str, path: str, timeout: float, body: dict | None = None):
    """``body`` goes in the request's body, which the shop reads as it reads the address: for a customer's name, which no web
    server's log should keep, and for a list of any length (a shop refuses a request line over 4,094 bytes)."""
    status, raw = _send(url, key, path, timeout, body)
    if not 200 <= status < 300:
        raise NotUpdated(f"the shop answered {status}") if _no_such_field(status, raw) else _refused(status)
    try:
        return _object(raw)
    except ValueError as e:
        raise ShopUnreadable(type(e).__name__) from None


def _rows(url: str, key: str, doctype: str, fields: list, filters: list, timeout: float, must: str, limit: int = 0) -> list[dict]:
    """A list read asked for in the request's body. Every row must carry ``must``, a field that was asked for: a shop whose request
    lost its body on the way answers the names of any records, never to be counted."""
    rows = _get(url, key, "/api/resource/" + urllib.parse.quote(doctype), timeout,
                {"fields": json.dumps(fields), "filters": json.dumps(filters), "limit_page_length": limit}).get("data")
    if not isinstance(rows, list) or not all(isinstance(r, dict) and must in r for r in rows):
        raise ShopUnreadable("the shop's answer is not what was asked for")
    return rows


def read_limits(url: str, key: str, prefix: str, timeout: float) -> list[dict]:
    """The *Limit per customer* records, a row for each listed item (``guard.limits_of``)."""
    return _rows(url, key, f"{prefix} Customer Limit", [*guard.LIMIT_FIELDS, "items.item_code as item_code"], [], timeout, "item_code")


def read_updated(url: str, key: str, prefix: str, timeout: float) -> bool:
    """Whether the site has *Limit per customer*: one that has not updated refuses a read naming the settings' hidden field. (It
    refuses the record type it lacks as it refuses one the app has no right to, so that answer alone says neither.)"""
    try:
        _get(url, key, "/api/resource/" + urllib.parse.quote(f"{prefix} Settings") + "?" + urllib.parse.urlencode(
            {"fields": json.dumps(["name", "with_limits"]), "limit_page_length": 1}), timeout)
    except NotUpdated:
        return False
    return True


def read_sizes(url: str, key: str, items: list, timeout: float) -> list[dict]:
    """Every size of the styles among ``items``."""
    return _rows(url, key, "Item", ["name", "variant_of"], [["variant_of", "in", items]], timeout, "variant_of")


def read_units(url: str, key: str, items: list, timeout: float) -> dict:
    """The items' units, ``{item: (stock unit, {unit: how many stock units it holds})}``: those columns by name, never an item's own
    record, which carries its cost and its suppliers."""
    out: dict = {}
    for r in _rows(url, key, "Item", ["name", "stock_uom", "uoms.uom as unit", "uoms.conversion_factor as holds"], [["name", "in", items]], timeout, "holds"):
        out.setdefault(r["name"], (r.get("stock_uom"), {}))[1][r.get("unit")] = float(r["holds"] or 0)
    return out


def read_sales(url: str, key: str, customer: str, items: list, since: str, timeout: float) -> list[dict]:
    """The lines of ``items`` in the customer's submitted till documents dated ``since`` or later, each with its document's head."""
    rows = _rows(url, key, "POS Invoice", SALE_FIELDS, [["customer", "=", customer], ["docstatus", "=", 1], ["posting_date", ">=", since],
                                                        ["POS Invoice Item", "item_code", "in", items]], timeout, "line_name")
    return list({r["line_name"]: r for r in rows if r["line_name"]}.values())


def read_orders(url: str, key: str, customer: str, since: str, timeout: float) -> list[dict]:
    """The customer's till orders dated ``since`` or later, each with the document it was made from: an order that was changed is
    a new document, dated the day of the change."""
    return _rows(url, key, "POS Invoice", ORDER_FIELDS, [["customer", "=", customer], ["docstatus", "=", 1], ["posting_date", ">=", since],
                                                         ["transaction_mode", "=", "Order"], ["is_return", "=", 0]], timeout, "from_mode")


def read_right(url: str, key: str, doctype: str, timeout: float) -> None:
    """Whether the app may read a record type: asked for the one record that nobody has (``Service.readable``)."""
    _rows(url, key, doctype, ["name"], [["name", "=", "-"]], timeout, "name", 1)


def read_day(url: str, key: str, timeout: float) -> str:
    """The site's own day, on which its sales are dated, or ``""`` when no sale can say. The app has no right to the site's time
    zone, so it asks for one till sale of *today*, which the site works out on its own clock; before the first sale of
    a day, for one of *yesterday*."""
    for word, days in (("today", 0), ("yesterday", 1)):
        rows = _rows(url, key, "POS Invoice", ["posting_date"], [["posting_date", "Timespan", word]], timeout, "posting_date", 1)
        if rows:
            return (datetime.date.fromisoformat(str(rows[0]["posting_date"])[:10]) + datetime.timedelta(days=days)).isoformat()
    return ""


def read_batches(url: str, key: str, item: str, store: str, timeout: float) -> list[tuple[str, float]]:
    """The store's batches of the item with stock, as the shop computes them: ``[(batch, quantity)]``. The integration
    user needs read on Batch (the manifest's ``role_rights`` give it, with Item Price)."""
    q = urllib.parse.urlencode({"item_code": item, "warehouse": store})
    rows = _get(url, key, "/api/method/ivendnext_mpos.api.v1.get_batch_qty?" + q, timeout).get("message") or []
    return [(str(r.get("batch_no")), float(r.get("qty") or 0)) for r in rows if isinstance(r, dict) and r.get("batch_no")]


def read_field(url: str, key: str, doctype: str, name: str, field: str, timeout: float) -> str:
    """One field of one of the shop's records, asked for by name, so that nothing else of the record leaves the shop: a batch
    opened whole brings its supplier, a POS Profile the sign-in name of everyone assigned to it, a store its phone and address.
    ``""`` when it is blank. A record the shop does not show is an empty list, and unreadable."""
    q = urllib.parse.urlencode({"fields": json.dumps([field]), "filters": json.dumps([["name", "=", name]]), "limit_page_length": 1})
    rows = _get(url, key, "/api/resource/" + urllib.parse.quote(doctype) + "?" + q, timeout).get("data")
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        raise ShopUnreadable("the shop did not show the record")
    return str(rows[0].get(field) or "")


def read_expiry(url: str, key: str, batch: str, timeout: float) -> str:
    """A batch's expiry date (``YYYY-MM-DD``), or ``""`` when it has none."""
    return read_field(url, key, "Batch", batch, "expiry_date", timeout)[:10]


def read_lowest(url: str, key: str, price_list: str, items: list[str], currency: str,
                timeout: float = READ_TIMEOUT) -> list[dict]:
    """The retailer's Item Price rows of its *Lowest prices* list for these items, in the sale's currency, naming no customer,
    supplier or batch (``guard.lowest_prices`` picks from them, and would skip such a row if one came)."""
    q = urllib.parse.urlencode({"fields": json.dumps(PRICE_FIELDS), "limit_page_length": 0, "filters": json.dumps(
        [["price_list", "=", price_list], ["item_code", "in", items], ["currency", "=", currency],
         ["customer", "is", "not set"], ["supplier", "is", "not set"], ["batch_no", "is", "not set"]])})
    rows = _get(url, key, "/api/resource/" + urllib.parse.quote("Item Price") + "?" + q, timeout).get("data")
    if not isinstance(rows, list):
        raise ShopUnreadable("the shop's prices are not a list")
    return [r for r in rows if isinstance(r, dict)]


def read_walk_in(url: str, key: str, store: str, profile: str, left=lambda: READ_TIMEOUT) -> tuple[str, str]:
    """The store's walk-in names, as the till decides them: ``(the warehouse's cash customer, the POS Profile's customer)``,
    each ``""`` when blank, and that field alone (``read_field``). ``left()`` is the time the check has left, asked again
    before each read, so both reads share one deadline, side by side. The integration user needs read on Warehouse and POS Profile
    (the manifest's ``role_rights`` give it)."""
    pool, jobs = ThreadPoolExecutor(max_workers=2), []
    try:
        for doctype, name, field in (("Warehouse", store, "custom_cash_customer"), ("POS Profile", profile, "customer")):
            time_left = left()
            if name and time_left < READ_LEAST:
                raise ShopUnreadable("the walk-in took too long")
            jobs.append(pool.submit(read_field, url, key, doctype, name, field, min(time_left, READ_TIMEOUT)) if name else None)
        return tuple(job.result() if job else "" for job in jobs)
    finally:
        pool.shutdown(wait=False)


def read_zone(url: str, key: str, store: str, timeout: float) -> str:
    """The store's time zone, or ``""`` when its Warehouse has none."""
    return read_field(url, key, "Warehouse", store, ZONE, timeout)


def utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _chunks(items: list[str]):
    """The items in reads whose codes, as ``read_lowest``'s query string carries them, stay within PRICE_CHUNK bytes."""
    chunk, size = [], 0
    for it in items:
        n = len(urllib.parse.quote_plus(json.dumps(it))) + 4          # the code and its ", " as urlencode sends them
        if chunk and size + n > PRICE_CHUNK:
            yield chunk
            chunk, size = [], 0
        chunk.append(it)
        size += n
    if chunk:
        yield chunk


READS = {"limits": read_limits, "updated": read_updated, "sizes": read_sizes, "units": read_units, "sales": read_sales,
         "orders": read_orders, "day": read_day, "right": read_right}


class Service:
    def __init__(self, conf: dict, store=None, reader=read_settings, clock=time.monotonic,
                 batches=read_batches, expiry=read_expiry, prices=read_lowest, now=utc_now, zone=read_zone, walk=read_walk_in,
                 reads=None, called=read_field):
        self.prefix = (conf.get("TGR_PREFIX") or "PP TGR").strip()
        self.app = oneshop.value(conf, oneshop.MANY)
        self.reader, self.clock, self.cache, self.lock = reader, clock, {}, threading.Lock()
        self.batches, self.expiry, self.expiries = batches, expiry, {}
        self.prices, self.now, self.lowest_cache = prices, now, {}
        self.zone, self.zone_cache = zone, {}
        self.walk, self.walk_cache = walk, {}
        self.reads = {**READS, **(reads or {})}         # *Limit per customer*'s reads
        self.limits_cache, self.units_cache, self.day_cache = {}, {}, {}
        self.called, self.names = called, {}
        if self.app:                                    # many shops: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one shop, from the settings
            one = oneshop.settings(conf, ["IVN_CHECK_SECRET", "IVN_SCAN_SECRET", "IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.secrets = {"guard": one["IVN_CHECK_SECRET"], "on_scan": one["IVN_SCAN_SECRET"]}
            self.shop = {"url": one["IVN_SHOP_URL"], "key": one["IVN_SHOP_KEY"]}

    def caller(self, route_key: str, headers) -> tuple[str, list[str], dict | None]:
        """(the shop's name for the cache, the secrets this route's call may be signed with, the shop's address, which keeps its
        connections open while this call is answered, and key)."""
        if not self.app:
            return "-", [self.secrets[route_key]], {**self.shop, "url": keepopen.Site(self.shop["url"])}
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{route_key}")]
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        shop = {"url": keepopen.Site(record["url"]), "key": record["secrets"][users[0]]} if record and users else None
        return site or "", secrets, shop

    def rules(self, name: str, shop: dict | None) -> dict:
        """The shop's rules, kept SETTINGS_TTL seconds; the last ones read stand in for SETTINGS_STALE if the shop is down."""
        now = self.clock()
        with self.lock:
            hit = self.cache.get(name)
        if hit and now - hit[0] < SETTINGS_TTL:
            return hit[1]
        try:
            if not shop:
                raise KeyRefused("the shop has not handed over its integration user's key")
            rules = guard.settings_of(self.reader(shop["url"], shop["key"], self.prefix))
        except ShopUnreadable:
            if hit and now - hit[0] < SETTINGS_STALE:
                return hit[1]
            raise
        with self.lock:
            self.cache[name] = (now, rules)
        return rules

    def left(self, t0: float) -> float:
        """The time this check has left, for a read about to start."""
        left = CHECK_BUDGET - (self.clock() - t0)
        if left < READ_LEAST:
            raise ShopUnreadable("the check ran out of time")
        return left

    def side_by_side(self, t0: float, calls: dict) -> dict:
        """Every call's answer, all started at once: ``{name: its answer, or the ShopUnreadable it raised}``. None is waited for
        past the check's own time: a read still waiting then is left behind, and never holds the answer back."""
        pool, out = ThreadPoolExecutor(max_workers=len(calls)), {}
        try:
            jobs = {k: pool.submit(*call) for k, call in calls.items()}
            for k, job in jobs.items():
                try:
                    out[k] = job.result(max(0.0, CHECK_BUDGET - (self.clock() - t0)))
                except TooLate:
                    out[k] = ShopUnreadable("the shop did not answer in time")
                except ShopUnreadable as e:
                    out[k] = e
            return out
        finally:
            pool.shutdown(wait=False)

    def all_of(self, t0: float, calls: dict) -> dict:
        """``side_by_side`` where every answer is needed."""
        out = self.side_by_side(t0, calls)
        for v in out.values():
            if isinstance(v, ShopUnreadable):
                raise v
        return out

    def limits(self, name: str, shop: dict | None, t0: float) -> list:
        """The shop's *Limit per customer* records with every size of a listed style, kept as the settings are. Those whose dates
        are past, or still to come, are left out. A site that has not updated has none."""
        now = self.clock()
        with self.lock:
            hit = self.limits_cache.get(name)
        if hit and now - hit[0] < SETTINGS_TTL:
            return hit[1]
        try:
            if not shop:
                raise KeyRefused("the shop has not handed over its integration user's key")
            at, left = (shop["url"], shop["key"]), self.left(t0)
            if hit:                                     # on a slow site the last limits stand in while there is time to use them
                left = min(left, READ_TIMEOUT)
            got = self.side_by_side(t0, {k: (self.reads[k], *at, self.prefix, left) for k in ("limits", "updated")})
            found = []
            if got["updated"] is not False:
                if isinstance(got["limits"], ShopUnreadable):
                    raise got["limits"]
                found = [lim for lim in guard.limits_of(got["limits"]) if any(guard.is_live(lim, d) for d in self.days())]
            if found:
                items = sorted({it for lim in found for it in lim["items"]})
                sizes = self.all_of(t0, {"sizes": (self.reads["sizes"], *at, items, self.left(t0))})["sizes"]
                found = guard.with_sizes(found, sizes)
        except ShopUnreadable:
            if hit and now - hit[0] < SETTINGS_STALE:
                return hit[1]
            raise
        with self.lock:
            self.limits_cache[name] = (now, found)
        return found

    def days(self) -> list[str]:
        """UTC's own day, the one before and the one after: the site's is one of them."""
        return [(self.now() + datetime.timedelta(days=n)).date().isoformat() for n in (0, -1, 1)]

    def day(self, name: str, shop: dict, t0: float) -> str:
        """The site's own day, kept a minute; UTC's when no till sale of today or yesterday can say it."""
        now = self.clock()
        with self.lock:
            hit = self.day_cache.get(name)
        if not hit or now - hit[0] >= WALK_TTL:
            hit = (now, self.reads["day"](shop["url"], shop["key"], self.left(t0)) or self.days()[0])
            with self.lock:
                self.day_cache[name] = hit
        return hit[1]

    def units(self, name: str, shop: dict, items: list, t0: float) -> dict:
        """The items' units, each kept a minute."""
        now = self.clock()
        with self.lock:
            out = {it: hit[1] for it in items if (hit := self.units_cache.get((name, it))) and now - hit[0] < SETTINGS_TTL}
        missing = [it for it in items if it not in out]
        if missing:
            read = self.reads["units"](shop["url"], shop["key"], missing, self.left(t0))
            if set(missing) - set(read):
                raise ShopUnreadable("an item could not be read")
            with self.lock:
                if len(self.units_cache) >= EXPIRY_MAX:
                    self.units_cache.clear()
                self.units_cache.update({(name, it): (now, read[it]) for it in missing})
            out.update(read)
        return out

    def limited(self, name: str, shop: dict | None, ctx: dict, limits: list, t0: float) -> dict | None:
        """*Limit per customer*: the refusal of a sale that goes over one, else ``None``. Raises ``ShopUnreadable`` when it could
        not be judged: with the walk-in's names unread too, or the walk-ins' own sales would be added up as one person's."""
        changes = ctx.get("changes_order") or ""
        if str(ctx.get("sale_ref") or "").startswith(guard.CHANGE) and not changes:
            return None                                 # before release 27.1.0 nothing says which order is changed
        limits = [lim for lim in limits if guard.touches(lim, ctx)]
        if not limits:
            return None
        if not shop:
            raise KeyRefused("the shop has not handed over its integration user's key")
        customer, swap = ctx.get("customer") or "", (ctx.get("exchange_of") or {}).get("lines") or []
        listed = sorted({ln["item_code"] for ln in [*ctx["lines"], *swap] if any(ln.get("item_code") in lim["items"] for lim in limits)})
        got = self.all_of(t0, {"day": (self.day, name, shop, t0), "units": (self.units, name, shop, listed, t0),
                               **({"names": (self.walk_ins, name, shop, ctx, t0)} if customer else {})})
        limits, sales, orders = [lim for lim in limits if guard.is_live(lim, got["day"])], [], []
        if limits and customer and not guard.is_walk_in(customer, *got["names"]):
            keys = {(lim["name"], lim["items"][ln["item_code"]]) for lim in limits for ln in guard.sold_lines(ctx) if ln.get("item_code") in lim["items"]}
            items = sorted({it for lim in limits for it, key in lim["items"].items() if (lim["name"], key) in keys})
            since, at = min(guard.start_of(lim, got["day"]) for lim in limits), (shop["url"], shop["key"], customer)
            bought = self.all_of(t0, {"sales": (self.reads["sales"], *at, items, since, self.left(t0)),
                                      "orders": (self.reads["orders"], *at, since, self.left(t0))})
            sales, orders = bought["sales"], bought["orders"]
        try:
            return guard.over_limit(ctx, limits, got["day"], got["units"], sales, orders)
        except (ValueError, KeyError, TypeError) as e:
            raise ShopUnreadable(type(e).__name__) from None

    def lowest(self, name: str, shop: dict | None, ctx: dict, rules: dict, t0: float) -> dict:
        """*Lowest prices*: ``guard.lowest_prices`` of the basket's priced sold items, read in chunks (``_chunks``) for the
        items not read in the last SETTINGS_TTL; an item's last rows stand in for SETTINGS_STALE while the shop cannot be read."""
        plist = rules["lowest_list"]
        items = sorted({ln["item_code"] for ln in guard.sold_lines(ctx) if ln["rate_minor"] > 0 and ln.get("item_code")})
        if not plist or not items:
            return {}
        now, rows, missing, mine_key = self.clock(), [], [], (name, plist)      # per shop: two shops may name one list
        with self.lock:
            hits = {it: self.lowest_cache.get(mine_key + (it,)) for it in items}
        for it in items:
            if hits[it] and now - hits[it][0] < SETTINGS_TTL:
                rows += hits[it][1]
            else:
                missing.append(it)
        if missing:
            todo = list(missing)
            try:
                if not shop:
                    raise KeyRefused("the shop has not handed over its integration user's key")
                for chunk in _chunks(missing):
                    left = CHECK_BUDGET - (self.clock() - t0)
                    if left < READ_LEAST:
                        raise ShopUnreadable("the prices took too long")
                    read = self.prices(shop["url"], shop["key"], plist, chunk, ctx.get("currency") or "",
                                       min(READ_TIMEOUT, left))
                    with self.lock:                 # each chunk kept as it comes: the next press reads only the rest
                        if len(self.lowest_cache) >= EXPIRY_MAX:
                            self.lowest_cache.clear()
                        for it in chunk:
                            mine = [r for r in read if r.get("item_code") == it]
                            self.lowest_cache[mine_key + (it,)] = (now, mine)
                            rows += mine
                            todo.remove(it)
            except ShopUnreadable:
                for it in todo:
                    if not (hits[it] and now - hits[it][0] < SETTINGS_STALE):
                        raise
                    rows += hits[it][1]
        return self.dated(name, shop, ctx, rows, t0)

    def dated(self, name: str, shop: dict | None, ctx: dict, rows: list, t0: float) -> dict:
        """The lowest prices on the store's own day. Its time zone is read (and kept a minute) only when a price that starts or
        ends about today makes the day matter; the last one read stands in while it cannot be. With none set, the day is the
        site's own (``day``); when that cannot be read either, UTC's."""
        now, days = self.now(), self.days()
        lowest = [guard.lowest_prices(rows, ctx.get("currency") or "", d) for d in days]
        if lowest[0] == lowest[1] == lowest[2]:
            return lowest[0]
        store = ctx.get("store") or ""
        with self.lock:
            hit = self.zone_cache.get((name, store))
        left = CHECK_BUDGET - (self.clock() - t0)
        if shop and store and left >= READ_LEAST and (not hit or self.clock() - hit[0] >= WALK_TTL):
            try:
                hit = (self.clock(), self.zone(shop["url"], shop["key"], store, min(READ_TIMEOUT, left)))
                with self.lock:
                    if len(self.zone_cache) >= EXPIRY_MAX:
                        self.zone_cache.clear()
                    self.zone_cache[(name, store)] = hit
            except ShopUnreadable:
                pass
        try:
            if hit and hit[1]:
                return lowest[days.index(now.astimezone(zoneinfo.ZoneInfo(hit[1])).date().isoformat())]
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            pass
        try:
            return lowest[days.index(self.all_of(t0, {"day": (self.day, name, shop, t0)})["day"])] if shop else lowest[0]
        except (ShopUnreadable, ValueError):            # a site that has not updated gives the app no right to a sale
            return lowest[0]

    def item_name(self, name: str, shop: dict | None, item: str) -> str:
        """The name the cashier knows a scanned item by, kept a day: that one field of it. A site that has not updated since the app reads
        items refuses it: no name, asked again after ten minutes."""
        with self.lock:
            hit = self.names.get((name, item))
        if hit and self.clock() - hit[0] < EXPIRY_TTL:
            return hit[1]
        if not shop:
            raise KeyRefused("the shop has not handed over its integration user's key")
        at = self.clock()
        try:
            called = self.called(shop["url"], shop["key"], "Item", item, "item_name", READ_TIMEOUT)
        except KeyRefused:
            called, at = "", at - EXPIRY_TTL + SETTINGS_STALE
        with self.lock:
            if len(self.names) >= EXPIRY_MAX:
                self.names.clear()
            self.names[(name, item)] = (at, called)
        return called

    def walk_ins(self, name: str, shop: dict | None, ctx: dict, t0: float) -> tuple[str, str]:
        """The store's walk-in names (``read_walk_in``), kept a minute for each store and POS Profile."""
        store, profile, now = ctx.get("store") or "", ctx.get("pos_profile") or "", self.clock()
        key = (name, store, profile)
        with self.lock:
            hit = self.walk_cache.get(key)
        if hit and now - hit[0] < WALK_TTL:
            return hit[1]
        if not shop:
            raise KeyRefused("the shop has not handed over its integration user's key")
        names = self.walk(shop["url"], shop["key"], store, profile, lambda: CHECK_BUDGET - (self.clock() - t0))
        with self.lock:
            if len(self.walk_cache) >= EXPIRY_MAX:
                self.walk_cache.clear()
            self.walk_cache[key] = (now, names)
        return names

    def reminder(self, name: str, shop: dict | None, ctx: dict, rules: dict, t0: float) -> dict:
        """*Question to ask at Pay for a walk-in sale*, for a sale the other rules allow. The store's walk-in is read once a
        minute per store and profile. FAIL-SAFE: a reminder is not a gate, so when the walk-in cannot be read (the shop is
        down, the key is gone, the time is spent) the answer is allow, never a refusal and never a 503."""
        customer = ctx.get("customer") or ""
        try:
            names = self.walk_ins(name, shop, ctx, t0) if customer else ("", "")
            return guard.walk_in_question(ctx, rules, guard.is_walk_in(customer, *names))
        except Exception as e:                      # whatever goes wrong with the walk-in: allow, it is a reminder
            print(json.dumps({"route": "/tgr/check", "walk_in": "unread", "error": type(e).__name__}), flush=True)
            return {"verdict": "allow"}

    @staticmethod
    def named(ctx: dict, called, left: float):
        """Puts the scanned item's name on its line (the till sends its code alone). One not read in time leaves the code."""
        try:
            ctx["line"]["item_name"] = called.result(max(0.0, left))
        except (ShopUnreadable, TooLate):
            pass

    def shelf(self, name: str, shop: dict, ctx: dict, t0: float, called) -> dict:
        """*Warn of a shorter-dated batch*: read the store's batches and their expiry dates inside SCAN_BUDGET, counted
        from ``t0``; when the shop cannot be read in time the answer is allow (the item goes on, nothing is shown)."""
        def left():
            return SCAN_BUDGET - (self.clock() - t0)
        try:
            if left() <= 0:
                return {"verdict": "allow"}
            line = ctx["line"]
            stock = self.batches(shop["url"], shop["key"], line["item_code"], ctx.get("store") or "", left())
            dated = []
            for batch, qty in stock:
                if qty <= 0:
                    continue
                hit = self.expiries.get((name, batch))
                if not hit or self.clock() - hit[0] >= EXPIRY_TTL:
                    if left() <= 0:
                        return {"verdict": "allow"}
                    hit = (self.clock(), self.expiry(shop["url"], shop["key"], batch, left()))
                    with self.lock:
                        if len(self.expiries) >= EXPIRY_MAX:
                            self.expiries.clear()
                        self.expiries[(name, batch)] = hit
                if hit[1]:
                    dated.append((hit[1], batch))
            if left() <= 0:                         # the answer would come too late to show: never a late warning
                return {"verdict": "allow"}
            self.named(ctx, called, 0.0)            # read beside all this, and never waited for
            return guard.on_scan_shelf(ctx, dated)
        except Exception:                           # any failure of the read (an answer of the wrong shape included): a plain allow
            return {"verdict": "allow"}

    def readable(self, name: str, shop: dict | None, route_key: str, t0: float):
        """Raises unless a call could be judged now: the settings, the limits, and what each rule the retailer has switched on asks
        for, of records that nobody has, with nothing kept from an earlier call. A warning or a question that cannot be read is
        silent at the till, so its rights are asked for too."""
        now = copy.copy(self)
        now.cache, now.limits_cache = {}, {}
        got = self.all_of(t0, {"rules": (now.rules, name, shop), **({"limits": (now.limits, name, shop, t0)} if route_key == "guard" else {})})
        rules, limits, asks = got["rules"], got.get("limits"), []
        if route_key == "on_scan":
            asks += ["Batch"] if rules["shelf_warning"] else []
        else:
            asks += ["POS Invoice", "Item"] if limits else []
            asks += ["Warehouse", "POS Profile"] if limits or rules["walk_in_question"] else []
            asks += ["Item Price"] if rules["lowest_list"] else []
        if asks:
            self.all_of(t0, {dt: (self.reads["right"], shop["url"], shop["key"], dt, self.left(t0)) for dt in asks})

    def answer(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        t0 = self.clock()
        if path not in ROUTES:
            return 404, {"error": "not found"}
        route_key, read, decide = ROUTES[path]
        try:
            name, secrets, shop = self.caller(route_key, headers)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(guard.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; no call is judged, only whether one could be
            return testcall.answer(route_key, lambda: self.readable(name, shop, route_key, t0), KeyRefused)
        try:
            ctx = read(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if path == "/tgr/check" and ctx["stage"] != "sale" and not guard.sold_lines(ctx):
            return 200, {"verdict": "allow"}            # a plain return sells nothing: no need to read the shop
        pool = ThreadPoolExecutor(max_workers=1)        # beside the settings: a check's limits, or the name of a scan's item
        try:
            limits = pool.submit(self.limits, name, shop, t0) if path == "/tgr/check" else None
            called = pool.submit(self.item_name, name, shop, ctx["line"]["item_code"]) if path == "/tgr/scan" else None
            rules = self.rules(name, shop)
        except ShopUnreadable:
            return 503, {"error": "the shop's settings cannot be read"}
        finally:
            pool.shutdown(wait=False)
        if path == "/tgr/scan" and rules["shelf_warning"]:
            return 200, self.shelf(name, shop, ctx, t0, called)
        if path == "/tgr/scan":
            self.named(ctx, called, NAME_BUDGET - (self.clock() - t0))
        if path == "/tgr/check":
            refused = guard.refusal(ctx, rules)          # first, and from the settings alone: never lost to a price read
            if refused:
                return 200, refused
            unread, lowest = [], {}
            try:
                refused = self.limited(name, shop, ctx, limits.result(max(0.0, CHECK_BUDGET - (self.clock() - t0))), t0)
                if refused:
                    return 200, refused
            except (ShopUnreadable, TooLate):
                unread.append("limit per customer")
            try:
                lowest = self.lowest(name, shop, ctx, rules, t0)
            except ShopUnreadable:
                unread.append("lowest prices")
            out = guard.on_check(ctx, rules, lowest, unchecked="Its " + " and ".join(unread) if unread else "")
            if unread:                                   # a large sale still goes to its approval, saying so
                return (200, out) if out["verdict"] != "allow" else (503, {"error": f"the shop's {' and '.join(unread)} cannot be read"})
            if out["verdict"] == "allow" and rules["walk_in_question"] and ctx["stage"] == "sale" and not ctx.get("exchange_of"):
                return 200, self.reminder(name, shop, ctx, rules, t0)     # last: after every refusal and approval
            return 200, out
        return 200, decide(ctx, rules)

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """One call: (status, answer). The web server below and the function entry both call this."""
        if method == "GET":
            return (200, {"status": "ok"}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        return self.answer(path, headers, raw)


def _log(log, rid: str, path: str, code: int, t0: float):
    """One line per call: never the body, the context, a secret or a signature."""
    log.write(json.dumps({"request": rid, "route": path[:40], "status": code, "ms": int((time.monotonic() - t0) * 1000)}) + "\n")
    log.flush()


def make_server(svc: Service, port: int, log=sys.stdout):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _send(self, code: int, body: dict):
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

        def log_message(self, fmt, *args):     # the framework's own access line carries the path; keep it off
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
    """The function's call: the answer, and one log line."""
    t0 = time.monotonic()
    code, out = svc.handle(method, path, headers, raw)
    _log(sys.stdout, (headers.get("X-iVendNext-Request-Id") or "-")[:40], path, code, t0)
    return code, out


# As a function on CitiXsys hosting (app.json "runs": "function"; guide chapter 1a): settings from the environment.
lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle)


def env_file(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    conf = dict(os.environ, **(env_file(sys.argv[1]) if len(sys.argv) > 1 else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_CHECK_SECRET", "IVN_SCAN_SECRET", "IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_CHECK_SECRET, IVN_SCAN_SECRET, IVN_SHOP_URL and IVN_SHOP_KEY (one shop), "
                         "or IVN_LIBRARY_APP with a store (many shops): the app does not start without a way to check a call")
    srv = make_server(Service(conf), int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1]}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
