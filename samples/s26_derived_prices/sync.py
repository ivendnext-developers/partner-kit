#!/usr/bin/env python3
"""S26 — keep a derived price list in step with its source. Python 3.9+, standard library only.

    DPL_KEY=… DPL_SECRET=… python3 sync.py run --base https://shop.example --state state/dpl.sqlite --watch 15

Each pass, in order:

  RULES     — read every PP DPL Rule; refuse (and report) a rule that cannot run: a bad number, two currencies, a step
              or floor finer than the rule's decimal places, two rules on one target list, a loop of lists (``prices.usable``).
  BACKFILL  — a rule that is new, or whose numbers changed, has every source price worked out again, in pages, the
              page cursor saved after each page: a crash resumes where it stopped, and nothing is written twice.
  FEED      — every Item Price event (``tools/feed_client``, the door by default): the row is read again; a source
              row gives its target row; a row gone gives its made rows an end date (never deleted).

  RECONCILE — a nightly, read-only report: every target price against its source, by name. It changes nothing.

ITEM GROUPS (0.3.0) — a rule may name an item group; one target list may then have one rule per group, and each item
takes the rule of its nearest group (``prices.pick``). A row another rule of the same list made is taken over when the
item's rule changes (the item moved group, or a group rule was added).

PAGES (0.3.0) — a backfill reads a source page, then the target's rows for that page's items and stamps in one read each,
not two reads a row, so a chain's whole list is worked out again in a few hundred reads (the hosted form does this after
a restart).

A target row the service made carries ``PP-DPL <rule> <source row>`` in its note (the stamp). It is found by that stamp
before every write, so a replayed event writes nothing new. A row at the target without this rule's stamp is a
person's price, and so is a stamped row last changed by anyone but the service: both are held, never overwritten, and
listed. The service's own writes make no event for it (the feed's contract), so it carries a change down a chain of
lists (A → B → C) itself.
"""

from __future__ import annotations

import argparse
import datetime as _dt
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
          "customer", "supplier", "batch_no", "modified_by"]
PAGE = 200
CHUNK_BYTES = 2000        # an ``in`` list is cut by its length in bytes, so the request line stays well under 4 KB
GENERAL = [["customer", "is", "not set"], ["supplier", "is", "not set"], ["batch_no", "is", "not set"]]


class Shop:
    """The shop over the record API (and one wrapper call, who am I). Nothing here computes a price."""

    def __init__(self, api: F.Api):
        self.api = api

    @staticmethod
    def _q(dt, name=None):
        p = "/api/resource/" + urllib.parse.quote(dt)
        return p if name is None else f"{p}/{urllib.parse.quote(name, safe='')}"

    def _list(self, dt, filters, fields, order_by="name asc", limit=0):
        return self.api.call("GET", self._q(dt), {"filters": json.dumps(filters), "fields": json.dumps(fields),
                                                  "order_by": order_by, "limit_page_length": limit}).get("data", [])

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

    def rows(self, price_list: str, item: str | None = None, uom: str | None = None, after: str = "", limit: int = 0) -> list[dict]:
        """The general price rows of a list (no customer, supplier or batch), by name; one item and unit, or a page."""
        f = [["price_list", "=", price_list], *GENERAL]
        if item is not None:
            f += [["item_code", "=", item], ["uom", "=", uom]]
        if after:
            f.append(["name", ">", after])
        return [r for r in self._list("Item Price", f, FIELDS, limit=limit) if P.general(r)]

    def say(self, rule: str, words: str):
        """The rule's own *What the service says* (0.3.0): why it does not run, or what it kept."""
        self.api.call("PUT", self._q(RULE, rule), body={"service_note": words})

    def groups(self) -> dict[str, str]:
        """Each item group's parent group (0.3.0)."""
        return {r["name"]: r.get("parent_item_group") or "" for r in self._list("Item Group", [], ["name", "parent_item_group"])}

    def item_groups(self, items) -> dict[str, str]:
        """Each item's group (0.3.0), read in chunks."""
        out = {}
        for part in _chunks(sorted(set(items))):
            out.update({r["name"]: r.get("item_group") or "" for r in self._list("Item", [["name", "in", part]], ["name", "item_group"])})
        return out

    def rows_for(self, price_list: str, items, notes) -> list[dict]:
        """A page's worth at once (0.3.0): the general rows of a list for some items, and the rows carrying some stamps."""
        out = {}
        for part in _chunks(sorted(set(items))):
            out.update({r["name"]: r for r in self._list("Item Price", [["price_list", "=", price_list], ["item_code", "in", part]], FIELDS)})
        for part in _chunks(sorted(set(notes))):
            out.update({r["name"]: r for r in self._list("Item Price", [["price_list", "=", price_list], ["note", "in", part]], FIELDS)})
        return list(out.values())

    def stamped(self, price_list: str, stamp: str) -> list[dict]:
        """The rows of a list carrying one stamp, whatever their item and unit."""
        return self._list("Item Price", [["price_list", "=", price_list], ["note", "=", stamp]], FIELDS)

    def made_from(self, source_row: str) -> list[dict]:
        """The rows made from one source row: their note is a stamp ending in that row's name."""
        return self._list("Item Price", [["note", "like", f"{P.STAMP} % {source_row}"]], FIELDS)

    def insert(self, doc: dict) -> dict:
        return self.api.call("POST", self._q("Item Price"), body={"doctype": "Item Price", **doc})["data"]

    def update(self, name: str, fields: dict) -> dict:
        return self.api.call("PUT", self._q("Item Price", name), body=fields)["data"]


