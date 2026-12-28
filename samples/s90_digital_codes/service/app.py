#!/usr/bin/env python3
"""S90 — *Digital codes*: the service that gives a paid sale line one code from the retailer's own stock (standard library only).

    POST /dgc/fulfil    the till's call after a sale is paid (extension point *fulfil*): ``issue`` gives the line its code,
                        ``void`` cancels it before the line is refunded
    a schedule ``pass`` (every 15 minutes): a new load is looked at before it sells, the counts, the codes a cut-off call left;
                        each hour, codes past their date and prices that are not the face value; each night at two on the site's
                        clock, the codes given against the sales
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

THE RULE: a code a customer may hold is never on sale again, and a line never gets two codes. What keeps it, here:

  * THE CODE SALE DECIDES. One record for each sold line, named by the till's key, so the site refuses a second one. It names
    a code before that code is claimed (``Till.choose``), and only the code it names is ever answered.
  * A WRITE CARRIES THE ``modified`` OF THE SERVICE'S OWN LAST READ, so the site refuses it if anything changed since; and it
    counts only when its reply shows the values sent (``save``). Else the record is read again before anything else.
    ``bulk_update`` is never used here: it answers 200 to a refusal.
  * A CLAIMED CODE GOES BACK ON SALE IN ONE CASE (``release``): it is Issued and holds the line's key, and that line is settled
    without it: its Code sale is Cancelled or Refused, or names another code for good. A Code sale turns Cancelled at once only
    from Waiting, before any answer carried the code; a code that was answered is made Refund asked, then Cancelled, before
    its Code sale is.
  * NO ANSWER IS BETTER THAN A WRONG ONE (``Unclear``): the till waits and asks again with the same key.
  * ONLY AN AVAILABLE CODE IS EVER SET ASIDE.

A code's value passes through the memory of this service while it answers, or looks at a load. It is never logged and never
kept. The till sends the customer's id with each call; it is not read. The log holds an outcome, a count or an error's kind.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL        https://erp.your-retailer.com
    IVN_SHOP_KEY        <api key>:<api secret> of the app's own user
    IVN_FULFIL_SECRET   the extension point's secret, as the install showed it (pp_dgc:sub:fulfil)
MANY RETAILERS (the app template's handshake; guide chapter 1a):
    IVN_LIBRARY_APP     the App library's id (ivendnext_dgc), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE
DGC_PREFIX names the record types (``PP DGC``, the default; the App library's copy: ``IVENDNEXT DGC``).

Run:
    python3 service/app.py service/.env.local            # the web server
    python3 service/app.py --pass service/.env.local     # one pass, for a schedule of your own; --hour and --night force those parts
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json; ``lambda_handler`` below).

The door (``Tenant``) is S84's (``samples/s84_store_groups/service/app.py``): a defect here is a defect there. Report it on
the kit's issues (``feedback/README.md``).
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import http.client
import json
import os
import random
import signal
import sys
import threading
import time
import urllib.parse
import zoneinfo
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import digital_codes as dc  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

ROUTE, KEY = "/dgc/fulfil", "fulfil"
SKEW_S = 300                         # a signed call older than this is refused
CALL_S = 9.0                         # one call of the till's: it waits 10 seconds
READ_S = 60.0                        # one read or write of a pass, where nobody waits
AT_ONCE = 16                         # retailers a pass serves side by side: one whose site is down or slow holds up no other's turn
STOP_S = 15                          # a pass stops asking a site this long before its own time is up, and frees the site for the next one
ROUNDS = 5                           # codes tried for one line in one call
TURNS = 12                           # times one call reads its Code sale again
CHOICE = 20                          # a batch's codes one is taken from, at random: busy tills reach for different ones
ZONE_S = 3600                        # how long a site's time zone is kept
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the clock a site keeps when its setup never set one
NAMES_BYTES = 2000                   # names in one read's filter: a site refuses an address over 4,094 bytes
PRICES_MAX = 500                     # items the till prices in one call
ASIDE_MAX = 500                      # set-aside codes of a batch one run looks at again
LEFT_S = 15 * 60                     # how long after a cancel the pass takes a claimed code back
PASS, HOUR, NIGHT = "pass", "hour", "night"
NIGHT_HOUR = 2


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code, self.kind = code, kind       # the HTTP status and the error's type, never the site's words


class KeyRefused(TenantError):
    """No key of the app's reached the service yet, or the site answered 401 or 403 to it: *Test connection* then says to press *Connect again*."""


class Unclear(Exception):
    """The service cannot tell what happened: it gives the till no answer, and the till asks again."""


