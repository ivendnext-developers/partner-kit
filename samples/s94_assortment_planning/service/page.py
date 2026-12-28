"""S94 — the page *Range plan*: what it is served and every call it makes (``page.html``, ``page.js``). A part of the service
(``app.Service``), in a file of its own.

    GET  /rng/deliver/               the page *Send to stores*, whose calls are in ``deliveries.py``
    GET  /rng/otb/ · /rng/otb-look/  the page *Open to buy*, whose calls are in ``budgets.py``
    GET  /rng/week/                  its view *By week* alone, under the name a planner looks for on the first day of her week: *Last week*
    GET  /rng/plan/ · /rng/look/     the page. Desk opens it with #ctx=<payload>.<signature>: *plan* for a planner, *look* for the
                                     people who read. Which of the two a person may open is the site's own rule (page_roles).
    POST /rng/api/open   {ctx}       a session of the page's own, and the item groups, clusters and stores this person may see
    POST /rng/api/grid               one item group and up to eight clusters: every item's figures, how it stands, the change being made
    POST /rng/api/store              one store's range beside its own sales, stock and levels
    POST /rng/api/read               reads the next stores' sales; the page asks again until all are read
    POST /rng/api/item               one item in one cluster, store by store
    POST /rng/api/prices             the list prices of the rows on the screen
    POST /rng/api/attributes         which styles of an item group are made in which color, size, material: what the page filters by
    POST /rng/api/worth              what the items of a category sold for and cost, in the whole chain (worth.py)
    POST /rng/api/options            the options in the clusters' ranges against the number their planner set, once a line was saved
    POST /rng/api/lines              lines put into the planner's change, or taken off it
    POST /rng/api/paste              rows of a spreadsheet: each difference from the range becomes a line
    POST /rng/api/start              the starting range of a category, from what its stores sold
    POST /rng/api/check              what a change comes to and what needs a look, read before it is sent; nothing is written
    POST /rng/api/send               *Send for approval*, with a word for the approver
    and the view *Buy*, in ``buyview.py``

A person's store permissions are read at every call and kept to: the service signs in as the app's own user, so the site's
fences do not stand here by themselves. The context check and the page's session are S66's (``samples/s66_store_tasks``) and
S80's: a defect here is a defect there — report it on the Partner Programme's board.
"""

from __future__ import annotations

import base64
import binascii
import datetime
import hashlib
import hmac
import json
import os
import re
import threading
import time
import urllib.parse
from collections import Counter

import shops
import testcall

import buy
import grid
import rng
from retailer import READERS, REPORT, Late, Site, TenantError, Wrong, batches, by_names, together

HERE = os.path.dirname(os.path.abspath(__file__))
PAGES = {"/rng/plan": "plan", "/rng/look": "look", "/rng/deliver": "deliver", "/rng/otb": "otb", "/rng/otb-look": "otb_look", "/rng/week": "week"}         # extension_subscriptions[].key, by route
HTML = {"/rng/deliver": "deliver.html", "/rng/otb": "budget.html", "/rng/otb-look": "budget.html", "/rng/week": "budget.html"}      # the others open page.html
STATIC = {"": ("page.html", "text/html; charset=utf-8"), "page.js": ("page.js", "text/javascript; charset=utf-8"), "buy.js": ("buy.js", "text/javascript; charset=utf-8"), "copy.js": ("copy.js", "text/javascript; charset=utf-8"), "deliver.js": ("deliver.js", "text/javascript; charset=utf-8"), "budget.js": ("budget.js", "text/javascript; charset=utf-8"), "week.js": ("week.js", "text/javascript; charset=utf-8"), "page.css": ("page.css", "text/css; charset=utf-8"),
          "ivn-kit.css": ("ivn-kit.css", "text/css; charset=utf-8"), "ivn-kit.js": ("ivn-kit.js", "text/javascript; charset=utf-8")}      # the kit's own files, copied beside the page and pinned
API = ("grid", "store", "item", "read", "prices", "lines", "paste", "start", "check", "send", "buy", "split", "first", "share", "curves", "colors", "own", "attributes", "options", "worth", "beside")
OUT = ("out_receipts", "out_goods", "out_new", "out_work", "out_show", "out_stores", "out_who", "out_picks", "out_set", "out_send")      # the page *Send to stores* (deliveries.py), its own and nobody else's
OTB = ("otb_read", "otb_set", "otb_lines", "otb_plan", "otb_plan_set", "otb_week", "otb_where")      # the page *Open to buy* (budgets.py) and its views *Make the budget* (making.py) and *By week* (trading.py)
VERBS = {**dict.fromkeys(API, ("plan", "look")), **dict.fromkeys(OUT, ("deliver",)), **dict.fromkeys(OTB, ("otb", "otb_look")), **dict.fromkeys(("otb_week", "otb_where"), ("otb", "otb_look", "week"))}      # which pages may make a call
WRITES = {**dict.fromkeys(("lines", "paste", "start", "check", "send", "first", "share", "colors", "own"), ("plan", "Changes are made by a range planner. You can read the plan.")), **dict.fromkeys(("otb_set", "otb_plan_set"), ("otb", "Budgets are typed by a range planner or an approver. You can read them."))}      # and the one that may write
CONTEXT_SKEW_S, SESSION_S, SESSION_TAG = 60, 12 * 3600, b"rng-session|"
READ_FOR_S, REPORT_MOST_S = 18.0, 40.0                     # one call starts new stores for this long; the load balancer waits 60 seconds
WORD_MAX = 1000                                            # letters of a word for the approver
SEND_S = 25.0                                              # a change is worked out while the planner waits this long, then by the pass
ROWS_MAX = 6000                                            # items the page shows at once
CLUSTERS_MAX = 8
PUT_MAX, DROP_MAX = 500, 100                               # lines put, and lines taken off, in one call: each of these is a delete of its own
KEEP_READING_DAYS = 14
ITEM = ["name", "item_name", "item_group", "brand", "image", "variant_of", "has_variants", "disabled", "end_of_life", "is_stock_item", "lead_time_days", "creation"]
LINE = ["name", "range_change", "item", "item_name", "color", "cluster", "store", "does", "from_date", "stop_on", "last_day", "similar_item", "moved", "filled", "first_order"]
RANGE = ["name", "item", "color", "cluster", "store", "in_range", "from_date", "to_date", "stop_on", "similar_item", "sizes", "read_on"]
CHANGE = ["name", "change_title", "asked_by", "workflow_state", "decided", "approved_on", "asked", "progress", "starting_range", "sales_from", "sales_to"]

LATE = {"week": "This page was open for a long time. Open Last week again.", "deliver": "This page was open for a long time. Open Send to stores again: what you typed is kept.", **dict.fromkeys(("otb", "otb_look"), "This page was open for a long time, so nothing more is saved here. Open it again: the budgets saved before are there.")}
LATE_PLAN = "This page was open for a long time. Open Range plan again: what you added is kept in your change."
YOURS_ELSEWHERE = "This view plans ranges for groups of stores. Your stores are under One store."
ALREADY_SELL = "What the stores already sell. No level starts, none stops, and no store gets a notice."
NO_STORE = "Your login is kept to places that are not selling stores here. Ask your administrator to look at your user permissions."
NOT_ALL_YOURS = "This change also plans stores that are not yours, so it is not yours to change or send. Pick A new change under This change."


