#!/usr/bin/env python3
"""S26 — keep a derived price list in step with its source. Python 3.9+, standard library only.

    DPL_KEY=… DPL_SECRET=… python3 sync.py run --base https://shop.example --state state/dpl.sqlite --watch 15

Each pass (``Service.work``), in order:

  RULES     — read every PP DPL Rule; refuse (and report) a rule that cannot run: a bad number, two currencies, a step
              or floor finer than the rule's decimal places, two rules on one target list, a loop of lists (``prices.usable``).
  FEED      — every Item Price event (``tools/feed_client``, the door by default): the row is read again, and the item is
              worked out again on each list the row touches (``settle``).
  ITEMS     — every item saved since the last pass is worked out again (``moved``): an item may have moved to another item
              group. The feed registration follows Item Price only, and an update may not add a record type to it, so
              this is one small read a pass of the items' own *modified*, with the read right the app already has.
  BACKFILL  — a rule that is new, or whose numbers or item groups changed, has every source price worked out again, in pages,
              the page cursor saved after each page: a crash resumes where it stopped, and nothing is written twice. Then,
              when the set of rules changed, the prices the service made earlier are read once, for those no rule makes now.
  SAYS      — each rule's *What the service says*, written when its words change.

  RECONCILE — a nightly, read-only report: what a full pass would write, by name. It changes nothing.

ONE ITEM ON ONE LIST (``settle``) is the unit of all that work. The item's rule is the rule of its nearest item group
(``prices.pick``); that rule's source prices of the item, each once, are matched with the rows the service made on the
target list: first the row made from the same source row, whichever rule made it, then the service's own row that already
starts on the same day (the site refuses two prices of one item that start on one day), then a row nothing makes any more.
A row the service made that no source price asks for now:
  * its source price was deleted: it ends yesterday, never deleted (history points at it);
  * no rule makes it any more (the item moved to a group with no rule; its rule was switched off, deleted or given other
    lists): it ends when the item has another price on that list for the same days, else it stays, so the till is never
    left with no price, and the rule that made it names it.

A target row the service made carries ``PP-DPL <rule> <source row>`` in its note (the stamp). A row without a stamp is a
person's price, and so is a stamped row last changed by anyone but the service: both are held, never overwritten, and
named on the rule. The service's own writes make no event for it (the feed's contract), so it carries a change down a
chain of lists (A → B → C) itself. One price the site refuses never stops a pass: it is named on the rule.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "feed_client"))
import feed_client as F  # noqa: E402
import prices as P  # noqa: E402

RULE = "PP DPL Rule"


def use_prefix(prefix: str):
    """The record type and the stamp for a copy under another prefix (the App library's is IVENDNEXT DPL): its rule list
    is ``<prefix> Rule`` and the prices it makes carry ``<PREFIX-WITH-DASHES> <rule> <source row>``."""
    global RULE
    RULE = f"{prefix} Rule"
    P.STAMP = prefix.replace(" ", "-")


FIELDS = ["name", "item_code", "uom", "price_list", "price_list_rate", "valid_from", "valid_upto", "note",
          "customer", "supplier", "batch_no", "packing_unit", "modified_by"]
PAGE = 200
ADDRESS = 3600            # a customer's site refuses a request line over 4,094 bytes: a list of names is cut to fit
OVERLAP = _dt.timedelta(minutes=10)     # an item saved in a long import carries the time it was saved, not committed
FAR = "9999-12-31"
GENERAL = [["customer", "is", "not set"], ["supplier", "is", "not set"], ["batch_no", "is", "not set"]]


class Shop:
    """The shop over the record API (and one wrapper call, who am I). Nothing here computes a price."""

    def __init__(self, api: F.Api):
        self.api = api

    @staticmethod
    def _q(dt, name=None):
        p = "/api/resource/" + urllib.parse.quote(dt)
        return p if name is None else f"{p}/{urllib.parse.quote(name, safe='')}"

    @staticmethod
    def _params(filters, fields, order_by="name asc", limit=0):
        return {"filters": json.dumps(filters), "fields": json.dumps(fields), "order_by": order_by, "limit_page_length": limit}

    def _list(self, dt, filters, fields, order_by="name asc", limit=0):
        return self.api.call("GET", self._q(dt), self._params(filters, fields, order_by, limit)).get("data", [])

    def _in(self, dt, field, values, filters, fields) -> list[dict]:
        """The rows whose ``field`` is one of ``values``: as many reads as it takes to keep each address short enough."""
        base = len(self._q(dt)) + len(urllib.parse.urlencode(self._params([*filters, [field, "in", []]], fields)))
        return [r for part in _chunks(sorted(set(values)), ADDRESS - base)
                for r in self._list(dt, [*filters, [field, "in", part]], fields)]

    def me(self) -> str:
        return self.api.call("POST", "/api/method/ivendnext_mpos.api.v1.get_logged_user").get("message") or ""

    def rules(self) -> list[dict]:
        return self._list(RULE, [], ["name", "enabled", "source_price_list", "target_price_list", "factor", "offset",
                                     "rounding_step", "rounding", "floor", "decimal_places", "item_group", "service_note"])

    def lists(self) -> dict[str, str]:
        """Each price list's currency."""
        return {r["name"]: r["currency"] for r in self._list("Price List", [], ["name", "currency"])}

    def price(self, name: str) -> dict | None:
        try:
            return self.api.call("GET", self._q("Item Price", name)).get("data")
        except F.FeedError as e:
            if str(e).startswith("404"):
                return None
            raise

    def rows(self, price_list: str, after: str = "", limit: int = 0) -> list[dict]:
        """The general price rows of a list (no customer, supplier or batch), by name: all of them, or a page."""
        f = [["price_list", "=", price_list], *GENERAL] + ([["name", ">", after]] if after else [])
        return [r for r in self._list("Item Price", f, FIELDS, limit=limit) if P.general(r)]

    def rows_for(self, price_list: str, items) -> list[dict]:
        """The general rows of a list for some items."""
        return [r for r in self._in("Item Price", "item_code", items, [["price_list", "=", price_list], *GENERAL], FIELDS)
                if P.general(r)]

    def by_name(self, names) -> dict[str, dict]:
        """Some price rows, by name; the ones for everyone (a row given a customer, supplier or batch is no source)."""
        return {r["name"]: r for r in self._in("Item Price", "name", names, [], FIELDS) if P.general(r)}

    def made_from(self, source_row: str) -> list[dict]:
        """The rows made from one source row: their note is a stamp ending in that row's name."""
        rows = self._list("Item Price", [["note", "like", f"{P.STAMP} % {source_row}"]], FIELDS)
        return [r for r in rows if P.stamp_source(r.get("note")) == source_row]

    def made(self, me: str, after: str = "", limit: int = 0) -> list[dict]:
        """The rows the service made and nobody changed since, on any list, by name: a page."""
        f = [["note", "like", f"{P.STAMP} %"], ["modified_by", "=", me]] + ([["name", ">", after]] if after else [])
        return self._list("Item Price", f, FIELDS, limit=limit)

    def groups(self) -> dict[str, str]:
        """Each item group's parent group (0.3.0)."""
        return {r["name"]: r.get("parent_item_group") or "" for r in self._list("Item Group", [], ["name", "parent_item_group"])}

    def item_groups(self, items) -> dict[str, str]:
        """Each item's group (0.3.0)."""
        return {r["name"]: r.get("item_group") or "" for r in self._in("Item", "name", items, [], ["name", "item_group"])}

    def newest_item(self) -> str:
        """When an item was last saved, by the site's own clock."""
        got = self._list("Item", [], ["modified"], order_by="modified desc", limit=1)
        return got[0]["modified"] if got else "2000-01-01 00:00:00"

    def items_since(self, when: str) -> list[dict]:
        """The items saved since then, oldest first, each with its group."""
        return self._list("Item", [["modified", ">", when]], ["name", "item_group", "modified"], order_by="modified asc")

    def say(self, rule: str, words: str):
        """The rule's own *What the service says* (0.3.0): why it does not run, or what it kept."""
        self.api.call("PUT", self._q(RULE, rule), body={"service_note": words})

    def insert(self, doc: dict) -> dict:
        return self.api.call("POST", self._q("Item Price"), body={"doctype": "Item Price", **doc})["data"]

    def update(self, name: str, fields: dict) -> dict:
        return self.api.call("PUT", self._q("Item Price", name), body=fields)["data"]


def _chunks(values: list[str], size: int):
    """``values`` cut so each part, as the address carries it, stays under ``size`` bytes."""
    part, n = [], 0
    for v in values:
        w = len(urllib.parse.quote_plus(json.dumps(v))) + 4          # the comma and the space after it
        if part and n + w > size:
            yield part
            part, n = [], 0
        part.append(v)
        n += w
    if part:
        yield part


def refused(e: F.FeedError) -> bool:
    """True when the site refused what was sent (a check of its own), not when it could not take the call."""
    return str(e)[:3] in ("409", "417")


def report() -> dict:
    return {"written": 0, "unchanged": 0, "ended": [], "held": [], "raised": [], "refused": []}


def _day(v) -> str:
    return str(v or "")[:10]


def _plus(day: str, days: int) -> str:
    return str(_dt.date.fromisoformat(day) + _dt.timedelta(days=days))


class Service:
    def __init__(self, shop, db, today: _dt.date | None = None, seconds: float | None = None):
        self.shop, self.db = shop, db
        self.today = str(today or _dt.date.today())
        self.stop_at = time.monotonic() + seconds if seconds else None
        for table in ("backfill (rule text primary key, fingerprint text, after text, done integer)",     # the rules worked out
                      "pages (lists text primary key, fingerprint text, after text)",                  # how far a list's pages got
                      "facts (list text, item text, row text, rule text, kind text, until text)",   # what the rules' notes say
                      "said (rule text primary key, words text)",
                      "saved (item text primary key, modified text)", "place (what text primary key, value text)"):
            db.execute(f"create table if not exists {table}")
        db.execute("create index if not exists facts_item on facts (list, item)")
        db.execute("create index if not exists facts_row on facts (row)")
        self.rules: dict[str, P.Rule] = {}
        self.refused: list[dict] = []
        self.parents: dict[str, str] = {}
        self.group_of: dict[str, str] = {}
        self._facts: list[tuple] = []
        self._read: set[str] | None = None       # the rows read since the last page of events came
        self.dry: list[dict] | None = None       # reconcile: the writes it would make, in place of making them

    def load(self):
        self.raw = self.shop.rules()
        self.rules, self.refused = P.usable(self.raw, self.shop.lists())
        self.targets = {r.get("target_price_list") for r in self.raw}
        self.me = self.shop.me()
        self.group_of = {}                    # an item's group is read again each pass: an item may move group
        off = {r["rule"] for r in self.refused}
        self.stopped = [P.Rule(r) for r in self.raw if r["name"] in off]
        self.parents = self.shop.groups() if any(r.group for r in [*self.rules.values(), *self.stopped]) else {}
        self.covers: dict[str, list[str]] = {}       # the item groups each rule prices, where its list has rules by group
        for target in {r.target for r in [*self.rules.values(), *self.stopped] if r.group}:
            for g in sorted(self.parents):
                rule = self._pick(target, g)
                if rule:
                    self.covers.setdefault(rule.name, []).append(g)

    def late(self) -> bool:
        """True when this retailer's share of the pass is used up: what is left waits for the next pass."""
        return self.stop_at is not None and time.monotonic() > self.stop_at

    # ---------- the rules of one target list, and the one that prices an item there
    def _writers(self, target: str) -> list[P.Rule]:
        return [r for r in self.rules.values() if r.target == target]

    def _groups(self, items):
        """Read the groups of the items not read yet this pass (only when a rule names a group)."""
        new = [i for i in set(items) if i not in self.group_of] if self.parents else []
        if new:
            self.group_of.update({i: "" for i in new})
            self.group_of.update(self.shop.item_groups(new))

    def _pick(self, target: str, group: str | None) -> P.Rule | None:
        """The rule of the nearest item group on a target list: one that cannot run counts too, so a slip in one group's rule
        never hands the whole group to a wider rule."""
        return P.pick([r for r in self.stopped if r.target == target] + self._writers(target), P.lineage(group, self.parents))

    def _rule_for(self, target: str, item: str) -> P.Rule | None:
        """The rule that prices an item on a target list, or none; one that cannot run is given as it is (``_runs``)."""
        return self._pick(target, self.group_of.get(item))

    def _runs(self, rule: P.Rule | None) -> bool:
        return rule is None or self.rules.get(rule.name) is rule

    def _covers(self, rule: P.Rule) -> str:
        """The item groups a rule prices, in short: a group moved in the tree, merged, or given a rule of its own changes it."""
        return hashlib.sha256(json.dumps(self.covers.get(rule.name)).encode()).hexdigest()[:16]

    # ---------- whose row is it, and is it selling
    def _ours(self, row: dict) -> bool:
        """A row the service made and nobody changed since."""
        return bool(P.stamp_source(row.get("note"))) and row.get("modified_by") == self.me

    def _over(self, row: dict) -> bool:
        return bool(row.get("valid_upto")) and _day(row["valid_upto"]) < self.today

    @staticmethod
    def _why(row: dict) -> str:
        return ("made by another rule, or by a rule since deleted" if P.stamp_source(row.get("note"))
                else "a price at the target that the service did not make")

    # ---------- some items on one target list: the unit of all the work
    def settle(self, target: str, items, rep: dict, made=(), depth: int = 0):
        """Work out some items' prices on one target list again and put its rows right; then the lists worked out from it.
        ``made``: rows made from a source row that now names another item (found by their stamp)."""
        items = sorted(set(items))
        if not items or depth > len(self.rules) + 1:
            return
        self._groups(items)
        rule_of = {i: self._rule_for(target, i) for i in items}
        items = [i for i in items if self._runs(rule_of[i])]        # an item whose rule cannot run now keeps what it has
        if not items:
            return
        srcs = []
        for lst in sorted({r.source for r in rule_of.values() if r}):
            srcs += self.shop.rows_for(lst, [i for i in items if rule_of[i] and rule_of[i].source == lst])
        single = {(s["item_code"], s["uom"]) for s in srcs if not s.get("packing_unit") and not self._over(s)}
        srcs = [s for s in srcs if not s.get("packing_unit") or (s["item_code"], s["uom"]) not in single]     # a pack's cost only
        srcs.sort(key=lambda s: (_day(s.get("valid_from")), -int(s.get("packing_unit") or 0), s["name"]))      # where it is alone
        rows = {r["name"]: r for r in [*self.shop.rows_for(target, items), *made] if r["price_list"] == target and P.general(r)}
        ours = {P.stamp_source(r["note"]): r for r in rows.values() if self._ours(r)}
        wanted = {s["name"] for s in srcs}
        theirs: dict[tuple, list] = {}              # a person's prices for the single unit, by item and unit
        for r in rows.values():
            if not self._ours(r) and not r.get("packing_unit"):
                theirs.setdefault((r["item_code"], r["uom"]), []).append(r)
        facts = self._facts = []

        jobs, idle, taken = [], {}, {}              # the prices to write; our rows that sell nothing now, and which must end
        for s in reversed(srcs):                    # the newest cost first: it has the first word on each day
            rule, own, hand = rule_of[s["item_code"]], ours.get(s["name"]), theirs.get((s["item_code"], s["uom"]), [])
            at = taken.setdefault((s["item_code"], s["uom"]), {})
            start = _day(own.get("valid_from")) if own and not s.get("valid_from") else self._start(s, hand, at)
            now = next((r for r in hand if not self._over(r) and (_day(r.get("valid_from")) <= self.today or not start)), None)
            if now and not self._over(s):
                self._hold(rep, target, rule, s, now)
            for r in hand:
                if r is not now and not self._over(r):          # kept in mind, not said: deleting it moves ours too, and from
                    since = _day(r.get("valid_from"))               # the day it starts it is named
                    self._fact(target, s["item_code"], r["name"], rule.name, "near", _plus(since, -1) if since > self.today else None)
            if start and start <= (_day(s.get("valid_upto")) or FAR):
                jobs.append([s, rule, own, start])
                at.setdefault(start, _day(s.get("valid_upto")))
            elif own:                               # under a price of theirs that started later ours may stay, else it would win
                idle[own["name"]] = bool(start) or any(_day(h.get("valid_from")) < _day(own.get("valid_from")) for h in hand)
        jobs.reverse()
        used = {j[2]["name"] for j in jobs if j[2]}
        for job in jobs:                            # then a row of ours that starts that day, then one nothing makes now
            s, rule, own, start = job
            if own or self._over(s):
                continue
            free = [r for r in rows.values() if self._ours(r) and r["name"] not in used and (r["item_code"], r["uom"]) == (s["item_code"], s["uom"])]
            free = [r for r in free if _day(r.get("valid_from")) == start] or \
                   [r for r in free if start <= self.today and not self._over(r) and r["name"] not in idle]
            if free:
                job[2] = max(free, key=lambda r: _day(r.get("valid_from")))
                used.add(job[2]["name"])
        for name, ends in idle.items():
            if name not in used:
                used.add(name)
                if ends and not self._over(rows[name]):
                    self._end(target, rows[name], P.stamp_rule(rows[name]["note"]), rows, rep, "a person's price, or a newer cost's, sells on its days")
        jobs = [j for j in jobs if j[2] or not self._over(j[0])]
        while jobs:                                 # again while it helps: one row may hold the day another moves to
            left = []
            for j in jobs:
                name = self._put(target, *j, rows, rep)
                used.add(name) if name else left.append(j)
            if len(left) == len(jobs):
                break
            jobs = left

        for name in used & set(rows):               # ours too: deleted by hand, it is written again
            if not self._over(rows[name]):
                self._fact(target, rows[name]["item_code"], name, "", "near")
        spare = [r for r in rows.values() if self._ours(r) and r["name"] not in used and r["item_code"] in items]
        standing = self.shop.by_name({P.stamp_source(r["note"]) for r in spare}) if spare else {}
        for r in sorted(spare, key=lambda r: (_day(r.get("valid_from")), r["name"])):
            self._spare(target, r, rule_of[r["item_code"]], standing.get(P.stamp_source(r["note"])), rows, used, rep)
        for job in jobs:                            # once more, now that a row nothing makes may have given up the day
            s, rule = job[:2]
            if not self._put(target, *job, rows, rep):
                self._fact(target, s["item_code"], s["name"], rule.name, "old" if self._sells(rows, s) else "none", self.today)    # tried again tomorrow
                rep["refused"].append({"rule": rule.name, "item": s["item_code"], "uom": s["uom"], "list": target})
        for lst in sorted({r.target for r in self.rules.values() if r.source == target}):
            self.settle(lst, items, rep, depth=depth + 1)      # our own writes make no event: carry them down the chain
        if self.dry is None:                        # last, when every price is written: a pass cut short finds the old facts again
            self.db.execute("savepoint facts")
            self.db.executemany("delete from facts where list=? and item=?", [(target, i) for i in items])
            self.db.executemany("insert into facts values (?,?,?,?,?,?)", facts)
            self.db.execute("release facts")

    def _start(self, s: dict, hand: list[dict], taken: dict[str, str]) -> str:
        """The day the target price starts: its source's own day; or, when a person's price (``hand``) with an end date sells on
        that day, the day after it ends, so the site changes over at its own midnight; or, when a newer cost's price starts on
        that day already (``taken``: start -> end), the day after that one ends. '' when theirs, or the newer one, has no end, and
        ours would never sell. A price that starts later wins on its own days (the site takes the newest start)."""
        start = _day(s.get("valid_from")) or self.today
        if any(not r.get("valid_upto") and _day(r.get("valid_from")) <= max(self.today, start) for r in hand):
            return ""
        spans = {(_day(r.get("valid_from")), _day(r.get("valid_upto"))) for r in hand}
        while True:
            ends = [upto for since, upto in spans if since <= start <= (upto or FAR)] + ([taken[start]] if start in taken else [])
            if not ends:
                return start
            if not all(ends):
                return ""
            start = _plus(max(ends), 1)

    def _put(self, target: str, s: dict, rule: P.Rule, own: dict | None, start: str, rows: dict, rep: dict) -> str:
        """Write one price, or leave it when it is right: its row's name, or '' when the site refused it."""
        rate, raised = P.derive(s["price_list_rate"], rule)
        want = {"item_code": s["item_code"], "uom": s["uom"], "price_list_rate": str(rate), "valid_from": start,
                "valid_upto": s.get("valid_upto") or None, "note": P.stamp(rule.name, s["name"])}
        off = [k for k, v in want.items() if (P.D(own[k]) != rate if k == "price_list_rate" else str(own.get(k) or "") != str(v or ""))] \
            if own else ["row"]
        name = own["name"] if own else "a new row"
        if not off:
            rep["unchanged"] += 1
        elif self.dry is not None:
            what = next(w for k, w in (("row", "no target price"), ("item_code", "item or unit differs from its source"),
                                       ("uom", "item or unit differs from its source"), ("price_list_rate", "price differs"),
                                       ("valid_upto", "end date differs"), ("note", "made by another rule"),
                                       ("valid_from", "start day differs")) if k in off)
            self.dry.append({"rule": rule.name, "item": s["item_code"], "uom": s["uom"], "source_row": s["name"], "what": what,
                             "want": str(rate), **({"row": own["name"], "have": str(P.D(own["price_list_rate"]))} if own else {})})
        else:
            try:
                row = self.shop.update(own["name"], want) if own else self.shop.insert({"price_list": target, **want})
            except F.FeedError as e:
                if refused(e):
                    return ""
                raise
            name = row["name"]
            rows[name] = row
            rep["written"] += 1
        if raised:
            rep["raised"].append({"rule": rule.name, "item": s["item_code"], "uom": s["uom"], "list": target, "rate": str(rate),
                                  "why": "below the floor: raised to the floor"})
        return name

    # ---------- a row of ours that no source price asks for now
    def _spare(self, target: str, r: dict, rule: P.Rule | None, source: dict | None, rows: dict, used: set, rep: dict):
        maker = P.stamp_rule(r["note"])
        if source is None:                          # its source price was deleted, or is for one customer now
            if not self._over(r):
                self._end(target, r, maker, rows, rep, "its source is gone, and it still sells")
            return
        if self._over(r) and self._over(source):
            return
        same = [o for o in rows.values() if (o["item_code"], o["uom"]) == (r["item_code"], r["uom"]) and o["name"] != r["name"]]
        if not self._over(r) and not self._covered(r, same, used):      # never leave the till with no price for the item
            self._fact(target, r["item_code"], r["name"], maker, "last")
        elif (self._over(r) or self._end(target, r, maker, rows, rep, "no rule makes it now, and the item has another price")) \
                and not any(o["name"] in used for o in same):           # its new rule's price took its place: nothing to say
            now = self._sells(rows, r)              # the note follows that other price: it may be deleted
            self._fact(target, r["item_code"], now or r["name"], maker, "ended" if now else "bare")

    def _covered(self, r: dict, same: list[dict], used: set) -> bool:
        """True when the item has another price on the list, in the same unit, once ``r`` is gone: the price its rule makes
        now, or a person's for every day ``r`` would sell. Another row that nothing makes any more is no cover."""
        since, until = max(self.today, _day(r.get("valid_from"))), _day(r.get("valid_upto")) or FAR
        return any(not o.get("packing_unit") and _day(o.get("valid_from")) <= since
                   and (_day(o.get("valid_upto")) or FAR) >= (since if o["name"] in used else until)
                   and (o["name"] in used or not self._ours(o)) for o in same)

    def _sells(self, rows: dict, like: dict) -> str:
        """The row the item sells at on the list today, in the unit of ``like`` (the newest start), or ''."""
        live = [r for r in rows.values() if (r["item_code"], r["uom"]) == (like["item_code"], like["uom"]) and not r.get("packing_unit")
                and _day(r.get("valid_from")) <= self.today and not self._over(r)]
        return max(live, key=lambda r: _day(r.get("valid_from")))["name"] if live else ""

    def _end(self, target: str, r: dict, maker: str, rows: dict, rep: dict, why: str) -> bool:
        """End a row of ours yesterday (never delete it). One that starts later moves its start back too, to a day no other
        price of the item starts on."""
        end = _plus(self.today, -1)
        fields = {"valid_upto": end}
        if _day(r.get("valid_from")) > end:
            taken = {_day(o.get("valid_from")) for o in rows.values() if (o["item_code"], o["uom"]) == (r["item_code"], r["uom"])}
            start = end
            while start in taken:
                start = _plus(start, -1)
            fields["valid_from"] = start
        if self.dry is not None:
            self.dry.append({"rule": maker, "row": r["name"], "item": r["item_code"], "what": why})
            return True
        try:
            rows[r["name"]] = self.shop.update(r["name"], fields)
        except F.FeedError as e:
            if not refused(e):
                raise
            self._fact(target, r["item_code"], r["name"], maker, "old", self.today)
            rep["refused"].append({"rule": maker, "item": r["item_code"], "uom": r["uom"], "list": target})
            return False
        rep["ended"].append(r["name"])
        return True

    # ---------- what the rules' notes will say: one row a fact, by list and item, put again each time the item is settled
    def _fact(self, target: str, item: str, row: str, rule: str, kind: str, until: str | None = None):
        self._facts.append((target, item, row, rule, kind, until))

    def _hold(self, rep: dict, target: str, rule: P.Rule, s: dict, row: dict):
        why = "changed by a person since the service wrote it" if P.stamp_source(row.get("note")) == s["name"] else self._why(row)
        rep["held"].append({"rule": rule.name, "item": s["item_code"], "uom": s["uom"], "list": target, "row": row["name"], "why": why})
        self._fact(target, s["item_code"], row["name"], rule.name, "held", _day(row.get("valid_upto")) or None)

    # ---------- the feed: every Item Price event, read again (one change writes several events; each is cheap)
    def handler(self, ev: dict, _db):
        if ev["doc_type"] != "Item Price":
            return None
        rep = report()
        name = ev["doc_name"]
        if self._read is not None and name in self._read:       # one save writes several events: read the row once for them all
            return None
        row = self.shop.price(name)
        made = self.shop.made_from(name)
        work: dict[str, set] = {}
        for lst, item in [(r["price_list"], r["item_code"]) for r in made] + \
                list(self.db.execute("select list, item from facts where row=?", (name,))):     # a price a note names
            work.setdefault(lst, set()).add(item)
        if row is not None and P.general(row):
            for lst in {r.target for r in self.rules.values() if r.source == row["price_list"]} | \
                    ({row["price_list"]} & self.targets):
                work.setdefault(lst, set()).add(row["item_code"])
        for lst in sorted(work):
            self.settle(lst, work[lst], rep, made=made)
        if any(rep[k] for k in ("written", "ended", "held", "raised", "refused")):
            print(json.dumps({"event": ev["event"], "row": name, **rep}), flush=True)
        if self._read is not None:
            self._read.add(name)
        return rep

    # ---------- the items saved since the last pass: each may have moved to another item group
    def moved(self, rep: dict):
        """Every item saved since, whether its group changed or not: another copy of the service may have seen the group it
        had in between. An item already worked out for that save is not worked out again."""
        lists = sorted({r.target for r in self.rules.values() if r.group})
        if not lists:
            self.db.execute("delete from place where what='items'")
            return
        got = self.db.execute("select value from place where what='items'").fetchone()
        if got is None:                         # a new copy, or the first rule by item group: the backfill reads every item
            self.db.execute("insert into place values ('items', ?)", (self.shop.newest_item(),))
            return
        rows = self.shop.items_since(self._before(got[0]))
        done = dict(self.db.execute("select item, modified from saved"))
        todo = [r for r in rows if done.get(r["name"]) != r["modified"]]
        self.group_of.update({r["name"]: r.get("item_group") or "" for r in todo})
        for n in range(0, len(todo), PAGE):
            if self.late():
                rep["more"] = True
                return
            part = todo[n:n + PAGE]
            for lst in lists:
                self.settle(lst, [r["name"] for r in part], rep)
            self.db.executemany("insert or replace into saved values (?,?)", [(r["name"], r["modified"]) for r in part])
        if rows:
            self.db.execute("update place set value=? where what='items'", (rows[-1]["modified"],))
            self.db.execute("delete from saved where modified<=?", (self._before(rows[-1]["modified"]),))

    @staticmethod
    def _before(when: str) -> str:
        return str(_dt.datetime.fromisoformat(when) - OVERLAP)

    def expired(self, rep: dict):
        """A person's price that a note names has ended, or a price was refused on an earlier day: the item is worked out again."""
        due: dict[str, list] = {}
        for lst, item in self.db.execute("select distinct list, item from facts where until<?", (self.today,)):
            due.setdefault(lst, []).append(item)
        for lst, items in due.items():
            for n in range(0, len(items), PAGE):
                if not self.late():
                    self.settle(lst, items[n:n + PAGE], rep)

    # ---------- a new or changed rule: every source price again, in pages, resumable
    def _at(self, rule: str, fp: str) -> str | None:
        """Where a backfill goes on: '' from the start, a row's name after it, None when it is done."""
        got = self.db.execute("select fingerprint, after, done from backfill where rule=?", (rule,)).fetchone()
        return "" if not got or got[0] != fp else None if got[2] else got[1]

    def _mark(self, rule: str, fp: str, after: str, done: int):
        self.db.execute("insert or replace into backfill values (?,?,?,?)", (rule, fp, after, done))

    def backfill(self, only: str | None = None, rep: dict | None = None) -> dict:
        rep = report() if rep is None else rep
        if only is None:      # a rule switched off or refused forgets its backfill, so it is worked out again when it is back
            off = f"not in ({','.join('?' * len(self.rules))})"
            self.db.execute(f"delete from backfill where rule<>'' and rule {off}", tuple(self.rules))
            self.db.execute(f"delete from facts where kind='held' and rule {off}", tuple(self.rules))
        prints = {r.name: r.fingerprint() + "|" + self._covers(r) for r in self.rules.values()}
        new: dict[tuple, list] = {}           # the rules to work out, by their two lists: a list's pages are read once for all
        for r in self.rules.values():
            if only in (None, r.name) and self._at(r.name, prints[r.name]) is not None:
                new.setdefault((r.source, r.target), []).append(r.name)
        for (source, target), names in new.items():
            lists, fp = json.dumps([source, target]), json.dumps([[n, prints[n]] for n in names])
            got = self.db.execute("select after from pages where lists=? and fingerprint=?", (lists, fp)).fetchone()
            after = got[0] if got else ""
            if not after:
                self.db.executemany("delete from facts where kind='held' and rule=?", [(n,) for n in names])
            while True:
                if self.late():
                    rep["more"] = True
                    return rep
                page = self.shop.rows(source, after=after, limit=PAGE)
                if not page:
                    break
                items = {r["item_code"] for r in page}
                self._groups(items)
                self.settle(target, [i for i in items if getattr(self._rule_for(target, i), "name", None) in names], rep)
                after = page[-1]["name"]
                self.db.execute("insert or replace into pages values (?,?,?)", (lists, fp, after))
            self.db.execute("delete from pages where lists=?", (lists,))
            for n in names:
                self._mark(n, prints[n], "", 1)
            rep.setdefault("worked", []).extend(names)
        if only is None:
            self._made_before(rep)
        return rep

    def _made_before(self, rep: dict):
        """When the set of rules changed: every price the service made, once, for those their rule does not make now."""
        fp = json.dumps(sorted([r.name, r.source, r.target, self._covers(r)] for r in self.rules.values()))
        after = self._at("", fp)
        while after is not None:
            if self.late():
                rep["more"] = True
                return
            page = self.shop.made(self.me, after=after, limit=PAGE)
            self._groups([r["item_code"] for r in page])
            sources = self.shop.by_name({P.stamp_source(r["note"]) for r in page if P.stamp_source(r["note"])}) if page else {}
            work: dict[str, set] = {}
            for r in page:
                rule, src = self._rule_for(r["price_list"], r["item_code"]), sources.get(P.stamp_source(r["note"]))
                right = rule and (self._over(r) or src and P.stamp_rule(r["note"]) == rule.name
                                  and (src["price_list"], src["item_code"]) == (rule.source, r["item_code"]))
                if not right and P.general(r):
                    work.setdefault(r["price_list"], set()).add(r["item_code"])
            for lst in sorted(work):
                self.settle(lst, work[lst], rep)
            after = page[-1]["name"] if page else None
            self._mark("", fp, after or "", int(after is None))

    # ---------- what each rule says on the retailer's own screen (0.3.0)
    WORDS = (("held", "Kept as set by hand (to hand an item to this rule from tomorrow, set today as that price's Valid Up To)"),
             ("last", "No rule gives these a new price now, and the last one stays on sale until you change it"),
             ("ended", "Ended, as no rule gives these a price now and the list has another one for them"),
             ("bare", "No price on the list now, as no rule gives these one"),
             ("none", "No price on the list, as the site refused it (correct the item or set a price; the app tries again tomorrow)"),
             ("old", "Still at the earlier price, as the site refused the new one (the app tries again tomorrow)"))

    def say(self) -> int:
        """Each rule's *What the service says*: why it does not run, or that it was worked out over its whole list; then the
        items whose price it kept, left or ended, or could not write (ten names at most, and how many more)."""
        swept = self.db.execute("select 1 from backfill where rule='' and done=1").fetchone()
        why, n = {r["rule"]: r["why"] for r in self.refused}, 0
        for r in self.raw:
            name, note = r["name"], r.get("service_note") or ""
            facts, tail = {}, ""
            for kind, lst, item in self.db.execute("select distinct kind, list, item from facts where rule=? and kind<>'near' order by list, item", (name,)):
                facts.setdefault((kind, lst), []).append(item)
            for (kind, lst), got in sorted(facts.items(), key=lambda f: ([k for k, _ in self.WORDS].index(f[0][0]), f[0][1])):
                tail += f" {dict(self.WORDS)[kind]}{'' if lst == r.get('target_price_list') else f', on {lst}'}: " \
                        f"{', '.join(got[:10])}{f' and {len(got) - 10} more' if len(got) > 10 else ''}."
            last = self.db.execute("select words from said where rule=?", (name,)).fetchone()
            if name in why:
                first, tail = f"Not running: {why[name]}.", ""
            elif name in self.rules:
                first = "Running: worked out over the whole list."
                if not swept or not self.db.execute("select 1 from backfill where rule=? and done=1", (name,)).fetchone():
                    if note.startswith("Running"):          # still being worked out: it keeps its words until that is done
                        continue
                    first, tail = "Running.", ""
            elif swept and (tail or last or note):          # one with nothing to say is left alone: someone is filling it in
                first = "Switched off."
            else:
                continue
            words = first + tail
            if words != note:
                if last and last[0] == words and note.startswith(first):
                    continue                                # two copies of the service never write over each other's names
                try:
                    self.shop.say(name, words)
                except F.FeedError as e:
                    if not refused(e):
                        raise
                    continue
                n += 1
            self.db.execute("insert or replace into said values (?,?)", (name, words))
        return n

    # ---------- one pass, the same for one retailer (``main``) and for many (``service/app.py``)
    def work(self, feed, store) -> dict:
        """The rules, the feed first (a price changed now never waits for a backfill), the items, then any backfill."""
        self.load()
        rep, events, self._read = report(), feed.events, set()

        def in_time(limit=100, page=None):          # a cost file of thousands keeps no other retailer waiting past its share
            self._read = set()
            return ([], None, 0) if self.late() else events(limit, page)
        feed.events = in_time
        out = {"refused": len(self.refused), "feed": F.poll(feed, store, self.handler)}
        self._read = None
        self.expired(rep)
        self.moved(rep)
        out["backfill"] = self.backfill(rep=rep)
        out["said"] = self.say()
        return out

    # ---------- the nightly report: read-only, by name
    def reconcile(self) -> dict:
        """What a full pass would write, and every person's price it would leave alone. It writes nothing."""
        self.dry, rep = [], report()
        try:
            for target in sorted({r.target for r in self.rules.values()}):
                rows = self.shop.rows(target)
                items = {r["item_code"] for r in rows} | {s["item_code"] for r in self._writers(target) for s in self.shop.rows(r.source)}
                items = sorted(items)
                self._groups(items)
                for n in range(0, len(items), PAGE):
                    self.settle(target, items[n:n + PAGE], rep, depth=len(self.rules) + 1)     # each list once: no chain
                named = {h["row"] for h in rep["held"]}
                for r in rows:
                    if not self._ours(r) and not self._over(r) and r["name"] not in named:
                        src = P.stamp_source(r.get("note"))
                        rep["held"].append({"row": r["name"], "item": r["item_code"], "list": target, "why":
                                            "its source is gone, but a person changed it: left as it is"
                                            if src and self.shop.price(src) is None else self._why(r)})
            diffs = self.dry
        finally:
            self.dry = None
        return {"rules": sorted(self.rules), "refused": self.refused, "differences": diffs, "held": rep["held"],
                "clean": not diffs and not self.refused}


def main(argv=None):
    p = argparse.ArgumentParser(description="S26 — keep a derived price list in step with its source")
    p.add_argument("command", choices=("run", "backfill", "reconcile", "status"))
    p.add_argument("--base", required=True)
    p.add_argument("--state", default="state/dpl.sqlite")
    p.add_argument("--transport", choices=("door", "engine"), default="door")
    p.add_argument("--app", help="the feed registration's name (engine transport only)")
    p.add_argument("--rule", help="backfill: this rule only, from the start")
    p.add_argument("--watch", type=float, help="run: repeat every N seconds")
    a = p.parse_args(argv)
    key, secret = os.environ.get("DPL_KEY"), os.environ.get("DPL_SECRET")
    if not key or not secret:
        sys.exit("set DPL_KEY and DPL_SECRET in the environment")
    api, store = F.Api(a.base, key, secret), F.Store(a.state)
    svc = Service(Shop(api), store.db)
    feed = F.DoorFeed(api) if a.transport == "door" else F.EngineFeed(api, a.app)
    while True:
        if a.command == "run":
            print(json.dumps(svc.work(feed, store)), flush=True)
            if not a.watch:
                return
            time.sleep(a.watch)
            svc = Service(Shop(api), store.db)          # the day may have changed
            continue
        svc.load()
        if a.command == "reconcile":
            print(json.dumps(svc.reconcile()))
        elif a.command == "status":
            print(json.dumps({"rules": sorted(svc.rules), "refused": svc.refused, "backlog": feed.backlog(),
                              "backfills": svc.db.execute("select rule, done from backfill where rule<>''").fetchall()}))
        else:
            if a.rule:
                svc.db.execute("delete from backfill where rule=?", (a.rule,))
            print(json.dumps({"refused": svc.refused, "backfill": svc.backfill(a.rule), "said": svc.say()}), flush=True)
        return


if __name__ == "__main__":
    try:
        main()
    except (F.FeedError, RuntimeError) as e:
        sys.exit(f"DPL_ERROR {e}")
