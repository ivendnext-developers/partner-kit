#!/usr/bin/env python3
"""S96 — *Bill payments*: a customer pays a bill they owe somebody else at the till, and this service pays the biller (standard
library only).

    GET  /bil/account/…      the till's **Bill account** page (page.html, page.js), opened with a signed context
    POST /bil/api/open · lookup · use     what that page asks
    POST /bil/check          the check before payment: a slip is stopped before money is taken
    POST /bil/fulfil         the till's call once the sale is paid (extension point *fulfil*): ``issue`` pays the biller,
                             ``void`` asks for the money back before the line is refunded
    POST /bil/setup          the button **Set up and check** on a *Biller*
    a schedule ``pass`` (every 15 minutes): payments a till stopped asking for, queries head office answered (a sale that
                             was cancelled in Desk among them), each biller's readiness, *Bills by day*; each night at two on the site's clock, the payments against the sales
    GET  /health             200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

THE RULE: one figure, paid once, to the account looked up on that sale. What keeps it, here:

  * THE BOOKED SALE IS THE ONLY SOURCE of the amount and of which account. Nothing goes to a biller unless the booked line is
    exactly as agreed (``bills.booked_as_agreed``); else the line is refused and refunded.
  * ONE *Bill payment* FOR A LOOKUP, ONE LINE FOR A *Bill payment*: ``line_key`` is unique, so the site refuses a second one. Its
    name is the reference the biller gets, the same on every try.
  * A WRITE CARRIES THE ``modified`` OF THE SERVICE'S OWN LAST READ, so the site refuses it if anything changed since; and it
    counts only when its reply shows the values sent (``save``). Else the record is read again before anything else.
  * THE BILLER IS ASKED TO PAY ONLY WHILE THE RECORD IS *Posting*. A cancel marks it *Cancel asked* first.
  * A REFUSAL IS GIVEN ONLY ON CERTAINTY. No clear answer is no answer: the till waits, and the next try asks again.
  * MONEY GOES BACK for a paid bill only when the biller's service gave it back, or head office says so on its query.

An account number, a masked name and what is owed pass through the memory of this service while it answers. They are never
logged. The till sends the customer's id and the cashier's login with some calls; they are not read. The log holds an outcome,
a count or an error's kind.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL        https://erp.your-retailer.com
    IVN_SHOP_KEY        <api key>:<api secret> of the app's own user
    IVN_PAGE_SECRET, IVN_CHECK_SECRET, IVN_FULFIL_SECRET, IVN_SETUP_SECRET   the extension points' secrets, as the install showed them
MANY RETAILERS (the app template's handshake; guide chapter 1a):
    IVN_LIBRARY_APP     the App library's id (ivendnext_bil), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE
BIL_PREFIX names the record types (``PP BIL``, the default; the App library's copy: ``IVENDNEXT BIL``).

Run:
    python3 service/app.py service/.env.local            # the web server
    python3 service/app.py --pass service/.env.local     # one pass, for a schedule of your own; --night forces that part
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json; ``lambda_handler`` below).

The door (``Tenant``) and ``save`` are S90's (``samples/s90_digital_codes/service/app.py``), the page's context is S76's: a defect
here is a defect there. Report it on the kit's issues (``feedback/README.md``).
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
sys.path[:0] = [HERE, SAMPLE]
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import billers  # noqa: E402
import bills  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

FULFIL, CHECK, SETUP, PAGE = "/bil/fulfil", "/bil/check", "/bil/setup", "/bil/account"
KEYS = {FULFIL: "fulfil", CHECK: "check", SETUP: "setup", PAGE: "page"}     # the manifest's extension_subscriptions[].key
SECRETS = {"page": "IVN_PAGE_SECRET", "check": "IVN_CHECK_SECRET", "fulfil": "IVN_FULFIL_SECRET", "setup": "IVN_SETUP_SECRET"}
SUBMIT = "/api/method/ivendnext_mpos.api.page.submit"
STATIC = {"": ("page.html", "text/html"), "page.js": ("page.js", "text/javascript"), "page.css": ("page.css", "text/css"),
          "ivn-kit.js": ("ivn-kit.js", "text/javascript"), "ivn-kit.css": ("ivn-kit.css", "text/css")}
CTX_MAX = 131072                     # the page's signed context: the till sends up to 500 lines of a sale
SKEW_S = 300                         # a signed call older than this is refused
FULFIL_S, CHECK_S, PAGE_S = 9.0, 4.2, 8.0       # one call of the till's: it waits 10 seconds for a payment, 5 for the check
READ_S = 60.0                        # one read or write of a pass, where nobody waits
AT_ONCE = 16                         # retailers a pass serves side by side: one whose site is down or slow holds up no other's turn
STOP_S = 15                          # a pass stops asking a site this long before its own time is up, and frees the site for the next one
BILLER_S, WRITE_S = 6.0, 1.5         # the longest a biller is waited for, and what is kept back to write its answer down
TURNS, ROUNDS = 8, 5                 # times one call reads its payment again, and tries one write
KEEP_S = 300                         # how long the list of billers is kept for sales with no bill on them
ZONE_S = 3600                        # how long a site's time zone is kept
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the clock a site keeps when its setup never set one
NAMES_BYTES = 2000                   # names in one read's filter: a site refuses an address over 4,094 bytes
STILL_S = 120                        # a payment a till may still be asking for is left to it
MISSED_S = 900                       # a paid sale the till asked nothing for in this time is taken up by the pass
DAY_S = 86400
SILENT = 3                           # payments in a row a biller does not answer before a pass asks it no more
DAYS_BACK, NIGHT_DAYS = 35, 7
PASS, NIGHT, NIGHT_HOUR = "pass", "night", 2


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
        """One of the app's own records, System Settings, or a biller's own item. No sale is opened by name: it would arrive whole."""
        return self._data("GET", f"{doctype}/{name}", dict)

    def rows(self, doctype: str, fields: list, filters: list, order_by: str, limit: int = 0, **more) -> list:
        """Every row unless ``limit`` says how many (a list read gives 20 when it is asked for neither)."""
        return self._data("GET", doctype, list, query={"fields": fields, "filters": filters, "order_by": order_by,
                                                       "limit_page_length": limit, **more})

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, dict, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", dict, body)

    def delete(self, doctype: str, name: str) -> None:
        """One of the app's own records."""
        self._open("DELETE", f"/api/resource/{urllib.parse.quote(doctype, safe='')}/{urllib.parse.quote(name, safe='')}", doctype, None)

    def answer(self, nonce: str, result: dict, secret: str, now: float) -> int:
        """The page's one answer to the till, signed with the page's own secret and sent with no key: the HTTP status."""
        raw, stamp = json.dumps({"ctx_nonce": nonce, "result": result}).encode(), str(int(now))
        line = self.kind(self.host, timeout=PAGE_S)
        try:
            line.request("POST", SUBMIT, raw, {"Content-Type": "application/json", "Accept": "application/json", "X-iVendNext-Timestamp": stamp,
                                               "X-iVendNext-Signature": signature(secret.encode(), stamp.encode() + b"." + raw)})
            r = line.getresponse()
            r.read()
            return r.status
        except (OSError, http.client.HTTPException):
            return 0
        finally:
            line.close()


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def log(**said) -> None:
    print(json.dumps(said) + "\n", end="", flush=True)     # one write: a pass's threads share the log


