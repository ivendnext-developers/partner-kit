"""S63 — after the sale: the event feed says a sale booked; the worker posts its Room Charge share to the guest's folio.

Per shop, each pass (a hosted function: once a minute; the container: every PP_WATCH seconds, default 30):
  1. any row still *Sending* from an earlier pass stopped mid-call, so it goes to the auditor;
  2. the feed: ``sale.booked`` and ``return.booked`` write a row and post it; ``sale.cancelled`` lands on *Refused*;
  3. the rows *Waiting* are sent again, oldest first.

A room charge rung while the store's row, or the mode it names, is wrong is written *Waiting* with why, and goes once the
settings are right. One the auditor marked Done while it waited is never sent.

WHAT IT READS OF A SALE. Named fields only, never the record whole: a sale holds the customer's phone, e-mail and address.
How each sale was paid comes first (``SALE``, ``PAID``); its room, guest, folio and tip only when a room may have paid it.

ONCE PER SALE. The ``PP RMC Post`` row is NAMED by the invoice and written *Sending* before the hotel system is called. A
second delivery of the event fails on the name and calls nobody. All state is that row: the service keeps none.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(KIT, "tools", "feed_client")]
import feed_client as F  # noqa: E402
import hotel as H  # noqa: E402
import rooms  # noqa: E402
from shop import Duplicate, ShopError  # noqa: E402

PASS_DEADLINE_S = 50
POST_TIMEOUT_S = 10
WANTED = ("sale.booked", "return.booked", "sale.cancelled")
SALE = ("name", "docstatus", "set_warehouse", "posting_date", "currency", "is_return", "return_against",
        "custom_mpos_tip_amount", "custom_mpos_roundup_amount")
PAID = ("idx", "mode_of_payment", "amount", "type")         # the type too: without it a card could be put on a folio
DETAIL = ("sale_attribute", "attribute_value")
LOST = "Sent, and the hotel system never answered. Check the folio: post it by hand if it isn't there."
STOPPED = "We stopped while sending this. Check the folio: post it by hand if it isn't there."
CANCELLED = "Cancelled in Desk. The cancel took it off the clearing account: no entry, unless this sale is in a day's clearing entry; then reverse that part."
NO_ROW = "This store has no row in the app's settings. If this is already on the folio, tick Done. If not, ask your administrator to add the row, and it goes by itself."
OTHER_TILE = "Paid by {0}, but this store's row in the app's settings names {1}. If {0} is your room tile, ask your administrator to name it there, and this goes by itself. If not, or if this is already on the folio, tick Done."
SETTLED = "Marked Done while it waited, so we did not send it."
GONE = "iVendNext no longer shows this sale to the app, so we did not send it. Check the folio."
DOWN = "The hotel system isn't answering. We keep trying."
TIP_JOURNAL = "Tip"          # the till's tip journals: custom_reference_1 the sale, _2 "Tip", _3 the paying mode (POS tip.py)
ROUNDUP_JOURNAL = "Round-up"  # its round-up journals (POS build 2.1.0.737 on): the same references, _2 "Round-up"


class Pass:
    """One pass over one shop."""

    def __init__(self, svc, t, feed):
        self.svc, self.t, self.feed = svc, t, feed
        self.table = f"{svc.prefix} Post"
        self.stores = svc.settings(t)
        self.count = {"posted": 0, "waiting": 0, "refused": 0}

    def write(self, name: str, status: str, **fields):
        self.t.update(self.table, name, dict(fields, status=status))
        key = status.lower()
        if key in self.count:
            self.count[key] += 1

    def rows_of(self, name: str, own: tuple, table: str, fields: tuple, *more) -> list[dict]:
        """One read of a sale by its name: its ``own`` fields, and one row for each row of ``table``. A field the app may not
        read is left out by the site without a word, and a payment that is not there reads as no room charge: so it is refused."""
        asked = [*own, *(f"{table}.{f} as row_{f}" for f in fields)]
        got = self.t.list("POS Invoice", [["name", "=", name], *more], asked)
        missing = [a.split(" as ")[0] for a in asked if a.split(" as ")[-1] not in got[0]] if got else []
        if missing:
            raise ShopError(403, f"on POS Invoice: the app may not read {', '.join(missing)}")
        return got

    def sale(self, name: str) -> dict | None:
        """The sale's own named fields and its payments, or None when the site shows no such sale."""
        got = self.rows_of(name, SALE, "payments", PAID)
        if not got:
            return None
        paid = [{f: r[f"row_{f}"] for f in PAID} for r in got if r["row_mode_of_payment"]]
        return dict({f: got[0][f] for f in SALE}, payments=sorted(paid, key=lambda p: p["idx"] or 0))

    def with_details(self, inv: dict) -> dict:
        """The sale with the four details this app declares; the site keeps any other."""
        got = self.rows_of(inv["name"], (), rooms.DETAILS_TABLE, DETAIL,
                           [rooms.DETAILS_ROW, "sale_attribute", "in", [rooms.ROOM, rooms.GUEST, rooms.FOLIO, rooms.TIP]])
        return dict(inv, **{rooms.DETAILS_TABLE: [{f: r[f"row_{f}"] for f in DETAIL} for r in got]})

    def booked_sale(self, name: str) -> dict:
        """The sale an event names. The feed calls a deleted record *deleted*, so one it calls booked and the site does not
        show is hidden from the app: the event stays undone, with a note, and no charge is lost in silence."""
        inv = self.sale(name)
        if inv is None:
            raise ShopError(403, "on POS Invoice: the site does not show this sale to the app")
        return inv

    def send(self, row: dict) -> None:
        """One row, already written *Sending*, to the hotel system. ``sent_at``: when that was, by the site's own clock, as its
        answer to the write says it (``modified``): *Posted on* is that day, never this service's."""
        name, s = row["name"] if "name" in row else row["sale"], self.stores[row["store"]]
        day, left = row["sent_at"][:10], ""             # read before the call: nothing may fail once the hotel has it
        if row.get("return_of"):
            first = self.t.get(self.table, row["return_of"])
            state, why = rooms.return_gate(first)
            if state != "go":
                return self.write(name, state, message=why)
            left = rooms.left_on_bill(first)
        try:
            hotel = H.adapter(self.svc.conf, s, POST_TIMEOUT_S)
        except H.HotelRefused as e:         # the row's hotel system or connection is not filled in: nothing was sent
            return self.write(name, "Waiting", message=rooms.plain(str(e), 280))
        try:
            folio = row.get("folio") or self.folio_for(row, hotel)
            refs = hotel.post(folio, rooms.lines_of(row, s), name, row["currency"])
        except H.HotelDown as e:
            return self.write(name, "Waiting", message=f"{DOWN} ({e})")
        except H.HotelLost:
            return self.write(name, "Refused", message=LOST)
        except H.HotelRefused as e:
            return self.write(name, "Refused", message=rooms.plain(str(e), 280))
        posted = {"folio": folio, "posted_on": day, "message": left}
        kinds = [ln["kind"] for ln in rooms.lines_of(row, s)]
        for kind, ref in zip(kinds, refs):
            posted[f"{kind}_reference"] = ref
        posted.setdefault("tip_reference", "")
        self.write(name, "Posted", **posted)

    def folio_for(self, row: dict, hotel) -> str:
        """A blank Folio (the cashier's Yes while the hotel system was down, or the service was down): the return's sale's
        own folio, else looked up now from the Room and Guest."""
        if row.get("return_of"):
            first = self.t.get(self.table, row["return_of"])
            if first and first.get("folio"):
                return first["folio"]
        if not row.get("room") or not row.get("guest"):
            raise H.HotelRefused("No room and guest on the sale.")
        return hotel.find(row["room"], row["guest"])

    def leg_extras(self, inv: dict, mode: str) -> tuple[float | None, float]:
        """(tip, round-up) the till booked on this sale's Room Charge leg: the sums of that leg's own *Tip* and *Round-up*
        journals, read together (one per tipped or rounded-up leg). (0, 0) when the sale carries neither or no Room Charge
        share, so such a sale reads no journal. The read is the app's own role's (``role_rights``: read on Journal Entry,
        from 0.1.3). A site still on an earlier package refuses it (403) until its manager updates the app: (None, 0), and the
        sale then posts as 0.1.2 did, with the *Tip* detail, so nothing waits on the update."""
        if not (float(inv.get("custom_mpos_tip_amount") or 0) or float(inv.get("custom_mpos_roundup_amount") or 0)) \
                or not rooms.share_of(inv, mode):
            return 0.0, 0.0
        try:
            rows = self.t.list("Journal Entry", [["custom_reference_1", "=", inv["name"]],
                                                 ["custom_reference_2", "in", [TIP_JOURNAL, ROUNDUP_JOURNAL]],
                                                 ["custom_reference_3", "=", mode], ["docstatus", "=", 1]],
                               ["total_debit", "custom_reference_2"])
        except ShopError as e:
            if e.status == 403:
                return None, 0.0
            raise

        def total(kind):
            return round(sum(float(r.get("total_debit") or 0) for r in rows if r.get("custom_reference_2") == kind), 6)
        return total(TIP_JOURNAL), total(ROUNDUP_JOURNAL)

    def work(self, inv: dict) -> dict | None:
        """The row this sale or return writes: *Sending*, or *Waiting* with why when the store's settings do not name the tile it
        was paid on. None: not a room charge. A sale on another tile with a room typed is listed too: only a person knows
        whether that tile is the room's, and a charge left out in silence is the worse mistake."""
        store = inv.get("set_warehouse") or ""
        s, tile = self.stores.get(store), rooms.tile_of(inv)
        ours = bool(s and rooms.share_of(inv, s["mode"]))
        if not ours and not tile:
            return None
        inv = self.with_details(inv)
        if ours:
            return rooms.work_of(inv, s, *self.leg_extras(inv, s["mode"]))
        if not (s and tile == rooms.MODE) and not rooms.details_of_sale(inv).get(rooms.ROOM) and not (
                inv.get("return_against") and self.t.get(self.table, inv["return_against"])):
            return None                     # no room typed: the store's own tile (a return may carry none: its sale's row says it)
        work = rooms.work_of(inv, {"store": store, "mode": tile}, *self.leg_extras(inv, tile))
        return work and dict(work, status="Waiting", message=self.why(inv, s))

    @staticmethod
    def why(inv: dict, s: dict | None) -> str:
        return OTHER_TILE.format(rooms.tile_of(inv) or "another payment", s["mode"]) if s else NO_ROW

    def ready(self, row: dict) -> dict | None:
        """A *Waiting* row as it goes now, or None: marked Done, or its store's settings still do not match it. While
        its row is missing or names another tile nothing is written, so a night of passes adds nothing to its changes."""
        name = row["name"]
        if row.get("done"):
            return self.write(name, "Refused", message=SETTLED)
        s, inv = self.stores.get(row.get("store") or ""), self.sale(name)
        if not inv:
            return self.write(name, "Refused", message=GONE)
        share = rooms.share_of(inv, s["mode"]) if s else 0.0
        if s and abs(share - float(row.get("amount") or 0)) < 0.005:
            return self.with_roundup(row)
        if share:                       # the row now names another of this sale's tiles: worked out again
            fresh = dict({"roundup": 0}, **self.work(inv))
            self.t.update(self.table, name, {k: v for k, v in fresh.items() if k != "sale"})
            return dict(row, **fresh)
        self.count["waiting"] += 1
        if row.get("message") != self.why(inv, s):
            self.t.update(self.table, name, {"message": self.why(inv, s)})
        return None

    def booked(self, name: str) -> None:
        inv = self.booked_sale(name)
        if inv["docstatus"] != 1:
            return
        work = self.work(inv)
        if not work:
            return
        try:
            kept = self.t.insert({"doctype": self.table, **work})
        except Duplicate:               # delivered twice: the first delivery owns this sale
            return
        if work["status"] != "Waiting":
            self.send(dict(work, sent_at=kept["modified"]))

    def cancelled(self, name: str) -> None:
        row = self.t.get(self.table, name)
        said = CANCELLED + (rooms.stays(row) if row else "")
        if row:
            if row["status"] == "Posted":
                refs = ", ".join(r for r in (row.get("charge_reference"), row.get("tip_reference"), row.get("roundup_reference")) if r)
                said += f" It is on the folio ({refs}): take it off there."
            elif row["status"] == "Refused" and row.get("message"):
                said += f" {row['message']}"
            return self.write(name, "Refused", message=said)
        work = self.work(self.booked_sale(name))
        if work:
            said += rooms.stays(work)
            try:
                self.t.insert({"doctype": self.table, **work, "status": "Refused", "message": said})
                self.count["refused"] += 1
            except Duplicate:
                pass

    def read_feed(self) -> None:
        page = None
        while True:
            events, page, _ = self.feed.events(100, page)
            ok = []
            for ev in events:
                try:
                    if ev.get("doc_type") == "POS Invoice" and ev.get("event") in WANTED:
                        (self.cancelled if ev["event"] == "sale.cancelled" else self.booked)(ev["doc_name"])
                    ok.append(ev["id"])
                except Exception as e:          # noqa: BLE001 — the event stays undone, with a note, for the next pass
                    self.feed.failed(ev["id"], F.explain(e))
            self.feed.done(ok)
            if page is None:
                return

    def with_roundup(self, row: dict) -> dict:
        """A row to send again, with its round-up. A site still on an earlier package has no Round-up field, so its row
        keeps the round-up only inside Clearing: read it again from the sale's journal, or the resend would post the
        charge without it (the first send posted both)."""
        if row.get("roundup") or row.get("return_of") or not float(row.get("clearing") or 0) > float(row.get("amount") or 0):
            return row
        inv, s = self.sale(row["name"]), self.stores.get(row.get("store") or "")
        tip, roundup = self.leg_extras(inv, s["mode"]) if inv and s else (0.0, 0.0)
        # only a round-up its Clearing already counts: a row the earlier function left Waiting at the update counted none
        counted = abs(float(row["clearing"]) - float(row["amount"]) - float(tip or 0) - roundup) < 0.005
        return dict(row, roundup=roundup) if roundup and counted else row

    def rows(self, status: str) -> list[dict]:
        # every field ("*"): a site still on an earlier package has no Round-up field, and a read naming it would be refused
        return self.t.list(self.table, [["status", "=", status]], ["*"])

    def run(self) -> dict:
        for row in self.rows("Sending"):        # a pass that stopped mid-call: it may be on the folio
            self.write(row["name"], "Refused", message=STOPPED)
        self.read_feed()
        for row in self.rows("Waiting"):
            row = self.ready(row)
            if row:
                kept = self.t.update(self.table, row["name"], {"status": "Sending"})
                self.send(dict(row, sent_at=kept["modified"]))
        return self.count


