#!/usr/bin/env python3
"""S92 — *Loyalty wallet card*: the service that gives each loyalty member a card number and a link, the public page the
link opens, and the Desk button that replaces a card (standard library only).

    a schedule ``pass`` (every 15 minutes): for each connected retailer whose settings hold something,
                        checks the set-up and keeps this app's own scan row in the till's scan control (every update of a
                        site writes that control again); takes the number and the link from customers who were disabled or
                        left the programme, their Google card first; while *Send cards to members* is ticked, a first link
                        has been opened and nothing is left to fix, gives a number and a link to members who have none,
                        newest first: the retailer's own Notification mails each one inside that save; counts, and writes
                        the figures and *What to fix* when one changed.
    POST /wlc/send      the retailer's signed press of *Send phone wallet card* on one customer (``desk_action/1``)
    GET  /              the member's page (its address carries #s=<the retailer's site>&t=<number>.<runs out>.<signature>)
    GET  /page.js · /page.css
    POST /wlc/open      {"s", "t"}  →  {"state": "open", "name", "apple", "google"}  or  {"state": "unknown"}
    POST /wlc/google    {"s", "t"}  →  {"state": "open", "url"}: Google's save address, signed
    POST /wlc/apple     s=…&t=… (a form, so the phone receives the file itself)  →  the signed card file
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

Every read and write uses the app's own integration user's key. A customer is read by named fields only (``name``,
``modified``, the number; never an e-mail address or a phone: only whether one is there) and saved through
``bulk_update``, whose answer brings back nothing of the record but what failed; that answer's text can quote a member's
address, so only the kind of a refusal is kept and the text is dropped unread. No name, number, link or key is logged.
The retailer's wallet keys are read with the settings at each call and kept no longer.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), IVN_SEND_SECRET (handed back at
    install as pp_wlc:sub:send), WLC_PAGE_URL (where this service's page is reached), PORT (8080)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_wlc), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
WLC_PREFIX (default PP WLC; IVENDNEXT WLC for the library's app)
WLC_CONSENT_PREFIX (default IVENDNEXT CNS, the App library's Consent; PP CNS for the kit's sample S69)
WLC_GOOGLE_API, WLC_GOOGLE_TOKEN   a stand-in for Google on a test bench only

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py service/.env.local            # the web server
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) and the pass are S79's (``samples/s79_customer_segments/service/app.py``), the page S49's
(``samples/s49_post_sale_feedback/service/app.py``), the save S22's (``samples/s22_customer_loyalty/service/shop.py``), kit
``main`` 2026-12-24: a defect here is a defect there.
"""

from __future__ import annotations

import base64
import concurrent.futures
import datetime
import http.client
import json
import os
import random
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
import wallets  # noqa: E402
import wlc  # noqa: E402

SUB = "send"                         # the manifest's extension_subscriptions[].key
READ_S = 30.0                        # one read or save in the pass, where nobody waits
PRESS_S, PRESS_BUDGET_S = 3.0, 8.0   # one call in a press, and the whole press: the retailer waits 10 seconds at most
SAVE_S = 5.0                         # one save, which runs the site's own rules and writes the member's e-mail
GOOGLE_S = 2.5                       # one call to Google in a press
PASS_SPARE_S = 60.0                  # the pass stops this long before the function's own time is up
SITES_AT_ONCE = 8                    # retailers worked side by side, so a slow one holds nobody up
A_CALL = 5                           # members in one save: each save runs the retailer's own rules and writes a mail
MOST_SAVED = 300                     # members given a card in one pass, one retailer
MOST_TRIED = 600                     # members asked for in one pass, saved or not
NEWEST = 200                         # of those, the newest first, before the round goes on where it stopped
SWEPT = 300                          # customers whose card is taken back in one pass
FAULTS = 5                           # this many saves in a row that break in a notification: the e-mail itself is broken
NAMES_BYTES = 1500                   # the names in one read's filter: a site refuses an address over 4,094 bytes
BUSY = {"QueryDeadlockError", "QueryTimeoutError", "TimestampMismatchError"}    # changed or held meanwhile: the next pass
IN_MAIL = "a notification broke"     # the kind given to a refusal raised while a Notification was being made
MEMBERS = [[wlc.MEMBER, "=", 1], ["disabled", "=", 0]]
NOTE_FIELDS = ["name", "modified", "enabled", "event", "channel", "condition", "condition_type", "recipients.receiver_by_document_field"]
STATIC = {"/": ("page.html", "text/html; charset=utf-8"), "/page.js": ("page.js", "text/javascript; charset=utf-8"),
          "/page.css": ("page.css", "text/css; charset=utf-8")}