class Tenant:
    """The service's only door into iVendNext, as the app's own integration user."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        at = urllib.parse.urlsplit(base)
        self.host, self.kind = at.netloc, http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection
        self.timeout, self._auth, self._line = timeout, f"token {key}:{secret}", None
        self.until = None                       # the moment (time.monotonic) by which every call must have answered

    def _open(self, method: str, path: str, what: str, body: bytes | None) -> dict:
        """One call. The connection is kept for the next one: a first ask makes seven, and a new connection to a site on
        another continent costs three round trips each time. An answer that sends the key elsewhere is an error."""
        wait = self.timeout if self.until is None else min(self.timeout, self.until - time.monotonic())
        if wait < 0.2:
            raise TenantError(f"{method} {what} -> out of time")
        try:
            if self._line is None:
                self._line = self.kind(self.host, timeout=wait)
                self._line.connect()
            self._line.sock.settimeout(wait)
            self._line.request(method, path, body, {"Authorization": self._auth, "Accept": "application/json", "Content-Type": "application/json"})
            r = self._line.getresponse()
            raw = r.read()
            if r.will_close:
                self.close()
            out = json.loads(raw or b"{}")
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds timeouts and TLS
            self.close()
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None
        if r.status != 200:
            kind = out.get("exc_type") if isinstance(out, dict) else ""
            raise (KeyRefused if r.status in (401, 403) else TenantError)(f"{method} {what} -> HTTP {r.status}", r.status, kind if isinstance(kind, str) and kind.isidentifier() else "")
        return out

    def close(self) -> None:
        line, self._line = self._line, None
        if line is not None:
            line.close()

    def _data(self, method: str, path: str, kind, body: dict | None = None, query: dict | None = None):
        url = "/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        what = path.split("/")[0]
        out = self._open(method, url, what, json.dumps(body).encode() if body is not None else None)
        data = out.get("data") if isinstance(out, dict) else None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        """One of the app's own records, or System Settings. No record of the retailer's trade is opened by name: it would
        arrive whole."""
        return self._data("GET", f"{doctype}/{name}", dict)

    def rows(self, doctype: str, fields: list, filters: list, order_by: str, limit: int = 0, **more) -> list:
        """Every row unless ``limit`` says how many (a list read gives 20 when it is asked for neither)."""
        return self._data("GET", doctype, list, query={"fields": fields, "filters": filters, "order_by": order_by,
                                                       "limit_page_length": limit, **more})

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, dict, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", dict, body)

    def call(self, name: str, body: dict) -> dict:
        """One of the till's v1 calls (``/api/method/ivendnext_mpos.api.v1.<name>``), its ``message``."""
        got = self._open("POST", f"/api/method/ivendnext_mpos.api.v1.{name}", name, json.dumps(body).encode()).get("message")
        if not isinstance(got, dict):
            raise TenantError(f"POST {name} -> an answer with no message")
        return got


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def log(**said) -> None:
    print(json.dumps(said) + "\n", end="", flush=True)     # one write: a pass's threads share the log


# ── a write that counts ──

def _same(got, sent) -> bool:
    if isinstance(sent, (int, float)) and not isinstance(sent, bool):
        return abs(dc.num(got) - sent) < 0.0005
    return str(got if got is not None else "").strip() == str(sent if sent is not None else "").strip()


def shows(reply: dict, body: dict) -> bool:
    """Does the site's reply hold every value that was sent? The site puts back, in silence and with a success answer, a field
    its writer may not write."""
    return all(_same(reply.get(k), v) for k, v in body.items() if k != "modified")


def save(door, doctype: str, rec: dict, body: dict) -> dict | None:
    """Update one of the app's own records as it was last read. The record as it now is, or None: refused as changed since, or
    no clear reply. The caller then reads the record again before it does anything else."""
    try:
        reply = door.update(doctype, rec["name"], {**body, "modified": rec["modified"]})
    except TenantError as e:
        log(write=doctype, unsure=e.kind or str(e))
        return None
    if not shows(reply, body) or not reply.get("modified"):
        log(write=doctype, unsure="the reply does not show what was sent")
        return None
    return {**rec, **reply}


FREED = {"status": dc.AVAILABLE, "line_key": "", "sale": "", "store": "", "issued_on": ""}


def release(door, sale: dict, name: str) -> bool:
    """Put a claimed code back on sale: only when it is Issued and holds this line's key, and this line is settled without it: its
    Code sale is Cancelled or Refused, or names another code for good. No answer ever carried it: see the top of this file."""
    if sale["state"] == dc.CLAIMING or (sale["state"] in (dc.ISSUED, dc.CANCEL_ASKED) and sale.get("digital_code") == name):
        return False
    code = door.doc(dc.CODE, name)
    return (code.get("status") == dc.ISSUED and code.get("line_key") == sale["name"]
            and save(door, dc.CODE, code, FREED) is not None)