def one_pass(svc, who: dict) -> dict:
    t = svc.shop(who, timeout=20)
    return Pass(svc, t, F.DoorFeed(F.Api(who["url"], who["key"], who["secret"]))).run()


def pass_all(svc, store=None, log=sys.stdout, deadline: float = PASS_DEADLINE_S, finished=None, busy: dict | None = None) -> dict:
    """One pass over every connected shop, each on its own thread, so a slow shop never holds up another."""
    out, busy = {}, ({} if busy is None else busy)
    if not svc.app:
        sites = ["-"]
    else:
        try:
            sites = (store or svc.store).sites()
        except Exception as e:           # noqa: BLE001 — the shops store did not answer: try again next pass
            log.write(json.dumps({"store": type(e).__name__}) + "\n")
            return {}

    def run(site):
        try:
            if svc.app:
                record = (store or svc.store).get(site)
                if not record:
                    return
                from app import user_key
                key, secret = user_key(record)
                who = {"site": site, "url": record["url"], "key": key, "secret": secret}
            else:
                who = svc.one
            out[site] = one_pass(svc, who)
        except (F.FeedError, ShopError) as e:
            out[site] = {"error": str(e)[:200]}
        except Exception as e:           # noqa: BLE001 — one shop's failure never stops the others
            out[site] = {"error": type(e).__name__}
        finally:
            log.write(json.dumps({"site": site, **out.get(site, {})}) + "\n")
            log.flush()
            if finished is not None:
                finished(site)

    started = []
    for site in sites:
        if busy.get(site) is not None and busy[site].is_alive():
            out[site] = {"busy": True}   # its last pass has not finished: never two at once for one shop
            continue
        busy[site] = threading.Thread(target=run, args=(site,), daemon=True)
        busy[site].start()
        started.append(busy[site])
    end = time.monotonic() + deadline
    for th in started:
        th.join(max(0.0, end - time.monotonic()))
    return out


def serve(svc):
    busy = {}
    while True:
        try:
            pass_all(svc, busy=busy)
        except Exception as e:           # noqa: BLE001 — the worker never dies
            print(json.dumps({"worker": type(e).__name__}), flush=True)
        time.sleep(float(svc.conf.get("PP_WATCH") or 30))
