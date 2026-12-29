#!/usr/bin/env python3
"""S49 — *Post-sale feedback*: the service behind the retailer's Desk button and the customer's answer page (standard
library only).

    POST /psf/send      the retailer's signed press of *Send feedback requests* (``desk_action/1``)
                        →  200 {"message": …, "refresh": true}
    GET  /              the customer's page (its address carries #s=<the retailer's site>&t=<the sale>.<signature>)
    GET  /page.js · /page.css
    POST /psf/open      {"s", "t"}                                  →  200 {"state", "name", "date", "question", "answers"}
    POST /psf/answer    {"s", "t", "answer": 0-2 or null, "comment", "stop"}  →  200 the same, after the write
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

On a press it reads, with the app's own integration user's key (that user's rights, never the pressing user's): the
pressed rules, every store's walk-in customer (the *Cash Customer* of its Warehouse, and each POS Profile's own), each POS Profile's store, each rule's submitted till sales of its last days
received since its last press (oldest first; an order once, never its hand-over, a payment on it or a change of it), the requests already made for those days, the customers who asked to
stop, and the mobile number, e-mail and *Disabled* of the customers it may ask; and, for a rule that names a consent purpose, that purpose and
those customers' consents in the Consent app (once the retailer gives the app's role Read on them; not readable: that rule asks nobody). It writes one request per sale to
ask, each holding the customer's signed link, several at once, until ``WRITE_UNTIL`` seconds into the press; then it
moves each rule's *asked up to* so the next press starts where this one stopped. The retailer's own Notification on
the request sends the message. A press that runs out of time before its writes writes nothing.

The page holds no secret. Its calls carry the link's ``s`` and ``t``; the service checks ``t``'s signature with the
retailer's press secret before it reads anything, so a guessed link never reaches the retailer's iVendNext. Then it
reads that one request and its rule, and writes the answer once (with the request's ``modified`` as read). *Stop these
messages* is also kept on a record of the customer's own, so that it outlives the request.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), IVN_SEND_SECRET (handed back at
    install as pp_psf:sub:send), PSF_PAGE_URL (where this service's page is reached), PORT (8080)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_psf), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
PSF_PREFIX (default PP PSF; IVENDNEXT PSF for the library's app)
PSF_CONSENT_PREFIX (default IVENDNEXT CNS, the App library's Consent; PP CNS for the kit's sample S69)

    python3 service/app.py service/.env.local
On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below).
"""

from __future__ import annotations

import concurrent.futures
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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import feedback as fb  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

SUB = "send"                         # the manifest's extension_subscriptions[].key
STALE, DUPLICATE = "TimestampMismatchError", "DuplicateEntryError"   # the retailer's error types the service branches on
REFUSED_ONE = {"InvalidPhoneNumberError", "InvalidEmailAddressError", "LinkValidationError"}   # this one request's values:
                                     # any other refusal (a Notification's condition that fails, a rule of the retailer's
                                     # own on the request) refuses every request, and the next press tries them again
BUDGET_S = 7.0                       # the whole press; the retailer waits 10 seconds at most, and a function's cold start
                                     # (about 2.5 s, APPF run 9) comes first
READ_S = 4.0                         # one read, within the budget
WRITE_UNTIL = 4.5                    # no new request is started after this many seconds into the press
WRITE_S = 2.0                        # one request's save (the retailer's Notification sends inside it)
WRITERS = 8                          # requests saved at once
SALES_MAX = 500                      # sales read for one rule in one press; more wait for the next press
BUYERS_MAX, BUYERS_LEAST = 300, 25   # customers looked up in one press, shared by its rules; each rule gets at least 25
SALE_FIELDS = ["name", "customer", "customer_name", "contact_mobile", "contact_email", "pos_profile", "posting_date",
               "docstatus", "is_return", "creation", "transaction_mode", "custom_pos_recall_reference"]
PREVIOUS = "custom_pos_recall_reference"     # on a changed order: the order it replaces (an order made from a quotation names that)
RULE_FIELDS = ["name", "enabled", "shown_name", "question", "answer_good", "answer_ok", "answer_bad", "look_back_days",
               "open_days", "asked_up_to", "profiles.pos_profile"]