SALE_FIELDS = ["name", "modified", "state", "digital_code", "reason"]
BATCH_FIELDS = ["name", "modified", "creation", "item", "face_value", "currency", "use_by", "code_length", "stop_selling", "how_1", "how_2", "how_3",
                "left_now", "looked_until", "note"]


class Till:
    """One call of the till's, for one sold line."""

    def __init__(self, door, line: dict, now: datetime.datetime, pick=random.choice):
        self.door, self.line, self.key, self.now, self.pick = door, line, line["key"], now, pick
        self.batches: dict = {}

    # ── the Code sale ──

    def sale(self) -> dict | None:
        """This line's Code sale, by a filter on the key: a sale's number may hold a slash."""
        got = self.door.rows(dc.SALE, SALE_FIELDS, [["name", "=", self.key]], "name asc")
        return got[0] if got else None

    def must(self) -> dict:
        got = self.sale()
        if not got:
            raise Unclear("the code sale cannot be read back")
        return got

    def open(self, body: dict) -> tuple[dict, bool]:
        """(this line's Code sale, was it made now): made, or read when it is there. The site refuses a second one of a key."""
        sent = {"line_key": self.key, **body}
        try:
            made = self.door.insert(dc.SALE, sent)
            if made.get("name") == self.key and shows(made, sent):
                return made, True
        except TenantError as e:
            log(write=dc.SALE, unsure=e.kind or str(e))
        return self.must(), False

    # ── issue ──

    def issue(self) -> dict:
        x = self.line
        sale, _ = self.open({"state": dc.CLAIMING, "sale": x["sale"], "line": x["line"], "item": x["item"], "store": x["store"],
                             "face_value": x["face_value"], "amount": x["amount"], "currency": x["currency"]})
        tried, claimed = 0, {}
        for _ in range(TURNS):
            if sale["state"] != dc.CLAIMING:
                for name in claimed:                    # another ask of this line settled it without a code this one claimed
                    release(self.door, sale, name)
            if sale["state"] in (dc.CANCEL_ASKED, dc.CANCELLED):
                return dc.refuse(dc.WAS_CANCELLED)
            if sale["state"] == dc.REFUSED:
                return dc.refuse(sale.get("reason") or dc.NONE_LEFT)
            if sale["state"] == dc.ISSUED:
                code = claimed.get(sale["digital_code"]) or self.door.doc(dc.CODE, sale["digital_code"])
                if code.get("status") == dc.ISSUED and code.get("line_key") == self.key:
                    return dc.answer(code, self.batch(code["batch"]))
                sale = self.must()                      # a cancel is on its way through
                continue
            if sale.get("digital_code"):
                code = self.claim(sale["digital_code"])
                if code:
                    claimed[code["name"]] = code
                    sale = self.mark(sale, code)
                    continue
            tried += 1
            if tried > ROUNDS:
                break
            sale = self.choose(sale)
        raise Unclear("no round settled the line")

    def batch(self, name: str) -> dict:
        if name not in self.batches:
            self.batches[name] = self.door.doc(dc.BATCH, name)
        return self.batches[name]

    def choose(self, sale: dict) -> dict:
        """Write on the Code sale the code this line may claim, or why it gets none. The Code sale as it then is."""
        for _ in (1, 2):                                # nothing found is believed on a second read only
            found = self.free()
            if found:
                break
        batch, code = found or (None, None)
        if batch is None:
            body = {"state": dc.REFUSED, "reason": dc.NONE_LEFT}
        elif not dc.is_face(batch, self.line):
            body = {"state": dc.REFUSED, "reason": dc.NOT_FACE}
        else:
            body = {"state": dc.CLAIMING, "digital_code": code}
        return save(self.door, dc.SALE, sale, body) or self.must()

    def free(self) -> tuple[dict, str] | None:
        """(the first batch with a code to sell, one of its codes): the earliest use-by date first."""
        got = self.door.rows(dc.BATCH, BATCH_FIELDS, [["item", "=", self.line["item"]], ["stop_selling", "=", 0], ["left_now", ">", 0]], "name asc")
        self.batches.update({b["name"]: b for b in got})
        for b in dc.in_order(got, self.now.date().isoformat()):
            codes = self.door.rows(dc.CODE, ["name"], [["batch", "=", b["name"]], ["status", "=", dc.AVAILABLE], ["creation", "<=", b["looked_until"]]],
                                   "name asc", limit=CHOICE)
            if codes:
                return b, self.pick(codes)["name"]
        return None

    def claim(self, name: str) -> dict | None:
        """The named code, made this line's; None when it cannot be: another line holds it, or it may not be sold."""
        for _ in range(ROUNDS):
            try:
                code = self.door.doc(dc.CODE, name)
            except TenantError as e:
                if e.code == 404:                       # an administrator deleted it
                    return None
                raise
            if code.get("status") == dc.ISSUED and code.get("line_key") == self.key:
                return code
            if code.get("status") != dc.AVAILABLE:
                return None
            batch = self.batch(code["batch"])
            if not dc.right_length(code, batch):
                if save(self.door, dc.CODE, code, {"status": dc.SET_ASIDE}):
                    if batch.get("note") != dc.ODD_CODE:
                        save(self.door, dc.BATCH, batch, {"note": dc.ODD_CODE})     # head office is told; the line goes on
                    return None
                continue
            if not dc.sells(batch, self.now.date().isoformat()):
                return None
            got = save(self.door, dc.CODE, code, {"status": dc.ISSUED, "line_key": self.key, "sale": self.line["sale"], "store": self.line["store"],
                                                  "issued_on": self.now.strftime(dc.STAMP)})
            if got:
                return got
        raise Unclear("the code's claim did not settle")

    def mark(self, sale: dict, code: dict) -> dict:
        """The Code sale marked Issued, now that it holds the code it names; or as it is, when something changed it."""
        for _ in range(ROUNDS):
            got = save(self.door, dc.SALE, sale, {"state": dc.ISSUED, "digital_code": code["name"]})
            if got:
                return got
            sale = self.must()
            if sale["state"] != dc.CLAIMING or sale.get("digital_code") != code["name"]:
                return sale
        raise Unclear("the code sale did not settle")

    # ── void ──

    def void(self) -> dict:
        """Cancel this line's code. The key decides; the ``ref`` only picks the words. What follows goes by the state the mark
        replaced, never by a read made before it."""
        sale, new = self.open({"state": dc.CANCELLED, "sale": self.line["sale"]})
        if new:
            return {"verdict": "voided"}
        for _ in range(ROUNDS):
            was = sale["state"]
            to = {dc.CLAIMING: dc.CANCELLED, dc.ISSUED: dc.CANCEL_ASKED}.get(was)
            if not to:
                break
            got = save(self.door, dc.SALE, sale, {"state": to})
            if got:
                sale = got
                break
            sale = self.must()
        else:
            raise Unclear("the cancel did not settle")
        if was in (dc.CLAIMING, dc.REFUSED, dc.CANCELLED):          # no answer ever carried a code, or it is cancelled already
            if was == dc.CLAIMING and sale.get("digital_code"):
                release(self.door, sale, sale["digital_code"])
            return {"verdict": "voided"}
        return self.give_back(sale)

    def give_back(self, sale: dict) -> dict:
        """The customer may hold this line's code: it is refunded only once head office recorded that the vendor blocked it."""
        for _ in range(ROUNDS):
            code = self.door.doc(dc.CODE, sale["digital_code"])
            if code.get("line_key") != self.key:
                raise Unclear("the code is not this line's")
            if code.get("status") != dc.ISSUED:
                break
            got = save(self.door, dc.CODE, code, {"status": dc.REFUND_ASKED})
            if got:
                code = got
                break
        mark = self.request(code).get("finished_as")
        if mark == dc.BLOCKED:
            if code.get("status") == dc.REFUND_ASKED:
                code = save(self.door, dc.CODE, code, {"status": dc.CANCELLED}) or self.door.doc(dc.CODE, code["name"])
            if code.get("status") != dc.CANCELLED:
                raise Unclear("the code is not marked cancelled")
            if not save(self.door, dc.SALE, sale, {"state": dc.CANCELLED}) and self.must()["state"] != dc.CANCELLED:
                raise Unclear("the code sale is not marked cancelled")
            return {"verdict": "voided"}
        if mark == dc.NOT_BLOCKED:
            return dc.refuse(dc.CANNOT_BLOCK)
        return dc.refuse(dc.BLOCK_FIRST if self.line["ref"] else dc.ON_ITS_WAY)

    def request(self, code: dict) -> dict:
        """The code's refund request, read or made. The service never moves it: its steps are people's."""
        def read():
            got = self.door.rows(dc.REQUEST, ["name", "finished_as"], [["name", "=", code["name"]]], "name asc")
            return got[0] if got else None
        got = read()
        if not got:
            try:
                got = self.door.insert(dc.REQUEST, {
                    "digital_code": code["name"], "item": code.get("item"), "sale": code.get("sale"), "store": code.get("store"),
                    "asked_on": self.now.strftime(dc.STAMP), "serial": code.get("serial"),
                    "batch_reference": self.batch(code["batch"]).get("batch_reference")})
            except TenantError as e:
                log(write=dc.REQUEST, unsure=e.kind or str(e))
                got = read()
        if not got:
            raise Unclear("the refund request cannot be read back")
        return got


