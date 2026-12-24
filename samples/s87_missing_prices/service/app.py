#!/usr/bin/env python3
"""S87 — *Missing prices*: the service that asks the till, each night, which items have no price on a store's price list, and
keeps the list of them on the retailer's site (standard library only).

    a schedule ``pass`` (every hour): for each connected retailer,
        1. at the first call between 02:00 and 06:00 on the site's own clock with no check made today, the night's check
           (``night``): for each price list the tills use, the items whose price rows do not already say they have a price are
           asked of the till (``item_prices``), a line is added for each one missing, *Why*, *Stores* and *On hand* are
           brought up to date, and the lines that were put right go. The check record is written last;
        2. at every other call, the lines there are, and nothing else (``look_again``): a line goes within about an hour of
           a price, a tick or an item group being put right.
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

Every read and write is made with the app's own integration user's key (that user's rights): read on POS Profile, Item, Item
Group, Item Price, Bin, Selling Settings and System Settings, and the app's own two records. It reads no customer, supplier,
cost or sale, and never the rate on a price row: the till says what it charges. The service keeps nothing between calls.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_msp), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
MSP_PREFIX (default PP MSP; IVENDNEXT MSP for the library's app)

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py --check service/.env.local    # the night's check now, whatever the hour
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``), the pass and the server are S77's (``samples/s77_bought_together/service/app.py``), the *or* filters
and the till's prices S72's, kit ``main`` ``503b06f1``: a defect here is a defect there — report it on the Partner
Programme's board.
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
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import msp  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402

READ_S = 60.0                        # one read in the pass, where nobody waits: the till prices 500 items in a call
READERS = 4                          # reads at once
WRITERS = 4                          # writes at once
PAGE = 5000                          # rows in one page of a long read
SAVES = 100                          # records saved in one call
LINK_MAX = 500                       # the length of the link's field
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
KEEP_S = 90                          # the run stops this long before its time runs out, for the last check record


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type), never its message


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
    """The service's only door into iVendNext: the record API, as the integration user."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _open(self, method: str, url: str, what: str, body: bytes | None) -> dict:
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None

    def _url(self, path: str, query: dict | None = None) -> str:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        return url

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict):
        what = path.split("/")[0]
        try:
            data = self._open(method, self._url(path, query), what,
                              json.dumps(body).encode() if body is not None else None)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {what} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        return self._data("GET", f"{doctype}/{name}")

    def rows(self, doctype: str, fields: list, filters: list, or_filters: list | None = None, order_by: str = "",
             limit: int = 0, group_by: str = "", parent: str = "") -> list:
        """``parent``: the record type whose rows ``doctype`` holds; its rights are the ones asked for."""
        query = {"fields": fields, "filters": filters, "limit_page_length": limit}
        query.update({k: v for k, v in (("or_filters", or_filters), ("order_by", order_by), ("group_by", group_by),
                                        ("parent", parent)) if v})
        return [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]

    def call(self, name: str, body: dict) -> dict:
        """One of the till's v1 calls (``/api/method/ivendnext_mpos.api.v1.<name>``), its ``message``."""
        url = f"{self.base}/api/method/ivendnext_mpos.api.v1.{urllib.parse.quote(name, safe='')}"
        got = self._open("POST", url, name, json.dumps(body).encode()).get("message")
        if not isinstance(got, dict):
            raise TenantError(f"POST {name} -> an answer with no message")
        return got

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def save_many(self, doctype: str, changes: dict) -> int:
        """Save several of the app's own records in one call: ``{name: fields}``. How many the site would not save (a line
        a person deleted meanwhile): the next check brings them up to date."""
        docs = [{**body, "doctype": doctype, "docname": name} for name, body in changes.items()]
        failed = self.call("bulk_update", {"docs": json.dumps(docs)}).get("failed_docs")
        return len(failed) if isinstance(failed, list) else 0

    def delete(self, doctype: str, name: str) -> None:
        try:
            self._open("DELETE", self._url(f"{doctype}/{name}"), doctype, None)
        except TenantError as e:
            if e.code != 404:                       # a person deleted it first
                raise


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("MSP_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but MSP_PREFIX is not (IVENDNEXT MSP for the App library's app)")
        msp.use_prefix(prefix or "PP MSP")
        self.tenants, self.now, self.clock = tenants, now, clock
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.site = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower()
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    def door(self, site, store=None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.tenant if site == self.site else None
        record = (store or self.store).get(site)
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None

    @staticmethod
    def together(calls: list, most: int = READERS) -> list:
        """Each call's answer, in order, the calls made side by side; the first failure is raised."""
        if not calls:
            return []
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(most, len(calls)))) as pool:
            return list(pool.map(lambda f: f(), calls))

    @staticmethod
    def pages(door, doctype: str, fields: list, filters: list, or_filters: list | None = None, key: str = "name",
              group_by: str = "") -> list:
        """A long read, ``PAGE`` rows at a time in the order of ``key``, each page from where the last one ended."""
        out, last = [], []
        while True:
            page = door.rows(doctype, fields, filters + last, or_filters, order_by=f"{key} asc", limit=PAGE, group_by=group_by)
            out += page
            if len(page) < PAGE:
                return out
            last = [[key, ">", page[-1][key]]]

    def named(self, door, doctype: str, fields: list, filters: list, or_filters: list | None, key: str, names) -> list:
        """One read per chunk of ``names`` (``key`` in the chunk), a few side by side."""
        parts = self.together([lambda c=c: door.rows(doctype, fields, filters + [[key, "in", c]], or_filters)
                               for c in msp.chunks(sorted(names))])
        return [r for p in parts for r in p]

    def local(self, door) -> datetime.datetime:
        """The site's own clock (System Settings' time zone), as the site writes its times: with no zone. A failed read
        raises: a price that starts or ends today is judged by the site's day."""
        name = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE
        try:
            zone = zoneinfo.ZoneInfo(name)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            zone = zoneinfo.ZoneInfo(SITE_DEFAULT_ZONE)        # the framework's own clock for a zone it cannot read
        return datetime.datetime.fromtimestamp(self.now(), zone).replace(tzinfo=None)

    # ── what the tills sell from ───────────────────────────────────────────────────────────────────────────────────

    @staticmethod
    def setting(door) -> tuple[dict, str]:
        """(the price lists the tills use, as ``msp.lists_of``; the default list the till falls back to, or "")."""
        lists = msp.lists_of(
            door.rows("POS Profile", ["name", "warehouse", "selling_price_list"], [["disabled", "=", 0]]),
            door.rows("POS Item Group", ["parent", "item_group"], [["parenttype", "=", "POS Profile"]], parent="POS Profile"),
            door.rows("Item Group", ["name", "lft", "rgt"], []))
        selling = door.doc("Selling Settings", "Selling Settings")
        return lists, (selling.get("selling_price_list") or "") if msp.num(selling.get("fallback_to_default_price_list")) else ""

    def items(self, door, today: str, names=None) -> dict:
        """The items the till can sell and prices from a list, by code: all, or those of ``names`` that still are."""
        ends = [["end_of_life", ">=", today], ["end_of_life", "is", "not set"]]
        got = (self.pages(door, "Item", msp.ITEM_FIELDS, msp.FOR_SALE, ends) if names is None
               else self.named(door, "Item", msp.ITEM_FIELDS, msp.FOR_SALE, ends, "name", names))
        return {r["name"]: r for r in got}

    def prices(self, door, price_list: str, fallback: str, today: str, names=None, free: bool = False) -> list:
        """The general price rows valid today on the list, and on the default list where the till falls back to it; ``free``:
        those at a price of 0 alone. The rate itself is never read. A blank date is no limit: the site counts a blank *Valid
        From* as long ago, and leaves a blank *Valid Up To* out unless it is asked for."""
        filters = msp.GENERAL + [["price_list", "in", sorted({price_list, fallback} - {""})], ["valid_from", "<=", today]]
        filters += [["price_list_rate", "=", 0]] if free else []
        ends = [["valid_upto", ">=", today], ["valid_upto", "is", "not set"]]
        return (self.pages(door, "Item Price", msp.PRICE_FIELDS, filters, ends) if names is None
                else self.named(door, "Item Price", msp.PRICE_FIELDS, filters, ends, "item_code", names))

    def stock(self, door, stores: dict, items: dict, since: str) -> tuple[set, dict]:
        """(the stock items with a balance, an order or a movement since ``since`` at a store of the list that sells them;
        {item: (the stores that hold it, on hand there)}), added up at the site."""
        moved, held = set(), {}
        any_of = [["actual_qty", "!=", 0], ["projected_qty", "!=", 0], ["modified", ">=", since]]
        for sells, names in msp.ranges(stores):
            def mine(code):
                return code in items and (sells is None or items[code].get("item_group") in sells)
            for part in msp.chunks(names):
                at = [["warehouse", "in", part]]
                here, full = self.together([
                    lambda at=at: self.pages(door, "Bin", ["item_code"], at, any_of, "item_code", "item_code"),
                    lambda at=at: self.pages(door, "Bin", ["item_code", "count(name) as stores", "sum(actual_qty) as qty"],
                                             at + [["actual_qty", ">", 0]], None, "item_code", "item_code")])
                moved |= {r["item_code"] for r in here if mine(r["item_code"])}
                for r in full:
                    if mine(r["item_code"]):
                        n, qty = held.get(r["item_code"], (0, 0.0))
                        held[r["item_code"]] = (n + int(msp.num(r.get("stores"))), round(qty + msp.num(r.get("qty")), 3))
        return moved, held

    # ── the lines ──────────────────────────────────────────────────────────────────────────────────────────────────

    @staticmethod
    def lines(door) -> dict:
        """The lines there are: {price list: {item: its line}}."""
        out = {}
        for r in door.rows(msp.LINE, ["name", "price_list", "item_code", "why", "stores", "on_hand"], []):
            out.setdefault(r["price_list"], {})[r["item_code"]] = r
        return out

    def ask(self, door, price_list: str, fallback: str, till: str, items: dict, codes: list, listed, today: str, rows: dict,
            deadline: float) -> tuple[dict, bool]:
        """({item: missing or not}, whether there are more than ``LINES_MAX``): the till asked about ``codes`` in order, until
        they end or one more is missing than a list may hold. An item the till left out is not in the answer. Raises when the
        time runs out: a list half asked is not a list checked."""
        said, held = {}, 0
        free = None
        for part in msp.chunks(codes, msp.PRICES_MAX, by_bytes=False):
            if self.clock() > deadline:
                raise TenantError("the time ran out")
            got = door.call("item_prices", {"pos_profile": till, "items": part})
            here = got.get("price_list") == price_list
            answers = {r["item_code"]: r.get("price_list_rate") for r in got.get("items") or []
                       if isinstance(r, dict) and r.get("item_code")}
            if free is None and any(not msp.num(a) for a in answers.values()):
                free = {c for c, rs in msp.by_item(self.prices(door, price_list, fallback, today, free=True)).items()
                        if c in items and any(msp.usable(r, items[c]) for r in rs)}
            for code in part:
                gone = msp.missing(items[code], answers.get(code), free or set(), here, rows)
                if gone is not None:
                    said[code] = gone
                held += gone or (gone is None and code in listed)
            if held > msp.LINES_MAX:
                return said, True
        return said, False

    def write(self, door, price_list: str, items: dict, lines: dict, said: dict, gone: set, today: str, known: dict, figures=None) -> None:
        """Bring the list's lines to what was said. ``gone``: the listed items no till of this
        list sells any more. ``known``: each item's
        general rows valid today. ``figures(item)``: (stores, on hand), when the stock was read."""
        stay = [c for c in lines if c not in gone and said.get(c, True)]
        room = max(0, msp.LINES_MAX - len(stay))
        fresh = [c for c in said if said[c] and c not in lines][:room] if figures else []
        judged = [c for c in stay + fresh if said.get(c)]
        rows = msp.by_item(self.named(door, "Item Price", ["name", "item_code", "valid_from", "valid_upto", "batch_no"],
                                      msp.NO_PARTY + [["price_list", "=", price_list]], None, "item_code", judged))

        def body(code):
            out = {"why": msp.why(rows.get(code) or [], today)}
            if figures:
                out["stores"], out["on_hand"] = figures(items[code])
            return out

        def add(code):
            to = msp.link(items[code], price_list, known.get(code) or [])
            try:
                door.insert(msp.LINE, {"price_list": price_list, "item_code": code, "add_the_price": to if len(to) <= LINK_MAX else "",
                                       **body(code)})
            except TenantError as e:
                if e.code not in (404, 409, 417):          # the item was deleted meanwhile, or the site will not take this line
                    raise
                print(json.dumps({"line_refused": str(e)}), flush=True)

        changes = {}
        for code in judged:
            if code in lines:
                was, now = lines[code], body(code)
                if any(was.get(k) != v if k == "why" else round(msp.num(was.get(k)), 3) != v for k, v in now.items()):
                    changes[was["name"]] = now
        self.together([lambda c=c: add(c) for c in fresh], WRITERS)
        for part in msp.chunks(sorted(changes), SAVES, by_bytes=False):
            door.save_many(msp.LINE, {n: changes[n] for n in part})
        self.drop(door, [lines[c]["name"] for c in lines if c in gone or said.get(c) is False])

    def drop(self, door, names: list) -> None:
        self.together([lambda n=n: door.delete(msp.LINE, n) for n in names], WRITERS)

    # ── the night's check ──────────────────────────────────────────────────────────────────────────────────────────

    def night(self, door, now: datetime.datetime, deadline: float) -> dict:
        """Every price list the tills use, those the last check did not reach first; then the check record. A list whose reads
        failed, or whose turn did not come, keeps its lines."""
        today = now.date().isoformat()
        lists, fallback = self.setting(door)
        items = self.items(door, today)
        lines = self.lines(door)
        last = door.rows(msp.CHECK, ["name"], [], order_by="checked_on desc", limit=1)
        before = (door.doc(msp.CHECK, last[0]["name"]).get("lists") or []) if last else []
        since = (now - datetime.timedelta(days=msp.MOVED_DAYS)).strftime(msp.STAMP)
        for gone in set(lines) - set(lists):                   # a list no till uses any more
            self.drop(door, [r["name"] for r in lines[gone].values()])
        out = {}
        for name in msp.in_turn(lists, before):
            mine = lines.get(name, {})
            try:
                more = self.check_list(door, name, lists[name], fallback, items, mine, today, since, deadline)
                out[name] = {"note": msp.FULL if more else "", "more": more}
            except TenantError as e:
                print(json.dumps({"list_failed": str(e)}), flush=True)
                out[name] = {"note": msp.NOT_CHECKED, "more": False}
        after = self.lines(door)                               # read again: a list that failed part-way may have new lines too
        there = {n: len(after.get(n, {})) for n in lists}
        new = {n: len(set(after.get(n, {})) - set(lines.get(n, {}))) for n in lists}
        door.insert(msp.CHECK, {
            "checked_on": now.strftime(msp.STAMP), "missing": sum(there.values()),
            "new_lines": sum(new.values()), "more": int(any(r["more"] for r in out.values())),
            "lists": [{"price_list": n, "stores": len(lists[n]["stores"]), "missing": there[n],
                       "new_lines": new[n], "note": out[n]["note"]} for n in sorted(lists)]})
        return {"lists": len(lists), "missing": sum(there.values()), "new": sum(new.values()),
                "not_checked": sum(r["note"] == msp.NOT_CHECKED for r in out.values())}

    def check_list(self, door, name: str, conf: dict, fallback: str, items: dict, lines: dict, today: str, since: str,
                   deadline: float) -> bool:
        """One price list checked and its lines written; whether it has more missing than it may list."""
        if self.clock() > deadline:
            raise TenantError("the time ran out")
        stores = conf["stores"]
        rows = msp.by_item(self.prices(door, name, fallback, today))
        moved, held = self.stock(door, stores, items, since)
        said, more = self.ask(door, name, fallback, conf["till"], items, msp.questions(items, rows, stores, moved, held, set(lines)),
                              set(lines), today, rows, deadline)
        gone = {c for c in lines if c not in items or not msp.in_range(items[c], stores)}
        self.write(door, name, items, lines, said, gone, today, rows, lambda i: msp.stock_of(i, stores, held))
        return more

    # ── every hour: the lines there are ────────────────────────────────────────────────────────────────────────────

    def look_again(self, door, now: datetime.datetime, deadline: float) -> dict:
        """The listed items alone, read by name: a line put right goes, and *Why* follows a price that is still not right. No
        line is added, and nothing is read when there is none."""
        lines = self.lines(door)
        out = {"lines": sum(len(v) for v in lines.values())}
        if not lines:
            return out
        today = now.date().isoformat()
        lists, fallback = self.setting(door)
        items = self.items(door, today, {c for v in lines.values() for c in v})
        for name, mine in sorted(lines.items()):
            if name not in lists:
                self.drop(door, [r["name"] for r in mine.values()])
                continue
            stores = lists[name]["stores"]
            codes = sorted(c for c in mine if c in items and msp.in_range(items[c], stores))
            try:
                rows = msp.by_item(self.prices(door, name, fallback, today, codes))
                said, _ = self.ask(door, name, fallback, lists[name]["till"], items, codes, set(mine), today, rows, deadline)
                self.write(door, name, items, mine, said, set(mine) - set(codes), today, rows)
            except TenantError as e:                       # the other lists are looked at all the same; this one in an hour
                print(json.dumps({"list_failed": str(e)}), flush=True)
        return out

    # ── the pass ───────────────────────────────────────────────────────────────────────────────────────────────────

    def pass_site(self, door, deadline: float, by_hand: bool = False) -> dict:
        now = self.local(door)
        last = door.rows(msp.CHECK, ["checked_on"], [], order_by="checked_on desc", limit=1)
        if by_hand or msp.night_due(now, last[0].get("checked_on") if last else ""):
            return {"check": self.night(door, now, deadline)}
        return {"look": self.look_again(door, now, deadline)}

    def pass_all(self, seconds: float = 900, by_hand: bool = False) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        end = self.clock() + seconds - KEEP_S             # once off the run, never off each retailer's share
        claimed = function.Claimed(self.store, seconds) if self.app else None
        sites = claimed.sites() if claimed else [self.site]
        for i, site in enumerate(sites):
            deadline = self.clock() + (end - self.clock()) / (len(sites) - i)     # each retailer an equal share of what is left
            try:
                door = self.door(site, claimed)
                out[site] = self.pass_site(door, deadline, by_hand) if door else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET":
            return _json(200, {"ok": 1}) if path == "/health" else _json(404, {"error": "not found"})
        if method == "POST" and self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        return _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status and the time; never the body or a key)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    print(json.dumps({"route": path.split("?", 1)[0][:20], "status": code,
                      "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = b""
            if method == "POST":
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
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
        out = _KEPT["svc"].pass_all(left)
        return {"schedule": str(event["ivn_schedule"]), "shops": len(out)}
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
    args = sys.argv[1:]
    job = args[0] if args and args[0] in ("--pass", "--check") else ""
    args = args[1:] if job else args
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_SHOP_URL and IVN_SHOP_KEY (one retailer), or IVN_LIBRARY_APP with a store (many "
                         "retailers)")
    svc = Service(conf)
    if job:                                           # one pass, as the hosting's schedule runs it (--check: the night's check now)
        svc.pass_all(by_hand=job == "--check")
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": msp.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