UNKNOWN, AWAY = {"state": "unknown"}, {"state": "unavailable"}

NOT_SET_UP = ("Loyalty wallet card is not set up yet: no key from this site has reached it. Ask whoever looks after "
              "iVendNext to check that the app's user has its key and to press Connect again on the app.")
REFUSED = "Loyalty wallet card may not read or change customers. Ask whoever looks after iVendNext to check the app's user and its role."
SLOW = "Your iVendNext was slow to answer. Open the customer again: if the card number has not changed, press again."
SENT, STOPPED = "A new card is on its way to the member's e-mail address.", " The earlier card no longer works at the till."
NO_ADDRESS = ("This member has no address in Email (the Sales Team tab, not Email Id). Somebody who may change customers adds one; "
              "then press again.")
NO_CONSENT = "This member has not agreed to this e-mail. Record their consent, then press again."
NOT_A_MEMBER = "This customer is not a loyalty member, or is disabled. Tick Loyalty Member on the customer, save, then press again."
NOT_SAVED = ("This customer's record could not be saved. Somebody who may change customers changes any field here and presses Save: Desk "
             "says why. Then press again.")
GOOGLE_STILL = " Google did not take the change, so the earlier card still shows in Google Wallet."
OPEN_ONE = "Send a card to yourself with Send phone wallet card on your own customer record, and open its link: sending starts then."
PROVE_AGAIN = ("The card e-mail was changed. Send a card to yourself with Send phone wallet card and open its link: sending goes on "
               "then.")
MAIL_BROKEN = ("Another Notification on Customer breaks when a customer is saved, so no card was sent. The Error Log says which: "
               "check its Condition, or untick Enabled on it.")
MAY_NOT = "The app's user may not change customers any more. In Role Permissions Manager give its role Read and Write on Customer."
CONSENT_UNREAD = ("The consents could not be read, so no card was sent. In Role Permissions Manager give the role Loyalty wallet "
                  "card service Read on Consent and on Consent purpose.")
NO_PURPOSE = "The Consent app has no purpose {0}, so no card was sent. Type Consent purpose as that app names it."
LOGO_AWAY = "The Logo's picture cannot be opened from outside. Attach a PNG picture under 500 KB, with Private unticked."
GOOGLE_REFUSES = ("Google refuses the service account, so nobody can add a Google card. In your Google Wallet issuer account add {0} as a "
                  "user, or paste a new Service account key.")
LONG_NAME = "Google's link would be too long. Shorten Name on the card, or give the Logo's file a shorter name."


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

    def _open(self, method: str, url: str, what: str, body: bytes | None = None, timeout: float = 0) -> dict:
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:
                out = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None
        if not isinstance(out, dict):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return out

    def doc(self, doctype: str, name: str) -> dict:
        path = "/".join(urllib.parse.quote(p, safe="") for p in (doctype, name))
        data = self._open("GET", f"{self.base}/api/resource/{path}", doctype).get("data")
        if not isinstance(data, dict):
            raise TenantError(f"GET {doctype} -> an answer with no data")
        return data

    def rows(self, doctype: str, fields: list, filters: list, order_by: str = "", limit: int = 0) -> list:
        query = {"fields": json.dumps(fields), "filters": json.dumps(filters), "limit_page_length": limit}
        if order_by:
            query["order_by"] = order_by
        data = self._open("GET", f"{self.base}/api/resource/{urllib.parse.quote(doctype)}?{urllib.parse.urlencode(query)}",
                          doctype).get("data")
        if not isinstance(data, list):
            raise TenantError(f"GET {doctype} -> an answer with no data")
        return [r for r in data if isinstance(r, dict)]

    def count(self, filters: list) -> int:
        """How many customers: a figure, nothing of any of them."""
        found = self.rows("Customer", ["count(name) as customer_count"], filters)
        return int((found[0] if found else {}).get("customer_count") or 0)

    def save(self, docs: list[dict]) -> dict:
        """Save records and receive nothing of them: {the record's name: the kind of its refusal}, empty when all were
        saved. The refusal's own text can quote a member's address: its kind is taken and the rest is dropped."""
        out = self._open("POST", f"{self.base}/api/method/ivendnext_mpos.api.v1.bulk_update", docs[0]["doctype"],
                         json.dumps({"docs": json.dumps(docs)}).encode(), max(self.timeout, SAVE_S))
        failed = (out.get("message") or {}).get("failed_docs") if isinstance(out.get("message"), dict) else None
        if not isinstance(failed, list):
            raise TenantError(f"POST {docs[0]['doctype']} -> an answer that says nothing of the save")
        kinds = {}
        for f in failed:
            trace = str(f.get("exc") or "")
            found = re.findall(r"^(?:\w+\.)*(\w+(?:Error|Exception))\b", trace, re.M)
            kinds[(f.get("doc") or {}).get("docname")] = IN_MAIL if ", in evaluate_alert" in trace else found[-1] if found else "refused"
        return kinds

    def picture(self, path: str) -> bytes | None:
        """The logo, read as Apple and Google read it: with no key. ``None`` when the site says there is none to see."""
        url = self.base + urllib.parse.quote(urllib.parse.unquote(path))
        try:
            with urllib.request.build_opener(_NoRedirect).open(urllib.request.Request(url), timeout=self.timeout) as r:
                data = r.read(wallets.LOGO_MAX + 1)
        except urllib.error.HTTPError as e:
            e.close()
            if e.code >= 500:
                raise TenantError(f"GET the logo -> HTTP {e.code}", e.code) from None
            return None
        except (OSError, ValueError, http.client.HTTPException) as e:
            raise TenantError(f"GET the logo -> {type(e).__name__}") from None
        return data if data.startswith(wallets.PNG) and len(data) <= wallets.LOGO_MAX else None


