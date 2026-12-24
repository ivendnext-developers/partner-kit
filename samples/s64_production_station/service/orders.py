"""The orders due at a fresh counter, by day (0.7.0): the rules alone, no reads (``app.py`` ``due`` makes them).

A customer's order lives in two records, and neither alone is right. Head office's *Update Items* changes the Sales Order and
never tells the till's order. A change at the till makes a new till order, whose lines keep the words and the new day; the Sales
Order keeps its first day, and its lines lose their words. So, for an order's line (measured on release 26.12.0):

- **which lines, how many, which store:** the Sales Order's;
- **the words:** the Sales Order line's when it has any, else the live till order's;
- **the day:** the Sales Order line's day is compared with the day on the FIRST till order that carries the line. Equal: nobody in
  Desk moved it, so the live till order is right. Different: Desk moved it, so the Sales Order is right. Both moved it: the earlier
  day, with both on the card. A line the till added in a later change took the Sales Order's own first day, not the till's: the
  live till order is right (``added``: the rows made after the till order that first carries them);
- **the live till order** is the one no later change names (``custom_pos_recall_reference``).

A sale paid now and collected later has no Sales Order: its own lines wait at the till until they are handed over.

``marked`` puts the crew's own notes on the lines: *Ready*, which holds for the day, the quantity and the words it was given for,
and the words typed after the customer called, which hold while the order still says the words they replaced.
"""

from __future__ import annotations

import datetime
import hashlib
import html
import json
import re

AHEAD = 7           # the list shows today and this many days after it, and what was due yesterday and is still here
WORDS_MAX = 140     # the till's own *Line note* takes this many characters
HIDDEN = ("Closed", "On Hold")      # a Sales Order canceled whole at the till is *Closed*, its lines still on it


def plain(v) -> str:
    """A description's words with no markup, as the till reads them for its receipt."""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", v if isinstance(v, str) else "")).split())


def words_of(description, item: dict) -> str:
    """The words the sale itself put on a line, or "": a line with none carries its item's own text (the receipt's rule)."""
    w = plain(description)
    return "" if w in ("", plain(item.get("description")), plain(item.get("item_name")), plain(item.get("name"))) else w


def minutes(v) -> int | None:
    """The minute of the day a collection time names (*08:00*, *8.30*, *2 pm*), or None: it only sorts the list."""
    m = re.fullmatch(r"(\d{1,2})(?:[:.h](\d{2}))?\s*([ap])?\.?m?\.?", plain(v).lower())
    if not m:
        return None
    hour, minute = int(m[1]) % 12 + (12 if m[3] == "p" else 0) if m[3] else int(m[1]), int(m[2] or 0)
    return hour * 60 + minute if hour < 24 and minute < 60 else None


def chain(copies: list[dict]) -> list[dict]:
    """A Sales Order's till orders, the first one first and the live one last. ``copies``: {name, recall, made}. The live one is the
    newest that no other names; one made from a quotation names the quotation, which is not among them."""
    by = {c["name"]: c for c in copies}
    named = {c.get("recall") for c in copies}
    out, at = [], next((c for c in sorted(copies, key=lambda c: str(c.get("made") or ""), reverse=True) if c["name"] not in named), None)
    while at and at not in out:
        out.append(at)
        at = by.get(at.get("recall"))
    return out[::-1]


def carried(copy: dict, row: str) -> dict | None:
    """The till order's line of a Sales Order's row, with its day: its plan row is the one that names the line's number (a promotion can
    split a line and leave two plan rows with one number: then the first of the item not taken)."""
    if "days" not in copy:
        plans, copy["days"] = list(copy.get("plans") or []), {}
        for ln in sorted(copy.get("lines") or [], key=lambda x: x.get("idx") or 0):
            got = next((p for p in plans if p.get("row_no") == ln.get("idx") and p.get("item") == ln.get("item")), None) or next(
                (p for p in plans if p.get("item") == ln.get("item")), None)
            if got:
                plans.remove(got)
                copy["days"][ln["line"]] = str(got.get("day") or "")[:10]
    ln = next((x for x in copy.get("lines") or [] if x.get("so_detail") == row), None)
    return dict(ln, day=copy["days"].get(ln["line"], "")) if ln else None


def unsure(line: dict, copies: list[dict]) -> dict | None:
    """The till order that first carries a Sales Order's line and is not the first of its chain, when the two days differ: only then
    does it matter who added the line."""
    first = next((c for c in copies if carried(c, line["line"])), None)
    return first if first and first is not copies[0] and carried(first, line["line"])["day"] != line["day"] else None


