"""S94 — goods sent out to stores (no framework, no network): how much a warehouse can send, what each store gets of it, and the words.

An **allocation** holds items, and each item its stores. ``split`` shares what is sent of one item with ``share.out``, the one place a
quantity is divided among stores, counting what each store has already or has coming. A figure a person typed stands, and the others
share what it leaves. ``again`` is the second look at the send: an item with less at the warehouse than its stores were to get is
shared again on what is there. Every sum here is one an allocator can check by hand.
"""

from __future__ import annotations

import math

import rng
import share
from rng import many, n, named, num, said, text

BY_CATEGORY, BY_ITEM = "This category's weekly sales", "The item's own sales in the last four weeks"
SENT = "Sent"                          # the mark the workflow writes in ``decided``; rng.NO is the other
CATEGORY_DAYS, ITEM_DAYS, RECEIPT_DAYS, DRAFT_DAYS = rng.DAYS, 28, 30, 3      # the sales looked at; receipts offered; a draft this old needs a look
LINES = 500                            # lines on one transfer: a save of 500 takes 2.2 s
DRAFTED, DELETED, CANCELED, REFUSED = "Drafted", "Deleted", "Canceled", "Refused: "


def available(here: dict, asked: float, drafted: float) -> float:
    """What a warehouse can send of an item: on hand, less what it keeps for customers' orders, less what open requests still ask it
    for, less what this app has drafted from it and nobody has submitted. Never below nothing."""
    return max(0.0, round(num(here.get("actual_qty")) - max(num(here.get("reserved_qty")), num(here.get("reserved_stock"))) - asked - drafted, 3))


def unit_of(x: dict) -> float:
    """How many of an item go together: a case, where it is sent in whole cases."""
    return num(x.get("case_size")) if num(x.get("in_cases")) and num(x.get("case_size")) > 1 else 1.0


def can_send(x: dict) -> float:
    """The most that may go: what is there and, from a receipt, never more than it brought."""
    return min(num(x["available"]), num(x["received"])) if num(x.get("from_receipt")) else num(x["available"])


def set_send(x: dict) -> None:
    """*Send now*: a percentage of what may go, in whole units; or the quantity a person typed, up to what is there."""
    x["send_now"] = min(num(x["send_now"]), num(x["available"])) if num(x.get("send_typed")) else float(math.floor(round(can_send(x) * min(100.0, max(0.0, num(x["send_percent"]))) / 100, 6)))


def total(x: dict) -> float:
    return round(sum(num(s["gets"]) for s in x["stores"]), 3)


def room(s: dict) -> float | None:
    """How many more a store takes before its own maximum; None where it keeps none."""
    return max(0.0, num(s["most"]) - num(s["has"]) - num(s["coming"])) if num(s["most"]) else None


def split(x: dict) -> dict:
    """What each ticked store gets of ``x["send_now"]``. What a person typed stays, and the others share the rest."""
    on = [s for s in x["stores"] if num(s["ticked"])]
    for s in x["stores"]:
        if s not in on:
            s.update(gets=0.0, typed=0)
    typed, rest = [s for s in on if num(s["typed"])], [s for s in on if not num(s["typed"])]
    left, least, most = max(0.0, num(x["send_now"]) - sum(num(s["gets"]) for s in typed)), num(x["least"]), num(x["most"])
    weights = {s["store"]: num(s["a_week"]) for s in rest}
    sold_none = any(num(s["a_week"]) for s in typed) and not any(weights.values())
    if sold_none:
        weights, most = dict.fromkeys(weights, 1), least      # the stores that sold any have a typed figure: these sold none, and get the least alone
        rest = rest if least else []
    got = share.out(left, {s["store"]: weights[s["store"]] for s in rest}, least, most, {s["store"]: num(s["has"]) + num(s["coming"]) for s in rest},
                    {s["store"]: num(s["most"]) for s in rest if num(s["most"])}, unit_of(x))
    for s in on:
        if not num(s["typed"]):
            s["gets"] = float(got.gets.get(s["store"], 0))
    x["short"], x["placed_all"], x["even"] = got.short + (max(0.0, sum(num(s["gets"]) for s in typed) - num(x["send_now"])) if got.short else 0), float(got.left) if rest and not sold_none else 0.0, int(got.even and len(rest) > 1 and x["send_now"] > 0)
    return finish(x)


