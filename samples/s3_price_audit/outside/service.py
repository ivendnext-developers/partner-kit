"""S3 outside — *Below list price*: the service that finds lines sold below list. Runs on the partner's own server, never in the shop (the four rules: your code runs on your server).

For every booked sale the event feed announces (``sale.booked``, ``return.booked`` and ``invoice.booked`` for a
back-office sale that is not the day's till roll-up), it reads the sale over the record API with the service's own key,
and writes one ``PP PDO Deviation`` record (installed by this sample's manifest) per SOLD line (a positive quantity)
charged below list by more than the threshold. So a return is judged only for the items it sells (an exchange), and an
item handed back inside a sale is never judged. The record's name is the sale line's id, so a second delivery of the
same event writes nothing.

It asks for named fields only (``HEAD``, ``LINE``), never the sale whole: that holds the customer's phone, e-mail and
address. A field its key may not read is left out of the answer without a word, so every field asked for must be there.

A till order is judged when it is placed. Its hand-over at the till (mode *Delivery*) is not judged again, nor is a line of
the invoice that bills it, nor a line of a changed order, while the item's price is still the order's (``judged_before``).

A price typed at the till (*Open price*) is judged against the list price it replaced: the till writes the typed price as
the line's own list price and keeps the real one beside it (``REPLACED``, ``list_price``).

The threshold is the shop's own: its ``PP PDO Settings`` record ``Default``, read with the same key at the first sale of
each pass, so a change applies on the next pass. A shop with no such record yet is judged at PP_THRESHOLD (10 unless
set). A shop that refuses the read fails the event, which stays not done and is tried again: never a silent default.
The threshold read at a pass's first sale holds for that whole pass, so a change applies to the sales checked after it.

    IVN_BASE=… FEED_KEY=… FEED_SECRET=… [PP_THRESHOLD=10] python3 service.py [--door-prefix pp_feed.api] [--watch 30]
One shop. For many shops, each connecting itself (the App library's app on CitiXsys hosting), run ``app.py``.
Standard library only, plus the event-feed client (tools/feed_client/feed_client.py — copy that one file).
"""
import argparse
import json
import os
import pathlib
import sys
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "tools" / "feed_client")]
import feed_client as F  # noqa: E402
from core import deviations  # noqa: E402

DT, SETTINGS = "PP PDO Deviation", "PP PDO Settings"     # use_prefix() renames both for the library's app
DEFAULT_THRESHOLD = 10.0
TILL, DESK = "POS Invoice", "Sales Invoice"
HEAD = {TILL: ("name", "docstatus", "posting_date", "pos_profile", "transaction_mode", "is_return", "custom_pos_recall_reference"),
        DESK: ("name", "docstatus", "posting_date", "pos_profile", "is_consolidated")}
LINE = ("name", "item_code", "qty", "price_list_rate", "rate", "pricing_rules")
REPLACED = "custom_mpos_list_rate"              # on a till sale's line alone: the list price a typed price took the place of
MORE = {TILL: (REPLACED,), DESK: ("sales_order",)}
TILL_ORDER = "custom_sale_order_reference_number"       # on a till order: the Sales Order it made
LIST_BYTES = 2000                               # a long ``in`` list is cut: a site refuses an address over about 4,000 bytes


def use_prefix(prefix: str):
    """The record types under another prefix: ``IVENDNEXT PDA`` for the App library's app."""
    global DT, SETTINGS
    DT, SETTINGS = f"{prefix} Deviation", f"{prefix} Settings"


def threshold_of(api, fallback=DEFAULT_THRESHOLD) -> float:
    """The shop's own threshold, from its Settings record ``Default``. No record yet (a 404 naming ``Default``, the
    record's name, which no translation of the shop's "not found" sentence changes):
    ``fallback``. Any other refusal (the key lacks the read right, the record type is missing, the shop does not answer)
    raises, so the event stays not done."""
    try:
        doc = api.call("GET", f"/api/resource/{urllib.parse.quote(SETTINGS)}/Default")
    except F.FeedError as e:
        if str(e).startswith("404") and "Default" in getattr(e, "detail", str(e)):
            return float(fallback)
        raise
    value = (doc.get("data") or {}).get("threshold_percent")
    return float(fallback) if value in (None, "") else float(value)


def rows_of(api, doc_type, filters, own, lines) -> list:
    """One row per line of the sales the filters find: ``own`` fields of the sale, then ``line_<field>`` for each of ``lines``.
    Refused when a field asked for is not in the answer: an unread price is never judged as 0."""
    asked = [*own, *(f"items.{f} as line_{f}" for f in lines)]
    rows = api.call("GET", f"/api/resource/{urllib.parse.quote(doc_type)}", {
        "fields": json.dumps(asked), "filters": json.dumps(filters), "limit_page_length": 0}).get("data") or []
    missing = [a.split(" as ")[0] for a in asked if a.split(" as ")[-1] not in rows[0]] if rows else []
    if missing:
        raise F.FeedError(f"not readable with this key on {doc_type}: {', '.join(missing)}. Give the role read on them")
    return rows


def chunks(names) -> list:
    """The names in lists short enough for an address, by their length as sent (an Arabic letter is eight bytes)."""
    out, size = [[]], 0
    for n in sorted(names):
        more = len(urllib.parse.quote(json.dumps(n))) + 6
        if out[-1] and size + more > LIST_BYTES:
            out, size = [*out, []], 0
        out[-1].append(n)
        size += more
    return out