def day_of(line: dict, copies: list[dict], added=frozenset()) -> tuple[str, list]:
    """(the day an order's line is due, [the till's day, head office's day] when each moved it)."""
    first = next((c for c in copies if carried(c, line["line"])), None)
    live = carried(copies[-1], line["line"]) if copies else None
    if not first or not live or not live["day"]:
        return line["day"], []                          # typed in Desk, sent by a connector, or added by head office
    said, began, now = line["day"], carried(first, line["line"])["day"], live["day"]
    if said in (now, began) or line["line"] in added:
        return now, []
    if now == began:
        return said, []
    return min(said, now), [now, said]


def order_line(line: dict, copies: list[dict], item: dict, added=frozenset()) -> dict:
    """One line of a Sales Order as the counter reads it. ``line``: {order, line, item, qty, delivered, returned, units, uom, day,
    words}; ``units``: its quantity in the stock unit."""
    live = copies[-1] if copies else {}
    held = next((x for x in (carried(c, line["line"]) for c in reversed(copies)) if x), None) or {}
    qty = float(line.get("qty") or 0)
    left = max(0.0, qty - float(line.get("delivered") or 0) - float(line.get("returned") or 0))
    day, days = day_of(line, copies, added)
    return _line(line, item, qty, left, float(line.get("units") or qty), day, days,
                 number=live.get("name") or line["order"], time=next((c["time"] for c in reversed(copies) if c.get("time")), ""),
                 words=words_of(line.get("words"), item) or words_of(held.get("words"), item),
                 numbers=[line["order"], *(c["name"] for c in copies)])


def sale_line(line: dict, sale: dict, item: dict) -> dict:
    """One line of a sale paid now and collected later. It leaves whole, by the till: ``done`` and ``back`` are the till's own marks."""
    qty = float(line.get("qty") or 0)
    left = 0.0 if line.get("done") or line.get("back") else qty
    probe = {"name": sale["name"], "plans": sale.get("plans"), "lines": [dict(x, so_detail=x["line"]) for x in sale.get("lines") or []]}
    return dict(_line(line, item, qty, left, float(line.get("units") or qty), (carried(probe, line["line"]) or {}).get("day") or "", [],
                      number=sale["name"], time=sale.get("time") or "", words=words_of(line.get("words"), item), numbers=[sale["name"]]),
                back=bool(line.get("back") and not line.get("done")))


def _line(line, item, qty, left, units, day, days, **more) -> dict:
    return dict({"line": line["line"], "order": line["order"], "item": line["item"], "name": item.get("item_name") or line["item"],
                 "uom": line.get("uom") or "", "stock_uom": item.get("stock_uom") or "", "qty": round(qty, 3), "left": round(left, 3),
                 "units": round(units, 3), "day": day, "days": days, "back": False}, **more)


# ── the crew's notes ──

def _with_words(line: dict, note: dict) -> dict:
    """The words the card shows: the crew's new ones while the order still says the ones they replaced; else the order's, with the
    crew's beside them to check (another line may have taken this row at the till, or head office wrote other words)."""
    new, old = plain(note.get("new_words")), plain(note.get("old_words"))
    if not new or new == line["words"]:
        return dict(line, shown=line["words"])
    by = {"by": note.get("changed_by") or "", "on": str(note.get("changed_on") or "")[:16]}
    if old == line["words"]:
        return dict(line, shown=new, was=old, **by)
    return dict(line, shown=line["words"], other=new, **by)


def stamp(line: dict) -> str:
    """What a *Ready* was given for, in few letters: the page sends it back, so a tap on a card that has changed is not taken."""
    return hashlib.sha256(json.dumps([line["day"], line["qty"], line["shown"]]).encode()).hexdigest()[:12]


def with_note(line: dict, note: dict) -> dict:
    """The line with its note's words and its *Ready*. A ready mark whose day, ordered quantity or words are no longer the line's is a
    line still to make, and says what changed; collecting a part of it is not a change."""
    out = _with_words(line, note)
    out["ready"] = False
    if note.get("ready"):
        was = {"day": str(note.get("day") or "")[:10], "qty": round(float(note.get("quantity") or 0), 3), "shown": plain(note.get("ready_words"))}
        moved = {k: v for k, v in was.items() if v != out[k]}
        out.update({"changed": moved} if moved else {"ready": True, "ready_by": note.get("ready_by") or "", "ready_on": str(note.get("ready_on") or "")[:16]})
    return dict(out, v=stamp(out))


