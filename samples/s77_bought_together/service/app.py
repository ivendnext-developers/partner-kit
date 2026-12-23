#!/usr/bin/env python3
"""S77 — *Bought together*: the service that counts what customers buy together and adds the companions
a merchandiser accepts (standard library only).

    a schedule ``pass`` (every 15 minutes): for each connected retailer,
        1. each *Accepted* suggestion is added to its main item's companion rows (the item saved with the ``modified`` it
           was read at, so a save someone made meanwhile refuses and the next pass tries again), and moves to *Offered*,
           or to *Not added* with the reason, in two writes (the mark the step's condition needs, then the step);
        2. once a day at 01:00 on the site's own clock, or at any pass while the last count read up to more than two
           days ago (the first install reads 13 weeks back, a day at a time, over several passes): the till's sales
           holding a main item, made since the last *Done* run, are read once with all their lines and counted into the
           weekly tallies, and an order changed or cancelled since comes off the week that holds it; each main item counted gets its suggestions; a *Run* record says what it did.
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

There is nothing to press: the merchandiser opens the suggestions in iVendNext Desk and takes Accept or Reject. Every
read and write is made with the app's own integration user's key (that user's rights): read on POS Invoice, Item Group
and System Settings (the site's time zone), read and write on Item (its companion rows), and the app's own tallies,
suggestions and runs. It reads no customer, price or amount of a sale. An item's own record holds its cost, its
suppliers and customers' own codes: it is never read, nor received back from a save (``Tenant.save``). The service keeps
nothing between passes: the tallies are on the retailer's site.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_btg), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
BTG_PREFIX (default PP BTG; IVENDNEXT BTG for the library's app)

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py --count service/.env.local    # one pass that counts now, whatever the hour
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) and the pass are S73's (``samples/s73_orders_waiting/service/app.py``), the site's clock S75's
(``samples/s75_aged_stock/service/app.py``), kit ``main`` ``7b40fd1c``: a defect here is a defect there — report it on
the Partner Programme's board.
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
import zoneinfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import btg  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402

READ_S = 30.0                        # one read in the pass, where nobody waits
READERS = 8                          # reads at once
WRITERS = 4                          # writes at once
BATCH, NAMES_BYTES = 50, 2600        # names in one read's filter, and their length in its address: a site refuses a
                                     # request line over 4,094 bytes, and one letter of a non-Latin name takes 8
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
KEEP_S = 120                         # a count stops reading this long before the pass's time runs out, for its writes
STAMP = "%Y-%m-%d %H:%M:%S.%f"
PREVIOUS = "custom_pos_recall_reference"     # on a changed order: the order it replaces (an order made from a quotation names that)


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type)
        self.words = words          # the retailer's own message to a person, when it gave one


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _answer(e: urllib.error.HTTPError) -> tuple[str, str]:
    """(the error type, the first message the site shows a person, without its markup)."""
    try:
        body = json.loads(e.read(64 * 1024) or b"{}")
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return "", ""
    kind = body.get("exc_type") if isinstance(body, dict) else None
    return kind if isinstance(kind, str) and kind.isidentifier() else "", _words(body, 0)


def _words(body, which: int) -> str:
    """One of an answer's messages to a person (0 the first, -1 the last), without its markup."""
    words = ""
    try:
        said = json.loads(json.loads(body.get("_server_messages") or "[]")[which])
        words = said.get("message", "") if isinstance(said, dict) else str(said)
    except (ValueError, IndexError, TypeError, AttributeError):
        pass
    while "<" in words and ">" in words.split("<", 1)[1]:
        head, rest = words.split("<", 1)
        words = head + rest.split(">", 1)[1]
    return " ".join(words.split())[:300]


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
            kind, words = _answer(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind, words) from None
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

    def rows(self, doctype: str, fields: list, filters: list, order_by: str = "", limit: int = 0,
             group_by: str = "", parent: str = "") -> list:
        """``parent``: the record type whose rows ``doctype`` holds; its rights are the ones asked for."""
        query = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if parent:
            query["parent"] = parent
        if order_by:
            query["order_by"] = order_by
        if group_by:
            query["group_by"] = group_by
        return [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        """Save one of the app's own records. A PUT is answered with the whole record, so a record of the retailer's is
        saved with ``save``."""
        return self._data("PUT", f"{doctype}/{name}", body)

    def save(self, doctype: str, name: str, body: dict) -> None:
        """Save a record of the retailer's and receive nothing of it: the answer holds only what the site refused, as this
        call sent it, and why. The site answers 200 to a refusal: 417 here when it said why to a person, else 500 (nothing
        said, or the item was held by another save), which the next pass tries again."""
        what = f"SAVE {doctype}"
        out = self._open("POST", f"{self.base}/api/method/ivendnext_mpos.api.v1.bulk_update", doctype,
                         json.dumps({"docs": json.dumps([{**body, "doctype": doctype, "docname": name}])}).encode())
        failed = (out.get("message") or {}).get("failed_docs") if isinstance(out, dict) else None
        if not isinstance(failed, list):
            raise TenantError(f"{what} -> an answer with no data")
        if failed:
            kinds = re.findall(r"^(?:\w+\.)*(\w+Error)\b", str(failed[0].get("exc") or ""), re.M)
            kind, words = kinds[-1] if kinds else "", _words(out, -1)
            busy = kind in ("QueryDeadlockError", "QueryTimeoutError")      # the words are then an earlier warning's
            raise TenantError(f"{what} -> refused", 417 if words and not busy else 500, kind, words)

    def delete(self, doctype: str, name: str) -> None:
        self._open("DELETE", self._url(f"{doctype}/{name}"), doctype, None)


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def sale_filters(extra: list | None = None) -> list:
    """A basket: a submitted till sale in Sale or Order mode that is not a return."""
    return [["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "in", btg.MODES]] + (extra or [])


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("BTG_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but BTG_PREFIX is not (IVENDNEXT BTG for the App library's app)")
        btg.use_prefix(prefix or "PP BTG")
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

    def batched(self, read, names) -> list:
        """One read per BATCH names or NAMES_BYTES of them, several at once, the rows together."""
        batches, room = [], 0
        for n in sorted(n for n in set(names) if n):
            size = len(urllib.parse.quote_plus(json.dumps(n))) + 4          # and the comma before it
            if not batches or len(batches[-1]) == BATCH or size > room:
                batches.append([])
                room = NAMES_BYTES
            batches[-1].append(n)
            room -= size
        parts = self.together([lambda b=b: read(b) for b in batches])
        return [r for p in parts for r in p]

    def local(self, door) -> datetime.datetime:
        """The site's own clock (System Settings' time zone), as the site writes its times: with no zone. A failed read
        raises: a count on another clock would move its mark hours away and leave those sales uncounted."""
        name = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE
        try:
            zone = zoneinfo.ZoneInfo(name)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            zone = zoneinfo.ZoneInfo(SITE_DEFAULT_ZONE)        # the framework's own clock for a zone it cannot read
        return datetime.datetime.fromtimestamp(self.now(), zone).replace(tzinfo=None)

    # ── 1. the accepted suggestions, added to their items ─────────────────────────────────────────────────────────

    def add_accepted(self, door) -> dict:
        accepted = door.rows(btg.SUGGESTION, ["name", "main_item", "companion", "modified"],
                             [["workflow_state", "=", btg.ACCEPTED]])
        out = {"offered": 0, "not_added": 0, "later": 0}
        STEP = {btg.OFFERED: "Added", btg.NOT_ADDED: "Refused"}      # the mark each step's condition names
        if not accepted:
            return out
        items = {r["name"]: r for r in self.batched(
            lambda b: door.rows("Item", btg.OFFER_FIELDS, [["name", "in", b]]), [s["companion"] for s in accepted])}
        by_main = {}
        for s in accepted:
            by_main.setdefault(s["main_item"], []).append(s)

        def move(s, state, why=""):
            """0.2.0: the two steps out of *Accepted* are offered to no person. Each step's condition asks that
            ``checked_move`` names it and that the suggestion was last saved by an installed app's own user, and the site
            reads it on the suggestion as it was before the save. So a move is two writes: the mark (with the reason),
            then the step, each carrying the ``modified`` read, so a save someone made meanwhile refuses and the next pass
            tries again. A person who saves the suggestion is its last saver, so no person meets the condition. The mark is
            written only once the companion row is on the item (or the reason known), so a mark left by a lost answer
            says what is true, and the next pass, which reads every *Accepted* suggestion again, moves it. On a site still
            on 0.1.0 the suggestion has no such field and its steps no condition: the mark changes nothing."""
            marked = door.update(btg.SUGGESTION, s["name"], {"checked_move": STEP[state], "why_not": why,
                                                            "modified": s.get("modified")})
            door.update(btg.SUGGESTION, s["name"], {"workflow_state": state, "checked_move": None,
                                                    "modified": (marked or {}).get("modified") or s.get("modified")})

        def on_item(main):
            """The item's companion rows, whole (a save sends back every row), and nothing else of the item."""
            return door.rows(btg.ROW, ["*"], [["parent", "=", main], ["parenttype", "=", "Item"],
                                              ["parentfield", "=", btg.ROWS]], order_by="idx asc", parent="Item")

        alone = threading.Lock()        # one item saved at a time: two saves that each add a companion row at once can block
                                        # each other, and the refused one waits for the next pass

        def save(main, rows, modified):
            with alone:
                door.save("Item", main, {btg.ROWS: rows, "modified": modified})

        def stamp(main):
            return next(iter(door.rows("Item", ["name", "modified"], [["name", "=", main]])), None)

        def take_off(main, new):
            """iVendNext keeps what it wrote before a refusal that comes last (an item that is a choice in an option group
            and is no longer sold): the rows this pass added come off again, and nothing else. This save meets the same
            refusal, and is kept as well."""
            now = stamp(main) or {}
            rows = on_item(main)
            left = [r for r in rows if r.get("item_code") not in new]
            if len(left) < len(rows):
                try:
                    save(main, left, now.get("modified"))
                except TenantError:
                    pass

        def one(main, mine):
            def run():
                done = {"offered": 0, "not_added": 0, "later": 0}
                try:
                    # ``modified`` before the rows: a save someone makes between the two reads refuses ours
                    item = stamp(main)
                    if item is None:
                        for s in mine:
                            move(s, btg.NOT_ADDED, "The main item is no longer an item in iVendNext.")
                        done["not_added"] += len(mine)
                        return done
                    there = on_item(main)
                    rows, offered, refused = btg.additions(there, mine, items)
                    if rows is not None:
                        try:
                            save(main, rows, item.get("modified"))
                        except TenantError as e:
                            if e.code is None or e.code >= 500 or e.kind == "TimestampMismatchError":
                                done["later"] += len(mine)      # saved by someone meanwhile, or no answer: next pass
                                return done
                            why = e.words or "iVendNext refused the companion row on the item."
                            new = {r.get("item_code") for r in rows} - {r.get("item_code") for r in there}
                            take_off(main, new)
                            refused += [(s, why) for s in offered if s["companion"] in new]
                            offered = [s for s in offered if s["companion"] not in new]
                    for s in offered:
                        move(s, btg.OFFERED)
                    for s, why in refused:
                        move(s, btg.NOT_ADDED, why)
                    done["offered"], done["not_added"] = len(offered), len(refused)
                except TenantError as e:
                    print(json.dumps({"item_failed": "added", "error": str(e)}), flush=True)
                    done["later"] += len(mine)
                return done
            return run

        for d in self.together([one(m, ss) for m, ss in sorted(by_main.items())], WRITERS):
            for k in out:
                out[k] += d[k]
        return out

    # ── 2. the count ──────────────────────────────────────────────────────────────────────────────────────────────

    def last_done(self, door) -> str:
        got = door.rows(btg.RUN, ["read_to"], [["status", "=", btg.DONE]], order_by="read_to desc", limit=1)
        return btg.stamp(got[0].get("read_to")) if got and got[0].get("read_to") else ""

    def due(self, now: datetime.datetime, last: str) -> bool:
        """Count at COUNT_HOUR once a day (the first pass in that hour), or at any pass while behind."""
        if not last or last < btg.stamp(now - datetime.timedelta(days=btg.BEHIND_DAYS)):
            return True
        return now.hour == btg.COUNT_HOUR and last < btg.stamp(now.replace(hour=0, minute=0, second=0, microsecond=0))

    def mains(self, door) -> set:
        groups = btg.main_groups(door.rows("Item Group", ["name", "lft", "rgt", btg.field("main")], []))
        if not groups:
            return set()
        return {r["name"] for r in self.batched(
            lambda b: door.rows("Item", ["name"], [["item_group", "in", b], ["disabled", "=", 0]]), groups)}

    def read_baskets(self, door, mains: set, start: str, end: str) -> dict:
        """The baskets made in [start, end) that hold a main item, with all their lines."""
        hits = self.batched(lambda b: door.rows(
            "POS Invoice", ["name"], sale_filters([["creation", ">=", start], ["creation", "<", end],
                                                   ["POS Invoice Item", "item_code", "in", b]])), mains)
        line = "`tabPOS Invoice Item`"
        return btg.baskets_of(self.batched(lambda b: door.rows(
            "POS Invoice", ["name", "creation", "posting_date", f"{line}.item_code as item_code"], [["name", "in", b]]),
            [h["name"] for h in hits]))

    def put_right(self, door, start: str, end: str, first: str) -> dict:
        """The orders changed or cancelled in [start, end), as ``btg.put_right`` counts them."""
        made = [["docstatus", "=", 1], ["transaction_mode", "=", "Order"], ["creation", ">=", start], ["creation", "<", end]]
        changes, cancels = self.together([
            lambda: door.rows("POS Invoice", ["name", "creation", f"{PREVIOUS} as sale"],
                              made + [["is_return", "=", 0], [PREVIOUS, "is", "set"]]),
            lambda: door.rows("POS Invoice", ["name", "creation", "return_against as sale"],
                              made + [["is_return", "=", 1], ["return_against", "is", "set"]])])
        line = "`tabPOS Invoice Item`"
        units = [f"{line}.item_code as item_code", f"{line}.qty as qty"]
        orders = self.batched(lambda b: door.rows("POS Invoice", ["name", "creation", "posting_date", *units],
                                                  [["name", "in", b], ["transaction_mode", "=", "Order"]]),
                              [r.get("sale") for r in changes + cancels])
        back = self.batched(lambda b: door.rows("POS Invoice", ["name", "creation", "return_against as sale", *units],
                                                [["return_against", "in", b], ["docstatus", "=", 1], ["is_return", "=", 1],
                                                 ["transaction_mode", "=", "Order"]]), [r.get("sale") for r in changes + cancels])
        return btg.put_right(changes, cancels, orders, back, first)

    def count_site(self, door, now: datetime.datetime, last: str, deadline: float) -> dict:
        """Read the baskets since the last Done run (a day at a time, until the time left), count them into the
        tallies, delete what is older than WEEKS, and plan the suggestions of every main item counted. A Run record
        says what it did; a failure leaves the last Done run where it was, so the next pass reads the same sales."""
        mains = self.mains(door)
        if not mains:
            return {"state": "no_main_items"}
        end = btg.stamp(now - datetime.timedelta(minutes=btg.MARGIN_MINUTES))
        first = (now - datetime.timedelta(weeks=btg.WEEKS)).replace(hour=0, minute=0, second=0, microsecond=0)
        start = last or btg.stamp(first)
        out = {"read_from": start, "read_to": start, "baskets": 0, "tallies": 0, "suggested": 0, "status": btg.DONE,
               "note": ""}
        baskets = {}
        try:
            upto = start
            while upto < end and (upto == start or self.clock() < deadline - KEEP_S):     # one day at least
                nxt = min(end, btg.stamp(datetime.datetime.strptime(upto, STAMP) + datetime.timedelta(days=1)))
                baskets.update(self.read_baskets(door, mains, upto, nxt))
                baskets.update(self.put_right(door, upto, nxt, btg.stamp(first)))
                upto = nxt
            out["read_to"], out["baskets"] = upto, sum("n" not in b for b in baskets.values())
            touched = sorted({m for b in baskets.values() for m in b["items"] & mains})
            cut = btg.week_of((now - datetime.timedelta(weeks=btg.WEEKS)).date())
            kept = self.batched(lambda b: door.rows(btg.TALLY, ["name", "main_item", "week", "counted_to", "baskets"],
                                                    [["main_item", "in", b], ["week", ">=", cut]]), touched)
            by_key = {(t["main_item"], str(t["week"])[:10]): t for t in kept}
            adds = btg.count(baskets, mains, {k: t.get("counted_to") for k, t in by_key.items()})
            failed = []

            def write(key, add):
                def run():
                    try:
                        t = by_key.get(key)
                        if t:
                            doc = door.doc(btg.TALLY, t["name"])
                            door.update(btg.TALLY, t["name"], {
                                "baskets": max(0, int(btg.num(doc.get("baskets"))) + add["baskets"]), "counted_to": upto,
                                "lines": btg.merge(doc.get("lines") or [], add["with"])})
                        elif add["baskets"] > 0:
                            door.insert(btg.TALLY, {"main_item": key[0], "week": key[1], "baskets": add["baskets"],
                                                    "counted_to": upto, "lines": btg.merge([], add["with"])})
                        return 1
                    except TenantError as e:
                        failed.append(str(e))
                        return 0
                return run

            out["tallies"] = sum(self.together([write(k, a) for k, a in sorted(adds.items())], WRITERS))
            self.forget(door, cut, now)
            out["suggested"] = self.suggest(door, touched, cut)        # also those a failed run already tallied
            if failed:
                out["status"], out["note"] = btg.FAILED, f"{len(failed)} tallies not written: {failed[0]}"
        except TenantError as e:
            out["status"], out["note"] = btg.FAILED, str(e)
        door.insert(btg.RUN, {"started": btg.stamp(now), "read_from": start, "read_to": out["read_to"],
                              "baskets": out["baskets"], "tallies": out["tallies"], "suggested": out["suggested"],
                              "status": out["status"], "note": out["note"][:500]})
        return out

    def forget(self, door, cut: str, now: datetime.datetime) -> None:
        """Tallies of weeks before ``cut`` and runs older than WEEKS are deleted: what the app keeps stays bounded."""
        old = btg.stamp(now - datetime.timedelta(weeks=btg.WEEKS))
        gone = ([(btg.TALLY, t["name"]) for t in door.rows(btg.TALLY, ["name"], [["week", "<", cut]])]
                + [(btg.RUN, r["name"]) for r in door.rows(btg.RUN, ["name"], [["started", "<", old]])])
        self.together([lambda d=d, n=n: door.delete(d, n) for d, n in gone], WRITERS)

    def suggest(self, door, mains: list, cut: str) -> int:
        """Each counted main item's figures over WEEKS weeks; its new suggestions made, the open ones kept current."""
        if not mains:
            return 0
        line = f"`tab{btg.TALLY_LINE}`"
        figs = btg.figures(self.batched(lambda b: door.rows(
            btg.TALLY, ["name", "main_item", "baskets", f"{line}.companion as companion", f"{line}.together as together"],
            [["main_item", "in", b], ["week", ">=", cut]]), mains))
        existing = self.batched(lambda b: door.rows(
            btg.SUGGESTION, ["name", "main_item", "companion", "workflow_state"] + list(btg.FIGURES),
            [["main_item", "in", b]]), mains)
        rows = "`tabCross Selling Product Detail`"
        on_item = {}
        for r in self.batched(lambda b: door.rows("Item", ["name", f"{rows}.item_code as companion"],
                                                  [["name", "in", b]]), mains):
            on_item.setdefault(r["name"], set()).add(r.get("companion"))
        wanted = ({c for f in figs.values() for c in btg.near(f)}
                  | {s["companion"] for s in existing if s.get("workflow_state") == btg.SUGGESTED})
        pos = "`tabPOS Invoice Item`"
        since = [["posting_date", ">=", cut]]
        lines_of = {r["item_code"]: btg.num(r.get("n")) for r in self.batched(lambda b: door.rows(
            "POS Invoice", [f"{pos}.item_code as item_code", "count(distinct `tabPOS Invoice`.name) as n"],
            sale_filters(since + [["POS Invoice Item", "item_code", "in", b]]), group_by=f"{pos}.item_code"), wanted)}
        total = door.rows("POS Invoice", ["count(`tabPOS Invoice`.name) as n"], sale_filters(since))
        all_baskets = int(btg.num(total[0].get("n"))) if total else 0
        items = {r["name"]: r for r in self.batched(
            lambda b: door.rows("Item", btg.OFFER_FIELDS, [["name", "in", b]]), wanted)}
        fresh, changes = [], []
        for m in mains:
            if m not in figs:
                continue
            f, c = btg.plan(m, figs[m], lines_of, all_baskets, [s for s in existing if s.get("main_item") == m],
                            on_item.get(m, set()), items)
            fresh += f
            changes += c
        made = self.together([lambda b=b: door.insert(btg.SUGGESTION, b) for b in fresh], WRITERS)
        self.together([lambda n=n, c=c: door.update(btg.SUGGESTION, n, c) for n, c in changes], WRITERS)
        return len(made)

    # ── the pass ───────────────────────────────────────────────────────────────────────────────────────────────────

    def pass_site(self, door, deadline: float, by_hand: bool = False) -> dict:
        out = {"added": self.add_accepted(door)}
        now = self.local(door)
        last = self.last_done(door)
        if by_hand or self.due(now, last):
            out["count"] = self.count_site(door, now, last, deadline)
        return out

    def pass_all(self, seconds: float = 900, by_hand: bool = False) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        end = self.clock() + seconds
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
    job = args[0] if args and args[0] in ("--pass", "--count") else ""
    args = args[1:] if job else args
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_SHOP_URL and IVN_SHOP_KEY (one retailer), or IVN_LIBRARY_APP with a store (many "
                         "retailers)")
    svc = Service(conf)
    if job:                                           # one pass, as the hosting's schedule runs it (--count: count now)
        svc.pass_all(by_hand=job == "--count")
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": btg.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