# ── a write that counts ──

def _same(got, sent) -> bool:
    if isinstance(sent, (int, float)) and not isinstance(sent, bool):
        return abs(bills.num(got) - sent) < 0.0005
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


def signature(secret: bytes, signed: bytes) -> str:
    return base64.b64encode(hmac.new(secret, signed, hashlib.sha256).digest()).decode()


PAYMENT_FIELDS = ["name", "modified", "creation", "state", "biller", "item", "store", "sale_ref", "account", "last_four", "owed", "least", "most", "currency", "digits", "trial",
                  "line_key", "sale", "line", "amount", "biller_reference", "more_lines", "reason", "claimed_on", "sale_day", "paid_day", "back_day", "needs_look", "what_differs"]
BILLER_FIELDS = ["name", "modified", "creation", "item", "account", "company", "typed_as", "stop_taking", "ready", "missing", "booked_wrong", "checked_on"]
CONNECTION_FIELDS = ["name", "biller", "kind", "biller_code", "address", "service_key"]


def billers_of(door, *filters) -> dict:
    """{name: *Biller*}, each with the payment methods it does not take."""
    out: dict = {}
    for r in door.rows(bills.BILLER, [*BILLER_FIELDS, "methods_not_taken.mode_of_payment as method"], list(filters), "name asc"):
        b = out.setdefault(r["name"], {**r, "methods": set()})
        if r.get("method"):
            b["methods"].add(r["method"])
    return out


def payments(door, *filters, order="creation asc", limit=0) -> list:
    return door.rows(bills.PAYMENT, PAYMENT_FIELDS, list(filters), order, limit)


def connection_of(door, biller: str) -> dict | None:
    got = door.rows(bills.CONNECTION, CONNECTION_FIELDS, [["biller", "=", biller]], "name asc")
    return got[0] if got else None