def chunks(names, most: int | None = None) -> list:
    """``names`` in lists short enough for one read's address, or of ``most`` names."""
    out, room = [], 0
    for n in sorted({n for n in names if n}):
        size = len(urllib.parse.quote_plus(json.dumps(n))) + 4          # and the comma before it
        if not out or (len(out[-1]) == most if most else size > room):
            out.append([])
            room = NAMES_BYTES
        out[-1].append(n)
        room -= size
    return out


class Pass:
    """One pass over one retailer's codes."""

    def __init__(self, door, now: datetime.datetime):
        self.door, self.now, self.today = door, now, now.date().isoformat()         # ``now``: the site's own clock
        self.did: dict = {}

    def named(self, doctype: str, fields: list, key: str, names, filters=()) -> list:
        return [r for part in chunks(names) for r in self.door.rows(doctype, fields, [*filters, [key, "in", part]], "name asc")]

    def put(self, doctype: str, rec: dict, body: dict) -> bool:
        """Save what differs from the record as it was read; a record somebody is saving waits for the next pass."""
        body = {k: v for k, v in body.items() if not _same(rec.get(k), v)}
        if not body:
            return False
        ok = save(self.door, doctype, rec, body) is not None
        self.did["saved" if ok else "later"] = self.did.get("saved" if ok else "later", 0) + 1
        return ok

    # ── every quarter of an hour ──

    def quarter(self) -> None:
        batches = {b["name"]: b for b in self.door.rows(dc.BATCH, BATCH_FIELDS, [], "name asc")}
        groups = self.door.rows(dc.CODE, ["batch", "item", "status", "count(name) as codes", "max(creation) as newest"], [], "batch asc",
                                group_by="batch, item, status")
        held: dict = {}
        for g in groups:
            h = held.setdefault(g["batch"], {"newest": "", dc.AVAILABLE: 0, dc.SET_ASIDE: 0})
            n = int(dc.num(g["codes"]))
            h["newest"] = max(h["newest"], str(g["newest"] or ""))
            h[g["status"]] = h.get(g["status"], 0) + n
        for name, b in batches.items():
            h = held.get(name) or {"newest": "", dc.AVAILABLE: 0, dc.SET_ASIDE: 0}
            body = {"left_now": h[dc.AVAILABLE]}
            if h["newest"] > str(b.get("looked_until") or ""):
                body.update(self.look(b, h))
            elif b.get("note") and not dc.num(b.get("stop_selling")) and not h[dc.SET_ASIDE]:
                body["note"] = ""                       # put right: the next trouble tells again
            if self.put(dc.BATCH, b, body):
                b.update(body)
            if h[dc.SET_ASIDE]:
                self.set_right(b)
        self.count(groups, batches)
        self.take_back()

    def look(self, b: dict, h: dict) -> dict:
        """What a new load is found to be, before any of it sells: from up to LOOK of its newest codes."""
        after = [["creation", ">", b["looked_until"]]] if b.get("looked_until") else []
        got = self.door.rows(dc.CODE, ["code"], [["batch", "=", b["name"]], ["status", "=", dc.AVAILABLE], ["creation", "<=", h["newest"]], *after],
                             "creation desc", limit=dc.LOOK)
        says = dc.look([str(r["code"] or "") for r in got], int(dc.num(b.get("code_length"))))
        self.did["loads"] = self.did.get("loads", 0) + 1
        return {"looked_until": h["newest"], **({"stop_selling": 1, "note": says} if says else {})}

    def set_right(self, b: dict) -> None:
        """A set-aside code goes back on sale once its batch's *Code length* is its own (only an Available code was ever set
        aside, so no customer holds one)."""
        for c in self.door.rows(dc.CODE, ["name", "modified", "code"], [["batch", "=", b["name"]], ["status", "=", dc.SET_ASIDE],
                                                                       ["modified", "<", b["modified"]]], "name asc", limit=ASIDE_MAX):
            if dc.right_length(c, b):
                self.put(dc.CODE, c, {"status": dc.AVAILABLE})

    def count(self, groups: list, batches: dict) -> None:
        there = {s["item"]: s for s in self.door.rows(dc.STOCK, ["name", "modified", "item", "warn_below", "running_low", *dc.nothing()], [], "name asc")}
        counted = dc.counts(groups, batches, self.today)
        for item in sorted({*there, *counted}):
            six, free = counted.get(item) or (dc.nothing(), 0)
            s = there.get(item)
            if not s:
                try:
                    s = self.door.insert(dc.STOCK, {"item": item})
                except TenantError as e:
                    log(write=dc.STOCK, unsure=e.kind or str(e))
                    continue
            self.put(dc.STOCK, s, {**six, "running_low": int(free < dc.num(s.get("warn_below")))})

    def take_back(self) -> None:
        """The codes a cut-off call left claimed for a line whose Code sale is Cancelled (``release``)."""
        def at(seconds):
            return (self.now - datetime.timedelta(seconds=seconds)).strftime(dc.STAMP)
        sales = {s["name"]: s for s in self.door.rows(
            dc.SALE, SALE_FIELDS, [["state", "=", dc.CANCELLED], ["digital_code", "is", "set"], ["modified", "<", at(LEFT_S)], ["modified", ">", at(3 * 86400)]], "name asc")}
        for c in self.named(dc.CODE, ["name", "line_key"], "name", {s["digital_code"] for s in sales.values()}, [["status", "=", dc.ISSUED]]):
            sale = sales.get(c["line_key"])             # by the line, for a code taken back once is named by more than one of them
            if sale and sale["digital_code"] == c["name"] and release(self.door, sale, c["name"]):
                self.did["released"] = self.did.get("released", 0) + 1

    # ── every hour ──

    def hour(self) -> None:
        """Does a till ring a code item at its codes' face value? Head office hears before a customer does."""
        face: dict = {}
        for b in dc.in_order(self.door.rows(dc.BATCH, BATCH_FIELDS, [["left_now", ">", 0]], "name asc"), self.today):
            face.setdefault(b["item"], b)
        tills = {}
        for p in self.door.rows("POS Profile", ["name", "selling_price_list", "warehouse"], [["disabled", "=", 0]], "name asc") if face else []:
            tills.setdefault((p.get("selling_price_list") or "", p.get("warehouse") or ""), p["name"])
        told: dict = {}
        for (_, store), till in sorted(tills.items()):
            for part in chunks(face, PRICES_MAX):
                got = self.door.call("item_prices", {"pos_profile": till, "items": part})
                for r in got.get("items") or []:
                    told.setdefault(r["item_code"], []).append((got.get("price_list") or "", store, r.get("price_list_rate"), got.get("currency") or ""))
        for s in self.door.rows(dc.STOCK, ["name", "modified", "item", "price_differs", "price_where"], [], "name asc"):
            b = face.get(s["item"])
            says = dc.where(told.get(s["item"]) or [], b["face_value"], b["currency"]) if b else ""
            self.put(dc.STOCK, s, {"price_differs": int(bool(says)), "price_where": says})

    # ── every night ──

    def night(self) -> None:
        """The last days' code lines against the codes given, each day worked out again for CHECK_DAYS nights."""
        first = (self.now.date() - datetime.timedelta(days=dc.CHECK_DAYS)).isoformat()
        days = [["posting_date", ">=", first], ["posting_date", "<", self.today]]
        sale_fields = ["name", "line_key", "line", "sale", "item", "state", "digital_code", "face_value", "currency", "creation"]
        made = self.door.rows(dc.SALE, sale_fields, [["creation", ">=", first], ["creation", "<", self.today], ["item", "is", "set"]], "name asc")
        since = {s["item"]: s["creation"] for s in self.door.rows(dc.STOCK, ["item", "creation"], [], "name asc")}
        items = {*since, *(s["item"] for s in made)}
        lines = [r for part in chunks(items) for r in self.lines([*days, ["POS Invoice Item", "item_code", "in", part]])]
        sales = {s["line_key"]: s for s in made}
        for s in self.named(dc.SALE, sale_fields, "name", {f"{r['invoice']}:{r['line']}" for r in lines if not r["is_return"]} - set(sales)):
            sales[s["line_key"]] = s
        for s in self.named(dc.SALE, sale_fields, "line", {r["returned_line"] for r in lines if r["is_return"]}):
            sales[s["line_key"]] = s
        booked = {f"{r['invoice']}:{r['line']}" for r in lines}
        gone = [s for s in made if s["line_key"] not in booked]             # a sale of another date, or one with no such line
        booked |= {f"{r['invoice']}:{r['line']}" for part in chunks({s["sale"] for s in gone})
                   for r in self.lines([["name", "in", part], ["POS Invoice Item", "item_code", "is", "set"]])}
        unbooked = [s for s in gone if s["line_key"] not in booked]
        settled = (self.now - datetime.timedelta(hours=1)).strftime(dc.STAMP)
        held = [c for state in (dc.ISSUED, dc.REFUND_ASKED) for c in self.door.rows(
            dc.CODE, ["name", "item", "line_key", "issued_on"], [["status", "=", state], ["issued_on", ">=", first], ["issued_on", "<", min(settled, self.today)]], "name asc")]
        for s in self.named(dc.SALE, sale_fields, "name", {c["line_key"] for c in held} - set(sales)):
            sales[s["line_key"]] = s
        strays = []
        for c in held:
            sale = sales.get(c["line_key"])
            if sale and release(self.door, sale, c["name"]):            # claimed by a call that was cut off, for a line settled without it
                continue
            if not sale or sale.get("digital_code") != c["name"] or sale["state"] not in (dc.ISSUED, dc.CANCEL_ASKED):
                strays.append(c)
        given = {s["digital_code"] for s in sales.values() if s.get("digital_code")}
        status = {c["name"]: c["status"] for c in self.named(dc.CODE, ["name", "status"], "name", given)}
        marks = {r["name"]: r["finished_as"] for r in self.named(dc.REQUEST, ["name", "finished_as"], "name", given)}
        by_line = {**{s["line"]: s for s in sales.values() if s.get("line")}, **sales}
        found = dc.day_check(lines, by_line, status, marks, since, unbooked, strays, self.now.strftime(dc.STAMP))
        nothing = dc.shown({**dc.NO_DAY, "differs": []})
        there = {(c["item"], str(c["day"])[:10]): c for c in self.door.rows(dc.CHECK, ["name", "modified", "item", "day", *nothing], [["day", ">=", first]], "name asc")}
        for at in sorted({*found, *there}):
            body = found.get(at) or nothing
            rec = there.get(at)
            if not rec and dc.worth_a_record(body):
                try:
                    rec = self.door.insert(dc.CHECK, {"item": at[0], "day": at[1]})     # then filled in, so that *Needs a look* changes and tells
                except TenantError as e:
                    log(write=dc.CHECK, unsure=e.kind or str(e))
            if rec and body:
                self.put(dc.CHECK, rec, body)
        self.did["days"] = len(found)

    def lines(self, filters: list) -> list:
        """The till's lines of code items, named fields only: never the customer, the cashier or another line."""
        fields = {"name": "line", "item_code": "item", "amount": "amount", "net_amount": "net", "distributed_discount_amount": "share", "pos_invoice_item": "returned_line"}
        got = self.door.rows("POS Invoice", ["name", "posting_date", "docstatus", "is_return", "creation", *(f"items.{f} as line_{f}" for f in fields)],
                             [["docstatus", "in", [1, 2]], *filters], "name asc")
        return [{"invoice": r["name"], "day": r["posting_date"], "docstatus": r["docstatus"], "is_return": r["is_return"], "creation": r["creation"],
                 **{to: r[f"line_{f}"] for f, to in fields.items()}} for r in got]


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("DGC_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but DGC_PREFIX is not (IVENDNEXT DGC for the App library's app)")
        dc.use_prefix(prefix or "PP DGC")
        self.tenants, self.now, self.clock, self.zones = tenants, now, clock, {}
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_FULFIL_SECRET"])
            self.site, self.secret = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower(), one["IVN_FULFIL_SECRET"]
            self.tenant = tenant or (lambda: tenants(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"]))

    def door(self, site, store=None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.tenant() if site == self.site else None
        record = (store or self.store).get(site)
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None

    def local(self, door, site, at: float | None = None) -> datetime.datetime:
        """The site's own clock, as the site writes its times. A zone that cannot be read raises: a code's last day is judged
        by the site's date."""
        kept = self.zones.get(site)
        if not kept or self.clock() - kept[0] > ZONE_S:
            name = door.doc("System Settings", "System Settings").get("time_zone") or SITE_DEFAULT_ZONE
            try:
                zone = zoneinfo.ZoneInfo(name)
            except (zoneinfo.ZoneInfoNotFoundError, ValueError):
                zone = zoneinfo.ZoneInfo(SITE_DEFAULT_ZONE)
            kept = self.zones[site] = (self.clock(), zone)
        return datetime.datetime.fromtimestamp(at or self.now(), kept[1]).replace(tzinfo=None)

    # ── the till's call ──

    def signed(self, headers, raw: bytes, secrets: list) -> bool:
        stamp, given = headers.get("X-iVendNext-Timestamp") or "", headers.get("X-iVendNext-Signature") or ""
        if not stamp.isdigit() or abs(self.now() - int(stamp)) > SKEW_S:
            return False
        return any(hmac.compare_digest(base64.b64encode(hmac.new(s, stamp.encode() + b"." + raw, hashlib.sha256).digest()).decode(), given) for s in secrets)

    def readable(self, site):
        """Raises unless a line could be answered now: the record types the till's call reads, asked for a record that is not there. No code is
        taken and nothing is written."""
        door = self.door(site)
        if door is None:
            raise KeyRefused("the site has not handed over its key")
        door.until = time.monotonic() + CALL_S
        for kind in (dc.SALE, dc.BATCH, dc.CODE, dc.REQUEST):
            door.rows(kind, ["name"], [["name", "=", "-"]], "name asc", 1)
        door.doc("System Settings", "System Settings")

    def fulfil(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site = shops.site_of(headers.get(shops.SITE_HEADER)) if self.app else self.site
            record = self.store.get(site) if self.app and site else None
        except Exception:                               # noqa: BLE001 — the store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        secrets = shops.secrets_for(record, f"{self.app}:sub:{KEY}") if self.app else [self.secret.encode()]
        if not self.signed(headers, raw, secrets):
            return 401, {"error": "the signature does not match"}
        if testcall.is_test(headers):                   # checked as a real call; nothing is done, only whether it could be
            return testcall.answer(KEY, lambda: self.readable(site), KeyRefused)
        try:
            line = dc.read(json.loads(raw))
        except ValueError:
            return 400, {"error": "not a fulfil call"}
        try:
            door = self.door(site)
            if door is None:
                raise Unclear("the site has not handed over its key")
            door.until = time.monotonic() + CALL_S
            till = Till(door, line, self.local(door, site))
            out = till.issue() if line["call"] == "issue" else till.void()
            log(fulfil=line["call"], verdict=out["verdict"])
            return 200, out
        except (Unclear, TenantError) as e:
            log(fulfil=line["call"], no_answer=str(e))
            return 503, {"error": "ask again"}

    # ── the schedule ──

    def run(self, job: str, seconds: float = 900) -> dict:
        """One pass over every connected retailer, side by side. Each is claimed, so two copies never work one at once. ``hour``
        and ``night`` run those parts now, whatever the site's clock says."""
        out, began, until = {}, self.now(), time.monotonic() + seconds - STOP_S
        claimed = function.Claimed(self.store, seconds, kind=PASS) if self.app else None

        def turn(site):
            try:
                door = self.door(site, claimed)
                if door is None:
                    out[site] = {"state": "not_set_up"}
                    return
                door.until = until
                now = self.local(door, site, began)             # one clock for the run: a site late in it has its hour and its night too
                p = Pass(door, now)
                for part, due in ((PASS, True), (HOUR, job == HOUR or now.minute < 15), (NIGHT, job == NIGHT or (now.minute < 15 and now.hour == NIGHT_HOUR))):
                    try:                            # one part's trouble (a till whose price cannot be read) stops no other part
                        if due:
                            {PASS: p.quarter, HOUR: p.hour, NIGHT: p.night}[part]()
                    except TenantError as e:
                        p.did[f"{part}_error"] = str(e)
                out[site] = p.did
            except TenantError as e:
                out[site] = {"error": str(e)}
            except Exception as e:      # noqa: BLE001 — one retailer's trouble never stops another's pass
                out[site] = {"error": type(e).__name__}
            finally:
                if claimed:
                    claimed.release(site)
        with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            list(pool.map(turn, claimed.sites() if claimed else [self.site]))
        log(**{job: out})
        return out

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """Every call. The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET" and path == "/health":
            return 200, {"ok": 1}
        if method == "POST" and path == ROUTE:
            return self.fulfil(headers, raw)
        if method == "POST" and self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        return 404, {"error": "not found"}


def scheduled(svc: Service, name: str, seconds: float = 900) -> dict:
    return svc.run(name if name in (HOUR, NIGHT) else PASS, seconds)


lambda_handler = function.entry(lambda: Service(dict(os.environ)), lambda svc, *call: svc.handle(*call), scheduled)


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 20

        def _answer(self, method: str):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if method == "POST" else b""
            code, answer = svc.handle(method, self.path, self.headers, raw)
            body = json.dumps(answer).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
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


def env_file(path: str) -> dict:
    with open(path) as f:
        return dict(line.rstrip("\n").split("=", 1) for line in f if "=" in line and not line.startswith("#"))


def main():
    args = sys.argv[1:]
    job = args.pop(0)[2:] if args and args[0] in (f"--{PASS}", f"--{HOUR}", f"--{NIGHT}") else ""
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_FULFIL_SECRET"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY and IVN_FULFIL_SECRET (one retailer), or IVN_LIBRARY_APP with a store (many retailers)")
    svc = Service(conf)
    if job:                                           # one pass, as the hosting's schedule runs it
        svc.run(job)
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": dc.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