CONSENT_FIELDS = ["consent_purpose", "consent_channel"]      # manifest 0.4.0's: a site not updated answers 417 to a read naming them
CUSTOMER_FIELDS = ["name", "disabled", "mobile_no", "email_id", "custom_phone_no", "custom_email"]
KEPT_A_PRESS = 80                    # stops held by an old request alone that one press gives a record of their own
NAMES_BYTES = 1200                   # the names in one read's filter, as its address carries them: a site refuses a request line
                                     # over 4,094 bytes, and one letter of a non-Latin name takes 8
STATIC = {"/": ("page.html", "text/html; charset=utf-8"), "/page.js": ("page.js", "text/javascript; charset=utf-8"),
          "/page.css": ("page.css", "text/css; charset=utf-8")}
NOT_SET_UP = ("Post-sale feedback is not set up yet: no key from this shop has reached it. Ask your manager to check that "
              "the app's user has its key and, if the site could not reach the app, or a key was lost or changed, to press Connect again on the app.")
REFUSED = ("Post-sale feedback may not read the sales or write the requests. Ask your manager to check the app's user, "
           "its role and its API key.")
CONSENT_UNREAD = ("{0}: Consent could not be read ({1}), so nobody was asked. Ask whoever looks after iVendNext to install Consent "
                  "and give the role Post-sale feedback service Read on Consent and Consent purpose.")