def finish(x: dict) -> dict:
    """The totals and the words, after a split or a figure typed over."""
    for s in x["stores"]:
        s["ends_with"] = round(num(s["has"]) + num(s["coming"]) + num(s["gets"]), 3)
    x["goes_out"] = total(x)
    x["wrong"] = wrong(x)
    x["stays"] = " ".join(words(x))
    return x


def amount(x: dict, v) -> str:
    """14 cases (168), or 168"""
    u = unit_of(x)
    return f"{many(int(num(v) // u), 'case')} ({n(v)})" if u > 1 and num(v) % u == 0 else n(v)


def wrong(x: dict) -> str:
    """What must be put right before this item can be sent."""
    if num(x.get("short")):
        return f"The least of {amount(x, x['least'])} needs {amount(x, x['short'])} more than the {amount(x, x['send_now'])} being sent. Lower the least or send more."
    if (over := x["goes_out"] - num(x["available"])) > 1e-6:
        return f"The stores get {amount(x, x['goes_out'])}, {amount(x, over)} more than the {amount(x, x['available'])} there. Lower a store's figure."
    return ""


def words(x: dict) -> list:
    """What was not sent of an item, and why."""
    out, send, there = [], num(x["send_now"]), can_send(x)
    if not x["stores"]:
        return ["In no store's range today."]
    if x["wrong"]:
        return out
    if not any(num(s["ticked"]) for s in x["stores"]):
        return ["No store is ticked."]
    if num(x.get("even")):
        out.append("No store has sold any yet: shared evenly.")
    if x["goes_out"] > send + 1e-6:
        out.append(f"{amount(x, x['goes_out'])} of {amount(x, send)}: {amount(x, x['goes_out'] - send)} more than set.")
    elif (left := round(send - x["goes_out"], 3)) > 0:
        part = send % unit_of(x) if unit_of(x) > 1 else 0
        if num(x.get("placed_all")) and abs(num(x["placed_all"]) + part - left) < 1e-6:
            out.append(f"{amount(x, x['placed_all'])} not sent: every store is at its most. They stay at the warehouse.")
        elif abs(left - part) < 1e-6:
            out.append(f"{n(part)} not sent: less than a case.")
        else:
            out.append(f"{amount(x, left)} of the {amount(x, send)} not given to a store.")
    if there > send:
        out.append(f"{amount(x, there - send)} held back.")
    return out


def again(x: dict, there: float, has: dict) -> str:
    """The second look, as the transfers are drafted. A store that would pass its own maximum by now gets what it has room for; where fewer are
    there than the stores were to get, the item is shared again on what is there. A typed figure stays while they all fit, a nought always.
    The words say who gets fewer or more; blank where nothing changed. ``has`` {store: (has, coming)}."""
    if num(x.get("short")):                                  # sent under Actions though its least could not be met: none of it goes
        for s in x["stores"]:
            s["gets"] = 0.0
        finish(x)
        return f"{called(x)}: none sent. {x['wrong']}"
    full, u = [], unit_of(x)
    for s in x["stores"]:
        s["has"], s["coming"] = has.get(s["store"], (0.0, 0.0))
        if (most := room(s)) is not None and num(s["gets"]) > most:
            s["gets"] = math.floor(most / u) * u
            full.append(f"{called(x)}: {s['store']} keeps a maximum of {n(s['most'])} and has {n(num(s['has']) + num(s['coming']))} by now, so it gets {amount(x, s['gets'])}.")
    need = finish(x)["goes_out"]
    if need <= there + 1e-6:
        return " ".join(full)
    was, dropped = {s["store"]: num(s["gets"]) for s in x["stores"]}, False
    if sum(num(s["gets"]) for s in x["stores"] if num(s["typed"])) > there:
        dropped = True
        for s in x["stores"]:
            s["typed"] = int(bool(num(s["typed"])) and not num(s["gets"]))
    x["available"] = x["send_now"] = there
    x["send_typed"] = 1
    least = num(x["least"])
    split(x)
    if num(x["short"]):                                      # so few are left that the least cannot be met: nothing is held up, they are shared without it
        x["least"] = 0
        split(x)
    moved: dict = {}
    for s in x["stores"]:
        if d := round(was[s["store"]] - num(s["gets"]), 3):
            moved.setdefault((d < 0, abs(d)), []).append(s["store"])
    who = "; ".join(f"{named(sorted(ss))} {'gets' if len(ss) == 1 else 'get'} {amount(x, d)} {'more' if up else 'fewer'}{'' if len(ss) == 1 else ' each'}" for (up, d), ss in sorted(moved.items()))
    return " ".join([*full, f"{called(x)}: {amount(x, there)} can be sent now, not {amount(x, need)}. Shared again" + (f", with no least of {amount(x, least)}" if least and not x["least"] else "") + (", the figures typed by hand too, since they no longer fit" if dropped else "") + f": {who}."])