class Payment:
    """One bill of the till's: its *Bill payment*, and the biller's side of it."""

    def __init__(self, door, site: str, now: datetime.datetime, lang: str = "en", anywhere: bool = False, sides=billers.of):
        self.door, self.site, self.now, self.lang, self.anywhere, self.sides = door, site, now, lang, anywhere, sides
        self.today = now.date().isoformat()

    # ── the record ──

    def by_key(self, key: str) -> dict | None:
        got = payments(self.door, ["line_key", "=", key])
        return got[0] if got else None

    def again(self, name: str) -> dict:
        got = payments(self.door, ["name", "=", name])
        if not got:
            raise Unclear("the payment cannot be read back")
        return got[0]

    def make(self, body: dict) -> dict | None:
        """A payment made already closed, under the till's key: None when the site refused it (another call has the key)."""
        try:
            made = self.door.insert(bills.PAYMENT, body)
        except TenantError as e:
            log(write=bills.PAYMENT, unsure=e.kind or str(e))
            return None
        return made if shows(made, body) else None

    # ── issue ──

    def issue(self, call: dict) -> dict:
        for _ in range(TURNS):
            rec = self.by_key(call["key"]) or self.open(call)
            if rec and rec["state"] == bills.POSTING:
                rec = self.pay(rec)
            if not rec:
                continue                                    # somebody else wrote first: read it again
            if rec["state"] == bills.PAID:
                return bills.receipt(rec, bool(bills.num(rec.get("trial"))))
            if rec["state"] in bills.CLOSED:
                return bills.refuse(rec.get("reason") or bills.WAS_CANCELLED)
            break
        raise Unclear("the payment is not settled")

    def open(self, call: dict) -> dict | None:
        """The till's first ask of this line: its lookup claimed, or its refusal written down. None: read again."""
        sale, line, taxes, named = self.booked(call)
        found = billers_of(self.door, ["item", "=", call["item"]])
        biller = next(iter(found.values()), None)
        lookup = next(iter(payments(self.door, ["name", "=", named])), None) if named else None
        why = bills.booked_as_agreed(call, biller, sale, line, taxes, lookup)
        if not why and lookup.get("sale_ref"):                              # the check says so before payment, when it is up
            newest = payments(self.door, ["sale_ref", "=", lookup["sale_ref"]], ["state", "=", bills.LOOKED], order="creation desc", limit=1)
            why = "" if not newest or newest[0]["name"] == lookup["name"] else bills.NOT_NEWEST
        put = {"line_key": call["key"], "sale": call["sale"], "line": call["line"], "amount": bills.major(call["amount_minor"], call["digits"]), "sale_day": str(sale["posting_date"])[:10],
               "claimed_on": self.now.strftime(bills.STAMP)}
        if not why:
            return save(self.door, bills.PAYMENT, lookup, {**put, "state": bills.POSTING})
        wrong = why in (bills.WRONG_ACCOUNT, bills.TAXED)
        made = self.make({**put, "state": bills.REFUSED, "reason": why, "item": call["item"], "store": call["store"], "pos_profile": call["till"], "currency": call["currency"], "digits": call["digits"],
                          **({"biller": biller["name"]} if biller else {}), **({"pos_day": sale.get("custom_pos_opening_entry") or "", "booked_wrong": 1} if wrong else {})})
        if made and wrong:
            self.stop(biller, call, why, line)
        return made

    def booked(self, call: dict) -> tuple[dict, dict, list, str]:
        """(the sale, the one line the key names, the sale's tax rows, the payment its own detail names): named fields only, never
        the customer, the cashier or another line."""
        here, line = ["name", "=", call["sale"]], "POS Invoice Item"
        got = self.door.rows("POS Invoice", ["name", "docstatus", "currency", "posting_date", "custom_pos_opening_entry", "custom_tender_discount_amount",
                                             *(f"items.{f} as line_{f}" for f in ("item_code", "qty", "amount", "net_amount", "income_account", "item_tax_rate"))],
                             [here, [line, "name", "=", call["line"]]], "name asc")
        if not got or got[0]["docstatus"] == 0:
            raise Unclear("the booked line cannot be read")
        taxes = self.door.rows("POS Invoice", ["taxes.account_head as account_head", "taxes.rate as rate"], [here], "name asc")
        named = self.door.rows("POS Invoice", ["`tabPOS Invoice Sale Attribute`.attribute_value as value"], [here, ["POS Invoice Sale Attribute", "sale_attribute", "=", bills.DETAIL]], "name asc")
        row = {k[5:]: v for k, v in got[0].items() if k.startswith("line_")}
        return got[0], row, [t for t in taxes if t.get("account_head")], bills.reference([{"name": bills.DETAIL, "value": n.get("value")} for n in named])

    def stop(self, biller: dict, call: dict, why: str, line: dict) -> None:
        """A bill was booked wrongly: the biller's bills stop before payment, and head office reads what to put right."""
        says = (bills.TAX_STOP if why == bills.TAXED else bills.ACCOUNT_STOP).format(sale=call["sale"], item=call["item"], account=line.get("income_account") or "no account", till=call["till"])
        for _ in range(ROUNDS):
            if save(self.door, bills.BILLER, biller, {"ready": 0, "booked_wrong": says}):
                return
            biller = billers_of(self.door, ["name", "=", biller["name"]])[biller["name"]]
        log(biller_not_stopped=1)

    def side(self, rec: dict):
        return self.sides(connection_of(self.door, rec["biller"]), self.site, self.lang, self.anywhere)

    def time_left(self) -> float:
        return BILLER_S if self.door.until is None else min(BILLER_S, self.door.until - time.monotonic() - WRITE_S)

    def asked(self, rec: dict) -> dict:
        """What the biller's side is given of a payment."""
        since = (self.now - datetime.datetime.strptime(str(rec["claimed_on"])[:19], bills.STAMP)).total_seconds() if rec.get("claimed_on") else 0
        return {**rec, "digits": int(bills.num(rec["digits"])), "asked_at": time.time() - since}

    def pay(self, rec: dict) -> dict | None:
        """Ask the biller to pay a *Posting* record, and write down what it said. None: no clear answer, or the record is another
        call's by now."""
        side, seconds = self.side(rec), self.time_left()
        if not side or seconds < 1:
            raise Unclear("no connection, or no time left")
        said = side.pay(self.asked(rec), seconds)
        if said is None:
            raise Unclear("the biller gave no clear answer")
        paid = isinstance(said, billers.Paid)
        body = ({"state": bills.PAID, "biller_reference": said.reference, "more_lines": "\n".join(said.lines), "paid_day": self.today} if paid
                else {"state": bills.REFUSED, "reason": f"the biller refused it: {said.sentence}"})
        for _ in range(ROUNDS):
            got = save(self.door, bills.PAYMENT, rec, body)
            if got:
                return got
            rec = self.again(rec["name"])
            if rec["state"] != bills.POSTING:
                break
        if paid and rec["state"] in bills.CLOSED:                    # closed while the biller was paying it: it is asked for it back
            back = side.cancel({**self.asked(rec), "biller_reference": said.reference}, max(1.0, self.time_left()))
            if back not in (billers.CANCELLED, billers.REVERSED):
                self.query(rec, bills.LATE, said.reference)
            raise Unclear("the biller paid a payment that was closed")
        return None

    # ── void ──

    def void(self, call: dict) -> dict:
        """Before the line is refunded: the biller gives the payment back, or the money stays."""
        for _ in range(TURNS):
            rec = self.by_key(call["key"])
            if not rec:                                              # nothing was asked yet: a later ask is refused
                if self.make({"line_key": call["key"], "sale": call["sale"], "state": bills.CANCELLED}):
                    return bills.VOIDED
                continue
            if rec["state"] in bills.CLOSED:
                return bills.VOIDED
            if rec["state"] != bills.CANCEL_ASKED:
                rec = save(self.door, bills.PAYMENT, rec, {"state": bills.CANCEL_ASKED})
            got = rec and self.give_back(rec)
            if got:
                return bills.VOIDED if got["state"] == bills.CANCELLED else bills.refuse(got["says"])
        raise Unclear("the cancel did not settle")

    def give_back(self, rec: dict) -> dict | None:
        """Ask the biller for a *Cancel asked* payment back. The record as it then is, with what the cashier reads; None: read again."""
        side, seconds = self.side(rec), self.time_left()
        said = side.cancel(self.asked(rec), seconds) if side and seconds >= 1 else None
        if said is None:
            return {**rec, "says": bills.NOT_CLEAR}
        if not isinstance(said, billers.Kept):
            return self.close(rec, was_paid=said == billers.REVERSED)
        rec = save(self.door, bills.PAYMENT, rec, {"state": bills.PAID, "biller_reference": said.reference or rec.get("biller_reference") or "-", "paid_day": rec.get("paid_day") or self.today})
        if not rec:
            return None
        mark = self.query(rec, bills.REFUND).get("finished_as")
        if mark == bills.MONEY_BACK:
            return self.close(rec, was_paid=True)
        return {**rec, "says": bills.KEPT_FOR_GOOD if mark == bills.KEEPS else bills.KEPT_ASK}

    def close(self, rec: dict, was_paid: bool, **more) -> dict | None:
        day = rec.get("paid_day")
        return save(self.door, bills.PAYMENT, rec, {"state": bills.CANCELLED, **({"paid_day": day or self.today, "back_day": self.today} if was_paid or day else {}), **more})

    def called_off(self, sale: str) -> bool:
        """Was the sale cancelled in Desk? Asked only as a query is made; no answer says nothing."""
        try:
            return bool(self.door.rows("POS Invoice", ["name"], [["name", "=", sale], ["docstatus", "=", 2]], "name asc", 1))
        except TenantError:
            return False

    def query(self, rec: dict, why: str, reference: str = "") -> dict:
        """The payment's query of one kind, read or made. The service never moves it: its steps are people's."""
        about = f"{rec['name']}-{why}"

        def read():
            got = self.door.rows(bills.QUERY, ["name", "finished_as", "biller_reference"], [["asked_about", "=", about]], "name asc")
            return got[0] if got else None
        got = read()
        if not got:
            told = reference or rec.get("biller_reference") or ""
            says = f"It has the payment, under its reference {told}." if told else "Nothing clear since the sale."
            if why == bills.REFUND and self.called_off(rec["sale"]):
                says += bills.OFF_IN_DESK
            try:
                got = self.door.insert(bills.QUERY, {"asked_about": about, "payment": rec["name"], "why": bills.WHY[why], "biller": rec["biller"], "store": rec.get("store"), "sale": rec.get("sale"),
                                                     "amount": rec["amount"], "currency": rec["currency"], "last_four": rec["last_four"], "asked_on": self.now.strftime(bills.STAMP), "service_said": says})
            except TenantError as e:
                log(write=bills.QUERY, unsure=e.kind or str(e))
                got = read()
        if not got:
            raise Unclear("the query cannot be read back")
        return got


def chunks(names) -> list:
    """``names`` in lists short enough for one read's address."""
    out, room = [], 0
    for n in sorted({n for n in names if n}):
        size = len(urllib.parse.quote_plus(json.dumps(n))) + 4          # and the comma before it
        if not out or size > room:
            out.append([])
            room = NAMES_BYTES
        out[-1].append(n)
        room -= size
    return out