class Answer(Exception):
    """An answer given at once, from wherever the call stands."""

    def __init__(self, **body):
        super().__init__(body.get("state"))
        self.body = body


def refuse(why: str):
    raise Answer(state="refused", why=why)


# ---- the site's context, and the page's own session ----------------------------------------------------------------------


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def read_context(ctx, secret: str, now: float) -> tuple[dict | None, str]:
    """``(payload, "")`` for a context the site signed with ``secret`` that has not run out, else ``(None, why)``. The signature
    is checked before the payload is parsed, over the bytes as they came."""
    if not isinstance(ctx, str) or ctx.count(".") != 1 or len(ctx) > 16384:
        return None, "unknown"
    try:
        raw, got = map(_unb64, ctx.split("."))
    except (binascii.Error, ValueError):
        return None, "unknown"
    if not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).digest(), got):
        return None, "unknown"
    try:
        payload = json.loads(raw)
    except ValueError:
        return None, "unknown"
    if not isinstance(payload, dict) or payload.get("v") != 1:
        return None, "unknown"
    if not isinstance(payload.get("exp"), int) or now > payload["exp"] or payload.get("iat", 0) > now + CONTEXT_SKEW_S:
        return None, "late"
    return payload, ""


def _sign(secret: str, body: str) -> str:
    return _b64(hmac.new(secret.encode(), SESSION_TAG + body.encode(), hashlib.sha256).digest())


def make_session(secret: str, site: str, user: str, page: str, now: float) -> str:
    body = _b64(json.dumps({"s": site, "u": user, "p": page, "x": int(now) + SESSION_S}, separators=(",", ":")).encode())
    return f"{body}.{_sign(secret, body)}"


def session_claims(token) -> dict | None:
    """What a session says, read before its signature is checked, only to find the secret."""
    if not isinstance(token, str) or token.count(".") != 1 or len(token) > 2048:
        return None
    try:
        claims = json.loads(_unb64(token.split(".")[0]))
    except (binascii.Error, ValueError):
        return None
    ok = isinstance(claims, dict) and all(isinstance(claims.get(k), str) for k in ("s", "u", "p")) and isinstance(claims.get("x"), int)
    return claims if ok and claims["p"] in PAGES.values() else None


# ---- the calls -----------------------------------------------------------------------------------------------------------


