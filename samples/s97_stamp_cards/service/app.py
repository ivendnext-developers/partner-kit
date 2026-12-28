#!/usr/bin/env python3
"""S97 — *Stamp cards*: the service (standard library only).

    POST /stc/check   the signed check before payment (``check/1``)   →  allow, or refuse a reward's coupon in words
    POST /stc/card    the signed press of the till's key *Stamp card* →  the stamps held, in one message
    POST /stc/earn    the signed ``earn/1`` call after a sale is booked (release 27.1.0) → what the sale gave
    POST /stc/look    the signed press of *Check campaign* in Desk → what to put right on a campaign, and how it goes, in one message
    GET  /            the customer's page; POST /stc/open is its one call, by the link's own signature
    GET  /health      200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only answers.

It keeps no stamp, no sale and no customer. Each answer works the card out from the customer's own sales, read there and then (``retailer.Site``, ``stc.card``).
A sale with no coupon is allowed at once and nothing is read. Which coupons are rewards is read once a minute for each retailer; a coupon whose campaign is not
giving is looked up again at once, so **Start** reaches the next customer.

When the site cannot be read, or refuses the app's user, the check answers 503 and the retailer's own down answer applies (``allow_and_flag`` in the manifest):
other coupons are not this app's to stop. The key says in words what to put right.

ONE RETAILER (env or an env file): IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the app's user), IVN_CHECK_SECRET, IVN_KEY_SECRET, IVN_EARN_SECRET,
              IVN_LOOK_SECRET (without it the button in Desk alone does not answer)
MANY RETAILERS: IVN_LIBRARY_APP (the App library's id), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE
STC_PREFIX (default PP STC) · STC_PAGE_URL (where customers reach this service's page; the links point there) · PORT (default 8080)

    python3 service/app.py [service/.env.local]
"""

from __future__ import annotations

import datetime
import json
import os
import signal
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path[:0] = [SAMPLE, HERE]
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import oneshop  # noqa: E402
import retailer  # noqa: E402
import shops  # noqa: E402
import stc  # noqa: E402
import testcall  # noqa: E402
from retailer import KeyRefused, SiteError  # noqa: E402

CHECK, KEY, EARN, LOOK = "check", "card", "earn", "look"  # the manifest's extension_subscriptions[].key, and the end of its remote key's
ROUTES = {"/stc/check": CHECK, "/stc/card": KEY, "/stc/earn": EARN, "/stc/look": LOOK}
BUDGET = {CHECK: 3.2, KEY: 4.2, EARN: 4.2, LOOK: 9.0, "page": 6.0}      # each answer whole, inside the manifest's 4, 5, 5 and 10 seconds
READ_S = 2.5                                            # one read, within that
KEEP_S, FRESH_S = 60, 3                                 # how long the list of campaigns is kept; one older than FRESH_S is read again before a "not now"
READERS = 6
RUNNING_MOST = 3                                        # campaigns worked out for one sale or press
STATIC = {"/": ("page.html", "text/html; charset=utf-8"), "/page.js": ("page.js", "text/javascript; charset=utf-8"),
          "/page.css": ("page.css", "text/css; charset=utf-8")}
NOT_SET_UP = "Stamp cards is not set up yet: no key from your site has reached it. Ask your administrator to press Connect again on the app."
REFUSED = "Stamp cards may not read the sales. Ask your administrator to check the app's user, its role and its key, then to press Connect again on the app."