def named(door, doctype: str, fields: list, key: str, names, *filters) -> list:
    return [r for part in chunks(names) for r in door.rows(doctype, fields, [*filters, [key, "in", part]], "name asc")]


def look_at(door, found: dict, now: datetime.datetime, afresh: bool = False, anywhere: bool = False) -> dict:
    """What each biller is missing, written on it: {name: the words, "" when it is ready}. ``afresh``: a person pressed the
    button, so an earlier wrong booking is taken as put right."""
    accounts = {a["name"]: a for a in named(door, "Account", ["name", "root_type", "account_type", "is_group", "disabled", "company"], "name", {b["account"] for b in found.values()})}
    items = {i["name"]: i for i in named(door, "Item", ["name", "disabled", "is_stock_item", "custom_is_gift_card", "custom_change_price", bills.TICK], "name", {b["item"] for b in found.values()})}
    own = {(r["name"], r.get("company")): r.get("account") for r in named(door, "Item", ["name", "item_defaults.company as company", "item_defaults.income_account as account"], "name", items)}
    sides = {c["biller"]: c for c in named(door, bills.CONNECTION, CONNECTION_FIELDS, "biller", found)}
    out = {}
    for name, b in found.items():
        account = accounts.get(b["account"])
        company = (account or {}).get("company") or ""
        wrong = "" if afresh else b.get("booked_wrong") or ""
        lacks = "\n".join(bills.what_is_missing(b, account, items.get(b["item"]), own.get((b["item"], company)) or "", sides.get(name),
                                                 anywhere or billers.outside(str((sides.get(name) or {}).get("address") or ""))))
        body = {"company": company, "missing": lacks, "ready": int(not (lacks or wrong)), "booked_wrong": wrong}
        if afresh:
            body["checked_on"] = now.strftime(bills.STAMP)
        out[name] = "\n".join(x for x in (wrong, lacks) if x)
        if any(not _same(b.get(k), v) for k, v in body.items()) and not save(door, bills.BILLER, b, body):
            raise Unclear("the biller cannot be saved")
    return out