def own_words(note: dict) -> str:
    """The order's own words when the note was made: under the crew's new ones, or the ones it was ready for."""
    return plain(note.get("old_words") if plain(note.get("new_words")) else note.get("ready_words"))


def notes_on(lines: list[dict], notes: list[dict]) -> tuple[dict, list]:
    """({line: its note}, the notes that have no line). When one of two like lines is taken off at the till, iVendNext gives the other
    its row: a note whose row is gone goes to the line of the same order with the same item, day and words, unless that line has a
    note for those words already; a note it finds there, made for the line taken off, is the one without a line."""
    here = {ln["line"] for ln in lines}
    on, gone = {n["line"]: n for n in notes if n.get("line") in here}, [n for n in notes if n.get("line") not in here]
    for n in list(gone):
        to = next((ln for ln in lines if ln["left"] > 0 and (ln["order"], ln["item"], ln["day"], ln["words"]) == (
            n.get("order_no"), n.get("item"), str(n.get("day") or "")[:10], own_words(n)) and (ln["line"] not in on or own_words(on[ln["line"]]) != ln["words"])), None)
        if to:
            gone.remove(n)
            gone += [on[to["line"]]] if to["line"] in on else []
            on[to["line"]] = n
    return on, gone


def cards(lines: list[dict], notes: list[dict], frm: str, to: str, names: dict, collected=frozenset()) -> list[dict]:
    """The list from ``frm`` to ``to``: each line still to hand over, earliest first (no time given: the top of its day), then what was
    marked ready and is no longer there: *moved* to another day, or *canceled* (``collected``: the rows that were handed over)."""
    on, gone = notes_on(lines, notes)
    out = []
    for ln in lines:
        note = on.get(ln["line"]) or {}
        card = with_note(ln, note)
        if ln["left"] > 0 and frm <= ln["day"] <= to:
            out.append(card)
        was = str(note.get("day") or "")[:10]
        if ln["left"] > 0 and note.get("ready") and was != ln["day"] and frm <= was <= to:
            out.append(_lost(ln, note, "moved", ln["name"], to=ln["day"]))
        if ln.get("back") and note.get("ready") and frm <= was <= to:
            out.append(_lost(ln, note, "canceled", ln["name"]))
    for n in gone:
        if n.get("ready") and n.get("line") not in collected and frm <= str(n.get("day") or "")[:10] <= to:
            out.append(_lost({"line": n["line"], "order": n.get("order_no") or "", "number": n.get("order_no") or "", "uom": "", "time": ""}, n,
                             "canceled", names.get(n.get("item")) or n.get("item") or ""))
    return sorted(out, key=lambda c: (c["day"], -1 if minutes(c["time"]) is None else minutes(c["time"]), c["name"], c["number"], c["line"]))


def _lost(line: dict, note: dict, gone: str, name: str, **more) -> dict:
    return dict({"line": line["line"], "order": line["order"], "number": line["number"], "uom": line["uom"], "time": line["time"], "item": note.get("item") or "",
                 "name": name, "left": round(float(note.get("quantity") or 0), 3), "day": str(note.get("day") or "")[:10], "shown": plain(note.get("ready_words")),
                 "ready": False, "gone": gone, "note": note.get("name") or "", "v": "gone"}, **more)


SENT = ("line", "order", "number", "name", "item", "uom", "stock_uom", "left", "each", "day", "days", "time", "shown", "was", "other", "by", "on",
        "ready", "ready_by", "ready_on", "changed", "gone", "to", "note", "v")


def answer(card: dict) -> dict:
    """A card as the counter's screen gets it: the fields it shows and no other. No customer and no amount is read at all."""
    each = card["units"] / card["qty"] if card.get("qty") and card.get("units") else 1
    return {k: v for k, v in dict(card, each=round(each, 6)).items() if k in SENT and v not in (None, "", [])}


def ordered(lines: list[dict], day: datetime.date) -> dict:
    """{item: units}: everything promised for ``day``, collected or not, in the stock unit."""
    out: dict = {}
    for ln in lines:
        if ln["day"] == day.isoformat() and not ln.get("back"):
            out[ln["item"]] = round(out.get(ln["item"], 0.0) + ln["units"], 3)
    return out