def _same(a, b) -> bool:
    return abs(float(a or 0) - float(b or 0)) < 0.005


def list_price(line) -> dict:
    """The line with its real list price: the one the till kept beside a typed price, else the line's own."""
    return {**line, "price_list_rate": float(line.get(REPLACED) or 0) or line["price_list_rate"]}


def judged_before(api, doc_type, sale, found) -> list:
    """Of the lines ``found`` below list, those at the price of the till order they come from: judged when it was placed.
    A changed order names the one it replaces; an invoice's line names the Sales Order the till's order made."""
    if doc_type == DESK:
        orders = {ln["sales_order"] for ln in found if ln["sales_order"]}
        given = [r for part in chunks(orders) if part for r in rows_of(
            api, TILL, [[TILL_ORDER, "in", part], ["transaction_mode", "=", "Order"]], (TILL_ORDER,), ("item_code", "rate"))]
        return [ln for ln in found if any(r[TILL_ORDER] == ln["sales_order"] and r["line_item_code"] == ln["item_code"]
                                          and _same(r["line_rate"], ln["rate"]) for r in given)]
    if sale["transaction_mode"] != "Order" or not sale["custom_pos_recall_reference"]:
        return []
    given = rows_of(api, TILL, [["name", "=", sale["custom_pos_recall_reference"]], ["transaction_mode", "=", "Order"]],
                    ("name",), ("item_code", "rate"))      # none when it was made from a quotation, which is not judged
    return [ln for ln in found if any(r["line_item_code"] == ln["item_code"] and _same(r["line_rate"], ln["rate"])
                                      for r in given)]


def handler_for(api, threshold, trace=None):
    """``threshold``: a number, or a callable read once, at the first sale this handler judges (the shop's Settings)."""
    got = []

    def limit():
        if not got:
            got.append(float(threshold() if callable(threshold) else threshold))
        return got[0]

    def note(ev, what):
        if trace:
            print(json.dumps({"event": ev["event"], "doc": ev["doc_name"], "what": what}), file=trace, flush=True)

    def handle(ev, db):
        if ev["event"] not in ("sale.booked", "return.booked", "invoice.booked"):
            note(ev, "not a sale")
            return                                          # not a sale: nothing to judge (the event is still done)
        doc_type = ev["doc_type"]
        fields = LINE + MORE[doc_type]
        rows = rows_of(api, doc_type, [["name", "=", ev["doc_name"]]], HEAD[doc_type], fields)
        if not rows:                                        # the feed calls a deleted sale *deleted*, never booked: this one is hidden
            raise F.FeedError(f"the site does not show this {doc_type} to this key: give the role read on it")
        sale = rows[0]
        if sale["docstatus"] != 1 or sale.get("is_consolidated"):
            note(ev, f"skipped: roll-up {sale.get('is_consolidated')}, docstatus {sale['docstatus']}")
            return                                          # the day's roll-up of till sales already judged, or a draft
        if sale.get("transaction_mode") == "Delivery" and not sale["is_return"]:
            note(ev, "skipped: an order's hand-over")
            return                                          # the order was judged when it was placed
        lines = [list_price({f: r[f"line_{f}"] for f in fields}) for r in rows
                 if float(r["line_qty"] or 0) > 0]          # an exchange's sold lines too
        threshold = limit()
        found = deviations(lines, threshold)
        before = judged_before(api, doc_type, sale, found) if found else []
        found = [ln for ln in found if ln not in before]
        note(ev, f"{len(lines)} lines, {len(found)} below list beyond {threshold}%, {len(before)} judged on their order")
        for row in found:
            rec = {"line_key": row["name"], "invoice_doctype": ev["doc_type"], "invoice": ev["doc_name"],
                   "posting_date": sale["posting_date"], "pos_profile": sale["pos_profile"],
                   "item_code": row["item_code"], "qty": row["qty"], "price_list_rate": row["price_list_rate"],
                   "charged_rate": row["rate"], "deviation_percent": row["deviation_percent"],
                   "threshold_percent": threshold, "pricing_rules": row["pricing_rules"] or ""}
            try:
                api.call("POST", f"/api/resource/{urllib.parse.quote(DT)}", body=rec)
                note(ev, f"recorded {row['name']}")
            except F.FeedError as e:
                if not str(e).startswith("409"):            # 409: this line was recorded by an earlier delivery
                    raise
                note(ev, f"already recorded {row['name']}")
    return handle


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--door-prefix", default="ivendnext_mpos.api.feed")
    p.add_argument("--state", default=str(HERE / "state" / "pdo.sqlite"))
    p.add_argument("--watch", type=float)
    p.add_argument("--trace", action="store_true", help="one line per event on stderr: what the service did")
    a = p.parse_args(argv)
    api = F.Api(os.environ["IVN_BASE"], os.environ["FEED_KEY"], os.environ["FEED_SECRET"])
    if os.environ.get("PDO_PREFIX"):
        use_prefix(os.environ["PDO_PREFIX"].strip())
    fallback = float(os.environ.get("PP_THRESHOLD", DEFAULT_THRESHOLD))
    feed, store = F.DoorFeed(api, a.door_prefix), F.Store(a.state)
    while True:
        handle = handler_for(api, lambda: threshold_of(api, fallback), sys.stderr if a.trace else None)
        print(json.dumps(F.poll(feed, store, handle)), flush=True)
        if not a.watch:
            break
        import time
        time.sleep(a.watch)


if __name__ == "__main__":
    main()