class RangePlan:
    """The page's calls. ``Service`` gives ``retailer``, ``sites``, ``now`` and ``send``."""

    def page_static(self, path: str) -> tuple[bytes, dict] | None:
        for route in PAGES:
            if path == route or path.startswith(route + "/"):
                name, kind = STATIC.get(path[len(route):].lstrip("/"), ("", ""))
                name = HTML.get(route, name) if name == "page.html" else name
                if name:
                    with open(os.path.join(HERE, name), "rb") as f:
                        return f.read(), {"Content-Type": kind, "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache",
                                          "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data: https: http://*.localhost:*; "
                                                                     "base-uri 'none'; form-action 'none'; frame-ancestors https: http://localhost:* http://*.localhost:*"}
        return None

    def page_test(self, page: str, headers, raw: bytes) -> tuple[int, dict]:
        """The site's test call to a page: checked with that page's secret, answered without reading anything."""
        secrets, _ = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site, page)
        if not secrets or all(rng.verify(headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature"), raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}
        return testcall.answer(page)

    def open_page(self, host: str, record: dict) -> dict:
        """The button *Open the range plan*: the page's own address with the record in its query, framed by the site."""
        query = urllib.parse.urlencode({"cluster" if record["doctype"] == rng.CLUSTER else "change": record["name"]})
        return {"open_page": {"url": f"https://{host}/rng/plan/?{query}"}}

    def api(self, verb: str, raw: bytes) -> dict:
        try:
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                return {"state": "unknown"}
            if verb == "open":
                return self.page_open(body)
            user, page, door = self.page_session(body)
            if page not in VERBS[verb]:
                return {"state": "unknown"}
            if verb in WRITES and page != WRITES[verb][0]:
                refuse(WRITES[verb][1])
            return {"state": "ok", **getattr(self, f"page_{verb}")(door, Seen(door, self.now(), user), body)}
        except Answer as a:
            return a.body
        except Late:
            return {"state": "slow", "why": "iVendNext did not answer in time. Try again in a minute."}
        except TenantError as e:
            print(json.dumps({"page_failed": verb, "error": str(e), "kind": e.kind}), flush=True)
            if e.code in (401, 403):
                return {"state": "refused", "why": "iVendNext refused the app's user. In the App library open Assortment planning and press Connect again."}
            return {"state": "slow" if e.code is None or e.code >= 500 else "refused",
                    "why": "iVendNext did not answer in time. Try again in a minute." if e.code is None or e.code >= 500 else f"iVendNext refused it: {e.words or f'HTTP {e.code}'}"}

    def page_session(self, body: dict) -> tuple[str, str, object]:
        """(the person, the page, the retailer's door) of a call's own session."""
        token = body.get("t")
        claims = session_claims(token)
        secrets, door = self.retailer(claims["s"], claims["p"]) if claims else ([], None)
        if not any(hmac.compare_digest(_sign(s.decode(), token.split(".")[0]), token.split(".")[1]) for s in secrets) or self.now() > claims["x"]:
            raise Answer(state="late", why=LATE.get((claims or {}).get("p"), LATE_PLAN))
        if door is None:
            raise Answer(state="not_set_up", why="The app has no key to this site yet. In the App library open Assortment planning and press Connect again.")
        return claims["u"], claims["p"], door

    def page_open(self, body: dict) -> dict:
        late = ""
        for page in PAGES.values():
            for site in self.page_sites():
                secrets, door = self.retailer(site, page)
                for secret in secrets:
                    payload, why = read_context(body.get("ctx"), secret.decode(), self.now())
                    late = late or (page if why == "late" else "")
                    if not payload:
                        continue
                    user = rng.text(payload.get("user"))
                    if not user or user == "Guest":
                        return {"state": "unknown"}
                    if door is None:
                        return {"state": "not_set_up", "why": "The app has no key to this site yet. In the App library open Assortment planning and press Connect again."}
                    return {"state": "ok", "t": make_session(secret.decode(), site, user, page, self.now()), "plans": page in ("plan", "otb"), "user": user, "lang": payload.get("lang") or "en",
                            "theme": payload.get("theme"), "home": door.base if hasattr(door, "base") else "", **self.facts(page, door, Seen(door, self.now(), user), body)}
        return {"state": "late" if late else "unknown", "why": LATE.get(late, LATE_PLAN) if late else ""}

    def facts(self, page: str, door, seen: Seen, body: dict) -> dict:
        return self.out_facts(door, seen) if page == "deliver" else {**self.otb_facts(door, seen), "week": int(page == "week")} if page in VERBS["otb_week"] else self.first_facts(door, seen, body)

    @staticmethod
    def first_facts(door, seen: Seen, body: dict) -> dict:
        """What the page needs before a category is picked. Opened from a cluster or a change, the category that one is about."""
        groups, stack = [], []
        for g in sorted(seen.groups.values(), key=lambda g: g["lft"]):
            while stack and stack[-1] < g["lft"]:
                stack.pop()
            groups.append([g["name"], len(stack)])
            stack.append(g["rgt"])
        change, start = rng.text(body.get("change")), ""
        if change:
            got = door.rows(rng.LINE, ["item", "store", "cluster"], [["range_change", "=", change]], limit=1)
            start = next((r.get("item_group") for r in door.rows("Item", ["item_group"], [["name", "=", got[0]["item"]]])), "") if got else ""
        cluster = rng.text(body.get("cluster"))
        return {"groups": groups, "group": start or (seen.site.about.get(cluster) or ""), "clusters": [[c, len(seen.site.clusters[c]), seen.site.about.get(c) or ""] for c in seen.clusters],
                "stores": seen.selling, "elsewhere": seen.elsewhere(), "today": seen.site.today.isoformat(), "usual": seen.site.usual, "lasts": seen.site.lasts,
                "days": rng.DAYS, "ahead": rng.AHEAD, "most": CLUSTERS_MAX}

    # ---- a category's items and their figures ----

    def page_grid(self, door, seen: Seen, body: dict) -> dict:
        group, clusters, today = seen.group(body), seen.named_clusters(body), seen.site.today
        stores = sorted({s for c in clusters for s in seen.site.clusters[c]})
        rows, lines, work = together([lambda: seen.styles(group), lambda: seen.lines_of(group), lambda: seen.work(body)])
        changes, open_lines, mine = work
        period = seen.period(body, changes.get(mine))
        readings = seen.readings(group, period, stores)
        book = rng.Book(seen.site.clusters, lines)
        cells = grid.Cells(book, changes, open_lines, today, mine)
        own: dict = {}
        for (item, color, _c, store), x in book.lines.items():
            if store and not color:
                own.setdefault(item, {})[store] = int(bool(cells.book.live(x, today)))
        figs = [grid.figures(seen.site.clusters[c], readings["figs"], own) for c in clusters]
        chain, money, worth_at = self.worth_of(door, seen, group, period, stores)
        for f in figs if chain is not None else ():           # [.., its sales value here, its margin, its class here and in the chain]
            for i, v in grid.worth(f, chain).items():
                f[i] += [round(v[0]), v[1], v[3], v[5]]
        fresh = self.fresh(seen, [(r["name"], c, "", [x], seen.site.clusters[c]) for r in rows for c in clusters if (x := book.line(r["name"], c)) and book.live(x, today)]
                           + [(i, x["cluster"], x["color"], [x], seen.site.clusters[x["cluster"]]) for i, xs in cells.apart.items() for x in xs if x.get("cluster") in clusters and not x.get("store") and book.live(x, today)])
        busy = {x["item"] for x in open_lines}
        out = []
        for r in sorted(rows, key=lambda r: ((r.get("item_name") or r["name"]).casefold(), r["name"])):
            i, row, any_ = r["name"], [], i_in(r["name"], book, clusters)
            for c, f in zip(clusters, figs):
                state, others = cells.cluster(i, c)
                cell = [state, f.get(i, 0)]
                more = {**({"w": others} if others else {}), **({"own": {s: v for s, v in own[i].items() if s in seen.site.clusters[c]}} if i in own else {}), **fresh.get((i, c), {}), **({"colors": named} if (named := cells.colors(i, c)) else {}), **({"coming": sorted(cells.coming[i, c])} if (i, c) in cells.coming else {})}
                row.append(cell + [{k: v for k, v in more.items() if v}] if any(more.values()) else cell)
                any_ = any_ or i in f or bool(others)
            if any_ or i in busy or seen.live(r):
                out.append([i, r.get("item_name") or i, r.get("brand") or "", r.get("image") or "", int(str(r.get("creation"))[:10] >= period[1].isoformat()), int(rng.num(r.get("has_variants"))),
                            next((x["similar_item"] for x in (book.line(i, c) for c in clusters) if x and x.get("similar_item")), ""), int(rng.num(r.get("lead_time_days"))), row, int(seen.orderable(r))])
        started = {x["cluster"] for x in lines if x.get("cluster")}
        options = seen.options(clusters, [x for x in open_lines if x["range_change"] == mine])
        return {"rows": out, "clusters": [[c, len(seen.site.clusters[c]), int(c in started)] for c in clusters], "options": options, "stores": len(stores), "money": money, "worth": int(chain is not None and worth_at >= f"{today.isoformat()} 00:00:00"), **seen.dated(period), **readings["told"], **self.my_change(seen, changes, open_lines, mine)}

    @staticmethod
    def fresh(seen: Seen, places: list) -> dict:
        """{(style, where): {"fresh": the sizes and colors made since its range was planned, that some of the stores there have no level
        for; "fresher": {a color with a line of its own there: its new sizes}}}. ``places`` [(style, where, the color of a color's own line
        or blank, the range lines that have it in there, the stores)]."""
        made, apart, born = {}, {}, {r["name"]: str(r.get("creation"))[:10] for r in seen.item_rows}
        for style, where, color, lines, stores in places:
            then = [json.loads(x.get("sizes") or "null") for x in lines]
            if color:
                apart.setdefault((style, where), set()).add(rng.fold(color))
            if then and all(then) and (new := [z for z in seen.sizes.get(style, ()) if not any(z in t for t in then)
                                               and (not color or born.get(z, "") >= min(str(x.get("read_on") or "")[:10] for x in lines))]):      # a color's line never had the other colors: only what was made since
                made[(style, where, color)] = (new, set(stores))
        every = {z for new, _s in made.values() for z in new}
        if not every:
            return {}
        items, levels, out = seen.site.items(every), seen.site.levels(every), {}
        for (style, where, color), (new, stores) in made.items():
            its = lambda z, a=apart.get((style, where), ()), c=rng.fold(color): rng.fold(items.color_of(z)) == c if c else rng.fold(items.color_of(z)) not in a      # noqa: E731
            bare = [z for z in new if its(z) and items.kept(z, seen.site.today) and stores - {x["store"] for x in levels.get(z, ()) if rng.num(x["level"]) or rng.num(x["qty"])}]
            if bare:
                at = out.setdefault((style, where), {})
                (at.setdefault("fresher", {}) if color else at)[color or "fresh"] = [items.size_of(z) if color else items.size_words(z) for z in bare]
        return out

    @staticmethod
    def my_change(seen: Seen, changes: dict, lines: list, mine: str) -> dict:
        """The drafts a planner may go on with, and the lines of the one the page is on."""
        drafts = [[c["name"], c.get("change_title") or c["name"], rng.text(c.get("asked_by")), int(rng.num(c.get("starting_range"))), int(rng.num(c.get("asked"))), rng.text(c.get("progress"))]
                  for c in changes.values() if c["name"] in seen.drafts]
        return {"drafts": drafts, "change": mine, "lines": [line_out(x) for x in lines if x["range_change"] == mine], "moved": sorted({x["store"] for x in lines if rng.num(x.get("moved")) and x["range_change"] in seen.drafts})}

    def page_store(self, door, seen: Seen, body: dict) -> dict:
        store, group = rng.text(body.get("store")), seen.group(body)
        if store not in seen.selling:
            refuse(seen.elsewhere() if not seen.selling else "Pick one of your stores.")
        rows, lines, work = together([lambda: seen.styles(group), lambda: seen.lines_of(group), lambda: seen.work(body)])
        changes, open_lines, mine = work
        period = seen.period(body, changes.get(mine))
        readings, book = seen.readings(group, period, [store]), rng.Book(seen.site.clusters, lines)
        cells, figs, out = grid.Cells(book, changes, open_lines, seen.site.today, mine), grid.unpack(readings["figs"].get(store)), []
        fresh = self.fresh(seen, [(r["name"], store, "", live, [store]) for r in rows if (live := [x for x in book.rules(store, r["name"]) if book.live(x, seen.site.today)])]
                           + [(i, store, c, live, [store]) for i, xs in cells.apart.items() for c in sorted({x["color"] for x in xs}) if (live := [x for x in book.rules(store, i, c) if x.get("color") and book.live(x, seen.site.today)])])
        own = {i for i, _c, _cluster, s in book.lines if s == store}
        pending = {x["item"] for x in open_lines if x.get("store") == store or not x.get("store") and x.get("cluster") in book.member.get(store, ())}
        for r in sorted(rows, key=lambda r: ((r.get("item_name") or r["name"]).casefold(), r["name"])):
            i = r["name"]
            state, others = cells.store(i, store)
            f = figs.get(i)
            here = bool(state or f or i in pending or cells.colors(i, "", store))          # the rest of the category is there to be found and added
            if here or seen.live(r):
                rules = book.rules(store, i)
                by = [x["cluster"] or "" for x in rules if grid.stands(x, seen.site.today)]
                out.append([i, r.get("item_name") or i, r.get("image") or "", int(rng.num(r.get("has_variants"))), len(seen.sizes.get(i, ())) or 1, state, others, by, f or 0, int(rng.num(r.get("lead_time_days"))), int(here), int(seen.orderable(r)), (got := fresh.get((i, store), {})).get("fresh", []), cells.colors(i, "", store), got.get("fresher", {}), int(i in own)])
        return {"rows": out, "store": store, "member": [c for c in book.member.get(store, ()) if c in seen.site.clusters], **seen.dated(period), **readings["told"], **self.my_change(seen, changes, open_lines, mine)}

    def page_item(self, door, seen: Seen, body: dict) -> dict:
        """One item in one cluster, store by store: sold, a week, in stock, on order, whether it is ordered there, whether it ran out."""
        group, period, (cluster, *_) = seen.group(body), seen.period(body), seen.named_clusters({"clusters": [body.get("cluster")]})
        item, figs = rng.text(body.get("item")), seen.readings(group, period, sorted(seen.site.clusters[cluster]))["figs"]
        rows = [(s, grid.unpack(figs.get(s)).get(item) or [0] * 10) for s in sorted(seen.site.clusters[cluster])]
        return {"stores": [[s, f[grid.SOLD], round(f[grid.DAY] * 7, 1), f[grid.STOCK], f[grid.COMING], int(f[grid.ORDERED] > 0), f[grid.DRY], int(s in figs)] for s, f in rows]}

    def page_read(self, door, seen: Seen, body: dict) -> dict:
        """The next stores' sales, for as long as one call may take. ``since``: read at or after this, a store is not read again."""
        group, period = seen.group(body), seen.period(body)
        store = rng.text(body.get("store"))
        stores = [store] if store in seen.selling else sorted({s for c in seen.named_clusters(body) for s in seen.site.clusters[c]})
        since = rng.text(body.get("since")) or (seen.clock() if body.get("again") else f"{seen.site.today.isoformat()} 00:00:00")
        have = {r["store"]: r for r in seen.reading_rows(group, period, stores, ["name", "store", "read_at"])}
        todo, start, lock = [s for s in stores if (have.get(s) or {}).get("read_at", "") < since], time.monotonic(), threading.Lock()
        if todo:
            seen.styles(group)
            items, done = rng.Items(seen.item_rows), []

            def one(s):
                if done and time.monotonic() - start > READ_FOR_S:
                    return
                lines, held = {r["item_code"]: r for r in door.report(REPORT, {"store": [s], "show": ["All"], "from_date": period[1].isoformat(), "to_date": period[2].isoformat(), "item_group": group}, REPORT_MOST_S)}, seen.held_at(s)
                figs = grid.pack(grid.reading(items, lines, held, period[1], period[2]))
                sizes = grid.pack(grid.by_size(items, lines, period[1], period[2]))
                row = {"store": s, "item_group": group, "compared": period[0], "sales_from": period[1].isoformat(), "sales_to": period[2].isoformat(), "read_at": seen.clock(), "figures": figs, "size_figures": sizes}
                with lock:                                   # a site makes two of one record type at once wait for each other
                    done.append(s)
                    try:
                        door.update(rng.READING, have[s]["name"], row) if s in have else door.insert(rng.READING, {**row, "pair_key": rng.key_of(s, group, period[0])})
                    except TenantError as e:                 # somebody else read this store a moment ago
                        if e.kind not in ("UniqueValidationError", "DuplicateEntryError", "DoesNotExistError") and e.code != 409:
                            raise
            together([lambda s=s: one(s) for s in todo], READERS)
            todo = [s for s in todo if s not in done]
        return {"since": since, "of": len(stores), "done": len(stores) - len(todo)}

    def page_attributes(self, door, seen: Seen, body: dict) -> dict:
        attributes, has = seen.site.attributes(seen.under(seen.group(body)))
        return {"attributes": attributes, "has": has}

    def page_options(self, door, seen: Seen, body: dict) -> dict:
        clusters, change = seen.named_clusters(body), rng.text(body.get("change"))
        return {"options": seen.options(clusters, door.rows(rng.LINE, LINE, [["range_change", "=", change]]) if change else [])}

    def page_prices(self, door, seen: Seen, body: dict) -> dict:
        """List prices, a style at its first size's, at the price list the till of one of these stores uses."""
        codes = [c for c in body.get("items") or [] if isinstance(c, str)][:200]
        stores = {s for c in seen.named_clusters(body) for s in seen.site.clusters[c]} if body.get("clusters") else set(seen.selling)
        till = next((p["name"] for p in door.rows("POS Profile", ["name", "warehouse"], [["disabled", "=", 0]], order_by="name asc") if p["warehouse"] in stores), "")
        if not till or not codes:
            return {"prices": {}, "currency": ""}
        first: dict = {}
        for r in by_names(lambda b: door.rows("Item", ["name", "variant_of"], [["variant_of", "in", b], ["disabled", "=", 0]]), codes):
            first[r["variant_of"]] = min(r["name"], first.get(r["variant_of"], r["name"]))
        got = door.call("item_prices", pos_profile=till, items=[first.get(c, c) for c in codes]) or {}
        price = {p["item_code"]: rng.num(p.get("price_list_rate")) for p in got.get("items") or []}
        return {"prices": {c: price[first.get(c, c)] for c in codes if price.get(first.get(c, c))}, "currency": got.get("currency") or ""}

    # ---- the change being made ----

    def draft(self, door, seen: Seen, body: dict, title: str, **more) -> dict:
        """The planner's change, made at its first line. One that was sent meanwhile takes no more."""
        name = rng.text(body.get("change"))
        if name:
            doc = seen.may_change(name)
            if doc.get("workflow_state") != rng.DRAFT or rng.num(doc.get("asked")):
                refuse("This change was sent meanwhile. Pick A new change under This change, and add it there.")
            return doc
        return door.insert(rng.CHANGE, {"change_title": title[:140], "asked_by": seen.user, **seen.dates(body), **more})

    def page_lines(self, door, seen: Seen, body: dict) -> dict:
        """Lines into the change, or off it. A cell that is no longer as the page showed it is given back and not written."""
        put, drop = [x for x in body.get("put") or [] if isinstance(x, dict)][:PUT_MAX], [x for x in body.get("drop") or [] if isinstance(x, str)][:DROP_MAX]
        change, doc = rng.text(body.get("change")), {}
        clash, out = [], []
        if put:
            for x in put:
                x.update(item=rng.text(x.get("item")), cluster=rng.text(x.get("cluster")), store=rng.text(x.get("store")), color=rng.text(x.get("color")), does=x["does"] if x.get("does") == rng.ADD or x.get("does") == rng.FOLLOW and x.get("store") else rng.OUT)
                if (x["store"] not in seen.selling if x["store"] else x["cluster"] not in seen.clusters):
                    refuse(f"You cannot plan {x['store'] or x['cluster'] or 'a line with no store'}.")
            cells = self.cells_of(door, seen, {x["item"] for x in put}, change)
            now = [cells.of(x["item"], x["cluster"], x["store"]) for x in put]
            clash = [{"item": x["item"], "cluster": x["cluster"], "store": x["store"], "now": n} for x, n in zip(put, now) if not grid.same(x.get("seen"), n)]
            put = [x for x, n in zip(put, now) if grid.same(x.get("seen"), n)]
        if put or drop:
            doc = self.draft(door, seen, body, f"{rng.text(body.get('group')) or 'Range'}, {rng.said(seen.site.today)}")
            change = doc["name"]
            # a line added to a starting range has the figures the planner saw, as the others have
            out = self.write_lines(door, change, put, self.figured(seen, body, doc, [(x["item"], x["cluster"]) for x in put if x["does"] == rng.ADD and not x["store"]]) if rng.num(doc.get("starting_range")) else {})
            self.drop_lines(door, change, drop)
        return {"change": change, "title": doc.get("change_title") or "", "put": out, "dropped": drop, "clash": clash}

    @staticmethod
    def drop_lines(door, change: str, names: list) -> None:
        """Lines taken off the change they are on; one that is gone already is no trouble."""
        for r in by_names(lambda b: door.rows(rng.LINE, ["name", "range_change"], [["name", "in", b]]), names):
            if r["range_change"] == change:
                door.delete(rng.LINE, r["name"])

    @staticmethod
    def figured(seen: Seen, body: dict, doc: dict, pairs: list) -> dict:
        """{(item, cluster): what a line of a starting range has from the reading the planner saw}: its sales are not read again."""
        group, period, clusters = seen.group(body), seen.period(body, doc), sorted({c for _i, c in pairs})
        readings = seen.readings(group, period, sorted({s for c in clusters for s in seen.site.clusters[c]}))
        figs = {c: grid.figures(seen.site.clusters[c], readings["figs"], {}) for c in clusters}
        seen.styles(group)
        return {(i, c): {"stores": len(seen.site.clusters[c]), "sizes": json.dumps(sorted(seen.sizes.get(i) or [i])), "filled": json.dumps({"noted": rng.key_of(i, c)}), "what_happens": "The starting range: no level starts and none stops.",
                         **dict(zip(("sold", "stores_sold", "a_week", "in_stock", "on_order", "stores_ordering", "ran_out"), figs[c].get(i, [0] * 7)))} for i, c in pairs}

    @staticmethod
    def cells_of(door, seen: Seen, items, change: str) -> grid.Cells:
        changes, lines, _mine = seen.work({"change": change}, items)
        return grid.Cells(seen.site.book(items), changes, lines, seen.site.today, change)

    @staticmethod
    def write_lines(door, change: str, put: list, more: dict | None = None) -> list:
        """Each line once: a second press on a cell changes the line the first one made, and of two rows that say one thing the
        later stands. ``more`` {(item, cluster): what else a line has}."""
        at = lambda x: (x["item"], rng.fold(x.get("color")), "" if x.get("store") else x.get("cluster") or "", x.get("store") or "")      # noqa: E731
        put = list({at(x): x for x in put}.values())
        have = {at(x): x for x in door.rows(rng.LINE, LINE, [["range_change", "=", change]])}
        new, old = [], []
        for x in put:
            body = {"does": x["does"], "similar_item": rng.text(x.get("similar_item")) or None if x["does"] == rng.ADD else None, "from_date": day_of(x.get("from_date")) if x["does"] == rng.ADD else None, "stop_on": day_of(x.get("stop_on")), "last_day": day_of(x.get("last_day")), "filled": "", **((more or {}).get((x["item"], x["cluster"])) or {})}
            was = have.get(at(x))
            if was:
                old.append({"name": was["name"], **body})
            else:
                new.append({"doctype": rng.LINE, "range_change": change, "item": x["item"], "color": x.get("color") or "", "cluster": None if x["store"] else x["cluster"], "store": x["store"] or None, **body})
        names = [*door.insert_many(new)] if new else []
        if old and (lost := door.update_many(rng.LINE, old)):
            raise TenantError(f"{len(lost)} lines of {change} could not be saved", 417)
        names += [x["name"] for x in old]
        return [line_out(x) for x in by_names(lambda b: door.rows(rng.LINE, LINE, [["name", "in", b]]), names)]

    def page_paste(self, door, seen: Seen, body: dict) -> dict:
        """Rows of a spreadsheet, at most PUT_MAX a call: ``heads`` its columns' titles, ``rows`` [code, [answers], similar item, date, last day]. A store may be
        named without its company's letters, and an item by its name, as the page shows it."""
        rows = [[*r, ""][:5] for r in body.get("rows") or [] if isinstance(r, list) and len(r) in (4, 5) and isinstance(r[1], list)][:PUT_MAX]
        short = Counter(bare(s).casefold() for s in seen.selling)
        clusters, stores, heads, keep, wrong = {c.casefold(): c for c in seen.clusters}, {**{k: s for s in seen.selling if short[k := bare(s).casefold()] == 1}, **{s.casefold(): s for s in seen.selling}}, [], [], []
        for n, h in enumerate(body.get("heads") or []):
            name = rng.text(h).casefold()
            if name in clusters or name in stores:
                heads.append((clusters.get(name, ""), "" if name in clusters else stores[name]))
                keep.append(n)
            elif name:
                wrong.append(f"There is no cluster or store called {rng.text(h)[:60]}: its column was left out")
        codes = {rng.text(c) for r in rows for c in (r[0], r[2]) if rng.text(c)}
        items = {r["name"].casefold(): r for r in by_names(lambda b: door.rows("Item", ["name", "variant_of"], [["name", "in", b]]), codes)}
        for r in by_names(lambda b: door.rows("Item", ["name", "variant_of", "item_name"], [["item_name", "in", b], ["variant_of", "is", "not set"]]), {c for c in codes if c.casefold() not in items}):
            k = rng.text(r["item_name"]).casefold()
            items[k] = {} if k in items else r               # two items of one name: neither is meant until she says which
        change, doc, put = rng.text(body.get("change")), {}, []
        cells = self.cells_of(door, seen, {i["name"] for i in items.values() if i}, change)
        mine = {(x["item"], "" if x.get("store") else x.get("cluster") or "", x.get("store") or ""): x["name"] for x in door.rows(rng.LINE, LINE, [["range_change", "=", change]]) if not x.get("color")} if change else {}
        starting = {"starting_range": 1, "reason": ALREADY_SELL} if body.get("starting") else {}      # her sheet is what the stores sell already
        hues = {(x["item"], x.get("cluster") or "", x.get("store") or "") for x in door.rows(rng.LINE, LINE, [["range_change", "=", change]]) if x.get("color") and x["does"] == rng.ADD} if change else set()
        by_color = lambda x: (x["item"], "" if x["store"] else x["cluster"], x["store"]) in hues or bool(not x["store"] and ((x["item"], x["cluster"]) in cells.coming or cells.colors(x["item"], x["cluster"])))      # noqa: E731 — in this change, in a colleague's, or in the range
        got = grid.pasted([[r[0], [r[1][k] if k < len(r[1]) else "" for k in keep], *r[2:]] for r in rows], heads, items, cells, seen.site.today, mine, seen.site.dates)
        if twice := [x for x in got["put"] if x["does"] == rng.ADD and by_color(x)]:      # the style whole beside its colors is one shoe planned twice
            names = {i["name"]: i.get("item_name") or i["name"] for i in by_names(lambda b: door.rows("Item", ["name", "item_name"], [["name", "in", b]]), {x["item"] for x in twice})}
            got["put"] = [x for x in got["put"] if x not in twice]
            got["wrong"] += [f"{names.get(x['item'], x['item'])} at {x['store'] or x['cluster']} is planned color by color: its colors stand as they are. To add the whole style too, press its cell" for x in twice]
        if got["put"] or got["drop"]:
            doc = self.draft(door, seen, body, f"Starting range: {rng.text(body.get('group'))}" if starting else f"{rng.text(body.get('group')) or 'Range'}, {rng.said(seen.site.today)}", **starting)
            change = doc["name"]
            put = self.write_lines(door, change, got["put"], self.figured(seen, body, doc, [(x["item"], x["cluster"]) for x in got["put"] if x["does"] == rng.ADD and not x["store"]]) if got["put"] and rng.num(doc.get("starting_range")) else {})
            self.drop_lines(door, change, got["drop"])
        return {"change": change, "title": doc.get("change_title") or "", "put": put, "taken_off": len(got["drop"]), "same": got["same"] - len(got["drop"]), "wrong": wrong + got["wrong"]}

    def page_start(self, door, seen: Seen, body: dict) -> dict:
        """The starting range, at most PUT_MAX lines a call, each with the figures the planner saw: the sales are not read again. An
        answer that was lost is asked for again, and finds the draft it made."""
        group, title = seen.group(body), f"Starting range: {rng.text(body.get('group'))}"
        put = [(rng.text(x[0]), rng.text(x[1])) for x in body.get("put") or [] if isinstance(x, list) and len(x) == 2][:PUT_MAX]
        if any(c not in seen.clusters for _i, c in put):
            refuse("Pick clusters whose stores you may plan.")
        if not rng.text(body.get("change")):
            lost = door.rows(rng.CHANGE, ["name"], [["change_title", "=", title[:140]], ["asked_by", "=", seen.user], ["workflow_state", "=", rng.DRAFT], ["asked", "=", 0], ["starting_range", "=", 1]], order_by="modified desc", limit=1)
            body = {**body, "change": lost[0]["name"]} if lost else body
        doc = self.draft(door, seen, body, title, starting_range=1, reason=ALREADY_SELL)
        have = {(x["item"], x.get("cluster")): x["name"] for x in door.rows(rng.LINE, ["name", "item", "color", "cluster"], [["range_change", "=", doc["name"]]]) if not x.get("color")}      # a color's line is hers
        if body.get("first"):                                # the suggestion was corrected since the answer that was lost
            self.drop_lines(door, doc["name"], [n for k, n in have.items() if k not in put][:DROP_MAX])
        more = self.figured(seen, body, doc, put)
        door.insert_many([{"doctype": rng.LINE, "range_change": doc["name"], "does": rng.ADD, "item": i, "cluster": c, "from_date": seen.site.today.isoformat(), **more[(i, c)]} for i, c in put if (i, c) not in have])
        return {"change": doc["name"], "made": len(put)}

    def page_check(self, door, seen: Seen, body: dict) -> dict:
        """What the approver will read, for the planner before she sends it: worked out as the send works it out, from the sales her page has read where it has them all. ``ready`` 0: a line must be put right first."""
        name, site = rng.text(body.get("change")), seen.site
        doc = seen.may_change(name)
        if doc.get("workflow_state") != rng.DRAFT or rng.num(doc.get("asked")):
            refuse("This change was sent meanwhile. It is under Range change, on Planning.")
        doc, every = {**doc, **seen.dates(body)}, self.lines(door, name)
        items, out = site.items(self.named(site, every)), {"ready": 1, "look": [], "totals": "", "first": "", "starts_on": None, "stops_on": None, "budget": [], "reason": rng.text(doc.get("reason")), "later": ""}
        wrong = self.wrong(doc, every, items, site) if every else ["It has no lines yet."]
        if wrong or (too_many := self.too_many(doc, every, items, site)):
            return {**out, "ready": 0, "look": wrong[:50] or [too_many]}

        def as_read(stores: set, codes: set, first, last) -> dict | None:
            period, (top, under) = seen.period(body, doc), self.whole(door, seen, site, every)
            if period[1:] != (first, last) or top not in seen.under(seen.group(body)):
                return None                                  # items of more than the group on the screen: the report itself is run
            if seen.readings(seen.group(body), period, stores, figures=False)["told"]["left"]:
                return None                                  # read before today: the send reads them anew, and may find another figure
            got = self.reports(seen, site, seen.group(body), period, stores, codes, under)
            return got if set(got) == stores else None
        try:
            lines, _typed, _first, _last, _report, _held, plan, first_, options = self.reckoned(door, site, doc, every, items, time.monotonic() + SEND_S, page=as_read)
        except Late:
            return {**out, "later": "It is too much to work out while you wait. What needs a look will stand on the change once it is sent."}
        except Wrong as e:
            return {**out, "ready": 0, "look": e.lines[:50]}
        drafts = first_.change(plan) if first_ else {"first_orders": "", "to_draft": 0}
        buys = self.bought_by(plan, first_, site, items, {x["item"] for x in lines})[0] if drafts["to_draft"] else {}
        days = rng.first_days(plan)
        try:
            budget = self.page_beside(door, seen, {"change": name, "buys": [x for xs in buys.values() for x in xs]})["said"] if buys else []
        except TenantError as e:                             # a budget never holds a change up
            print(json.dumps({"budget_not_read": e.code or 0}), flush=True)
            budget = ["What is open to buy could not be read just now. The change says it once it is sent."]
        look = [re.sub(r"(type a share beside (?:it|them))", r"\1 on Buy", w) for w in rng.worst_first(self.to_look_at(doc, lines, items, plan, options))]
        return {**out, "look": list(dict.fromkeys(look)), "totals": rng.totals(lines, site.clusters, options), "first": drafts["first_orders"],
                "starts_on": days[rng.JOIN], "stops_on": days[rng.LEAVE], "budget": budget}

    def page_send(self, door, seen: Seen, body: dict) -> dict:
        name, title = rng.text(body.get("change")), rng.text(body.get("title"))
        doc = seen.may_change(name)
        if doc.get("workflow_state") == rng.DRAFT and not rng.num(doc.get("asked")):      # compared with the days on the screen: its own, unless she picked others
            door.update(rng.CHANGE, name, {**({"change_title": title[:140]} if title else {}), **({"reason": rng.text(body["reason"])[:WORD_MAX]} if isinstance(body.get("reason"), str) else {}), **seen.dates(body)})
        said, level = self.send(door, name, seen.user, SEND_S)
        after = door.doc(rng.CHANGE, name)
        return {"said": said, "level": level, "sent": int(after.get("workflow_state") != rng.DRAFT or bool(rng.num(after.get("asked")))), "waits": int(after.get("workflow_state") != rng.DRAFT), "look": rng.text(after.get("needs_look")).split("\n") if after.get("needs_look") else [],
                "totals": after.get("totals") or "", "starts_on": after.get("starts_on"), "stops_on": after.get("stops_on"), "how_ordered": after.get("how_ordered") or "", "first": after.get("first_orders") or "", "budget": rng.text(after.get("against_budget")).split("\n") if after.get("against_budget") else []}

    @staticmethod
    def old_readings(door, site: Site, end: float) -> int:
        """Readings nobody opened again go: they are read anew in a minute."""
        old = door.rows(rng.READING, ["name"], [["read_at", "<", (site.today - datetime.timedelta(days=KEEP_READING_DAYS)).isoformat()]], limit=100)
        for r in old:
            door.delete(rng.READING, r["name"])
        return len(old)


def i_in(item: str, book: rng.Book, clusters: list) -> bool:
    return any(k[0] == item and k[2] in clusters for k in book.lines)


def bare(store: str) -> str:
    """A store as people call it: iVendNext puts the company's letters after a warehouse's name (Asheville - WXC)."""
    return re.sub(r" - [^-]+$", "", store)


def day_of(v):
    d = rng.day(v)
    return d.isoformat() if d else None


def line_out(x: dict) -> dict:
    return {**{k: x.get(k) or "" for k in ("name", "item", "item_name", "color", "cluster", "store", "does", "similar_item")}, **{k: str(x.get(k) or "")[:10] for k in ("from_date", "stop_on", "last_day")}, "moved": int(rng.num(x.get("moved"))), "first": int(buy.asks(x)), "shared": int(buy.by_share(x))}


class Seen:
    """What one person may see of one retailer, read for one call."""

    def __init__(self, door, now: float, user: str):
        self.door, self.user, self.now = door, user, now
        self.site, fences, groups = together([lambda: Site(door, now), lambda: door.rows("User Permission", ["allow", "for_value", "applicable_for", "hide_descendants"], [["user", "=", user], ["allow", "in", ["Warehouse", "Company"]]]),
                                              lambda: door.rows("Item Group", ["name", "lft", "rgt"], [])])
        self.groups = {g["name"]: g for g in groups}
        self.only = self._fence(fences)                      # None: no limit
        stores = self.site.stores
        self.selling = sorted(s for s, w in stores.items() if rng.num(w.get("custom_is_retail_store")) and (self.only is None or s in self.only))
        self.clusters = sorted(c for c, ss in self.site.clusters.items() if ss and (self.only is None or ss <= self.only))
        self.item_rows, self.sizes, self.kept, self.drafts = [], {}, set(), set()

    def _fence(self, rows: list) -> set | None:
        """The stores this person is kept to, by the site's own user permissions on stores and on companies, read as the site reads
        them: a group stands for what is under it, unless its row hides that; None: all."""
        about, stores, out = [r for r in rows if not r.get("applicable_for") or r["applicable_for"] in ("Warehouse", rng.NOTICE, rng.RANGE)], self.site.stores, None

        def named(kind: str) -> tuple[set, list]:
            mine = [r for r in about if r["allow"] == kind]
            open_ = {r["for_value"] for r in mine if not rng.num(r.get("hide_descendants"))}
            return {r["for_value"] for r in mine}, [t for t in by_names(lambda b: self.door.rows(kind, ["name", "lft", "rgt"], [["name", "in", b]]), open_) if t.get("lft")]

        def under(w: dict, trees: list) -> bool:
            return any(t["lft"] <= (w.get("lft") or 0) and (w.get("rgt") or 0) <= t["rgt"] for t in trees)
        names, trees = named("Warehouse")
        if names:
            out = {s for s, w in stores.items() if s in names or under(w, trees)}
        names, trees = named("Company")
        if names:
            firms = names | ({c["name"] for c in self.door.rows("Company", ["name", "lft", "rgt"], []) if under(c, trees)} if trees else set())
            mine = {s for s, w in stores.items() if w.get("company") in firms}
            out = mine if out is None else out & mine
        return out

    def elsewhere(self) -> str:
        """Where a person who may not plan any whole cluster is sent; blank where there is one, or no limit."""
        return "" if self.only is None or self.clusters else YOURS_ELSEWHERE if self.selling else NO_STORE

    def theirs(self, lines: list) -> bool:
        """Every line of a change is about stores this person may see."""
        return self.only is None or all((x["store"] in self.selling) if x.get("store") else x.get("cluster") in self.clusters for x in lines)

    def may_change(self, name: str) -> dict:
        """The change a call names, for somebody who may see all of it."""
        doc = self.door.doc(rng.CHANGE, name)
        if self.only is not None and not self.theirs(self.door.rows(rng.LINE, ["store", "cluster"], [["range_change", "=", name]])):
            refuse(NOT_ALL_YOURS)
        return doc

    def options(self, clusters: list, mine: list) -> dict:
        """{cluster: what its heading says of its options}, for those whose planner set a number."""
        return {c: rng.options_said(*got) for c, got in self.site.options(mine, clusters).items()} if any(self.site.most.get(c) for c in clusters) else {}

    def clock(self) -> str:
        return datetime.datetime.fromtimestamp(self.now, self.site.zone).strftime("%Y-%m-%d %H:%M:%S")

    # ---- what a call names ----

    def group(self, body: dict) -> str:
        g = rng.text(body.get("group"))
        if g not in self.groups:
            refuse("Pick an item group.")
        return g

    def named_clusters(self, body: dict) -> list:
        got = [c for c in body.get("clusters") or [] if c in self.clusters][:CLUSTERS_MAX]
        if not got:
            raise Answer(state="refused", why=self.elsewhere() or "Pick a cluster.")
        return got

    @staticmethod
    def dates(body: dict) -> dict:
        """The days a change is compared with: those picked on the page, or none, which is the last 90 at the day it is sent."""
        first, last = rng.day(body.get("from")), rng.day(body.get("to"))
        return {"sales_from": first.isoformat() if first and last else None, "sales_to": last.isoformat() if first and last else None}

    def period(self, body: dict, change: dict | None = None) -> tuple:
        """(its name, the first day, the last day) of the sales looked at: the days picked on the page, else those of the change it is
        on, else the report's own 90."""
        yesterday = self.site.today - datetime.timedelta(days=1)
        first, last = rng.day(body.get("from")), rng.day(body.get("to"))
        if not (first and last) and not body.get("picked"):
            first, last = rng.day((change or {}).get("sales_from")), rng.day((change or {}).get("sales_to"))
        if first and last and first <= yesterday:
            last = max(first, min(last, yesterday))
            return f"{first.isoformat()} to {last.isoformat()}", first, last
        return f"the last {rng.DAYS} days", yesterday - datetime.timedelta(days=rng.DAYS - 1), yesterday

    @staticmethod
    def dated(period: tuple) -> dict:
        return {"days": int(" to " in period[0]), "from": period[1].isoformat(), "to": period[2].isoformat()}

    # ---- reads ----

    def under(self, group: str) -> list:
        g = self.groups[group]
        return [x["name"] for x in self.groups.values() if g["lft"] <= x["lft"] and x["rgt"] <= g["rgt"]]

    def styles(self, group: str) -> list:
        """The styles and single items of a category; their sizes are kept beside them."""
        names = batches(self.under(group))
        tops, off, sizes = together([lambda: [r for b in names for r in self.door.rows("Item", ITEM, [["item_group", "in", b], ["variant_of", "is", "not set"], ["disabled", "=", 0]], limit=ROWS_MAX + 1)],
                                     lambda: [r for b in names for r in self.door.rows("Item", ITEM, [["item_group", "in", b], ["variant_of", "is", "not set"], ["disabled", "=", 1]])],
                                     lambda: [r for b in names for r in self.door.rows("Item", ITEM, [["item_group", "in", b], ["variant_of", "is", "set"]])]])
        if len(tops) > ROWS_MAX:
            refuse(f"{group} holds more than {ROWS_MAX:,} items. Pick one of the item groups under it.")
        tops += off
        self.item_rows, self.sizes, self.kept = tops + sizes, {}, set()
        for r in sizes:
            self.sizes.setdefault(r["variant_of"], []).append(r["name"])
            if self.live(r) and rng.num(r.get("is_stock_item")):
                self.kept.add(r["variant_of"])               # a style one of whose sizes may still be ordered
        return [r for r in tops if rng.num(r.get("is_stock_item")) or rng.num(r.get("has_variants"))]

    def orderable(self, row: dict) -> bool:
        return row["name"] in self.kept if rng.num(row.get("has_variants")) else self.live(row) and bool(rng.num(row.get("is_stock_item")))

    def live(self, row: dict) -> bool:
        end = rng.day(row.get("end_of_life"))
        return not rng.num(row.get("disabled")) and not (end and end <= self.site.today)

    def lines_of(self, group: str) -> list:
        return [r for b in batches(self.under(group)) for r in self.door.rows(rng.RANGE, RANGE, [["item_group", "in", b]])]

    def reading_rows(self, group: str, period: tuple, stores, fields: list) -> list:
        return by_names(lambda b: self.door.rows(rng.READING, fields, [["item_group", "=", group], ["compared", "=", period[0]], ["store", "in", b]]), stores)

    @staticmethod
    def refuse(why: str):
        refuse(why)

    def readings(self, group: str, period: tuple, stores, figures: bool = True) -> dict:
        """The stores' figures as they were last read, still packed; and for the page when the oldest of them was, how many were not read
        today (``left``) and how many were never read for these days (``unread``). ``figures``: they are wanted too."""
        got = self.reading_rows(group, period, stores, ["store", "read_at", *(["figures"] if figures else [])])
        return {"figs": {r["store"]: r.get("figures") for r in got}, "told": {"read_at": min((r["read_at"] for r in got), default=""), "left": len(stores) - sum(r["read_at"] >= self.site.today.isoformat() for r in got),
                                                                              "unread": len(stores) - len(got)}}

    def held_at(self, store: str) -> dict:
        """{item: (in stock, on order, what that stock is worth)} at one store, what it asked for counted as on its way."""
        return {b["item_code"]: (rng.num(b.get("actual_qty")), rng.num(b.get("ordered_qty")) + rng.num(b.get("indented_qty")), rng.num(b.get("stock_value"))) for b in
                self.door.rows("Bin", ["item_code", "actual_qty", "ordered_qty", "indented_qty", "stock_value"], [["warehouse", "=", store]])}

    def work(self, body: dict, items=None) -> tuple[dict, list, str]:
        """(the changes not carried into the range yet, their lines, the draft the page is on: the one it names, else this
        person's last)."""
        changes = {c["name"]: c for c in self.door.rows(rng.CHANGE, CHANGE, [["approved_on", "is", "not set"], ["canceled_on", "is", "not set"]], order_by="modified desc") if grid.is_open(c)}
        # by the items or by the changes, never both in one address: a site refuses a line over 4,094 bytes
        what, names = ("range_change", changes) if items is None else ("item", items)
        lines = [r for r in by_names(lambda b: self.door.rows(rng.LINE, LINE, [[what, "in", b]], order_by="creation asc"), names) if r["range_change"] in changes] if changes else []
        by: dict = {}
        for r in lines:
            by.setdefault(r["range_change"], []).append(r)
        self.drafts = {n for n, c in changes.items() if c["workflow_state"] == rng.DRAFT and (items is not None or self.theirs(by.get(n, [])))}      # those this person may go on with
        drafts = [n for n in changes if n in self.drafts and not rng.num(changes[n].get("asked"))]
        named = rng.text(body.get("change"))
        mine = named if named in drafts else "" if body.get("new") else next((n for n in drafts if changes[n].get("asked_by") == self.user), "")
        return changes, lines, mine