def tenant_of(url: str, key: str, timeout: float = READ_S) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret, timeout)


def together(calls: list) -> list:
    """Each call's answer, in order, the calls made side by side; the first failure is raised."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(calls))) as pool:
        return list(pool.map(lambda f: f(), calls))


def in_parts(names: list) -> list[list]:
    """The names in lists of at most NAMES_BYTES in an address (S77's rule)."""
    out, room = [], 0
    for n in names:
        size = len(urllib.parse.quote_plus(json.dumps(n))) + 4
        if not out or size > room:
            out.append([])
            room = NAMES_BYTES
        out[-1].append(n)
        room -= size
    return out


class ConsentUnread(Exception):
    """Why nobody's consent could be read: a sentence for *What to fix*."""


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("WLC_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's fields are not the sample's: every read would fail
            raise SystemExit("IVN_LIBRARY_APP is set but WLC_PREFIX is not (IVENDNEXT WLC for the App library's app)")
        wlc.use_prefix(prefix or "PP WLC")
        self.page = (conf.get("WLC_PAGE_URL") or "").strip().rstrip("/")
        if not self.page.startswith(("https://", "http://")):
            raise SystemExit("set WLC_PAGE_URL, where members reach this service's page (their links point there)")
        self.consent = (conf.get("WLC_CONSENT_PREFIX") or "IVENDNEXT CNS").strip().upper()
        self.google = {"api": conf.get("WLC_GOOGLE_API") or wallets.API, "token": conf.get("WLC_GOOGLE_TOKEN") or wallets.TOKEN}
        self.tenants, self.now, self.clock = tenants, now, clock
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_SEND_SECRET"])
            self.site = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower()
            self.secret, self.url, self.key, self.tenant = one["IVN_SEND_SECRET"], one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"], tenant

    def retailer(self, site, timeout: float, store=None) -> tuple[str, list[bytes], object | None]:
        """(the retailer's site, the secrets its press and its links may be signed with, newest first, its door: None until
        it handed over a user's key). A site the service does not know has no secrets."""
        if not self.app:
            known = site == self.site
            return (self.site, [self.secret.encode()], self.tenant or self.tenants(self.url, self.key, timeout)) if known else ("", [], None)
        site = shops.site_of(site)
        record = (store or self.store).get(site) if site else None
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]], timeout) if record and users else None
        return site or "", shops.secrets_for(record, f"{self.app}:sub:{SUB}"), door

    # ---- the set-up ------------------------------------------------------------------------------------------------

    def set_up(self, door) -> tuple[dict, wlc.SetUp]:
        settings = door.doc(wlc.SETTINGS, wlc.SETTINGS)
        return settings, wlc.SetUp(settings, self.now())

    def site_reads(self, door) -> list:
        """The four reads of the set-up check: the scan control, the retail settings, the scale labels and the member's mail."""
        return [lambda: door.doc("Input Control", wlc.CONTROL), lambda: door.doc("Retail Setting", "Retail Setting"),
                lambda: door.rows("Barcode Mask", ["name", "start_sentinel"], []), lambda: self.card_mail(door)]

    @staticmethod
    def card_mail(door) -> list:
        return door.rows("Notification", NOTE_FIELDS, [["document_type", "=", "Customer"], ["value_changed", "=", wlc.LINK]])

    def keep_row(self, door, control: dict) -> dict:
        """The scan control with this app's row, added when it is not there. An administrator's change made since the read is
        never written over: the site refuses the save, and the row waits for the next pass."""
        if wlc.scan_row(control)[0]:
            return control
        rows = wlc.with_row(control)
        said = door.save([{"doctype": "Input Control", "docname": wlc.CONTROL, "modified": control.get("modified"),
                           "search_sequence": rows}])
        if said and set(said.values()) - BUSY:
            raise TenantError(f"POST Input Control -> {sorted(said.values())[0]}", 403, sorted(said.values())[0])
        return dict(control, search_sequence=rows)

    def card_fix(self, setup, door) -> str:
        """What the settings alone say, then what only the site or the finished link shows: a logo nobody outside can open, a
        link too long for a browser."""
        if setup.fix:
            return setup.fix
        if setup.google and len(self.save_link(setup, wlc.new_number(), door)) - len(wallets.SAVE) > wallets.LINK_MAX:
            return LONG_NAME
        try:
            return LOGO_AWAY if setup.logo and door.picture(setup.logo) is None else ""
        except TenantError:                     # no answer this time: the logo is not at fault
            return ""

    def save_link(self, setup, number: str, door) -> str:
        return wallets.save_link(setup, number, door.base, self.page, self.now())

    # ---- consent ---------------------------------------------------------------------------------------------------

    def agreed(self, door, purpose: str, names: list) -> set:
        """Which of these customers said yes to the purpose by e-mail. ``ConsentUnread`` when that cannot be known."""
        try:
            found = door.rows(f"{self.consent} Purpose", ["name", "needs_no_consent"], [["name", "=", purpose]])
            if not found:
                raise ConsentUnread(NO_PURPOSE.format(purpose))
            rows = [r for part in in_parts(names) for r in door.rows(
                f"{self.consent} Consent", ["customer", "status"],
                [["purpose", "=", purpose], ["channel", "=", "Email"], ["customer", "in", part]], "modified desc")]
        except TenantError as e:
            if e.code in (403, 404):            # the app is not there, or its role was not given Read
                raise ConsentUnread(CONSENT_UNREAD) from None
            raise
        yes = wlc.agreed(found, rows)
        return set(names) if yes is None else yes & set(names)

    # ---- the saves -------------------------------------------------------------------------------------------------

    def issue(self, door, site: str, secret: bytes, members: list) -> tuple[dict, dict]:
        """A new number and link on each member, in one call: ({name: why it was refused}, {name: ``modified`` now} for those
        whose save broke only after it was written). Those are blanked again: they would hold a card nobody mailed them, and
        be passed over for good."""
        drawn = {m["name"]: wlc.new_number() for m in members}
        failed = door.save([{"doctype": "Customer", "docname": m["name"], "modified": m["modified"], wlc.NUMBER: drawn[m["name"]],
                             wlc.LINK: wlc.link_of(self.page, site, drawn[m["name"]], secret, self.now())} for m in members])
        written: dict = {}
        asked = [n for n in failed if n in drawn]

        def now(names: list) -> list:
            return [r for part in in_parts(names) for r in door.rows("Customer", ["name", "modified", wlc.NUMBER], [["name", "in", part]])]
        if asked:
            left = [r for r in now(asked) if r.get(wlc.NUMBER) == drawn.get(r.get("name"))]
            if left:
                self.blank(door, left)
                written = {r["name"]: r["modified"] for r in now([r["name"] for r in left])}
        return {n: failed[n] for n in asked}, written

    @staticmethod
    def blank(door, customers: list) -> dict:
        return door.save([{"doctype": "Customer", "docname": c["name"], "modified": c["modified"], wlc.NUMBER: "", wlc.LINK: ""}
                          for c in customers])

    # ---- the pass --------------------------------------------------------------------------------------------------

    def sweep(self, door, settings: dict, setup, wallet, until: float, out: dict) -> None:
        """Take the card back from customers who were disabled (an erase disables them) or left the programme: the Google
        card first, then the number and the link, so the list empties itself. One Google did not answer for waits."""
        fields, has = ["name", "modified", wlc.NUMBER], [wlc.NUMBER, "is", "set"]
        if not setup.google and any(wlc.text(settings, f) for f in ("google_issuer_id", "google_key")):
            return                                          # its Google details need a fix first, or a card would stay active
        gone = {r["name"]: r for flt in ([["disabled", "=", 1], has], [["disabled", "=", 0], [wlc.MEMBER, "=", 0], has])
                for r in door.rows("Customer", fields, flt, "modified desc", SWEPT)}
        todo = list(gone.values())
        for i in range(0, len(todo), A_CALL):
            if self.clock() >= until:
                return
            ready = [c for c in todo[i:i + A_CALL] if not wallet or wallet.stop(c[wlc.NUMBER]) != "silent"]
            if ready:
                failed = self.blank(door, ready)
                out["taken_back"] = out.get("taken_back", 0) + len(ready) - len(failed)
                out["kept"] = out.get("kept", 0) + len(failed)      # an erase can empty a field the chain made mandatory

    def send(self, door, site: str, secret: bytes, purpose: str, mark: wlc.Mark, until: float, out: dict) -> str:
        """Cards to the members who wait: the newest ones, then the day's round from where the last pass left it. What to fix
        when the retailer's own e-mail, right or consent stands in the way, else ``""``."""
        waiting = [*MEMBERS, [wlc.EMAIL, "is", "set"], [wlc.NUMBER, "is", "not set"]]
        tried, broke, held, seen, quiet = 0, 0, {}, set(), mark.top
        until_then = [["modified", "<=", quiet]] if quiet else []     # changed since the last pass: the next one's

        def page(flt: list, most: int) -> list:
            return door.rows("Customer", ["name", "modified"], waiting + flt, "modified desc", most)

        def give(members: list, round_: bool) -> str:
            nonlocal tried, broke
            members = [m for m in members if m["name"] not in seen and not mark.tried(m)]
            seen.update(m["name"] for m in members)
            tried += len(members)
            if purpose and members:
                yes = self.agreed(door, purpose, [m["name"] for m in members])
                out["no_consent"] = out.get("no_consent", 0) + len(members) - len(yes)
                members = [m for m in members if m["name"] in yes]
            for i in range(0, len(members), A_CALL):
                if self.clock() >= until or out["sent"] >= MOST_SAVED:
                    return "stop"
                if not mark.stands(self.card_mail(door)):   # switched off or changed while this pass sends: they would hold a
                    return "stop"                           # number and get no mail. The next pass says what to do
                batch = members[i:i + A_CALL]
                failed, written = self.issue(door, site, secret, batch)
                out["sent"] += len(batch) - len(failed)
                if len(failed) == len(batch) and set(failed.values()) == {"PermissionError"}:
                    return MAY_NOT
                for m in batch:                             # in the order they were saved
                    kind, modified = failed.get(m["name"]), written.get(m["name"], m["modified"])
                    if kind is None:
                        broke = 0
                        mark.saved(m["name"])
                    elif kind == IN_MAIL:
                        broke += 1
                        held[m["name"]] = modified
                    elif kind not in BUSY:
                        mark.refuse(m["name"], modified)
                if broke >= FAULTS:
                    return MAIL_BROKEN
                if round_:
                    mark.down = str(batch[-1]["modified"])
            return ""

        def work() -> str:
            newest = page([], 1)
            mark.top = str(newest[0]["modified"]) if newest else mark.top or "0"
            if mark.down or mark.done:                      # whoever joined since, before the round goes on
                said = give(page(until_then, NEWEST), False)
                if said:
                    return said
            while not mark.done and tried < MOST_TRIED:
                members = page([["modified", "<", mark.down]] if mark.down else until_then, 100)
                if not members:
                    mark.done = True
                    break
                said = give(members, True)
                if said:
                    return said
                mark.down = str(members[-1]["modified"])    # past those already seen, without consent or refused
            return ""

        said = work()
        if said not in ("", "stop"):
            return said
        if held and not out["sent"]:                        # each save broke in a notification, and none went through
            return MAIL_BROKEN
        for name, modified in held.items():                 # others went through: it is this customer's own record
            mark.refuse(name, modified)
        return ""

    def pass_site(self, door, site: str, secret: bytes, until: float) -> dict:
        """One retailer."""
        out: dict = {"sent": 0}
        settings, setup = self.set_up(door)
        if not wlc.started(settings):                       # nobody has begun: the site and its form are left alone
            return {"state": "not_started"}
        control, retail, masks, notes = together(self.site_reads(door))
        if setup.name:
            control = self.keep_row(door, control)
        fix = self.card_fix(setup, door) or wlc.site_fix(retail, masks, control, notes)
        wallet = wallets.Wallet(setup.google, self.now(), **self.google) if setup.google else None
        warning = GOOGLE_REFUSES.format(setup.google.email[:120]) if wallet and wallet.refuses(wlc.new_number()) else setup.warning
        self.sweep(door, settings, setup, wallet, until, out)
        today = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date().isoformat()
        mark, refused, was = wlc.Mark(settings.get("send_mark"), today), "", 0
        change = {"apple_until": setup.apple_until or None}
        opened = settings.get("first_opened")
        if not fix:
            if mark.another_mail(notes, self.now()):
                change["first_opened"] = opened = None
            change["send_mark"] = mark.stored()
        if not fix and wlc.on(settings.get("send_cards")):
            if not opened:
                fix = PROVE_AGAIN if mark.since else OPEN_ONE
            else:
                try:
                    fix = self.send(door, site, secret, wlc.text(settings, "consent_purpose"), mark, until, out)
                except ConsentUnread as e:
                    fix = str(e)
                was = int(settings.get("not_saved") or 0)
                if mark.done or mark.refused > was:         # the day's round is over, or has already found more
                    change["not_saved"], mark.said = mark.refused, wlc.refused_words(mark)
                refused, change["send_mark"] = mark.said, mark.stored()
        with_card, waiting, no_email = together([
            lambda: door.count([*MEMBERS, [wlc.NUMBER, "is", "set"]]),
            lambda: door.count([*MEMBERS, [wlc.EMAIL, "is", "set"], [wlc.NUMBER, "is", "not set"]]),
            lambda: door.count([*MEMBERS, [wlc.EMAIL, "is", "not set"], [wlc.NUMBER, "is", "not set"]])])
        change.update(with_card=with_card, waiting=waiting, no_email=no_email, what_to_fix=fix or warning or refused)
        # customers that could not be saved are mailed about once, not again for every other name
        self.write(door, settings, change, bool(fix or warning) or not was)
        out["to_fix"] = bool(fix)
        return out

    @staticmethod
    def write(door, settings: dict, change: dict, tell: bool = True) -> None:
        """The figures and *What to fix*, only where one changed (each save of the form asks an administrator who has it open
        to load it again). A new sentence is marked for the save that brings it: the app's own notification mails that one,
        and no later save."""
        change = {k: v for k, v in change.items() if str(settings.get(k) or "") != str(v or "")}
        if not change:
            return
        doc = {"doctype": wlc.SETTINGS, "docname": wlc.SETTINGS}
        new = bool(change.get("what_to_fix")) and tell
        failed = door.save([{**doc, **change, "fix_is_new": 1}, {**doc, "fix_is_new": 0}] if new else [{**doc, **change}])
        if failed:
            raise TenantError(f"POST {wlc.SETTINGS} -> {sorted(failed.values())[0]}")

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once), several side
        by side, in another order each time. One retailer's failure is that retailer's alone."""
        out: dict = {}
        until = self.clock() + max(0.0, seconds - PASS_SPARE_S)
        claimed = function.Claimed(self.store, seconds) if self.app else None
        sites = list(claimed.sites()) if claimed else [self.site]
        random.shuffle(sites)

        def one(site):
            try:
                if self.clock() >= until:
                    out[site] = {"state": "no_time"}
                    return
                site_, secrets, door = self.retailer(site, READ_S, claimed)
                out[site] = self.pass_site(door, site_, secrets[0], until) if door and secrets else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)}
            except Exception as e:      # noqa: BLE001 — its kind alone: a message can carry the retailer's data
                out[site] = {"error": type(e).__name__}
            finally:
                if claimed:
                    claimed.release(site)

        with concurrent.futures.ThreadPoolExecutor(max_workers=SITES_AT_ONCE) as pool:
            list(pool.map(one, sites))
        print(json.dumps({"pass": out}), flush=True)
        return out

    # ---- the press: Send phone wallet card -------------------------------------------------------------------------

    def run(self, door, site: str, secret: bytes, name: str) -> dict:
        end = self.clock() + PRESS_BUDGET_S
        only = [["name", "=", name], *MEMBERS]

        def member(flt):
            return lambda: door.rows("Customer", ["name", "modified", wlc.NUMBER], only + flt, limit=1)

        (settings, setup), found, mailed, *site_ = together([lambda: self.set_up(door), member([]), member([[wlc.EMAIL, "is", "set"]]),
                                                             *self.site_reads(door)])
        if not found:
            return wlc.message(NOT_A_MEMBER, "warning")
        if not mailed:
            return wlc.message(NO_ADDRESS, "warning")
        control, retail, masks, notes = site_
        if not setup.fix:                       # a card sent now scans now, and not at the next pass
            control = self.keep_row(door, control)
        fix = self.card_fix(setup, door) or wlc.site_fix(retail, masks, control, notes)
        if fix:
            return wlc.message(fix, "warning")
        purpose = wlc.text(settings, "consent_purpose")
        if purpose:
            try:
                if not self.agreed(door, purpose, [name]):
                    return wlc.message(NO_CONSENT, "warning")
            except ConsentUnread as e:
                return wlc.message(str(e), "warning")
        mark = wlc.Mark(settings.get("send_mark"), "")
        seen, another = mark.mail, mark.another_mail(notes, self.now())
        if mark.mail != seen:                   # this card is the one that may prove this e-mail, and no later version of it
            self.write(door, settings, {"send_mark": mark.stored(), **({"first_opened": None} if another else {})})
        before = found[0].get(wlc.NUMBER) or ""
        failed, written = self.issue(door, site, secret, [found[0]])
        if failed.get(name) in BUSY:            # somebody saved the customer meanwhile: once more, as it now stands
            found = member([])()
            if found:
                before = found[0].get(wlc.NUMBER) or ""
                failed, written = self.issue(door, site, secret, [found[0]])
        if failed:
            tail = "" if not before else STOPPED if name in written else " The earlier card still works at the till."
            return wlc.message(NOT_SAVED + tail, "warning")
        said = SENT + (STOPPED if before else "")
        if before and setup.google:
            spare = max(0.5, min(GOOGLE_S, (end - self.clock()) / 2))
            if wallets.Wallet(setup.google, self.now(), spare, **self.google).stop(before) != "stopped":
                return wlc.message(said + GOOGLE_STILL, "warning")
        return wlc.message(said)

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site, PRESS_S)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(wlc.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the extension point itself does not run
            return testcall.answer(SUB)
        try:
            name = wlc.customer_of_press(json.loads(raw))
        except ValueError:
            return 400, {"error": "one customer a press"}
        if door is None:
            return 200, wlc.message(NOT_SET_UP, "warning")
        try:
            return 200, self.run(door, site, secrets[0], name)
        except TenantError as e:
            return 200, wlc.message(REFUSED if e.code in (401, 403) else SLOW, "warning")

    # ---- the member's page -----------------------------------------------------------------------------------------

    def member_of(self, s, t) -> tuple[int, dict, tuple | None]:
        """(status, what to answer when it is not open, (number, door, settings, set-up, the link) when it is). The signature is checked
        before anything is read, with the secret of the site the link names; then one count finds whether an enabled member
        holds that number today, so only the latest card's link works."""
        if not isinstance(s, str):
            return 404, UNKNOWN, None
        try:
            site, secrets, door = self.retailer(s, PRESS_S)
        except Exception:               # noqa: BLE001 — the shops store did not answer
            return 503, AWAY, None
        number = wlc.number_of(site, t, secrets, self.now()) if site else None
        if not number:                  # the same answer for a retailer the app does not know, a bad link and an old one
            return 404, UNKNOWN, None
        if door is None:
            return 503, AWAY, None
        try:
            (settings, setup), holders = together([lambda: self.set_up(door), lambda: door.count([*MEMBERS, [wlc.NUMBER, "=", number]])])
        except TenantError:
            return 503, AWAY, None
        if holders != 1:                # nobody, or two after an import: neither gets a card
            return 404, UNKNOWN, None
        if not setup.name or not (setup.apple or setup.google):
            return 503, AWAY, None
        return 200, {}, (number, door, settings, setup, t)

    def page_call(self, path: str, raw: bytes) -> tuple[int, dict]:
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        code, said, member = self.member_of(*((body.get("s"), body.get("t")) if isinstance(body, dict) else (None, None)))
        if not member:
            return code, said
        number, door, settings, setup, link = member
        if path == "/wlc/google":
            return (200, {"state": "open", "url": self.save_link(setup, number, door)}) if setup.google else (404, UNKNOWN)
        if not settings.get("first_opened") and wlc.Mark(settings.get("send_mark"), "").proves(link):
            # the one proof the retailer's e-mail arrives: sending may start
            today = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date().isoformat()
            try:
                self.write(door, settings, {"first_opened": today})
            except TenantError:
                pass                                    # the next card opened says it
        return 200, {"state": "open", "name": setup.name, "apple": bool(setup.apple), "google": bool(setup.google)}

    def apple(self, raw: bytes) -> tuple[int, bytes, dict]:
        """The card file, as the answer to a form the page sends: the link stays in the body, and the phone gets the file.
        Anything else goes back to the page, which says what to do."""
        form = urllib.parse.parse_qs(raw.decode("utf-8", "replace"))
        code, _said, member = self.member_of(*((form.get(k) or [None])[0] for k in ("s", "t")))
        if member and member[3].apple:
            number, door, _settings, setup, _link = member
            try:
                logo = (door.picture(setup.logo) or b"") if setup.logo else b""
            except TenantError:
                logo = b""                              # the card shows its name instead
            return 200, wallets.card_file(setup, number, logo, self.now()), {
                "Content-Type": wallets.APPLE_TYPE, "Content-Disposition": 'attachment; filename="card.pkpass"',
                "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"}
        return 303, b"", {"Location": "/#e=busy" if code == 503 else "/#e=unknown", "Cache-Control": "no-store",
                          "Content-Type": "text/plain", "Referrer-Policy": "no-referrer"}

    # ---- every call ------------------------------------------------------------------------------------------------

    @staticmethod
    def csp() -> str:
        return ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'none'; "
                "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET":
            if path == "/health":
                return _json(200, {"ok": 1})
            if path in STATIC:
                fname, ctype = STATIC[path]
                with open(os.path.join(HERE, fname), "rb") as f:
                    data = f.read()
                return 200, data, {"Content-Type": ctype, "Content-Security-Policy": self.csp(), "Referrer-Policy": "no-referrer",
                                   "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"}
            return _json(404, {"error": "not found"})
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path == "/wlc/send":
            return _json(*self.press(headers, raw))
        if path in ("/wlc/open", "/wlc/google"):
            return _json(*self.page_call(path, raw))
        if path == "/wlc/apple":
            return self.apple(raw)
        return _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"}