class Pass:
    """One pass over one retailer's payments."""

    def __init__(self, door, site: str, now: datetime.datetime, anywhere: bool = False, sides=billers.of):
        self.door, self.now, self.did = door, now, {}               # ``now``: the site's own clock
        self.bill = Payment(door, site, now, anywhere=anywhere, sides=sides)

    def ago(self, seconds: float) -> str:
        return (self.now - datetime.timedelta(seconds=seconds)).strftime(bills.STAMP)

    def day(self, back: int) -> str:
        return (self.now.date() - datetime.timedelta(days=back)).isoformat()

    def count(self, what: str) -> None:
        self.did[what] = self.did.get(what, 0) + 1

    def cancelled(self, sales) -> set:
        """Those of ``sales`` that were cancelled."""
        return {s["name"] for s in named(self.door, "POS Invoice", ["name"], "name", sales, ["docstatus", "=", 2])}

    def quarter(self) -> None:
        self.finish()
        self.called_off()
        ticked = [i["name"] for i in self.door.rows("Item", ["name"], [[bills.TICK, "=", 1]], "name asc")]      # before the billers: one added since has its item
        found = billers_of(self.door)
        self.missed({b["item"]: str(b["creation"]) for b in found.values() if b["item"] in ticked})
        self.late()
        for item in sorted(set(ticked) - {b["item"] for b in found.values()}):
            self.let_go(item)
        for name, says in look_at(self.door, {n: b for n, b in found.items() if b.get("checked_on")}, self.now, anywhere=self.bill.anywhere).items():
            self.count("not_ready" if says else "ready")
        self.days()
        for r in payments(self.door, ["state", "=", bills.LOOKED], ["creation", "<", self.ago(DAY_S)], limit=500):
            self.door.delete(bills.PAYMENT, r["name"])              # a lookup nobody paid on
            self.count("lookups_dropped")

    def missed(self, since: dict) -> None:
        """Paid sales the till's call never reached us for (it asks three times, in about six minutes): each is taken up as the till's
        ask would be. The next pass pays it. ``since``: {a bill item: when its biller was made}; an item not set up yet is no bill."""
        there: set | None = None
        for part in chunks(since):
            sold = self.door.rows("POS Invoice", ["name", "creation", "currency", "set_warehouse", "pos_profile", "items.name as line", "items.item_code as item", "items.amount as amount"],
                                  [["docstatus", "=", 1], ["is_return", "=", 0], ["posting_date", ">=", self.day(1)], ["creation", "<", self.ago(MISSED_S)], ["POS Invoice Item", "item_code", "in", part]], "name asc")
            if sold and there is None:
                there = {p["line_key"] for p in self.door.rows(bills.PAYMENT, ["line_key"], [["sale_day", ">=", self.day(1)]], "name asc")}
            left = [s for s in sold if str(s["creation"]) > since[s["item"]] and f"{s['name']}:{s['line']}" not in there]
            back = {r["line"] for r in named(self.door, "POS Invoice", ["name", "items.pos_invoice_item as line"], "return_against", {s["name"] for s in left}, ["docstatus", "=", 1])}
            for s in left:
                key, d = f"{s['name']}:{s['line']}", bills.digits(s["currency"])
                if s["line"] in back or self.bill.by_key(key):
                    continue
                try:
                    self.bill.open({"call": "issue", "key": key, "sale": s["name"], "line": s["line"], "store": s["set_warehouse"], "till": s["pos_profile"], "item": s["item"],
                                    "currency": s["currency"], "digits": d, "amount_minor": bills.minor(s["amount"], d)})
                    self.count("missed")
                except (Unclear, TenantError) as e:
                    log(missed=str(e))

    def let_go(self, name: str) -> None:
        """An item no biller names any more is an ordinary item again: at the till it would take money that nobody is paid."""
        item = self.door.doc("Item", name)
        own = [dict(d) for d in item.get("item_defaults") or []]
        held = {a["name"] for a in named(self.door, "Account", ["name"], "name", {d.get("income_account") for d in own}, ["root_type", "=", "Liability"])}
        for d in own:
            if d.get("income_account") in held:
                d["income_account"] = None
        try:
            self.door.update("Item", name, {"custom_change_price": 0, bills.TICK: 0, "item_defaults": own, "modified": item["modified"]})
            self.count("items_let_go")
        except TenantError as e:                                    # the next pass tries again
            log(item_kept=e.kind or str(e))

    def finish(self) -> None:
        """The payments a till stopped asking for: paid, or given back, as soon as the biller answers. In no order: a few that wait
        long must not stand before the rest at every pass."""
        waiting = payments(self.door, ["state", "in", [bills.POSTING, bills.CANCEL_ASKED]], ["modified", "<", self.ago(STILL_S)])
        gone = self.cancelled({r["sale"] for r in waiting})
        silent: dict = {}
        random.shuffle(waiting)
        for rec in waiting:
            if silent.get(rec["biller"], 0) >= SILENT:              # not asked in this pass; a day without an answer is still told
                if str(rec["claimed_on"]) < self.ago(DAY_S):
                    self.unsettled(rec["name"], rec["sale"] in gone, asked=False)
                continue
            try:
                got = self.one(rec, rec["sale"] in gone)
            except (Unclear, TenantError):
                got = None
            settled = got and got["state"] not in (bills.POSTING, bills.CANCEL_ASKED)
            silent[rec["biller"]] = 0 if settled else silent.get(rec["biller"], 0) + 1
            self.count("settled" if settled else "still_waiting")
            if settled and got["state"] in bills.CLOSED and rec["sale"] not in gone:
                save(self.door, bills.PAYMENT, got, {"needs_look": 1, "what_differs": bills.OWED_BACK})
            elif not settled and str(rec["claimed_on"]) < self.ago(DAY_S):
                self.unsettled(rec["name"], rec["sale"] in gone)

    def one(self, rec: dict, gone: bool) -> dict | None:
        if rec["state"] == bills.POSTING and not gone:
            return self.bill.pay(rec)
        if rec["state"] == bills.POSTING:
            rec = save(self.door, bills.PAYMENT, rec, {"state": bills.CANCEL_ASKED})
        return rec and self.bill.give_back(rec)

    def unsettled(self, name: str, gone: bool, asked: bool = True) -> None:
        """A day without a clear answer: head office is asked, and its answer decides once the biller was asked again (``asked``)."""
        rec = self.bill.again(name)
        if rec["state"] not in (bills.POSTING, bills.CANCEL_ASKED):
            return
        word = self.bill.query(rec, bills.UNSETTLED)
        if not asked:
            return
        if word.get("finished_as") == bills.KEEPS and word.get("biller_reference"):
            save(self.door, bills.PAYMENT, rec, {"state": bills.PAID, "biller_reference": word["biller_reference"], "paid_day": self.bill.today})
        elif word.get("finished_as") == bills.MONEY_BACK:
            if rec["state"] == bills.POSTING:                       # no later try pays it now; the biller is asked for it first
                rec = save(self.door, bills.PAYMENT, rec, {"state": bills.CANCEL_ASKED})
                if rec:
                    self.bill.give_back(rec)
                rec = self.bill.again(name)
            if rec["state"] == bills.CANCEL_ASKED and self.bill.time_left() >= 1:       # less: the biller was not asked in this pass, the next one asks it
                rec = self.bill.close(rec, was_paid=False)
            if rec and rec["state"] == bills.CANCELLED and not gone:
                save(self.door, bills.PAYMENT, rec, {"needs_look": 1, "what_differs": bills.OWED_BACK})

    def called_off(self) -> None:
        """A sale cancelled in Desk asks the biller once, and no cashier presses **Cancel code** for it again: when head office then
        records that the biller does not have the payment, it closes here. A sale that stands waits for that press."""
        said = {q["payment"] for q in self.door.rows(bills.QUERY, ["payment"], [["why", "=", bills.WHY[bills.REFUND]], ["finished_as", "=", bills.MONEY_BACK], ["modified", ">=", self.day(DAYS_BACK)]], "name asc")}
        kept = [r for part in chunks(said) for r in payments(self.door, ["name", "in", part], ["state", "=", bills.PAID])]
        gone = self.cancelled({r["sale"] for r in kept})
        for rec in kept:
            if rec["sale"] in gone and self.bill.close(rec, was_paid=True, needs_look=0, what_differs=""):
                self.count("closed_with_its_sale")

    def late(self) -> None:
        """A payment the biller took after it was closed, and head office says it keeps: it counts as paid."""
        kept = {q["payment"]: q for q in self.door.rows(bills.QUERY, ["payment", "biller_reference"], [["why", "=", bills.WHY[bills.LATE]], ["finished_as", "=", bills.KEEPS]], "name asc")}
        for part in chunks(kept):
            for rec in payments(self.door, ["name", "in", part], ["state", "in", list(bills.CLOSED)], ["back_day", "is", "not set"]):
                save(self.door, bills.PAYMENT, rec, {"state": bills.PAID, "biller_reference": kept[rec["name"]]["biller_reference"], "paid_day": rec.get("paid_day") or self.bill.today})

    def days(self) -> None:
        """*Bills by day*, worked out again for the days that can still change."""
        first = self.day(DAYS_BACK)

        def grouped(day: str, *filters):
            return self.door.rows(bills.PAYMENT, ["biller", "currency", f"{day} as day", "count(name) as n", "sum(amount) as total"], [[day, ">=", first], ["biller", "is", "set"], ["trial", "=", 0], *filters], "biller asc",
                                  group_by=f"biller, currency, {day}")
        want = bills.by_day(grouped("paid_day", ["paid_day", "is", "set"]), grouped("back_day", ["back_day", "is", "set"]),
                            grouped("sale_day", ["state", "in", [bills.POSTING, bills.CANCEL_ASKED]]), grouped("sale_day", ["needs_look", "=", 1]))
        there = {(d["biller"], d["currency"], str(d["day"])[:10]): d for d in self.door.rows(bills.DAY, ["name", "modified", "biller", "currency", "day", *bills.NO_DAY], [["day", ">=", first]], "name asc")}
        for at in sorted({*want, *there}):
            body, rec = want.get(at) or bills.NO_DAY, there.get(at)
            if not rec:
                self.door.insert(bills.DAY, {"biller": at[0], "currency": at[1], "day": at[2], **body})
            elif any(not _same(rec.get(k), v) for k, v in body.items()):
                save(self.door, bills.DAY, rec, body)

    def night(self) -> None:
        """The last days' payments against the sales as they now stand: a customer who was not refunded, or was and the biller
        still has the payment."""
        old = self.ago(3600)
        rows = {r["name"]: r for more in ([["sale_day", ">=", self.day(NIGHT_DAYS)]], [["needs_look", "=", 1]])
                for r in payments(self.door, ["line", "is", "set"], ["state", "in", [bills.PAID, *bills.CLOSED]], *more)}
        sales = {r["sale"] for r in rows.values()}
        gone = self.cancelled(sales)
        back = {r["line"] for r in named(self.door, "POS Invoice", ["name", "items.pos_invoice_item as line"], "return_against", sales, ["docstatus", "=", 1], ["is_return", "=", 1])}
        for r in rows.values():
            returned = r["sale"] in gone or r["line"] in back
            if not returned and r["state"] in bills.CLOSED and str(r["modified"]) >= old:
                continue                                            # closed just now: the cashier may be giving the money back
            says = bills.RETURNED if returned and r["state"] == bills.PAID else bills.OWED_BACK if not returned and r["state"] in bills.CLOSED else ""
            if says != (r.get("what_differs") or ""):
                save(self.door, bills.PAYMENT, r, {"needs_look": int(bool(says)), "what_differs": says})
                self.count("to_look_at" if says else "put_right")