def _chunks(values: list[str]):
    """``values`` cut so each part's text stays under CHUNK_BYTES (S62's CHUNK_BYTES, kit run 26)."""
    part, size = [], 0
    for v in values:
        n = len(v.encode()) + 4
        if part and size + n > CHUNK_BYTES:
            yield part
            part, size = [], 0
        part.append(v)
        size += n
    if part:
        yield part


def report() -> dict:
    return {"written": 0, "unchanged": 0, "ended": [], "held": [], "raised": []}


def _day(v) -> str:
    return str(v or "")[:10]


class Service:
    def __init__(self, shop, db, today: _dt.date | None = None):
        self.shop, self.db, self.today = shop, db, today
        db.execute("create table if not exists backfill (rule text primary key, fingerprint text, after text, done integer)")
        self.rules: dict[str, P.Rule] = {}
        self.refused: list[dict] = []
        self.parents: dict[str, str] = {}
        self.group_of: dict[str, str] = {}
        self._page: dict[str, dict] = {}      # a target list's rows for the backfill page being worked, by list

    def load(self):
        raw = self.shop.rules()
        self.rules, self.refused = P.usable(raw, self.shop.lists())
        self.notes = {r["name"]: r.get("service_note") or "" for r in raw}
        self.me = self.shop.me()
        self.group_of = {}                    # an item's group is read again each pass: an item may move group
        self.parents = self.shop.groups() if any(r.group for r in self.rules.values()) else {}

    # ---------- the rules of one target list, and the one that prices an item there
    def _writers(self, target: str) -> list[P.Rule]:
        return [r for r in self.rules.values() if r.target == target]

    def _group(self, item: str) -> str:
        if item not in self.group_of:
            self.group_of.update(self.shop.item_groups([item]))
        return self.group_of.get(item) or ""

    def _prices(self, rule: P.Rule, item: str) -> bool:
        """True when ``rule`` is the rule that prices ``item`` on its target list."""
        writers = self._writers(rule.target)
        if len(writers) == 1 and not rule.group:
            return True
        return P.pick(writers, P.lineage(self._group(item), self.parents)) is rule

    # ---------- the target's rows: from the page read at once when there is one, else one read
    def _rows(self, target: str, item: str, uom: str) -> list[dict]:
        page = self._page.get(target)
        if page and item in page["items"]:
            return [dict(r) for r in page["rows"].values() if (r["item_code"], r["uom"]) == (item, uom) and P.general(r)]
        return self.shop.rows(target, item, uom)

    def _stamped(self, target: str, stamp: str) -> list[dict]:
        page = self._page.get(target)
        if page:        # the page holds the rows of its items and its rule's stamps: another rule's stamp on one of its
            return [dict(r) for r in page["rows"].values() if r.get("note") == stamp]    # items is among them, no read
        return self.shop.stamped(target, stamp)

    def _wrote(self, target: str, row: dict):
        page = self._page.get(target)
        if page:
            page["rows"][row["name"]] = dict(row)

    def _read_page(self, rule: P.Rule, page: list[dict]):
        """Before a backfill page: each target's rows for the page's items and stamps, and the items' groups, at once."""
        self._page = {}
        if not hasattr(self.shop, "rows_for"):
            return
        items = {r["item_code"] for r in page}
        if self.parents:
            self.group_of.update(self.shop.item_groups(items))
        for target in {r.target for r in self.rules.values() if r.source == rule.source}:
            notes = {P.stamp(rule.name, s["name"]) for s in page}
            self._page[target] = {"items": items, "notes": notes,
                                  "rows": {r["name"]: r for r in self.shop.rows_for(target, items, notes)}}

    def _yesterday(self) -> str:
        return str((self.today or _dt.date.today()) - _dt.timedelta(days=1))

    def _theirs(self, rows: list[dict], rule: P.Rule) -> list[dict]:
        """A person's prices: rows still selling (no end date, or one from today on) without the stamp of a rule that
        writes this list (this rule, or another item group's rule of the same list)."""
        today = str(self.today or _dt.date.today())
        names = [w.name for w in self._writers(rule.target)] or [rule.name]
        return [r for r in rows if not any(P.stamped_by(r.get("note"), n) for n in names) and not self._orphan(r, names)
                and (not r.get("valid_upto") or _day(r["valid_upto"]) >= today)]

    def _orphan(self, row: dict, names: list[str]) -> bool:
        """A row a rule since switched off or deleted made, which nobody changed after the service: the service's own,
        taken over by the rule that prices the item now (never held as a person's price)."""
        return ((row.get("note") or "").startswith(P.STAMP + " ") and row.get("modified_by") == self.me
                and not any(P.stamped_by(row.get("note"), n) for n in names))

    @staticmethod
    def _why(row: dict) -> str:
        return ("made by another rule, or by a rule since deleted" if (row.get("note") or "").startswith(P.STAMP + " ")
                else "a price at the target that the service did not make")

    # ---------- a source row gives its target rows, and on down the chain
    def on_row(self, src: dict, rep: dict, only: str | None = None, depth: int = 0):
        if depth > len(self.rules) or not P.general(src):
            return
        for rule in [r for r in self.rules.values() if r.source == src["price_list"] and only in (None, r.name)]:
            if not self._prices(rule, src["item_code"]):      # another item group's rule of that list prices this item
                continue
            rate, raised = P.derive(src["price_list_rate"], rule)
            st = P.stamp(rule.name, src["name"])
            what = {"rule": rule.name, "item": src["item_code"], "uom": src["uom"], "list": rule.target}
            theirs = self._theirs(self._rows(rule.target, src["item_code"], src["uom"]), rule)
            if theirs:
                rep["held"].append({**what, "row": theirs[0]["name"], "why": self._why(theirs[0])})
                continue
            mine = []                                          # by its stamp: found even when the source's item or unit
            for w in [rule] + [w for w in self._writers(rule.target) if w is not rule]:   # changed; another group's rule's
                mine = self._stamped(rule.target, P.stamp(w.name, src["name"]))         # row is taken over
                if mine:
                    break
            if not mine:                                       # a row a removed rule made for this item: taken over too
                names = [w.name for w in self._writers(rule.target)]
                mine = [r for r in self._rows(rule.target, src["item_code"], src["uom"]) if self._orphan(r, names)]
            want = {"item_code": src["item_code"], "uom": src["uom"], "price_list_rate": str(rate),
                    "valid_upto": src.get("valid_upto") or None, "note": st}
            if src.get("valid_from"):
                want["valid_from"] = src["valid_from"]
            if mine and mine[0].get("modified_by") != self.me:
                rep["held"].append({**what, "row": mine[0]["name"], "why": "changed by a person since the service wrote it"})
                continue
            if mine and P.D(mine[0]["price_list_rate"]) == rate and all(str(mine[0].get(k) or "") == str(v or "")
                                                                        for k, v in want.items() if k != "price_list_rate"):
                row = mine[0]
                rep["unchanged"] += 1
            elif mine:
                row = self.shop.update(mine[0]["name"], want)
                rep["written"] += 1
            else:
                row = self.shop.insert({"price_list": rule.target, **want})
                rep["written"] += 1
            self._wrote(rule.target, row)
            if raised:
                rep["raised"].append({**what, "rate": str(rate), "why": "below the floor: raised to the floor"})
            self.on_row(row, rep, depth=depth + 1)       # our own write makes no event: carry it down the chain

    # ---------- a source row deleted: the rows made from it stop selling (never deleted: history points at them)
    def on_gone(self, source_row: str, rep: dict):
        y = self._yesterday()
        for row in self.shop.made_from(source_row):
            if row.get("valid_upto") and _day(row["valid_upto"]) <= y:
                continue
            if row.get("modified_by") != self.me:
                rep["held"].append({"row": row["name"], "why": "its source is gone, but a person changed it: left as it is"})
                continue
            fields = {"valid_upto": y}
            if row.get("valid_from") and _day(row["valid_from"]) > y:
                fields["valid_from"] = y
            row = self.shop.update(row["name"], fields)
            rep["ended"].append(row["name"])
            self.on_row(row, rep, depth=1)               # the end date goes down the chain too

    def handler(self, ev: dict, _db):
        """The feed handler: every Item Price event, read again (one change writes several events; each is cheap)."""
        if ev["doc_type"] != "Item Price":
            return
        rep = report()
        row = self.shop.price(ev["doc_name"])
        if row is None or not P.general(row):          # deleted, or now for one customer, supplier or batch: no longer a source
            self.on_gone(ev["doc_name"], rep)
        else:
            self.on_row(row, rep)
        if rep["written"] or rep["ended"] or rep["held"] or rep["raised"]:
            print(json.dumps({"event": ev["event"], "row": ev["doc_name"], **rep}), flush=True)

    # ---------- a new or changed rule: every source price again, in pages, resumable
    def backfill(self, only: str | None = None) -> dict:
        rep = report()
        if only is None:      # a rule switched off or refused forgets its backfill, so it is worked out again when it is back
            self.db.execute(f"delete from backfill where rule not in ({','.join('?' * len(self.rules))})", tuple(self.rules))
        for rule in [r for r in self.rules.values() if only in (None, r.name)]:
            got = self.db.execute("select fingerprint, after, done from backfill where rule=?", (rule.name,)).fetchone()
            fp = rule.fingerprint()
            if got and got[0] == fp and got[2] and not only:
                continue
            after = got[1] if got and got[0] == fp and not got[2] else ""
            while True:
                page = self.shop.rows(rule.source, after=after, limit=PAGE)
                if not page:
                    break
                self._read_page(rule, page)
                try:
                    for src in page:
                        self.on_row(src, rep, only=rule.name)
                finally:
                    self._page = {}
                after = page[-1]["name"]
                self.db.execute("insert into backfill values (?,?,?,0) on conflict(rule) do update set "
                                "fingerprint=excluded.fingerprint, after=excluded.after, done=0", (rule.name, fp, after))
            self.db.execute("insert into backfill values (?,?,'',1) on conflict(rule) do update set "
                            "fingerprint=excluded.fingerprint, after='', done=1", (rule.name, fp))
            rep.setdefault("worked", []).append(rule.name)
        return rep

    # ---------- what each rule says on the retailer's own screen (0.3.0)
    def say(self, rep: dict) -> int:
        """Each rule's *What the service says*: a refused rule says why it does not run; a rule worked out over its whole
        list this pass says so and names the prices it kept as set by hand. Written only when the words change."""
        if not hasattr(self.shop, "say"):
            return 0
        by_rule = {}
        for h in rep.get("held") or []:
            by_rule.setdefault(h.get("rule"), []).append(h.get("item") or h.get("row"))
        words = {r["rule"]: f"Not running: {r['why']}." for r in self.refused}
        for name, rule in self.rules.items():
            if name in rep.get("worked", ()):
                kept = sorted({k for k in by_rule.get(name, []) if k})
                words[name] = "Running: worked out over the whole list." + (
                    f" Kept as set by hand: {', '.join(kept[:10])}{f' and {len(kept) - 10} more' if len(kept) > 10 else ''}."
                    if kept else "")
            elif rule.note.startswith("Not running") or not rule.note:
                words[name] = "Running."
        changed = [n for n, w in words.items() if self.notes.get(n, w) != w]
        for n in changed:
            self.shop.say(n, words[n])
        return len(changed)

    # ---------- the nightly report: read-only, by name
    def reconcile(self) -> dict:
        diffs, held = [], []
        today = str(self.today or _dt.date.today())
        if self.parents and hasattr(self.shop, "item_groups"):   # every source item's group at once, not one read each
            self.group_of.update(self.shop.item_groups({s["item_code"] for r in self.rules.values()
                                                        for s in self.shop.rows(r.source)}))
        for rule in self.rules.values():
            srcs, tgts = self.shop.rows(rule.source), self.shop.rows(rule.target)
            srcs = [s for s in srcs if self._prices(rule, s["item_code"])]
            mine = {r["note"]: r for r in tgts if P.stamped_by(r.get("note"), rule.name)}
            them = self._theirs(tgts, rule)
            theirs = {(r["item_code"], r["uom"]) for r in them}
            held += [{"rule": rule.name, "row": r["name"], "item": r["item_code"], "why": self._why(r)} for r in them]
            for s in srcs:
                if (s["item_code"], s["uom"]) in theirs:
                    continue
                want, _ = P.derive(s["price_list_rate"], rule)
                row = mine.get(P.stamp(rule.name, s["name"]))
                at = {"rule": rule.name, "item": s["item_code"], "uom": s["uom"], "source_row": s["name"]}
                if row is None:
                    diffs.append({**at, "what": "no target price", "want": str(want)})
                elif row.get("modified_by") != self.me:
                    held.append({**at, "row": row["name"], "why": "changed by a person since the service wrote it"})
                elif (row["item_code"], row["uom"]) != (s["item_code"], s["uom"]):
                    diffs.append({**at, "row": row["name"], "what": "item or unit differs from its source"})
                elif P.D(row["price_list_rate"]) != want:
                    diffs.append({**at, "row": row["name"], "what": "price differs", "have": str(P.D(row["price_list_rate"])), "want": str(want)})
                elif _day(row.get("valid_upto")) != _day(s.get("valid_upto")):
                    diffs.append({**at, "row": row["name"], "what": "end date differs"})
            names = {s["name"] for s in srcs}
            for note, row in mine.items():
                if note.split(" ")[-1] in names or (row.get("valid_upto") and _day(row["valid_upto"]) < today):
                    continue
                if row.get("modified_by") != self.me:
                    held.append({"rule": rule.name, "row": row["name"], "item": row["item_code"],
                                 "why": "its source is gone, but a person changed it: left as it is"})
                else:
                    diffs.append({"rule": rule.name, "row": row["name"], "item": row["item_code"],
                                  "what": "its source is gone, and it still sells"})
        return {"rules": sorted(self.rules), "refused": self.refused, "differences": diffs, "held": held,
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
        svc.load()
        if a.command == "reconcile":
            print(json.dumps(svc.reconcile()))
            return
        if a.command == "status":
            print(json.dumps({"rules": sorted(svc.rules), "refused": svc.refused, "backlog": feed.backlog(),
                              "backfills": svc.db.execute("select rule, done from backfill").fetchall()}))
            return
        if a.command == "backfill" and a.rule:
            svc.db.execute("delete from backfill where rule=?", (a.rule,))
        out = {"refused": svc.refused, "backfill": svc.backfill(a.rule)}
        out["said"] = svc.say(out["backfill"])
        if a.command == "run":
            out["feed"] = F.poll(feed, store, svc.handler)
        print(json.dumps(out), flush=True)
        if not (a.watch and a.command == "run"):
            return
        time.sleep(a.watch)


if __name__ == "__main__":
    try:
        main()
    except (F.FeedError, RuntimeError) as e:
        sys.exit(f"DPL_ERROR {e}")