ROUTES = {"/", "/page.js", "/page.css", "/health", "/wlc/send", "/wlc/open", "/wlc/google", "/wlc/apple", shops.CONNECT, shops.DISCONNECT}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line: the route, the status and the time; never the body, a link, a number or a key, and an
    address the service does not have only as *other* (somebody may paste a link's end into one)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    route = path.split("?", 1)[0]
    print(json.dumps({"request": (headers.get("X-iVendNext-Request-Id") or "-")[:40], "route": route if route in ROUTES else "other",
                      "status": code, "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if method == "POST" else b""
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
    ``{"ivn_schedule": "pass"}``; every other call is the load balancer's. The card file is bytes: it goes back in base64."""
    if "svc" not in _KEPT:
        _KEPT["svc"] = Service(dict(os.environ))
    if isinstance(event, dict) and "ivn_schedule" in event:
        left = context.get_remaining_time_in_millis() / 1000 if hasattr(context, "get_remaining_time_in_millis") else 900
        return {"schedule": str(event["ivn_schedule"]), "shops": len(_KEPT["svc"].pass_all(left))}
    method, path, headers, raw = function.request(event)
    code, body, hdrs = handle(_KEPT["svc"], method, path, headers, raw)
    binary = hdrs.get("Content-Type") == wallets.APPLE_TYPE
    return {"statusCode": code, "statusDescription": f"{code} {http.client.responses.get(code, 'Error')}", "isBase64Encoded": binary,
            "headers": hdrs, "body": base64.b64encode(body).decode() if binary else body.decode("utf-8")}


def env_file(path: str) -> dict:
    out = {}
    with open(path) as f:
        for line in f:
            if "=" in line and not line.startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                out[k] = v
    return out


def main():
    args = sys.argv[1:]
    once = bool(args) and args[0] == "--pass"
    args = args[1:] if once else args
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_SEND_SECRET"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY and IVN_SEND_SECRET (one retailer), or IVN_LIBRARY_APP with a "
                         "store (many retailers): the app does not start without a way to check a press")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": wlc.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