CONSENT_SLOW = "{0}: Consent did not answer in time, so nobody was asked. Press again."
NO_PURPOSE = "{0}: Consent has no purpose {1!r}, so nobody was asked. Type it as Consent purpose names it."
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way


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
    """The service's only door into iVendNext: the record API, as the integration user (S44's door, with an insert)."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = 3):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _call(self, method: str, path: str, body: dict | None = None, query: dict | None = None,
              timeout: float | None = None) -> dict:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {path.split('/')[0]} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {path.split('/')[0]} -> {type(e).__name__}") from None   # the outcome is unknown

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict,
              timeout: float | None = None):
        try:
            data = self._call(method, path, body, query, timeout)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {path.split('/')[0]} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {path.split('/')[0]} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str, timeout: float | None = None) -> dict:
        return self._data("GET", f"{doctype}/{name}", timeout=timeout)

    def rows(self, doctype: str, fields: list, filters: list, timeout: float | None = None, order_by: str = "",
             limit: int = 0) -> list:
        q = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            q["order_by"] = order_by
        return self._data("GET", doctype, query=q, kind=list, timeout=timeout)

    def insert(self, doctype: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("POST", doctype, body, timeout=timeout)

    def update(self, doctype: str, name: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=timeout)


def parts(names) -> list:
    """The names, sorted, in lists of at most NAMES_BYTES in an address (S78's rule: a defect here is a defect there)."""
    out, room = [], 0
    for n in sorted({n for n in names if n}):
        size = len(urllib.parse.quote_plus(json.dumps(n))) + 4          # and the comma before it
        if not out or size > room:
            out.append([])
            room = NAMES_BYTES
        out[-1].append(n)
        room -= size
    return out


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def _host(url: str) -> str:
    return (urllib.parse.urlsplit(url).netloc or "").lower()


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=None, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("PSF_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but PSF_PREFIX is not (IVENDNEXT PSF for the App library's app)")
        fb.use_prefix(prefix or "PP PSF")
        self.consent = (conf.get("PSF_CONSENT_PREFIX") or "IVENDNEXT CNS").strip().upper()
        self.page = (conf.get("PSF_PAGE_URL") or "").strip()
        if not self.page.startswith(("https://", "http://")):
            raise SystemExit("set PSF_PAGE_URL, where customers reach this service's page (its links point there)")
        self.tenants, self.now, self.clock = tenants, now, clock
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_SEND_SECRET"])
            self.site = _host(one["IVN_SHOP_URL"])
            self.secret = one["IVN_SEND_SECRET"]
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    def retailer(self, site) -> tuple[str, list[bytes], object | None]:
        """(the retailer's site, the secrets its press may be signed with, newest first, its door: None until it handed
        over a user's key). A site the service does not know has no secrets."""
        if not self.app:
            return (self.site, [self.secret.encode()], self.tenant) if site == self.site else ("", [], None)
        site = shops.site_of(site)
        record = self.store.get(site) if site else None
        secrets = shops.secrets_for(record, f"{self.app}:sub:{SUB}")
        users = sorted(k for k in (record or {}).get("secrets") or {}
                       if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None
        return site or "", secrets, door

    def left(self, t0: float, most: float = READ_S) -> float:
        rest = BUDGET_S - (self.clock() - t0)
        if rest <= 0:
            raise TenantError("the press ran out of time")
        return min(most, rest)

    def together(self, calls: list) -> list:
        """Each call's answer, in order, the calls made side by side; the first failure is raised."""
        if not calls:
            return []
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(WRITERS, len(calls))) as pool:
            return list(pool.map(lambda f: f(), calls))

    # ---- the press -------------------------------------------------------------------------------------------------

    def store_walk_ins(self, door, t0: float) -> set:
        """The customer the till puts on a sale nobody is named on: the *Cash Customer* of the store's Warehouse. None on a
        site whose app has no *Read* on Warehouse yet (not updated to 1.2.0): the tills' own customers are then all there is."""
        try:
            return {r["custom_cash_customer"] for r in door.rows("Warehouse", ["custom_cash_customer"],
                                                                 [["custom_cash_customer", "is", "set"]], timeout=self.left(t0))}
        except TenantError as e:
            if e.code != 403:
                raise
            return set()

    def rules(self, door, names: list[str], t0: float) -> tuple[list, bool]:
        """(the pressed rules' rows, whether the site has manifest 0.4.0: the rule's consent fields and the stopped customers)."""
        try:
            return door.rows(fb.RULE, RULE_FIELDS + CONSENT_FIELDS, [["name", "in", names]], timeout=self.left(t0)), True
        except TenantError as e:
            if e.code != 417:
                raise
            return door.rows(fb.RULE, RULE_FIELDS, [["name", "in", names]], timeout=self.left(t0)), False

    def purpose(self, door, rule, t0: float) -> tuple[dict | None, str]:
        """(the consent purpose a rule names, as Consent keeps it; why nobody can be asked)."""
        try:
            found = door.rows(f"{self.consent} Purpose", ["name", "needs_no_consent"], [["name", "=", rule.purpose]],
                              timeout=self.left(t0))
        except TenantError as e:            # Consent not installed, or the app's role not given Read on it
            return None, unread(rule, e)
        return (found[0], "") if found else (None, NO_PURPOSE.format(rule.name, rule.purpose))

    def agreed(self, door, rule, purpose: dict, who: set, t0: float) -> tuple[set | None, str]:
        """(which of these customers gave the rule's consent, None for everyone; why it could not be read)."""
        if fb.consented(purpose, []) is None:
            return None, ""
        try:
            rows = self.together([lambda c=c: door.rows(f"{self.consent} Consent", ["customer", "status"], [
                ["purpose", "=", purpose["name"]], ["channel", "=", rule.channel], ["customer", "in", c]],
                timeout=self.left(t0), order_by="modified desc") for c in parts(who)])
        except TenantError as e:
            return set(), unread(rule, e)
        return fb.consented(purpose, [r for g in rows for r in g]), ""

    def run(self, door, names: list[str], site: str, secret: bytes) -> dict:
        t0 = self.clock()
        today = fb.today_utc(self.now)
        rows, updated = self.rules(door, names, t0)
        found = fb.rules_from_rows(rows)
        rules, problems = [], [f"{n} was not found." for n in names if n not in found]
        for n in names:
            if n in found:
                r = fb.rule_of(found[n])
                (problems if isinstance(r, str) else rules).append(r)
        if not rules:
            return fb.message(" ".join(problems), "warning")
        first = min(fb.since(r, today) for r in rules)

        def sales(r):
            f = [["docstatus", "=", 1], ["is_return", "=", 0], ["posting_date", ">=", fb.since(r, today).isoformat()],
                 ["transaction_mode", "not in", list(fb.NOT_A_SALE)]]
            if r.profiles:
                f.append(["pos_profile", "in", r.profiles])
            if r.asked_up_to:
                f.append(["creation", ">=", r.asked_up_to])
            return door.rows("POS Invoice", SALE_FIELDS, f, timeout=self.left(t0), order_by="creation asc", limit=SALES_MAX)

        # the reads that need only the rules, side by side: a far retailer pays one round of waits, not seven
        asking = [r for r in rules if r.purpose]
        got = self.together(
            [lambda: door.rows("POS Profile", ["name", "customer", "warehouse"], [], timeout=self.left(t0)),
             lambda: door.rows(fb.REQUEST, ["name", "customer"], [["sale_date", ">=", first.isoformat()]], timeout=self.left(t0)),
             lambda: door.rows(fb.REQUEST, ["customer", "mobile", "email"], [["asked_to_stop", "=", 1]],
                               timeout=self.left(t0)),
             lambda: self.store_walk_ins(door, t0),
             lambda: door.rows(fb.STOP, ["customer", "mobile", "email", "status"], [], timeout=self.left(t0)) if updated else None]
            + [lambda r=r: sales(r) for r in rules] + [lambda r=r: self.purpose(door, r, t0) for r in asking])
        tills, done, stops, sales_of = got[0], got[1], got[2], {r.name: s for r, s in zip(rules, got[5:])}
        purposes = {r.name: p for r, p in zip(asking, got[5 + len(rules):])}
        problems += [why for _, why in purposes.values() if why]
        rules = [r for r in rules if not purposes.get(r.name, (None, ""))[1]]       # a rule whose consent is not known asks nobody
        walk_ins = {t.get("customer") for t in tills if isinstance(t, dict) and t.get("customer")} | got[3]
        store = {t.get("name"): t.get("warehouse") or "" for t in tills if isinstance(t, dict)}
        asked = set()                                   # the sales, and the customers, already asked in these days
        for q in done:
            asked.update(v for v in (q.get("name"), q.get("customer")) if v)
        stopped, alone = fb.stops_of(got[4], stops)
        full = {r.name for r in rules if len(sales_of[r.name]) >= SALES_MAX}
        buyers, share = {}, max(BUYERS_LEAST, BUYERS_MAX // max(1, len(rules)))
        for r in rules:                                 # the first customers of each rule, as many as a press can look up; the rest wait
            who = buyers[r.name] = set()
            for i, s in enumerate(sales_of[r.name]):
                c = s.get("customer") if isinstance(s, dict) else None
                if not c or c in walk_ins or c in asked or c in stopped or c in who:
                    continue
                if len(who) == share:
                    sales_of[r.name] = sales_of[r.name][:i]
                    full.add(r.name)
                    break
                who.add(c)
        who = parts(set().union(*buyers.values()))
        follow = {s["name"]: s[PREVIOUS] for r in rules for s in sales_of[r.name]
                  if isinstance(s, dict) and s.get("transaction_mode") == "Order" and s.get(PREVIOUS)}
        named = sorted(set(follow.values()))
        n = len(who)
        got = self.together([lambda c=c: door.rows("Customer", CUSTOMER_FIELDS, [["name", "in", c]], timeout=self.left(t0)) for c in who]
                            + [lambda c=named[i:i + 50]: door.rows("POS Invoice", ["name"], [["name", "in", c], ["transaction_mode", "=", "Order"]],
                                                                   timeout=self.left(t0)) for i in range(0, len(named), 50)]
                            + [lambda r=r: self.agreed(door, r, purposes[r.name][0], buyers[r.name], t0) for r in rules if r.purpose])
        agreed = dict(zip([r.name for r in rules if r.purpose], got[n + -(-len(named) // 50):]))
        got = got[:n + -(-len(named) // 50)]
        problems += [why for _, why in agreed.values() if why]
        rules = [r for r in rules if not agreed.get(r.name, (None, ""))[1]]
        if not rules:
            return fb.message(" ".join(problems), "warning")
        customers = {}
        for rows in got[:n]:
            customers.update(fb.contacts_of(rows))
        orders = {r.get("name") for rows in got[n:] for r in rows}
        changes = {name for name, previous in follow.items() if previous in orders}
        self.left(t0)                                    # out of time after the reads: nothing is written
        taken, counts, plan = set(), dict.fromkeys(("asked", "stopped", "no_contact", "disabled", "no_consent"), 0), []
        for r in rules:
            chosen, c = fb.choose(sales_of[r.name], r, walk_ins, asked, stopped, customers, taken, today, changes,
                                  agreed.get(r.name, (None, ""))[0])
            for k in counts:
                counts[k] += c[k]
            plan += [(r, s, m, e) for s, m, e in chosen]
        self.keep_old(door, alone[:WRITERS], t0)         # one round before the requests: a full press leaves no time after them
        made, failed, unmade = self.write(door, plan, site, secret, store, t0)
        for r in rules:
            mark = fb.mark_after(r, sales_of[r.name], unmade.get(r.name, []))
            if mark != r.asked_up_to:
                try:
                    door.update(fb.RULE, r.name, {"asked_up_to": mark}, timeout=self.left(t0, WRITE_S))
                except TenantError:
                    problems.append(f"{r.name}: where the next press starts could not be saved; it reads these days again.")
        left = any(unmade.values()) or any(r.name in full for r in rules)
        if plan and not made and not failed:
            problems.append("Reading your sales took the press's time, so none was made yet.")
        self.keep_old(door, alone[WRITERS:KEPT_A_PRESS], t0)
        return fb.press_answer(made, counts, failed, left, problems)

    def keep_old(self, door, alone: list, t0: float) -> None:
        """A record of its own for each stop that only a request holds (one made before 1.3.0), while the press has time. One not
        kept now holds all the same: its request still says stop, and the next press tries again."""
        def keep(q):
            if self.clock() - t0 >= WRITE_UNTIL:
                return
            try:
                door.insert(fb.STOP, stop_body(q), timeout=WRITE_S)
            except TenantError as e:
                print(json.dumps({"stop_not_kept": str(e)}), flush=True)
        self.together([lambda q=q: keep(q) for q in alone])

    def keep_stop(self, door, req: dict) -> None:
        """The customer's stop, on a record of their own. A site not updated has no such record type, which it answers with a
        403 (measured; a 404 is read the same): the request alone holds the stop, as before."""
        try:
            kept = door.rows(fb.STOP, ["name", "status"], [["customer", "=", req.get("customer")]], timeout=READ_S)
        except TenantError as e:
            if e.code not in (403, 404):
                raise
            return
        if not kept:
            door.insert(fb.STOP, stop_body(req), timeout=READ_S)
        elif all(k.get("status") == fb.AGAIN for k in kept):        # staff had lifted it: the customer says stop again
            door.update(fb.STOP, kept[0]["name"], stop_body(req), timeout=READ_S)

    def write(self, door, plan: list, site: str, secret: bytes, store: dict, t0: float) -> tuple[int, int, dict]:
        """Save the requests several at once until WRITE_UNTIL: (made, refused or unknown, the sales not made by rule)."""
        made, failed, unmade = 0, 0, {}

        def save(item):
            r, s, mobile, email = item
            if self.clock() - t0 >= WRITE_UNTIL:
                return item, "late"
            body = fb.request_of(s, r, mobile, email, store.get(s.get("pos_profile"), ""),
                                 fb.link_of(self.page, site, s["name"], secret))
            try:
                door.insert(fb.REQUEST, body, timeout=WRITE_S)
                return item, "made"
            except TenantError as e:
                if e.kind == DUPLICATE:          # made before (another press at the same moment): asked
                    return item, "made"
                if e.kind in REFUSED_ONE:        # the retailer refused this one request (a number its Phone field
                    return item, "refused"       # refuses): never tried again, or it would hold the rule's place
                return item, "failed"            # no answer, or a fault: the next press tries it again

        with concurrent.futures.ThreadPoolExecutor(max_workers=WRITERS) as pool:
            for item, how in pool.map(save, plan):
                if how == "made":
                    made += 1
                    continue
                failed += how != "late"
                if how != "refused":
                    unmade.setdefault(item[0].name, []).append(item[1])
        return made, failed, unmade

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(fb.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(SUB)
        try:
            body = json.loads(raw)
            names, _user = fb.rules_of_press(body)
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, fb.message(NOT_SET_UP, "warning")
        try:
            return 200, self.run(door, names, site, secrets[0])
        except TenantError as e:
            if e.code in (401, 403):    # the retailer refused the app's user: say so
                return 200, fb.message(REFUSED + (CONNECT_AGAIN if self.app else ""), "warning")
            # the retailer tells the user "did not answer in time. Check the record before you try again"; requests
            # already saved are found asked by the next press
            return 502, {"error": str(e)}

    # ---- the customer's page ---------------------------------------------------------------------------------------

    def page_call(self, path: str, raw: bytes) -> tuple[int, dict]:
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if not isinstance(body, dict) or not isinstance(body.get("s"), str):
            return 400, {"state": "unknown"}
        try:
            site, secrets, door = self.retailer(body["s"])
        except Exception:               # noqa: BLE001 — the shops store did not answer
            return 503, {"state": "unavailable"}
        sale = fb.sale_of_token(site, body.get("t"), secrets) if site else None
        if not sale:                    # the same answer for a retailer the app does not know and a bad signature
            return 404, {"state": "unknown"}
        if door is None:
            return 503, {"state": "unavailable"}
        try:
            if path == "/psf/open":
                return 200, self.view(door, sale)[0]
            return self.answer(door, sale, body)
        except TenantError as e:
            return (404, {"state": "unknown"}) if e.code == 404 else (503, {"state": "unavailable"})

    def view(self, door, sale: str) -> tuple[dict, dict]:
        req = door.doc(fb.REQUEST, sale, timeout=READ_S)
        try:
            rule = door.doc(fb.RULE, req.get("rule") or "", timeout=READ_S) if req.get("rule") else {}
        except TenantError as e:
            if e.code != 404:
                raise
            rule = {}                   # a rule deleted since: the app's own words
        return fb.page_of(req, rule, fb.today_utc(self.now)), req

    def answer(self, door, sale: str, body: dict) -> tuple[int, dict]:
        try:
            a, comment, stop = fb.answer_of(body)
        except ValueError:
            return 400, {"state": "unknown"}
        page, req = self.view(door, sale)
        write, lost = {"modified": req.get("modified")}, None
        if stop:
            write["asked_to_stop"] = 1      # the request's tick holds too, if the customer's own record cannot be written now
            try:
                self.keep_stop(door, req)
            except TenantError as e:
                lost = e
        if a is not None and page["state"] == "open":
            write.update(answer=fb.ANSWERS[a], comment=comment, status="Answered",
                         answered_at=fb.now_text(self.now if self.now is not None else time.time()))
        if len(write) == 1:             # nothing to write: an answer to a link already answered or past its last day
            return 200, page
        try:
            door.update(fb.REQUEST, sale, write, timeout=READ_S)
        except TenantError as e:
            if e.kind != STALE:         # another tap saved first: show what it saved
                raise
        if lost:
            raise lost
        page = self.view(door, sale)[0]
        return 200, dict(page, stopped=page["stopped"] or stop)

    # ---- every call ------------------------------------------------------------------------------------------------

    def csp(self) -> str:
        return ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'none'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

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
                return 200, data, {"Content-Type": ctype, "Content-Security-Policy": self.csp(),
                                   "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
                                   "Cache-Control": "no-cache"}
            return _json(404, {"error": "not found"})
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path == "/psf/send":
            return _json(*self.press(headers, raw))
        if path in ("/psf/open", "/psf/answer"):
            return _json(*self.page_call(path, raw))
        return _json(404, {"error": "not found"})


def unread(rule, e: TenantError) -> str:
    """Why a rule that names a consent asks nobody: the site refused the read, or did not answer it in time."""
    return CONSENT_UNREAD.format(rule.name, e.code) if e.code else CONSENT_SLOW.format(rule.name)


def stop_body(req: dict) -> dict:
    return {"customer": req.get("customer"), "status": fb.STOPPED, "mobile": req.get("mobile") or "", "email": req.get("email") or ""}


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status and the time; never the body, a link, a number or a key)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    print(json.dumps({"request": (headers.get("X-iVendNext-Request-Id") or "-")[:40], "route": path.split("?", 1)[0][:20],
                      "status": code, "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = None
            if method == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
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
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_SEND_SECRET"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY and IVN_SEND_SECRET (one retailer), or IVN_LIBRARY_APP with a "
                         "store (many retailers): the app does not start without a way to check a press")
    svc = Service(conf)
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": fb.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