def shoe(x: dict) -> str:
    """Trail Runner 2: what the box says, its color and its size told beside it"""
    return text(x.get("style_name")) if text(x.get("style")) not in ("", x["item"]) and text(x.get("style_name")) else called(x)


def called(x: dict) -> str:
    """Trail Runner 2, Slate 10"""
    return text(x.get("item_name")) or x["item"]


def typed(x: dict, store: str, qty) -> str:
    """A person's own figure for a store, or (None) back to the split. No store goes past the maximum it keeps: the words say so."""
    s = next(s for s in x["stores"] if s["store"] == store)
    if qty is None:
        s["typed"] = 0
        split(x)
        return ""
    u, most = unit_of(x), room(s)
    q = max(0.0, float(round(num(qty) / u)) * u)
    said_ = ""
    if most is not None and q > most:
        q = math.floor(most / u) * u
        said_ = f"{store} keeps a maximum of {n(s['most'])} and has {n(num(s['has']) + num(s['coming']))} with what is coming, so it gets {amount(x, q)}."
    s.update(gets=q, typed=1, ticked=1)
    finish(x)
    return said_


NOT_RANGED, LEFT_OUT, TYPED_NONE, SOLD_NONE, MORE, FEW = "None of these is in its range", "You left it out", "You typed 0", "It sold none of this in the days looked at", "the others have less for what they sell", "Too few to go round: the others sell more"


def nothing_why(r: dict) -> str:
    """Why a store gets nothing of a whole delivery; blank where it gets some. ``r`` its lines added up {lines, ticked, typed, gets, has, coming, a_week}, and ``note`` why one is not ticked."""
    there = num(r.get("has")) + num(r.get("coming"))
    return "" if num(r.get("gets")) else NOT_RANGED if not num(r.get("lines")) else (text(r.get("note")) or LEFT_OUT) if not num(r["ticked"]) else TYPED_NONE if num(r["typed"]) else SOLD_NONE if not num(r["a_week"]) \
        else f"It has {n(there)}{' with what is coming' if num(r['coming']) else ''}: {MORE}" if there else FEW


def nothing_said(rows: list) -> list:
    """The stores that get nothing, by why: a sentence each. ``rows`` [(store, why)]."""
    by: dict = {}
    for store, why in rows:
        if why:
            by.setdefault(MORE if why.endswith(MORE) else why, []).append(store)
    words = {NOT_RANGED: ("none of these is in its range", "none of these is in their range"), LEFT_OUT: ("you left it out", "you left them out"), TYPED_NONE: ("you typed 0", "you typed 0"),
             SOLD_NONE: ("it sold none of this in the days looked at", "they sold none of this in the days looked at"), MORE: ("for what it sells, it has more already than the others", "for what they sell, they have more already than the others")}
    return [f"{named(sorted(ss), 12)} {'gets' if len(ss) == 1 else 'get'} nothing: {words.get(why, (why[:1].lower() + why[1:],) * 2)[len(ss) > 1]}." for why, ss in sorted(by.items(), key=lambda x: (x[0] == NOT_RANGED, x[0]))]