class Service:
    def __init__(self, conf: dict, store=None, site=retailer.Site, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("STC_PREFIX") or "").strip()
        if self.app and not prefix:                     # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but STC_PREFIX is not (IVENDNEXT STC for the App library's app)")
        stc.use_prefix(prefix or "PP STC")
        self.page = oneshop.value(conf, "STC_PAGE_URL")
        if not self.page.startswith(("https://", "http://")):
            raise SystemExit("set STC_PAGE_URL, where customers reach this service's page (its links point there)")
        self.site, self.now, self.clock, self.kept, self.lock = site, now, clock, {}, threading.Lock()
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_CHECK_SECRET", "IVN_KEY_SECRET", "IVN_EARN_SECRET"])
            self.name = urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc.lower()
            self.one = {CHECK: one["IVN_CHECK_SECRET"], KEY: one["IVN_KEY_SECRET"], EARN: one["IVN_EARN_SECRET"], LOOK: oneshop.value(conf, "IVN_LOOK_SECRET")}
            self.door = (one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    # ---------- whose call it is ----------

    def caller(self, site, point: str) -> tuple[str, list[bytes], object | None]:
        """(the retailer's site, the secrets ``point`` may be signed with, newest first, its door: None until it handed over a user's key). A site the service does
        not know has no secrets, and nothing of one retailer's is reached by another's name."""
        if not self.app:
            return self.name, [self.one[point].encode()] if self.one[point] else [], self.site(*self.door)
        site = shops.site_of(site)
        record = self.store.get(site) if site else None
        secrets = shops.secrets_for(record, f"{self.app}:{self.app}_{KEY}" if point == KEY else f"{self.app}:sub:{point}")
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return site or "", secrets, self.site(record["url"], record["secrets"][users[0]]) if record and users else None

    def left(self, point: str):
        end = self.clock() + BUDGET[point]

        def rest() -> float:
            s = end - self.clock()
            if s <= 0.05:
                raise SiteError("out of time")
            return s if point == LOOK else min(READ_S, s)       # nobody waits at a till: a sum over many cards may take what is left
        return rest

    @staticmethod
    def together(*calls) -> list:
        """Each call's answer, in order, the calls made side by side (None for a None); the first failure is raised."""
        with ThreadPoolExecutor(max_workers=READERS) as pool:
            going = [pool.submit(f) if f else None for f in calls]
            return [g.result() if g else None for g in going]

    def tills(self, door, c: stc.Campaign, left, limits: bool = False) -> list[dict]:
        """The tills that take part, a long list read side by side."""
        parts = retailer.chunks(sorted(c.tills)) or [[]]
        return [r for part in self.together(*(lambda p=p: door.tills(c, p, left, limits) for p in parts)) for r in part]

    def today(self) -> datetime.date:
        return datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date()

    # ---------- the campaigns, and one customer's card ----------

    def campaigns(self, site: str, door, left, older_than: float = KEEP_S) -> list[dict]:
        """A row for each campaign and coupon, kept a minute for that site and that key, by the time of day: the other clock may stand still while a hosted
        function rests between two calls."""
        with self.lock:
            hit = self.kept.get(site)
        if hit and hit[1] == door.key and 0 <= self.now() - hit[0] < older_than:
            return hit[2]
        rows = door.campaigns(left)
        with self.lock:
            self.kept[site] = (self.now(), door.key, rows)
        return rows

    def running(self, site: str, door, company, till, left) -> list[stc.Campaign]:
        """The campaigns giving today at this till, the one that ends first first."""
        names = {r["name"] for r in self.campaigns(site, door, left) if stc.open_on(r, self.today())}
        found = self.together(*(lambda n=n: stc.campaign_of(door.campaign(n, left)) for n in sorted(names))) if names else []
        return sorted((c for c in found if c.giving and not c.wrong and c.runs_at(till, company)), key=lambda c: (c.swap, c.name))

    def work_out(self, door, c: stc.Campaign, customer: str, group: str | None, left, exchange=None, exponent: int = 2) -> tuple[stc.Card, bool, list]:
        """(the customer's card, whether they take part, the documents read). ``group`` None: they do, and it was looked at."""
        line_by_line = c.lists or c.units
        docs, rows, lines, coupons, goods, groups = self.together(
            lambda: door.docs(c, customer, left), lambda: door.coupon_rows(c, customer, left),
            (lambda: door.lines_of_customer(c, customer, left)) if line_by_line else None,
            lambda: door.coupons(sorted({x for s in c.steps for x in (s.coupon, s.first) if x}), left),
            (lambda: door.tree("Item Group", left)) if c.item_groups else None,
            (lambda: door.tree("Customer Group", left)) if c.groups and group is not None else None)
        c.codes(coupons)
        back, coming = stc.coming_back(exchange, docs, exponent)
        docs = docs + back
        look = [n for n in stc.returned_to_look_at(docs) if not back or n != back[0]["name"]]
        began = stc.began_outside(docs)
        outside, more = self.together((lambda: door.orders_among(began, left)) if began else None,
                                      (lambda: door.lines_of(look, left)) if look and not line_by_line else None)
        lines = lines or more or []
        if back:
            stc.match_lines(coming, [x for x in lines if x["name"] == back[0]["return_against"]])
        takes_part = group is None or not c.groups or group in stc.groups_under(groups, c.groups)
        card = stc.card(c, docs, rows, stc.Lines(lines + coming), outside or set(), stc.groups_under(goods, c.item_groups) if c.item_groups else set(),
                        takes_part)
        return card, takes_part, docs

    def make_card(self, door, site: str, secret: bytes, c: stc.Campaign, customer: str, body: dict, left) -> dict:
        """The customer's first card in the campaign, or the one another call made meanwhile."""
        for nth in range(4):
            number = stc.card_number(site, c.name, customer, nth)
            door.new_card({"card_number": number, "campaign": c.name, "customer": customer, "page_link": stc.link_of(self.page, site, number, secret), **body}, left)
            if found := door.find_card(c.name, customer, left):
                return found
        raise SiteError("no card could be made")

    def write(self, door, site: str, secrets: list[bytes], c: stc.Campaign, customer: str, card: stc.Card, left, found: dict | None = None) -> dict:
        """The figures on the card, as of now, with the sales they came from. Nothing decides from them. The card as it was before is returned."""
        at = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc)
        body = {"stamps_earned": card.earned, "stamps_swapped": card.swapped, "stamps_held": card.held, "worked_out_from": card.words(),
                "worked_out_at": f"{stc.day_text(at.date())} {at:%H:%M} UTC", **({"by_till": card.rows()} if c.by_till else {})}
        found = found or door.find_card(c.name, customer, left)
        if not found:
            return self.make_card(door, site, secrets[0], c, customer, body, left)
        if not stc.link_holds(found.get("page_link"), self.page, site, found["card_number"], secrets):
            body["page_link"] = stc.link_of(self.page, site, found["card_number"], secrets[0])
        door.show_on_card(found["name"], body, left)
        return found

    def group_today(self, door, site: str, secrets: list[bytes], c: stc.Campaign, customer: str, left) -> str:
        """The customer's own group, as the site writes it on a card at each save, on any card they have: asked only where a campaign names groups."""
        if not c.groups:
            return ""
        found = door.find_card(None, customer, left)
        if found:
            door.show_on_card(found["name"], {}, left)
            found = door.find_card(found["campaign"], customer, left)
        else:
            found = self.make_card(door, site, secrets[0], c, customer, {}, left)
        return (found or {}).get("customer_group") or ""

    def walk_in(self, door, customer: str, left) -> bool:
        return not customer or any(self.together(lambda: door.is_till_walk_in(customer, left), lambda: door.is_store_walk_in(customer, left)))

    # ---------- the check before payment ----------

    def check(self, site: str, door, body: dict, page: list[bytes]) -> dict:
        ctx = stc.check_context(body)
        allow = {"verdict": "allow"}
        if not ctx["coupon_codes"] or ctx["stage"] == "return":
            return allow                                # nothing to judge, and nothing is read
        if door is None:
            raise SiteError("no key from the site yet")
        left, today, company = self.left(CHECK), self.today(), ctx.get("company") or ""
        rows = self.campaigns(site, door, left)
        mine = [x for x in ctx["coupon_codes"] if any(r.get("coupon") == x for r in rows)]
        if mine and ctx.get("changes_order"):           # a change adds no coupon: the order took its own when it was placed, and keeps them
            took = door.coupons_on(str(ctx["changes_order"]), left)
            mine = [x for x in mine if x not in took]
        if not mine:
            return allow
        if not all(stc.giving_rows(x, rows, today) for x in mine):              # about to say "not now": started a moment ago?
            rows = self.campaigns(site, door, left, FRESH_S)
            mine = [x for x in mine if any(r.get("coupon") == x for r in rows)]
        customer, till = ctx.get("customer") or "", ctx.get("pos_profile")
        code, known = {}, {}

        def codes():
            code.update({r["name"]: r.get("coupon_code") or r["name"] for r in door.coupons(mine, left)})

        def read(name):
            known[name] = stc.campaign_of(door.campaign(name, left))
        nobody, *_done = self.together(lambda: self.walk_in(door, customer, left), codes,
                                       *(lambda n=n: read(n) for n in sorted({r["name"] for x in mine for r in stc.giving_rows(x, rows, today)})))
        if not mine:
            return allow
        by: dict[str, list[str]] = {}
        for x in mine:
            why, row = stc.whose(x, rows, known, till, company, today)
            if why and not (nobody and why == stc.NOT_HERE and known[row["name"]].tills):       # first the customer, then the till
                return stc.refuse(why, code=code.get(x, x), title=row.get("title") or row["name"])
            by.setdefault(row["name"], []).append(x)
        if nobody:
            return stc.refuse(stc.ADD_CUSTOMER, code=code.get(mine[0], mine[0]))
        # two tills are told apart by their terminals, else by the POS day each has open: never by the cashier, whom a site need not send
        place = "|".join(str(ctx.get(k) or "") for k in (("pos_terminal",) if ctx.get("pos_terminal") else ("pos_profile", "pos_opening")))
        found, sale, exponent = [], str(ctx.get("sale_ref") or ""), ctx.get("currency_exponent")
        for name, asked in by.items():
            c, first = known[name], code.get(asked[0], asked[0])
            card, takes_part, docs = self.work_out(door, c, customer, ctx.get("customer_group") or "", left,
                                                   ctx.get("exchange_of"), exponent if isinstance(exponent, int) and 0 <= exponent <= 4 else 2)
            if not takes_part:
                return stc.refuse(stc.NOT_HERE, code=first, title=c.title)
            need = sum(s.need for s in c.steps if s.coupon in asked)
            if card.held < need:
                return stc.too_few(card.held, [code.get(x, x) for x in asked], need)
            found.append((c, card, need, [code.get(x, x) for x in asked], {stc.sale_id(d.get("custom_mpos_sale_ref")) for d in docs}))
        for c, card, need, asked, booked in found:
            if not self.hold(door, site, page[0], c, customer, card.held, need, sale, place, booked, left, asked):
                return stc.refuse(stc.IN_USE, code=asked[0])
        return allow

    def hold(self, door, site: str, secret: bytes, c: stc.Campaign, customer: str, held: int, need: int, sale: str, place: str, booked: set[str], left, codes=()) -> bool:
        """The reward is this sale's for two minutes: written on the customer's card with its ``modified`` as read, so of two tills asking at once one finds the
        other's. A sale booked meanwhile counts for itself. False when what is left does not reach."""
        for _again in range(3):
            card = door.find_card(c.name, customer, left)
            notes = stc.holds_of((card or {}).get("in_use"))
            if held - stc.held_elsewhere(notes, sale, place, booked, self.now()) < need:
                return False
            note = json.dumps(stc.with_hold(notes, sale, place, need, self.now(), codes))
            if card is None:
                made = self.make_card(door, site, secret, c, customer, {"in_use": note}, left)
                if made.get("in_use") == note:
                    return True
                continue                                # another call made it first: read what it wrote
            try:
                door.save_card(card["name"], {"in_use": note, "modified": card["modified"]}, left)
                return True
            except SiteError as e:
                if e.kind != "TimestampMismatchError":
                    raise
        raise SiteError("the card was written on by others")

    # ---------- the till's key ----------

    def press(self, site: str, door, body: dict, page: list[bytes]) -> dict:
        ctx = body.get("context") if isinstance(body, dict) else None
        if not isinstance(ctx, dict):
            raise ValueError("no context")
        if door is None:
            return stc.message(NOT_SET_UP, "warning")
        customer, left = ctx.get("customer") or "", self.left(KEY)
        try:
            if self.walk_in(door, customer, left):
                return stc.message(stc.NO_CUSTOMER)
            giving = self.running(site, door, ctx.get("company"), ctx.get("pos_profile"), left)
            return stc.key_answer(self.cards(door, site, page, giving, customer, None, left, str(ctx.get("sale_ref") or "")), self.today(), bool(giving))
        except SiteError as e:
            if e.code in (401, 403):
                return stc.message(REFUSED, "warning")
            raise

    def cards(self, door, site: str, secrets, giving: list[stc.Campaign], customer: str, group: str | None, left, sale: str = "") -> list[tuple]:
        """Each of these campaigns the customer takes part in, with their card worked out and written, and what the rewards on this sale take. ``group``: the customer's
        own when the call names it."""
        named = [c for c in giving if c.groups]
        if named:
            if group is None:
                group = self.group_today(door, site, secrets, named[0], customer, left)
            tree = door.tree("Customer Group", left)
            giving = [c for c in giving if not c.groups or group in stc.groups_under(tree, c.groups)]

        def one(c):
            card = self.work_out(door, c, customer, None, left)[0]
            was = self.write(door, site, secrets, c, customer, card, left)
            return c, card, stc.on_this_sale(was.get("in_use"), sale)
        return self.together(*(lambda c=c: one(c) for c in giving[:RUNNING_MOST]))

    # ---------- after payment, from release 27.1.0 ----------

    def earned(self, site: str, door, body: dict, page: list[bytes]) -> dict:
        ctx = body.get("context") if isinstance(body, dict) and body.get("point") == "earn/1" else None
        if not isinstance(ctx, dict):
            raise ValueError("not an earn/1 call")
        if door is None:
            return {"verdict": "none"}
        left = self.left(EARN)
        giving = self.running(site, door, ctx.get("company"), ctx.get("pos_profile"), left)
        if ctx.get("walk_in") or not ctx.get("customer"):
            return {"verdict": "none", **({"lines": [stc.NO_NAME]} if any(c.start <= self.today() <= c.until for c in giving) else {})}
        return stc.earn_answer(self.cards(door, site, page, giving, ctx["customer"], ctx.get("customer_group") or "", left), str(ctx.get("invoice") or ""))

    # ---------- the button on a campaign, in Desk ----------

    def look(self, site: str, door, body: dict, page: list[bytes]) -> dict:
        """*Check campaign*: it reads and answers, and writes nothing."""
        ctx = body.get("context") if isinstance(body, dict) and body.get("point") == "desk_action/1" else None
        records = ctx.get("records") if isinstance(ctx, dict) else None
        name = records[0].get("name") if isinstance(records, list) and records and isinstance(records[0], dict) else None
        if not isinstance(name, str) or not name:
            raise ValueError("no campaign")
        if door is None:
            return stc.message(NOT_SET_UP, "warning", stc.LOOK_TITLE)
        left = self.left(LOOK)
        try:
            c, rows = self.together(lambda: stc.campaign_of(door.campaign(name, left)), lambda: self.campaigns(site, door, left, 0))
            mine = {s.coupon for s in c.steps}
            shared = sorted({r["name"] for r in rows if r.get("coupon") in mine and r["name"] != name})
            more = (lambda: door.sums(name, left), lambda: door.earned(name, left), lambda: door.stores_limit(left)) if c.by_till else (None, None, None)
            terms, tills, sources, sums, earned, limit, *others = self.together(
                lambda: door.coupons_whole(sorted(mine), left), lambda: self.tills(door, c, left, True), lambda: door.coupon_stores(sorted(mine), left), *more, *(lambda n=n: stc.campaign_of(door.campaign(n, left)) for n in shared))
        except SiteError as e:
            if e.code in (401, 403):
                return stc.message(REFUSED, "warning", stc.LOOK_TITLE)
            raise
        return stc.look_answer(name, c, dict(zip(shared, others)), terms, tills, sums or [], stc.num(earned), limit, self.today(), sources)

    # ---------- the customer's page ----------

    def open_page(self, raw: bytes) -> tuple[int, dict]:
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if not isinstance(body, dict) or not isinstance(body.get("s"), str):
            return 400, {"state": "unknown"}
        try:
            site, secrets, door = self.caller(body["s"], CHECK)
        except Exception:                               # noqa: BLE001 — the shops store did not answer
            return 503, {"state": "unavailable"}
        number = stc.number_of(site, body.get("t"), secrets) if site == body["s"].strip().lower() else None
        if not number:                                  # the same answer for a retailer the app does not know and a bad signature
            return 404, {"state": "unknown"}
        if door is None:
            return 503, {"state": "unavailable"}
        left = self.left("page")
        try:
            found = door.card(number, left)
            if not found:
                return 404, {"state": "unknown"}
            c = stc.campaign_of(door.campaign(found["campaign"], left))
            if c.wrong or stc.page_of(c, 0, self.today())["state"] == "closed":
                return 200, {"state": "closed", "title": stc.plain(c.title, 80)}
            def stores():
                try:
                    return self.tills(door, c, left)
                except SiteError:                       # the stamps are what the customer came for
                    return []
            (card, _part, _docs), tills = self.together(
                lambda: self.work_out(door, c, found["customer"], self.group_today(door, site, secrets, c, found["customer"], left), left), stores)
            if card.held != found.get("stamps_held"):
                self.write(door, site, secrets, c, found["customer"], card, left, found)
            return 200, stc.page_of(c, card.held, self.today(), tills)
        except SiteError as e:
            return (404, {"state": "unknown"}) if e.code == 404 else (503, {"state": "unavailable"})

    # ---------- every call ----------

    def readable(self, door, point: str):
        """Raises unless a call of ``point`` could be answered now: the record types it reads, asked for a record that is not there, so nothing kept from an earlier
        call hides a key that is refused."""
        if door is None:
            raise KeyRefused("no key from the site yet")
        left = self.left(point)
        kinds = [stc.CAMPAIGN, stc.CARD, "Coupon", "POS Profile"] + ([] if point == LOOK else ["POS Invoice", "Warehouse", "Customer Group", "Item Group"])
        self.together(*(lambda t=t: door.rows(t, ["name"], [["name", "=", "-"]], left) for t in kinds))

    def answer(self, point: str, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.caller(headers.get(shops.SITE_HEADER), point)
        except Exception:                               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(stc.verify(ts, sig, raw, s.decode(), self.now()) for s in secrets):
            return 401, {"error": "the signature does not match"}       # the same words for a site the app does not know
        if testcall.is_test(headers):                   # checked as a real call; nothing is done, only whether it could be
            return testcall.answer(point, lambda: self.readable(door, point), KeyRefused)
        page = secrets if point == CHECK else self.caller(headers.get(shops.SITE_HEADER), CHECK)[1]     # the links are signed with the check's secret
        try:
            return 200, {CHECK: self.check, KEY: self.press, EARN: self.earned, LOOK: self.look}[point](site, door, json.loads(raw), page or secrets)
        except ValueError as e:                         # json's own errors are ValueErrors too
            return 400, {"error": str(e)[:200]}
        except SiteError as e:                          # nothing was judged: the retailer's down answer applies
            print(json.dumps({"error": str(e)[:120]}), file=sys.stderr, flush=True)
            return 503, {"error": "the site cannot be read"}

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        path = path.split("?", 1)[0]
        if method == "GET":
            if path == "/health":
                return _json(200, {"ok": 1})
            if path not in STATIC:
                return _json(404, {"error": "not found"})
            name, kind = STATIC[path]
            with open(os.path.join(HERE, name), "rb") as f:
                data = f.read()
            return 200, data, {"Content-Type": kind, "Cache-Control": "no-cache", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
                               "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'none'; "
                                                          "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path in ROUTES:
            return _json(*self.answer(ROUTES[path], headers, raw))
        return _json(*self.open_page(raw)) if path == "/stc/open" else _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line: the route, the status and the time; never the body, a link, a customer or a key."""
    t0 = time.monotonic()
    code, body, out = svc.handle(method, path, headers, raw)
    print(json.dumps({"request": (headers.get("X-iVendNext-Request-Id") or "-")[:40], "route": path.split("?", 1)[0][:20], "status": code,
                      "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
    return code, body, out


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if method == "POST" else b""
            code, body, out = handle(svc, method, self.path, self.headers, raw)
            self.send_response(code)
            for k, v in out.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._answer("GET")

        def do_POST(self):
            self._answer("POST")

        def log_message(self, fmt, *args):              # the server's own access line carries the path; keep it off
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


_KEPT: dict = {}        # the function's settings, opened on the first call of each copy and kept while it lives


def lambda_handler(event, context=None):
    """As a function on CitiXsys hosting. The template's ``function`` reads the load balancer's call; the answer carries its own content type, because this
    app also serves a page."""
    if "svc" not in _KEPT:
        _KEPT["svc"] = Service(dict(os.environ))
    code, body, out = handle(_KEPT["svc"], *function.request(event))
    return {"statusCode": code, "statusDescription": f"{code} {'OK' if code == 200 else 'Error'}", "isBase64Encoded": False, "headers": out,
            "body": body.decode("utf-8")}


def env_file(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    conf = dict(os.environ, **(env_file(sys.argv[1]) if len(sys.argv) > 1 else {}))
    srv = make_server(Service(conf), int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": stc.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