# ── the page's signed context (S76's) ──

def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sealed(value: dict, secret: bytes) -> str:
    raw = json.dumps(value).encode()
    return _b64(raw) + "." + _b64(hmac.new(secret, b"offer." + raw, hashlib.sha256).digest())


def unsealed(text, secret: bytes, tag: bytes = b"") -> dict | None:
    """The value signed with ``secret``, else None. The signature is checked before anything is parsed, over the bytes as they came."""
    if not isinstance(text, str) or text.count(".") != 1 or len(text) > CTX_MAX:
        return None
    try:
        raw, got = (_unb64(p) for p in text.split("."))
        if not hmac.compare_digest(hmac.new(secret, tag + raw, hashlib.sha256).digest(), got):
            return None
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


CLOSE_AGAIN = "Close this page and press Bill account again."
TAKE_OFF = "Take {item} off the sale. Do not take the money."


class Told(Exception):
    """What the page shows instead: a sentence for the cashier."""


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic, sides=billers.of):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("BIL_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but BIL_PREFIX is not (IVENDNEXT BIL for the App library's app)")
        bills.use_prefix(prefix or "PP BIL")
        self.tenants, self.now, self.clock, self.sides, self.zones, self.kept = tenants, now, clock, sides, {}, {}
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", *SECRETS.values()])
            self.site, self.secrets = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower(), {k: one[v].encode() for k, v in SECRETS.items()}
            self.tenant = tenant or (lambda: tenants(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"]))

    def door(self, site, store=None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.tenant() if site == self.site else None
        record = (store or self.store).get(site)
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None

    def local(self, door, site, at: float | None = None) -> datetime.datetime:
        """The site's own clock, as the site writes its times."""
        kept = self.zones.get(site)
        if not kept or self.clock() - kept[0] > ZONE_S:
            name = door.doc("System Settings", "System Settings").get("time_zone") or SITE_DEFAULT_ZONE
            try:
                zone = zoneinfo.ZoneInfo(name)
            except (zoneinfo.ZoneInfoNotFoundError, ValueError):
                zone = zoneinfo.ZoneInfo(SITE_DEFAULT_ZONE)
            kept = self.zones[site] = (self.clock(), zone)
        return datetime.datetime.fromtimestamp(at or self.now(), kept[1]).replace(tzinfo=None)

    def signers(self, record, key: str) -> list:
        return shops.secrets_for(record, f"{self.app}:sub:{key}") if self.app else [self.secrets[key]]

    # ── a signed call of the site's ──

    def signed(self, headers, raw: bytes, secrets: list) -> bool:
        stamp, given = headers.get("X-iVendNext-Timestamp") or "", headers.get("X-iVendNext-Signature") or ""
        if not stamp.isdigit() or abs(self.now() - int(stamp)) > SKEW_S:
            return False
        return any(hmac.compare_digest(signature(s, stamp.encode() + b"." + raw), given) for s in secrets)

    def readable(self, site, path: str):
        """Raises unless a call of ``path`` could be answered now: the record types it reads, asked for a record that is not there. Nothing is
        written, and no biller is asked."""
        door = self.door(site)
        if door is None:
            raise KeyRefused("the site has not handed over its key")
        door.until = time.monotonic() + {CHECK: CHECK_S, PAGE: CHECK_S}.get(path, FULFIL_S)
        for kind in (bills.BILLER, *{CHECK: (bills.PAYMENT, "POS Profile"), SETUP: (bills.CONNECTION, "Account", "Item", "POS Profile"),
                                     PAGE: (bills.PAYMENT, bills.CONNECTION, "Item"), FULFIL: (bills.PAYMENT, bills.CONNECTION, bills.QUERY, "POS Invoice")}[path]):
            door.rows(kind, ["name"], [["name", "=", "-"]], "name asc", 1)
        if path in (SETUP, FULFIL):
            door.doc("System Settings", "System Settings")

    def called(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """A call of an extension point: its signature first, then its answer. No clear answer is a 503."""
        key = KEYS[path]
        try:
            site = shops.site_of(headers.get(shops.SITE_HEADER)) if self.app else self.site
            record = self.store.get(site) if self.app and site else None
        except Exception:                               # noqa: BLE001 — the store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        if not self.signed(headers, raw, self.signers(record, key)):
            return 401, {"error": "the signature does not match"}
        if testcall.is_test(headers):                   # checked as a real call; nothing is done, only whether it could be
            return testcall.answer(key, lambda: self.readable(site, path), KeyRefused)
        if path == PAGE:
            return 404, {"error": "not found"}
        try:
            body = json.loads(raw)
            ctx = body["context"]
            call = bills.read(body) if path == FULFIL else {"call": key}
            if not isinstance(ctx, dict):
                raise ValueError("no context")
        except (ValueError, KeyError, TypeError):
            return 400, {"error": f"not a {key} call"}
        try:
            door = self.door(site)
            if door is None:
                raise Unclear("the site has not handed over its key")
            door.until = time.monotonic() + (CHECK_S if path == CHECK else FULFIL_S)
            if path == CHECK:
                out = self.check(door, site, ctx)
            elif path == SETUP:
                out = self.set_up(door, site, ctx)
            else:
                bill = Payment(door, site, self.local(door, site), str(ctx.get("lang") or "en"), not self.app, self.sides)
                out = bill.issue(call) if call["call"] == "issue" else bill.void(call)
            if path != CHECK or out is not bills.ALLOW:
                log(**{key: call["call"]}, verdict=out.get("verdict") or "answered")
            return 200, out
        except (Unclear, TenantError) as e:
            log(**{key: call["call"]}, no_answer=str(e))
            return 503, {"error": "ask again"}

    # ── the check before payment ──

    def bill_items(self, door, site, fresh: bool) -> dict:
        """{item: its *Biller*}. Kept for some minutes for the sales with no bill on them: a till asks at every payment."""
        kept = self.kept.get(site)
        if fresh or not kept or self.clock() - kept[0] > KEEP_S:
            kept = self.kept[site] = (self.clock(), {b["item"]: b for b in billers_of(door).values()})
        return kept[1]

    def check(self, door, site: str, ctx: dict) -> dict:
        """A sale with no bill, a refund and the lines coming back in an exchange are allowed at once."""
        lines = [ln for ln in ctx.get("lines") or [] if bills.num(ln.get("qty_milli")) > 0]
        named = bills.reference(ctx.get("sale_attributes"))
        items = self.bill_items(door, site, bool(named)) if lines else {}
        bill = [ln for ln in lines if ln.get("item_code") in items]
        if not bill:
            return bills.ALLOW
        if ctx.get("stage") != "sale":
            return bills.refuse(bills.APART)
        ref, till, day = str(ctx.get("sale_ref") or ""), str(ctx.get("pos_profile") or ""), str(ctx.get("pos_opening") or "")
        lookup = payments(door, ["sale_ref", "=", ref], ["state", "=", bills.LOOKED], order="creation desc", limit=1) if ref and named else []
        profile = door.rows("POS Profile", ["name", "income_account"], [["name", "=", till]], "name asc")
        wrong = door.rows(bills.PAYMENT, ["name"], [["pos_day", "=", day], ["item", "=", bill[0]["item_code"]], ["booked_wrong", "=", 1], ["reason", "=", bills.WRONG_ACCOUNT]], "name asc", 1) if day else []
        return bills.before_payment(ctx, items, bill, lookup[0] if lookup else None, profile[0] if profile else {}, bool(wrong))

    # ── the button on a biller ──

    def set_up(self, door, site: str, ctx: dict) -> dict:
        """**Set up and check**: the item's two ticks and its own account, which the Item form does not let a person choose; then
        what is still missing."""
        name = ((ctx.get("records") or [{}])[0] or {}).get("name") or ""
        b = billers_of(door, ["name", "=", name]).get(name)
        if not b:
            raise Unclear("the biller cannot be read")
        account = next(iter(named(door, "Account", ["name", "root_type", "account_type", "is_group", "disabled", "company"], "name", [b["account"]])), None)
        no_tax = False
        if account and account["root_type"] == "Liability" and not bills.num(account["is_group"]) and account.get("account_type") not in ("Payable", "Receivable"):
            item = door.doc("Item", b["item"])                      # whole: its table of defaults is written back as it was read
            no_tax = not item.get("taxes")
            if not bills.num(item.get("is_stock_item")) and not bills.num(item.get("custom_is_gift_card")):
                body = {k: 1 for k in ("custom_change_price", bills.TICK) if not bills.num(item.get(k))}
                own = [dict(d) for d in item.get("item_defaults") or []]
                mine = next((d for d in own if d.get("company") == account["company"]), None)
                if bills.has_its_own(b, {bills.TICK: item.get(bills.TICK)}, (mine or {}).get("income_account") or ""):
                    body = {}                                               # sold as something else: a wrong pick changes nothing on it
                elif not mine or mine.get("income_account") != b["account"]:
                    if not mine:
                        own.append(mine := {"company": account["company"]})
                    mine["income_account"] = b["account"]
                    body["item_defaults"] = own
                if body:
                    door.update("Item", b["item"], {**body, "modified": item["modified"]})
        says = look_at(door, {name: b}, self.local(door, site), afresh=True, anywhere=not self.app)[name]
        self.kept.pop(site, None)
        tills = [p["name"] for p in door.rows("POS Profile", ["name"], [["company", "=", account["company"]], ["income_account", "is", "set"], ["disabled", "=", 0]], "name asc", 4)] if account else []
        more = [f"These tills can't take bills until Income Account is empty on their POS Profile: {', '.join(tills[:3])}{' and more' if len(tills) > 3 else ''}."] if tills else []
        more += ["If your stores charge tax, give the item a 0% item tax template first."] if no_tax and not says else []
        return {"message": {"title": "Not ready yet" if says else "Ready to take bills", "level": "warning" if says or more else "success",
                            "body": bills.cut(" ".join([says.replace("\n", " ") or "The tills can take its bills now.", *more]), 280)}, "refresh": True}

    # ── the page ──

    def opened(self, body: dict) -> tuple:
        """(site, door, secret, the context's payload) of the page's call: its signature and its time checked. ``at``: the site the
        page heard back, only where to look first (the context does not name one)."""
        first = body.get("at")
        for site in dict.fromkeys(([first] if isinstance(first, str) and first else []) + (self.store.sites() if self.app else [self.site])):
            if self.app and not shops.site_of(site):
                continue
            for secret in self.signers(self.store.get(site) if self.app else None, "page"):
                ctx = unsealed(body.get("ctx"), secret)
                if ctx is None:
                    continue
                if ctx.get("v") != 1 or not isinstance(ctx.get("sale"), dict) or not isinstance(ctx.get("nonce"), str) or not isinstance(ctx.get("exp"), int) or self.now() > ctx["exp"]:
                    raise Told(f"This page was open too long. {CLOSE_AGAIN}")
                door = self.door(site)
                if door is None:
                    raise Told("Bill payments is not connected yet. Tell head office.")
                door.until = time.monotonic() + PAGE_S
                return site, door, secret, ctx
        raise Told(CLOSE_AGAIN)

    def the_bill(self, door, site: str, ctx: dict) -> tuple[dict, str]:
        """(the biller of the one bill on this sale, the bill item's name)."""
        items = self.bill_items(door, site, True)
        mine = [ln for ln in ctx["sale"].get("lines") or [] if ln.get("item_code") in items]
        if not mine:
            raise Told("Add the bill's item to the sale first, then press Bill account.")
        if len(mine) > 1:
            raise Told(bills.TWO_BILLS)
        b = items[mine[0]["item_code"]]
        item = bills.cut((named(door, "Item", ["name", "item_name"], "name", [b["item"]]) or [{}])[0].get("item_name") or b["item"], 60)     # as the basket shows it
        if not bills.num(b["ready"]) or bills.num(b["stop_taking"]) or bills.other_company(b, ctx["sale"].get("company")):
            raise Told(f"{b['name']}'s bills can't be taken here now. {TAKE_OFF.format(item=item)} Tell head office.")
        return b, item

    def page_open(self, site, door, secret, ctx, body) -> dict:
        b, item = self.the_bill(door, site, ctx)
        return {"biller": b["name"], "typed_as": b.get("typed_as") or "Account number", "item": item}

    def page_lookup(self, site, door, secret, ctx, body) -> dict:
        b, item = self.the_bill(door, site, ctx)
        typed, currency = " ".join(str(body.get("account") or "").split())[:60], ctx["sale"].get("currency") or ""
        if not typed:
            raise Told(f"Type the {(b.get('typed_as') or 'account number').lower()} first.")
        connection, digits = connection_of(door, b["name"]), bills.digits(currency)
        side = self.sides(connection, site, str(ctx.get("lang") or "en"), not self.app)
        got = side.lookup(typed, currency, digits, max(1.0, min(BILLER_S, door.until - time.monotonic()))) if side else None
        log(lookup=type(got).__name__)
        if got is None:
            raise Told(f"{b['name']} did not answer. Try again, or: {TAKE_OFF.format(item=item)}")
        if isinstance(got, billers.NotFound):
            raise Told(got.sentence)
        offer = {"biller": b["name"], "item": b["item"], "account": got.account, "owed": got.owed, "least": got.least, "most": got.most, "currency": currency, "digits": digits,
                 "trial": int(connection["kind"] == bills.SIMULATOR), "nonce": ctx["nonce"]}
        takes = bills.limits(-1, {**offer, "least": bills.major(got.least, digits), "most": bills.major(got.most, digits)}) if got.least or got.most else ""
        return {"account": got.account, "name": got.name, "owed": bills.money(got.owed, currency, digits) if got.owed else "", "takes": takes, "offer": sealed(offer, secret)}

    def page_use(self, site, door, secret, ctx, body) -> dict:
        """**Use this account**: the *Bill payment* this sale will be paid on, and the till's own sheet."""
        offer = unsealed(body.get("offer"), secret, b"offer.")
        if not offer or offer.get("nonce") != ctx["nonce"]:
            raise Told(CLOSE_AGAIN)
        _, item = self.the_bill(door, site, ctx)
        d = offer["digits"]
        made = door.insert(bills.PAYMENT, {
            "state": bills.LOOKED, "biller": offer["biller"], "item": offer["item"], "store": ctx.get("store"), "pos_profile": ctx.get("pos_profile"), "sale_ref": str(ctx["sale"].get("sale_ref") or ""),
            "account": offer["account"], "last_four": offer["account"][-4:], "currency": offer["currency"], "digits": d, "trial": offer["trial"],
            **{k: bills.major(offer[k], d) for k in ("owed", "least", "most")}})
        sent = door.answer(ctx["nonce"], {
            "message": {"title": "Bill account", "body": bills.cut(f"Ask the customer how much. Press Apply, then tap {item}, Open price, and type it.", 280), "level": "info"},
            "sale_attributes": [{"sale_attribute": bills.DETAIL, "attribute_value": bills.detail(made)}]}, secret.decode(), self.now())
        if sent == 409:                         # this page's first answer had reached the till; the page had not heard
            these = payments(door, ["sale_ref", "=", made["sale_ref"]], ["state", "=", bills.LOOKED], order="creation desc", limit=2)
            door.delete(bills.PAYMENT, made["name"])
            if any(p["name"] != made["name"] and p["account"] == made["account"] for p in these):
                return {"done": True}
        if sent != 200:
            raise Told(f"Not added to the sale. {CLOSE_AGAIN}")
        return {"done": True}

    def page_api(self, verb: str, raw: bytes) -> tuple[int, dict]:
        try:
            body = json.loads(raw or b"{}")
            site, door, secret, ctx = self.opened(body if isinstance(body, dict) else {})
            return 200, {"state": "ok", "at": site, "theme": ctx.get("theme"), "lang": ctx.get("lang") or "en", **getattr(self, f"page_{verb}")(site, door, secret, ctx, body)}
        except Told as t:
            return 200, {"state": "told", "why": str(t)}
        except ValueError:
            return 400, {"state": "told", "why": CLOSE_AGAIN}
        except (TenantError, Unclear) as e:
            log(page=verb, error=str(e))
            return 200, {"state": "told", "why": f"iVendNext did not answer. {CLOSE_AGAIN}"}

    # ── the schedule ──

    def run(self, job: str, seconds: float = 900) -> dict:
        """One pass over every connected retailer, side by side. Each is claimed, so two copies never work one at once. ``night``
        runs that part now, whatever the site's clock says."""
        out, began, until = {}, self.now(), time.monotonic() + seconds - STOP_S
        claimed = function.Claimed(self.store, seconds, kind=PASS) if self.app else None

        def turn(site):
            try:
                door = self.door(site, claimed)
                if door is None:
                    out[site] = {"state": "not_set_up"}
                    return
                door.until = until
                now = self.local(door, site, began)             # one clock for the run: a site late in it has its night too
                p = Pass(door, site, now, not self.app, self.sides)
                for part, due in ((PASS, True), (NIGHT, job == NIGHT or (now.minute < 15 and now.hour == NIGHT_HOUR))):
                    try:                            # one part's trouble stops no other part
                        if due:
                            {PASS: p.quarter, NIGHT: p.night}[part]()
                    except (TenantError, Unclear) as e:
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
        """Every call that answers JSON. The web server and the function entry both use it, after ``static``."""
        path = path.split("?", 1)[0]
        if method == "GET" and path == "/health":
            return 200, {"ok": 1}
        if method == "POST" and path.rstrip("/") in KEYS:
            return self.called(path.rstrip("/"), headers, raw)
        if method == "POST" and path in ("/bil/api/open", "/bil/api/lookup", "/bil/api/use"):
            return self.page_api(path.rsplit("/", 1)[1], raw)
        if method == "POST" and self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        return 404, {"error": "not found"}


def static(method: str, path: str) -> tuple[bytes, dict] | None:
    """The page's own files, or None."""
    path = path.split("?", 1)[0]
    if method != "GET" or not (path == PAGE or path.startswith(PAGE + "/")) or path[len(PAGE):].lstrip("/") not in STATIC:
        return None
    name, kind = STATIC[path[len(PAGE):].lstrip("/")]
    with open(os.path.join(HERE, name), "rb") as f:
        return f.read(), {"Content-Type": f"{kind}; charset=utf-8", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache",
                          "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
                                                     "form-action 'none'; frame-ancestors https: http://localhost:* http://*.localhost:* http://127.0.0.1:*"}


def scheduled(svc: Service, name: str, seconds: float = 900) -> dict:
    return svc.run(name if name == NIGHT else PASS, seconds)


_json_handler = function.entry(lambda: Service(dict(os.environ)), lambda svc, *call: svc.handle(*call), scheduled)


def lambda_handler(event, context=None):
    """As a function on CitiXsys hosting: the page's files as they are, every other call through the template's entry."""
    page = static(event.get("httpMethod") or "", event.get("path") or "") if isinstance(event, dict) else None
    if page:
        return {"statusCode": 200, "statusDescription": "200 OK", "isBase64Encoded": False, "headers": page[1], "body": page[0].decode()}
    return _json_handler(event, context)


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 20

        def _answer(self, method: str):
            raw = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1 << 20)) if method == "POST" else b""
            page = static(method, self.path)
            code, answer = (200, None) if page else svc.handle(method, self.path, self.headers, raw)
            body, heads = page or (json.dumps(answer).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store"})
            self.send_response(code)
            for k, v in heads.items():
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


def env_file(path: str) -> dict:
    with open(path) as f:
        return dict(line.rstrip("\n").split("=", 1) for line in f if "=" in line and not line.startswith("#"))


def main():
    args = sys.argv[1:]
    job = args.pop(0)[2:] if args and args[0] in (f"--{PASS}", f"--{NIGHT}") else ""
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    svc = Service(conf)
    if job:                                           # one pass, as the hosting's schedule runs it
        svc.run(job)
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": bills.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
