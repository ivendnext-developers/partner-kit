"""S72 — the price files' part of the hourly pass: what it reads, and the one record it writes for each store and kind
(``pricefiles`` holds the rules). A retailer with no store that asks for a file, or on a version with no such record, costs two
small reads an hour.

    open()      the stores that ask for a file, and their records (made once, empty)
    small()     every scale file, whole, from each store's own till; then each label file's changes since it was last written
    mornings()  each label file made anew, once a day: the store whose file is oldest first

Each store is one save of one record, so a file is whole or untouched, and a store that is done stays done when the pass is cut
short. No new store is started once ``deadline`` has passed. Every save goes through ``bulk_update``, whose answer holds what the
site refused and never the record. The name in *Tell* is never read.
"""

from __future__ import annotations

import contextlib
import datetime
import json

import pricefiles as pf
import slp

HEAD = ["name", "store", "kind", "made_at", "item_rows", "left_out", "changes_to", "state"]     # never the text, never ``tell``
PAGE = 5000                          # rows a read of a whole table takes at once
ITEMS_MAX = 50_000                   # items on sale a site may have for a label file: a function has 512 MB
WHOLE = 1                            # whole label files at once: four at once at 40,000 items go past the function's memory
MANY = 2000                          # price rows changed since a label file was written: past it the file is made anew
NAMED = 150                          # items named in a label file's *Left out*