# ---- the transfers -------------------------------------------------------------------------------------------------------


def lots(items: list) -> dict:
    """{store: [the lines of one transfer, …]}: at most LINES on one, a style's sizes together."""
    out: dict = {}
    for x in sorted(items, key=lambda x: (x.get("place") or 0, x["item"])):
        for s in x["stores"]:
            if num(s["gets"]) > 0:
                parts = out.setdefault(s["store"], [[]])
                if len(parts[-1]) == LINES:
                    parts.append([])
                parts[-1].append((x, num(s["gets"])))
    return dict(sorted(out.items()))


def body(doc: dict, company: str, store: str, lines: list) -> dict:
    """One draft transfer. It names its store a second time, in a field of the app's own: a site that moves goods in two steps puts its
    warehouse on the way in the store's place, on the draft, and whoever receives it types the store."""
    source, rows = doc["warehouse"], []
    for x, q in lines:
        u = unit_of(x)
        whole = u > 1 and q % u == 0 and x.get("case_unit")
        rows.append({"item_code": x["item"], "qty": q / u if whole else q, "s_warehouse": source, "t_warehouse": store, **({"uom": x["case_unit"], "conversion_factor": u} if whole else {})})
    return {"stock_entry_type": "Material Transfer", "purpose": "Material Transfer", "company": company, "from_warehouse": source, "to_warehouse": store, rng.SENT_FROM: doc["name"], rng.FOR_STORE: store,
            "remarks": f"For {store}: {text(doc.get('allocation_title')) or doc['name']}", "items": rows}


def became(e: dict | None) -> dict:
    """What became of a transfer. ``e`` as it stands {docstatus, transit, came (percent), day, units}, None where it is gone."""
    if not e:
        return {"state": DELETED, "still": 0, "moved": 0.0}
    if num(e["docstatus"]) == 0:
        return {"state": DRAFTED, "still": 1, "moved": 0.0}
    if num(e["docstatus"]) == 2:
        return {"state": CANCELED, "still": 0, "moved": 0.0}
    if num(e["transit"]) and num(e["came"]) < 100:
        return {"state": "On its way" + (f", {n(round(num(e['came'])))}% received" if num(e["came"]) else ""), "still": 1, "moved": num(e["units"])}
    return {"state": "Received" if num(e["transit"]) else f"Submitted on {said(e['day'])}", "still": 0, "moved": num(e["units"])}


def how_far(rows: list) -> str:
    """8 transfers: 5 drafts, 1 on its way, 2 submitted or received."""
    if not rows:
        return "No transfer was drafted: no store gets any."
    of = lambda test: sum(1 for r in rows if test(text(r["state"])))      # noqa: E731
    parts = [(of(lambda s: s == DRAFTED), "draft", "drafts"), (of(lambda s: s.startswith("On its way")), "on its way", "on their way"), (of(lambda s: s.startswith(("Submitted", "Received"))), "submitted or received", ""),
             (of(lambda s: s in (DELETED, CANCELED)), "deleted or canceled", ""), (of(lambda s: s.startswith(REFUSED)), "refused", "")]
    return (f"{many(len(rows), 'transfer')}: " + ", ".join(f"{k} {one if k == 1 else more or one}" for k, one, more in parts if k) + ("." if any(num(r["still"]) for r in rows) else ". Carried out."))[:140]


def to_look_at(rows: list, drafted, today) -> str:
    """What a person should do about the transfers today."""
    out = [f"No transfer for {r['store']}. {r['state'][len(REFUSED):]} It is tried again tomorrow." for r in rows if text(r["state"]).startswith(REFUSED)]
    old = [r for r in rows if r["state"] == DRAFTED]
    if old and drafted and (today - drafted).days >= DRAFT_DAYS:
        out.append(f"Still {'a draft' if len(old) == 1 else 'drafts'}, {many((today - drafted).days, 'day')} on: {named(r['transfer'] + ' for ' + r['store'] for r in old)}. Ask the warehouse to submit or delete {'it' if len(old) == 1 else 'them'}.")
    return "\n".join(out)