class Files:
    def __init__(self, svc, door, deadline: float, app):
        self.svc, self.door, self.deadline, self.app = svc, door, deadline, app       # app: the service's own module
        self.out = {"files": 0, "failed": 0, "waiting": 0}
        self.anew: set = set()
        self.labels: list = []
        self.wanted, self.records, self.zone = set(), {}, app.zone_of(app.SITE_DEFAULT_ZONE)
        self.looked: set = set()                        # the records whose file this pass could make, or found right

    # ── the stores ──
    def open(self) -> bool:
        """False: no store asks for a file (or the site is on a version that has none)."""
        try:
            records = self.door.rows(pf.FILE, HEAD, [])
            self.records = {(r["store"], r["kind"]): r for r in records}
            self.wanted = {key for key, r in self.records.items() if r.get("made_at")}      # until the stores say which: those that have a file
            asked = self.door.rows("Warehouse", ["name", "disabled", pf.LABEL_TICK, pf.SCALE_TICK], [["is_group", "=", 0]],
                                   or_filters=[[pf.LABEL_TICK, "=", 1], [pf.SCALE_TICK, "=", 1]])
        except self.app.TenantError as e:
            if e.code in self.app.NO_CHECKS and not (self.records and isinstance(e, self.app.KeyRefused)):
                return False                            # a site that has price files is on a version that has them: its 403 is a right lost
            raise
        ticks = {pf.LABELS: pf.LABEL_TICK, pf.SCALES: pf.SCALE_TICK}
        self.wanted = {(w["name"], kind) for w in asked if not int(w.get("disabled") or 0) for kind, t in ticks.items() if int(w.get(t) or 0)}
        if not self.wanted and not self.records:
            return False
        self.settings, warehouses, self.profiles = self.app.together([
            lambda: self.door.doc("System Settings", "System Settings") or {}, lambda: self.svc.warehouses(self.door),
            lambda: self.door.rows("POS Profile", slp.PROFILE_FIELDS + ["currency"], [])])
        self.zone = self.app.zone_of(self.settings.get("time_zone") or self.app.SITE_DEFAULT_ZONE)
        self.stores = {}
        for w in warehouses:
            price_list, profile = slp.store_list(w, self.profiles)
            self.stores[w["name"]] = {"name": w["name"], "price_list": price_list, "profile": profile, "walk_in": w.get(slp.WALK_IN) or ""}
        for store, kind in sorted(self.wanted - set(self.records)):
            try:
                made = self.door.insert(pf.FILE, {"store": store, "kind": kind})
                self.records[(store, kind)] = {"name": made["name"], "store": store, "kind": kind}
            except self.app.TenantError as e:
                self.out[self.failed(store, kind, e)] += 1
        return True

    def at(self) -> datetime.datetime:
        """The site's own clock, now."""
        return datetime.datetime.fromtimestamp(self.svc.now(), self.zone).replace(tzinfo=None)

    def late(self) -> bool:
        return self.svc.clock() >= self.deadline

    def failed(self, store: str, kind: str, e: Exception) -> str:
        said = str(e) if isinstance(e, self.app.TenantError) else type(e).__name__       # never a price or a name from a record
        print(json.dumps({"file_failed": store, "kind": kind, "error": said}), flush=True)
        return "failed"

    def each(self, todo: list, work, most: int = 0) -> None:
        """``work(record)`` for each store, ``STORES`` at once (or ``most``), none started after the deadline; one that fails stops no other."""
        def one(record):
            if self.late():
                return "waiting"
            try:
                did = "files" if work(record) else ""
                self.looked.add(record["name"])
                return did
            except Exception as e:                  # noqa: BLE001 — a store's own fault never stops the others' files
                if isinstance(e, self.app.KeyRefused) and work != self.say_unread:
                    with contextlib.suppress(self.app.TenantError):
                        self.say_unread(record)
                return self.failed(record["store"], record["kind"], e)
        for did in self.app.together([lambda r=r: one(r) for r in todo], most or self.app.STORES):
            if did:
                self.out[did] += 1

    def of(self, kind: str) -> list:
        """The records of ``kind`` a store asks for, the oldest file first."""
        return sorted((r for (s, k), r in self.records.items() if k == kind and (s, k) in self.wanted), key=lambda r: (r.get("made_at") or "", r["store"]))

    # ── the record ──
    def whole(self, record: dict) -> dict:
        got = self.door.rows(pf.FILE, HEAD + ["price_file"], [["name", "=", record["name"]]])
        if not got:
            raise self.app.TenantError("GET price file -> gone")
        return got[0]

    def save(self, name: str, body: dict | None) -> int:
        """Write one record; 1 when it was written. The site answers 200 to a refusal too, with the refusal inside."""
        if body is None:
            return 0
        got = self.door.call("bulk_update", {"docs": json.dumps([{**body, "doctype": pf.FILE, "docname": name}])})
        if not isinstance(got.get("failed_docs"), list) or got["failed_docs"]:
            raise self.app.TenantError("POST price file -> refused")
        return 1

    def none(self, record: dict, why: str) -> int:
        """The store can have no file: *Left out* says why, and no price stays in the record."""
        if not int(record.get("item_rows") or 0) and (record.get("left_out") or "") == why:
            return 0
        old = self.whole(record)
        state = pf.state_of(old) if record["kind"] == pf.SCALES else {}      # a label file starts anew when it can be made again
        return self.save(record["name"], pf.changed(old, record["kind"], [], [why], state, self.at()))

    def unread(self) -> None:
        """The app's role has lost a right: each file stays as it is and *Left out* says so, with its bell, until a pass can make it again."""
        self.each([r for key, r in sorted(self.records.items()) if key in self.wanted and r["name"] not in self.looked], self.say_unread)

    def say_unread(self, record: dict) -> int:
        if (record.get("left_out") or "") == pf.NO_RIGHT:
            return 0
        state = {k: v for k, v in pf.state_of(record).items() if k != "whole"}           # a label file is then made whole again
        return self.save(record["name"], {"left_out": pf.NO_RIGHT, "left_out_count": 1, "left_out_at": self.at().strftime(slp.STAMP), "state": json.dumps(state, ensure_ascii=False)})

    # ── the pass ──
    def small(self) -> None:
        off = [r for key, r in sorted(self.records.items()) if key not in self.wanted]
        self.each(off, lambda r: self.none(r, pf.SCALES_OFF if r["kind"] == pf.SCALES else pf.LABELS_OFF))
        self.scales()
        self.changes()

    def scales(self) -> None:
        todo = self.of(pf.SCALES)
        if not todo:
            return
        items = self.door.rows("Item", pf.SCALE_FIELDS + [pf.SCALE_NO], [["disabled", "=", 0], ["has_variants", "=", 0]],
                               or_filters=[["custom_is_weighted_item", "=", 1], [pf.SCALE_NO, "is", "set"]])
        codes, stock = [i["name"] for i in items], [i["name"] for i in items if int(i.get("is_stock_item") or 0)]
        bins, barcodes = self.app.together([
            lambda: self.svc.chunked(self.door, "Bin", ["item_code", "warehouse"], [], "item_code", stock),
            lambda: self.svc.chunked(self.door, "Item Barcode", ["parent", "barcode", "uom"], [], "parent", codes, parent="Item")])
        barcodes, stocked, here = slp.by_item(barcodes, "parent"), {}, {r["store"] for r in todo}
        for b in bins:
            if b.get("warehouse") in here:
                stocked.setdefault(b["warehouse"], set()).add(b.get("item_code"))
        self.each(todo, lambda r: self.scale(r, items, stocked.get(r["store"], set()), barcodes))

    def scale(self, record: dict, items: list, stocked: set, barcodes: dict) -> int:
        """⛔ One store's scale file: the till's own answer in this pass, or no file (``pricefiles``' words say why)."""
        store, now = record["store"], self.at()
        profile, _, why = pf.scale_store(store, self.profiles)
        if why:
            return self.none(record, why)
        fit, cannot = pf.scale_items(items, stocked)
        codes = [i["name"] for i in fit]
        prices, currency, listed = self.svc.till_says(self.door, profile, codes or ["-"])    # with no item, only which till answers
        if listed is None:
            return self.none(record, pf.NOT_YET)
        if not listed or not currency:
            return self.none(record, pf.NO_LIST)
        if listed != currency:
            return self.none(record, pf.OTHER_MONEY.format(listed, currency))
        if set(codes) - set(prices):                         # why, nobody knows: the file stays as it is
            raise self.app.TenantError("POST item_prices -> fewer items than asked")
        rows, more = pf.scale_rows(store, fit, prices, currency, pf.places(self.settings, currency), barcodes)
        old = self.whole(record)
        gone = pf.gone_now(pf.rows_of(old.get("price_file")), rows, pf.state_of(old).get("gone") or {}, now.date())
        lines = pf.gone_lines(gone) + more + cannot
        return self.save(record["name"], pf.changed(old, pf.SCALES, rows, lines if rows or lines else [pf.NO_ITEMS], {"gone": gone}, now))

    def label_stores(self) -> list:
        """The label file records whose store has a price list; the others are told."""
        out = [r for r in self.of(pf.LABELS) if self.stores[r["store"]]["price_list"]]
        self.each([r for r in self.of(pf.LABELS) if not self.stores[r["store"]]["price_list"]], lambda r: self.none(r, pf.NO_LABEL_LIST))
        return out

    def changes(self) -> None:
        """Each label file brought up to date as a label list is worked out, with the file in the place of the store's lists."""
        self.labels = self.label_stores()
        now, todo = self.at(), []
        for r in self.labels:
            state = pf.state_of(r)
            if r.get("changes_to") and state.get("whole") and state.get("list") == self.stores[r["store"]]["price_list"]:
                todo.append(dict(self.stores[r["store"]], since=slp.when(r["changes_to"]), record=r))
        firsts: dict = {}
        for s in todo:
            firsts[s["price_list"]] = min(s["since"], firsts.get(s["price_list"], s["since"]))
        counts = dict(zip(firsts, self.app.together([lambda pl=pl, t=t: self.door.rows(
            "Item Price", ["count(name) as n"], [["price_list", "=", pl]] + slp.GENERAL, or_filters=slp.changed_since(t)) for pl, t in firsts.items()])))
        many = {pl for pl, n in counts.items() if n and int(n[0].get("n") or 0) > MANY}
        self.anew = {s["name"] for s in todo if s["price_list"] in many}
        todo = [s for s in todo if s["name"] not in self.anew]
        shelf = {s["name"]: {pair: p for pair, (p, _) in pf.recent_of(pf.state_of(s["record"])).items()} for s in todo}
        for n in self.svc.changed_labels(self.door, todo, now, {}, shelf, lambda *a: self.bring(now, *a), self.late):
            self.out["failed" if n is None else "files"] += 1 if n is None else n

    def money(self, says: tuple) -> str:
        """The till's currency where its answer named the list's money and the two are one, else blank: nothing said it."""
        _, currency, listed = says
        return currency if currency and listed == currency else ""

    def bring(self, now, s: dict, labels: list, pairs: set, says: tuple, items: dict, rows: dict, factors: dict) -> int:
        old = self.whole(s["record"])
        state, have, money = pf.state_of(old), pf.by_pair(pf.rows_of(old.get("price_file"))), self.money(says)
        new = pf.label_file_rows(s["name"], labels, items, rows, factors, money, pf.places(self.settings, says[1]))
        asked = {(c, u or items[c].get("stock_uom") or "") for c, u in pairs if c in items}
        after = {**{k: r for k, r in have.items() if k not in asked}, **new}
        if after == have:                                   # looked at and right: the next hour reads on from here
            return self.save(old["name"], {"changes_to": now.strftime(slp.STAMP)}) and 0
        before, still = {c for c, _ in have}, {c for c, _ in after}
        names, count = dict(state.get("none") or {}), int(state.get("count") or 0)
        lost = {c: pf.one_line(items[c].get("item_name") or c) for c in {c for c, _ in asked} & before - still if not int(items[c].get("disabled") or 0)}
        priced = {c for c, _ in asked} & still - before
        count = max(0, count - len(priced)) if count else 0
        names = {c: n for c, n in names.items() if c not in priced and c not in lost}
        count = max(count + len(lost), len(names) + len(lost))
        kept = sorted(names, key=lambda c: names[c])[:max(0, NAMED - len(lost))]
        names = {**{c: names[c] for c in kept}, **dict(sorted(lost.items())[:NAMED])}
        state = {"whole": state.get("whole"), "list": s["price_list"], "recent": pf.moved(have, after, pf.recent_of(state), now.date()), "none": names, "count": count}
        body = pf.changed(old, pf.LABELS, pf.in_order(after), pf.unpriced(names, count), state, now)
        return self.save(old["name"], dict(body or {}, changes_to=now.strftime(slp.STAMP)))

    def every(self, doctype: str, fields: list, filters: list, parent: str = "") -> list:
        """A whole table, ``PAGE`` rows a read, by name."""
        out, last = [], ""
        while True:
            got = self.door.rows(doctype, ["name"] + fields, filters + ([["name", ">", last]] if last else []), parent=parent,
                                 order_by="name asc", limit=PAGE)
            out += got
            if len(got) < PAGE:
                return out
            last = got[-1]["name"]

    def mornings(self) -> None:
        now = self.at()
        today = now.date().isoformat()
        states = {r["store"]: pf.state_of(r) for r in self.labels}
        whole = {store: str(state.get("whole") or "") for store, state in states.items()}
        due = [r for r in self.labels if whole[r["store"]] != today or r["store"] in self.anew
               or states[r["store"]].get("list") != self.stores[r["store"]]["price_list"]]
        if not due or self.late():
            self.out["waiting"] += len(due)
            return
        on_sale = [["disabled", "=", 0], ["has_variants", "=", 0]]
        n = self.door.rows("Item", ["count(name) as n"], on_sale)
        n = int(n[0].get("n") or 0) if n else 0
        if n > ITEMS_MAX:
            self.each(due, lambda r: self.none(r, pf.TOO_MANY.format(n, ITEMS_MAX)))
            return
        items, sizes, barcodes = self.app.together([
            lambda: self.every("Item", slp.ITEM_FIELDS[1:], on_sale),
            lambda: self.every("UOM Conversion Detail", ["parent", "uom", "conversion_factor"], [["parenttype", "=", "Item"]], parent="Item"),
            lambda: self.every("Item Barcode", ["parent", "barcode", "uom"], [["parenttype", "=", "Item"]], parent="Item")])
        items = {i["name"]: i for i in items}
        factors = {(f.get("parent"), f.get("uom")): f.get("conversion_factor") for f in sizes}
        barcodes = slp.by_item(barcodes, "parent")
        by_list: dict = {}
        for r in sorted(due, key=lambda r: (whole[r["store"]], r.get("made_at") or "", r["store"])):
            by_list.setdefault(self.stores[r["store"]]["price_list"], []).append(r)
        for price_list, mine in by_list.items():             # one list's prices in memory at a time
            if self.late():
                self.out["waiting"] += len(mine)
                continue
            rows = slp.by_item(self.every("Item Price", slp.PRICE_FIELDS[1:], [["price_list", "=", price_list]] + slp.GENERAL))
            self.each(mine, lambda r: self.morning(r, now, items, factors, barcodes, rows), WHOLE)

    def morning(self, record: dict, now, items: dict, factors: dict, barcodes: dict, rows: dict) -> int:
        s, today = self.stores[record["store"]], now.date()
        stocked = {b.get("item_code") for b in self.door.rows("Bin", ["item_code"], [["warehouse", "=", s["name"]]])} & set(items)
        pairs = pf.every_pair(stocked, items, rows, factors, today)
        says = self.svc.till_says(self.door, s["profile"], sorted(stocked), self.app.STORES)
        labels = slp.label_rows(pairs, items, stocked, says[0], rows, barcodes, factors, today)
        new = pf.label_file_rows(s["name"], labels, items, rows, factors, self.money(says), pf.places(self.settings, says[1]))
        none = sorted((pf.one_line(items[c].get("item_name") or c), c) for c in stocked - {c for c, _ in new})
        names, old = {c: n for n, c in none[:NAMED]}, self.whole(record)
        state = {"whole": today.isoformat(), "list": s["price_list"], "none": names, "count": len(none),
                 "recent": pf.moved(pf.by_pair(pf.rows_of(old.get("price_file"))), new, pf.recent_of(pf.state_of(old)), today)}
        body = pf.changed(old, pf.LABELS, pf.in_order(new), pf.unpriced(names, len(none)), state, now)
        return self.save(record["name"], dict(body or {}, changes_to=now.strftime(slp.STAMP)))
