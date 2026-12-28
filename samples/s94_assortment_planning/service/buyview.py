"""S94 — the view *Buy* of the page *Range plan*, and one store's sizes: how many of a new item each store gets first, with the
split by size beside it. A part of the service (``app.Service``), in a file of its own.

    POST /rng/api/buy      {cluster}          the lines of the planner's change that add an item there, without their figures
    POST /rng/api/split    {items, full}      the figures of these items' lines, in every cluster of the change
    POST /rng/api/first    {put, levels}      what was typed on lines, saved; and their figures
    POST /rng/api/share    {line, how, …}     a line's sizes: a share typed, another curve, its own sales again, a whole category
    POST /rng/api/curves                      the size curves this person may pick
    POST /rng/api/colors   {line, colors}     a line for a style whole becomes a line for each of these colors
    POST /rng/api/own      {line, store, …}   the sizes one store gets, typed: a line of its own

**It has no sum of its own.** The figures come from ``rng.Plan`` and ``buy.First``, called as the send calls them, with each store's
report as the page last read it (``grid.by_size``). So a line reads here what its change will say. Two lines meet only where they are
about one item (a store in two clusters, a warehouse's stock), so an item's lines are worked out together, and no others.
"""

from __future__ import annotations

import datetime

import buy
import grid
import rng
from rng import num
from retailer import by_names, child, together

SET = ("first_order", "a_store_gets", "in_packs", "pack_size", "by_size", "for_warehouse", "filled_from", "level_too", "size_curve", "similar_color", "share_total", "share_rule", *buy.OF_A_RULE)
NUMBERS = ("a_store_gets", "pack_size", "for_warehouse", "share_total", "least_a_store", "most_a_store", "held_back")
BUY = ["name", "item", "item_name", "color", "cluster", "store", "does", "from_date", "similar_item", "similar_color", "moved", "modified", "rule_filled", *(k for k in SET if k != "similar_color")]
ITEMS_AT_ONCE = 60                                         # items worked out in one call
CURVES_SHOWN = 300
MOST = 1_000_000


class BuyView:
    """``Service`` gives ``lines``, ``prepared``, ``first_basis`` and ``curves``."""

    # ---- what is read ----

    def page_buy(self, door, seen, body: dict) -> dict:
        (cluster, *_), group = seen.named_clusters({"clusters": [body.get("cluster")]}), seen.group(body)
        changes, open_lines, mine = seen.work(body)
        period = seen.period(body, changes.get(mine))
        lines = door.rows(rng.LINE, BUY, [["range_change", "=", mine], ["does", "=", rng.ADD]], order_by="creation asc, name asc") if mine else []
        info = {r["name"]: r for r in by_names(lambda b: door.rows("Item", ["name", "item_name", "item_group", "image", "has_variants"], [["name", "in", b]]), {i for x in lines for i in (x["item"], x.get("similar_item"))})}
        # the change's other clusters are read too: the foot says what the whole change comes to, and an item's lines are worked out together
        every = sorted({cluster} | {x["cluster"] for x in lines if x.get("cluster") in seen.clusters and not x.get("store")})
        told = seen.readings(group, period, {s for c in every for s in seen.site.clusters[c]}, figures=False)["told"]
        under, here = set(seen.under(group)), [x for x in lines if x.get("cluster") == cluster and not x.get("store")]
        ours = lambda x: (info.get(x["item"]) or {}).get("item_group") in under      # noqa: E731
        (doc,) = door.rows(rng.CHANGE, ["name", "start_levels"], [["name", "=", mine]]) if mine else ({},)
        here.sort(key=lambda x: rng.text((info.get(x["item"]) or {}).get("item_name") or x["item"]).casefold())      # as the grid has them: a style planned by color stays where it stood
        return {"rows": [self.told(x, info) for x in here if ours(x)], "elsewhere": len(here) - sum(map(ours, here)), "items": sorted({x["item"] for x in lines if ours(x)}), "cluster": cluster, "clusters": every, "of": len(seen.site.clusters[cluster]), "start_levels": int(num(doc.get("start_levels", 1))),
                "warehouses": sorted(s for s, w in seen.site.stores.items() if not num(w.get("custom_is_retail_store")) and (seen.only is None or s in seen.only)), "stores": len({s for c in every for s in seen.site.clusters[c]}),
                "rules": [[r["name"], *(r.get(k) or ("" if k == "share_by" else 0) for k in buy.OF_A_RULE)] for r in door.rows(rng.RULE, ["name", *buy.OF_A_RULE], [], order_by="name asc")], "options": seen.options([cluster], [x for x in open_lines if x["range_change"] == mine]), **seen.dated(period), **told, **self.my_change(seen, changes, open_lines, mine)}

    @staticmethod
    def told(x: dict, info: dict) -> dict:
        """A line as the page holds it: what was typed on it."""
        row = info.get(x["item"]) or {}
        return {**{k: x.get(k) or "" for k in ("name", "item", "color", "cluster", "store", "similar_item", "similar_color", "by_size", "filled_from", "level_too", "size_curve", "share_rule", "share_by", "modified")}, "item_name": row.get("item_name") or x["item"], "image": row.get("image") or "",
                "similar_name": (info.get(x.get("similar_item")) or {}).get("item_name") or x.get("similar_item") or "", "from_date": str(x.get("from_date") or "")[:10], "first": int(buy.asks(x)), "shared": int(buy.by_share(x)), "in_packs": int(num(x.get("in_packs"))),
                **{k: num(x.get(k)) for k in NUMBERS}, "style": int(num(row.get("has_variants")))}

    def page_split(self, door, seen, body: dict) -> dict:
        doc = seen.may_change(rng.text(body.get("change")))
        return self.split(door, seen, body, doc, {rng.text(i) for i in (body.get("items") or [])[:ITEMS_AT_ONCE]}, rng.text(body.get("full")))

    @staticmethod
    def line_holds(x: dict) -> dict:
        """What a line holds, for a page that has it already."""
        return {k: x.get(k) or (0 if k in (*NUMBERS, "in_packs") else "") for k in (*SET, "modified")} | {"first": int(buy.asks(x)), "shared": int(buy.by_share(x))}

    def split(self, door, seen, body: dict, doc: dict, wanted: set, full: str = "") -> dict:
        """The lines of these items worked out as the send works them out. ``full``: the line whose sizes are open on the screen."""
        site, every = seen.site, self.lines(door, doc["name"])
        lines, (top, under) = [x for x in every if x["item"] in wanted], self.whole(door, seen, site, every)
        if not lines or top and top not in seen.under(seen.group(body)):
            return {"figs": {}, "currency": "", "left": 0, "wider": top if lines else "", "lines": {x["name"]: self.line_holds(x) for x in lines}}
        items = site.items({x["item"] for x in lines} | {x["similar_item"] for x in lines if x.get("similar_item")})
        typed_ = {x["name"]: dict(x) for x in lines}
        wrong = dict(w.split(": ", 1) for w in rng.problems(lines, items, site.clusters, site.stores, site.today))
        lines, _days = self.prepared(site, doc, [x for x in lines if x["name"] not in wrong], items)
        group, (_name, first, last) = seen.group(body), seen.period(body, doc)
        codes = {z for i in items.row if not items.row[i].get("variant_of") for z in (i, *items.opened(i))}
        book, stores = site.book({x["item"] for x in lines}), {s for x in lines for s in rng.scope(x, site.clusters)}
        for x in lines:                                      # a new item may start from the other stores of the group
            stores |= site.clusters.get(x.get("cluster") or "", set()).union(*(site.clusters[c] for c in book.member.get(x.get("store") or "", ())))
        stores &= set(site.stores)
        report = self.reports(seen, site, group, (_name, first, last), stores, codes, under)
        held, levels = together([lambda: site.held(codes), lambda: site.levels(codes)])
        week = self.paces(door, site, [x for x in lines if x["does"] == rng.ADD], items, report, first, last)
        first_ = self.first_basis(door, site, doc, lines, items, report, first, last, {full}, wrong)
        plan = rng.Plan(lines, items, site.clusters, site.stores, book, report, held, site.today, site.usual, levels, {}, last, site.mostly, first_)
        wrong.update(w.split(": ", 1) for w in first_.wrong.values()) if first_ else None
        for x in lines:
            typed_[x["name"]].update(x.get("by_rule", {}))
        out = {}
        for x in lines:
            if x["does"] == rng.ADD:
                out[x["name"]] = self.figures(plan, first_, x, items, week[x["name"]], full == x["name"])
        for name, why in wrong.items():
            out[name] = {**out.get(name, {}), "wrong": why[:1].upper() + why[1:]}
        for name, f in out.items():                          # what the line holds, so a page that was open shows it as it is
            f["line"] = self.line_holds(typed_[name])
        buys, orders = self.bought_by(plan, first_, site, items, wanted)
        return {"figs": out, "buys": buys, "orders": orders, "currency": first_.currency if first_ else "", "cost_money": first_.cost_money if first_ else "", "left": len(stores - set(report))}

    @staticmethod
    def bought_by(plan: rng.Plan, first_, site, items: rng.Items, wanted: set) -> tuple[dict, dict]:
        """({an item of the change: [[company, a size of it, the month it is needed in, units]]}, what open to buy will count of it once it is sent; {the same: [[its name and color, its code, for which store or
        warehouse, the day it is needed, a size, units, what one costs or none, its usual supplier]]}, as a buyer places it, what a warehouse holds back in it)."""
        by, out = {i: {} for i in wanted}, {i: {} for i in wanted}
        for store, pairs in plan.pairs.items() if first_ else ():
            for p in pairs:
                if p["first_kind"] == buy.TO_BUY and p["first_qty"]:
                    a, k = by.setdefault(p["ranged_item"], {}), ((site.stores.get(store) or {}).get("company") or "", p["item"], p["first_by"][:7])
                    a[k] = a.get(k, 0.0) + p["first_qty"]
                    a, k = out.setdefault(p["ranged_item"], {}), (p["named"], p["ranged_item"], store, p["first_by"], items.place(p["item"]), items.size_of(p["item"]) if items.color_of(p["item"]) in p["named"] else items.size_words(p["item"]), first_.costs.get(p["item"]), (first_.supplied.get(p["item"]) or {}).get((site.stores.get(store) or {}).get("company") or "") or "")
                    a[k] = a.get(k, 0.0) + p["first_qty"]
        return {i: [[*k, q] for k, q in ks.items()] for i, ks in by.items()}, {i: [[*k[:4], k[5], ks[k], k[6], k[7]] for k in sorted(ks, key=lambda k: k[:5])] for i, ks in out.items()}

    @staticmethod
    def whole(door, seen, site, every: list) -> tuple[str, set]:
        """(the smallest item group that holds the whole change and the items it starts like, the groups under it): what the send reads. Where
        the screen is on a smaller one, the view cannot show the split the send will make."""
        about = {r["item_group"] for r in by_names(lambda b: door.rows("Item", ["name", "item_group"], [["name", "in", b]]), {i for x in every for i in (x["item"], x.get("similar_item"))})}
        top = site.group_of(about)
        return top, set(seen.under(top)) if top else set()

    @staticmethod
    def reports(seen, site, group: str, period: tuple, stores: set, codes: set, under: set) -> dict:
        """{store: {item: the report's line}} from what the page read. A store's week of sales is of the smallest category that holds the
        whole change (``under``), as at the send: it says which store is dealt first."""
        out = {}
        for r in seen.reading_rows(group, period, stores, ["store", "size_figures"]):      # one opened at a time
            got = grid.unpack(r.get("size_figures"))
            if not got:                                      # read before its figures were kept by size
                continue
            out[r["store"]] = grid.sized(got, codes, r["store"])
            site.weeks[r["store"]], site.mostly[r["store"]] = grid.about_store(got, under)
        return out

    @staticmethod
    def figures(plan: rng.Plan, first_, x: dict, items: rng.Items, pace: tuple, full: bool) -> dict:
        y, curve = plan.of_line[x["name"]], first_.curves.get(x["name"]) if first_ else None
        f, sized = y["first"] or {}, [z for z in items.opened(x["item"], x["color"]) if items.size_of(z)]
        made = items.colors(x["item"])
        like, color = (x["similar_item"], x.get("similar_color") or "") if x.get("similar_item") else (x["item"], x["color"])
        week, cut = pace
        out = {"words": f.get("words") or [], "look": y["look"] + rng.not_bought(plan, [x]), "week": round(week, 1 if week >= 1 else 2), "rate": week, "cut": buy.cut_words(cut) if cut else "", "called": items.named_as(x), "code": x["item"], "at": x.get("store") or x.get("cluster") or "", "whose": items.called(like) + (f", {color}" if color else ""), "colors": sorted(made.values()) if len(made) > 1 and not x["color"] else [],
               "likes": sorted(items.colors(x["similar_item"]).values()) if x.get("similar_item") else [], "names": list(dict.fromkeys(items.size_of(z) for z in sorted(sized, key=items.place))), "sized": int(bool(sized)), "bought": y.get("bought", 0.0), "bought_cost": y.get("bought_cost", 0.0),
               **{k: f.get(k) or 0 for k in ("a_store", "units", "sent", "made", "value", "cost", "buys", "buys_cost", "stores", "held_back")}, "sizes": [[w, q, round(float(curve.of(w)), 1) if curve else 0, int(bool(curve and w and curve.low(w)))] for w, q in f.get("sizes") or []]}
        if full and (f or curve):                            # also where it cannot be worked out yet: a new style nothing is known of has its shares typed here
            by, units, words = {rng.fold(w): i for i, (w, _q) in enumerate(f.get("sizes") or [])}, f.get("units") or 0, {rng.fold(items.size_of(z)) for z in sized}
            rows = curve.figures() if curve else []
            out["full"] = {"by": f.get("by") or [], "held": f.get("held") or [], "share": f.get("share") or [], "curve": {"name": x.get("curve") or "", "called": curve.called, "words": curve.words(), "sold": curve.sold} if curve else None,
                           "rows": [[r["size"], r["sold"], r["from_sales"], r["yours"], r["share"], r["note"], round(float(curve.of(r["size"])) * units / 100, 1), f["sizes"][by[k]][1] if (k := rng.fold(r["size"])) in by else 0, int(k in words)] for r in rows]
                           + [[w, 0, 0, "", 0, "Not on this size curve. Type a share to plan it.", 0, f["sizes"][by[k]][1] if (k := rng.fold(w)) in by else 0, 1] for w in out["names"] if curve and rng.fold(w) not in curve.at],
                           "pack": buy.pack_of(x, [w for w, _q in f["sizes"]], curve) if f and buy.in_packs(x) else []}
        return out

    # ---- what is written ----

    def may_write(self, door, seen, body: dict) -> dict:
        """The planner's change, still hers to change."""
        doc = seen.may_change(rng.text(body.get("change")))
        if doc.get("workflow_state") != rng.DRAFT or num(doc.get("asked")):
            seen.refuse("This change was sent meanwhile. Take it back under Range change, on Planning, or pick another under This change.")
        return doc

    @staticmethod
    def clean(site, new: dict) -> dict:
        """What may be typed on a line, as the record takes it."""
        out = {}
        for k in SET:
            if k not in new:
                continue
            v = new[k]
            if k in NUMBERS:
                v = min(max(num(v), 0), 100 if k == "held_back" else MOST)
                v = int(v) if k == "pack_size" else v
            elif k == "in_packs":
                v = int(bool(v))
            elif k == "first_order":
                v = v if v in (buy.SAME, buy.SHARED) else buy.NONE
            elif k == "share_by":
                v = v if v in (buy.BY_CATEGORY, buy.BY_SIMILAR) else ""
            elif k == "level_too":
                v = v if v in ("Yes", "No") else rng.AS_THE_CHANGE
            else:
                v = rng.text(v)[:500]
                if k == "filled_from" and v and v not in site.stores:
                    continue
                v = v or (None if k in ("filled_from", "size_curve", "share_rule") else "")
            out[k] = v
        return out

    @staticmethod
    def rule(door, name: str) -> dict | None:
        return next(iter(door.rows(rng.RULE, ["name", *buy.OF_A_RULE], [["name", "=", name]])), None)

    def line_of(self, door, doc: dict, name: str) -> dict:
        return next((x for x in door.rows(rng.LINE, BUY, [["range_change", "=", doc["name"]], ["name", "=", name]])), None) or {}

    def page_first(self, door, seen, body: dict) -> dict:
        """What was typed on lines. One that somebody changed since the page showed it is not written, and is given back as it is."""
        doc, put = self.may_write(door, seen, body), {rng.text(x.get("name")): x for x in (body.get("put") or [])[:500] if isinstance(x, dict)}
        have = {x["name"]: x for x in by_names(lambda b: door.rows(rng.LINE, BUY, [["name", "in", b]]), put) if x["name"] in {r["name"] for r in door.rows(rng.LINE, ["name"], [["range_change", "=", doc["name"]]])}}
        clash = sorted(k for k, x in have.items() if rng.text(put[k].get("seen")) != x["modified"])
        new = [{"name": k, "modified": x["modified"], **self.clean(seen.site, put[k].get("set") or {})} for k, x in have.items() if k not in clash]
        for x in new:
            was, rule = have[x["name"]], x.get("share_rule") or ""
            if "share_rule" in x:                            # another rule: its four figures, in place of the last one's
                x["rule_filled"] = ""
                x.update({**(buy.of_rule({}, self.rule(door, rule) or seen.refuse("This share rule was deleted meanwhile. Pick another.")) if rule else {}), **{k: x[k] for k in buy.OF_A_RULE if k in x}})      # sent with figures of its own: as the style's last color has them, typed over the rule's
            elif was.get("share_rule") and not was.get("rule_filled") and set(x) & set(buy.OF_A_RULE):      # named on the form or in a sheet: filled in now, and what was typed over it
                x.update({**buy.of_rule(was, self.rule(door, was["share_rule"]) or {"name": was["share_rule"]}), **x})
        if new:
            clash += door.update_many(rng.LINE, new)         # the site refuses one saved a moment ago
        if "levels" in body:
            door.update(rng.CHANGE, doc["name"], {"start_levels": int(bool(body["levels"]))})
            doc["start_levels"] = int(bool(body["levels"]))
        return {**self.split(door, seen, body, doc, {x["item"] for x in have.values()}, rng.text(body.get("full"))), "clash": clash, "gone": sorted(set(put) - set(have))}

    def page_share(self, door, seen, body: dict) -> dict:
        """How a line's sizes share its buy. What is typed here is this line's own: no other line moves."""
        doc, how, said = self.may_write(door, seen, body), body.get("how"), ""
        x = self.line_of(door, doc, rng.text(body.get("line")))
        if not x:
            seen.refuse("This line was taken off meanwhile.")
        own = next((door.doc(rng.CURVE, r["name"]) for r in door.rows(rng.CURVE, ["name"], [["pair_key", "=", x["name"]]])), None)
        if how == "own":                                     # from its own sales again: what was typed, copied or read from a category goes
            if own:
                door.update(rng.CURVE, own["name"], {"modified": own["modified"], "item_group": None, "copied_from": "", "sizes": []})
            door.update(rng.LINE, x["name"], {"size_curve": None})
        elif how == "category":
            said = self.category(door, seen, body, doc, x, own)
        else:
            self.type_share(door, seen, body, doc, x, own)
        return {**self.split(door, seen, body, doc, {x["item"]}, x["name"]), "said": said}

    def category(self, door, seen, body: dict, doc: dict, x: dict, own: dict | None) -> str:
        """A line's sizes from every style of its similar item's category, in the same stores, out of what the page has read. The shares typed
        on it stand."""
        site, (name, first, last) = seen.site, seen.period(body, doc)
        about = next(r["item_group"] for r in door.rows("Item", ["name", "item_group"], [["name", "=", x.get("similar_item") or x["item"]]]))
        top, under = self.whole(door, seen, site, self.lines(door, doc["name"]))
        if top not in seen.under(seen.group(body)):
            seen.refuse(f"Pick {top} under Item group first: this change holds items of more than one.")
        items, stores = site.group_items(about), self.curve_stores(site, self.place(site, x))
        site.ranks(items)
        sizes = [z for zs in items.sizes.values() for z in zs]
        report = self.reports(seen, site, seen.group(body), (name, first, last), stores, set(sizes), under)
        sold = {z: {s for s in report if num(report[s].get(z, {}).get("sold"))} for z in sizes}
        none = {rng.fold(items.size_of(z)) for z in sizes} - {rng.fold(items.size_of(z)) for z in sizes if sold[z]}
        came = {**sold, **site.came([z for z in sizes if rng.fold(items.size_of(z)) in none], last)}      # a size no style of it sold: did it ever come?
        curve = buy.Curve(buy.curve_rows(items, sizes, report, came, stores, (last - first).days + 1, {rng.fold(r["size"]): r.get("yours") for r in (own or {}).get("sizes") or []}), len(stores))
        where = self.place(site, x)
        new = {"item_group": about, "copied_from": "", "cluster": where["cluster"] or None, "store": where["store"] or None, "sales_from": first.isoformat(), "sales_to": last.isoformat(), "read_on": site.today.isoformat(), "asked": 0, **self.read_out(curve)}
        if own:
            door.update(rng.CURVE, own["name"], {"modified": own["modified"], **new})
        else:
            own = door.insert(rng.CURVE, {"pair_key": x["name"], "curve_title": self.curve_title(site, x), "item": x.get("similar_item") or x["item"], **new})
        door.update(rng.LINE, x["name"], {"size_curve": own["name"]})
        return f"From every style in {about}: {rng.n(curve.sold)} sold in {rng.many(len(stores), 'store')}."

    @staticmethod
    def curve_title(site, x: dict) -> str:
        return f"{x.get('item_name') or x['item']}{', ' + x['color'] if x.get('color') else ''} at {x.get('store') or x.get('cluster')}"[:140]

    def type_share(self, door, seen, body: dict, doc: dict, x: dict, own: dict | None) -> None:
        """A share typed beside a size, on the line's own curve: made here from its sales, or as a copy of the one that was picked."""
        size, value = rng.text(body.get("size")), rng.text(str(body.get("value") if body.get("value") is not None else ""))
        if isinstance(bad := buy.share_typed(value), str):
            seen.refuse(f"{bad[:1].upper()}{bad[1:]}.")
        picked = x.get("size_curve") and x["size_curve"] != (own or {}).get("name")
        if picked:                                           # the other one, and every line that uses it, stays as it is
            other = door.doc(rng.CURVE, x["size_curve"])
            source = {"copied_from": rng.text(other.get("curve_title")) or other["name"], "sizes": [{k: v for k, v in r.items() if k in ("size", "sold", "stores_in", "stores_dry", "in_stock", "days_of", "yours")} for r in other.get("sizes") or []],
                      **{k: other.get(k) for k in ("item", "color", "cluster", "store", "sales_from", "sales_to")}, "item_group": None}
            rows = source["sizes"]
        else:
            source, rows = {}, [dict(r) for r in (own or {}).get("sizes") or []]
            if not rows or not ((own or {}).get("item_group") or (own or {}).get("copied_from")):      # from its sales, as they were last read
                got, stands = self.live_curve(door, seen, body, doc, x)
                source, rows = stands, got
        mine = next((r for r in rows if rng.fold(r["size"]) == rng.fold(size)), None)
        if not mine:                                         # a size that what it is read from was never made in
            rows.append(mine := {"size": size, "sold": 0})
        mine["yours"] = value
        curve = buy.Curve(buy.of_record(rows))
        new = {**source, **self.read_out(curve)}
        name = own["name"] if own else ""
        if own:
            door.update(rng.CURVE, name, {"modified": own["modified"], **new})
        else:
            name = door.insert(rng.CURVE, {"pair_key": x["name"], "curve_title": self.curve_title(seen.site, x), **new})["name"]
        if x.get("size_curve") != name:
            door.update(rng.LINE, x["name"], {"size_curve": name})

    def live_curve(self, door, seen, body: dict, doc: dict, x: dict) -> tuple[list, dict]:
        """(the rows of a line's own size curve from the sales the page read, with the shares typed before; what it is read from)."""
        site, group, period = seen.site, seen.group(body), seen.period(body, doc)
        items = site.items({x["item"]} | {i for i in [x.get("similar_item")] if i})
        ((x,), _days) = self.prepared(site, doc, [dict(x)], items)
        site.ranks(items)
        where = self.place(site, x)
        source, color = (x["similar_item"], x.get("similar_color") or "") if x.get("similar_item") else (x["item"], x["color"])
        report = self.reports(seen, site, group, period, self.curve_stores(site, where), set(items.opened(source, color)), set())
        curve = self.curves(door, site, [{**x, "first_order": buy.SAME}], items, report, period[1], period[2], {x["name"]})[x["name"]]
        return curve.figures(), {"item": source, "color": color, "cluster": where["cluster"] or None, "store": where["store"] or None, "sales_from": period[1].isoformat(), "sales_to": period[2].isoformat(), "read_on": site.today.isoformat()}

    def page_curves(self, door, seen, body: dict) -> dict:
        """The curves a line may use: those of stores this person may see, the newest first."""
        rows = door.rows(rng.CURVE, ["name", "curve_title", "cluster", "store", "item_group", "pair_key", "sold"], [["sold", ">", 0]], order_by="modified desc", limit=CURVES_SHOWN)
        return {"curves": [[r["name"], r.get("curve_title") or r["name"], num(r.get("sold"))] for r in rows if (r["cluster"] in seen.clusters if r.get("cluster") else r.get("store") in seen.selling if r.get("store") else seen.only is None)]}

    def page_colors(self, door, seen, body: dict) -> dict:
        """A line for a style whole becomes one for each of these colors: a first order is given color by color."""
        doc = self.may_write(door, seen, body)
        x = self.line_of(door, doc, rng.text(body.get("line")))
        if not x or x.get("color"):
            seen.refuse("This line was changed meanwhile. Look at it again.")
        made = seen.site.items({x["item"]}).colors(x["item"])
        want = [made[k] for k in dict.fromkeys(rng.fold(c) for c in body.get("colors") or []) if k in made]
        if not want:
            seen.refuse("Tick at least one color.")
        there = {rng.fold(r.get("color")) for r in door.rows(rng.LINE, ["color", "cluster", "store"], [["range_change", "=", doc["name"]], ["item", "=", x["item"]]]) if (r.get("cluster") or "", r.get("store") or "") == (x.get("cluster") or "", x.get("store") or "")}
        (days,) = door.rows(rng.LINE, ["from_date", "stop_on", "last_day", "filled"], [["name", "=", x["name"]]])
        copy = {**{k: x.get(k) for k in ("item", "cluster", "store", "does", "similar_item", "similar_color", "level_too")}, **days, "range_change": doc["name"], "doctype": rng.LINE}
        door.insert_many([{**copy, "color": c} for c in want if rng.fold(c) not in there])
        door.delete(rng.LINE, x["name"])
        return {"made": len(want)}

    def page_own(self, door, seen, body: dict) -> dict:
        """What one store gets of each size, typed. It becomes the store's own line, a copy of its cluster's but for the quantities."""
        doc, store = self.may_write(door, seen, body), rng.text(body.get("store"))
        x = self.line_of(door, doc, rng.text(body.get("line")))
        if not x or store not in seen.selling:
            seen.refuse("This line was taken off meanwhile, or the store is not one of yours.")
        sizes = [(rng.text(s), int(min(max(num(q), 0), MOST))) for s, q in (body.get("sizes") or [])[:200]]
        total, words = sum(q for _s, q in sizes), buy.sizes_said((s, q) for s, q in sizes if s)
        new = {"first_order": buy.SAME if total else buy.NONE, "a_store_gets": total, "in_packs": 0, "pack_size": 0, "by_size": words if total else "", "for_warehouse": 0}
        there = door.rows(rng.LINE, ["name", "modified", "color"], [["range_change", "=", doc["name"]], ["item", "=", x["item"]], ["store", "=", store], ["does", "=", rng.ADD]])
        mine = next((r for r in there if rng.fold(r.get("color")) == rng.fold(x.get("color"))), None)
        if mine:
            door.update(rng.LINE, mine["name"], {"modified": mine["modified"], **new})
            name = mine["name"]
        else:
            (days,) = door.rows(rng.LINE, ["from_date", "stop_on", "last_day", "filled"], [["name", "=", x["name"]]])
            name = door.insert(rng.LINE, {**{k: x.get(k) for k in ("item", "color", "does", "similar_item", "similar_color", "level_too", "filled_from")}, **days, **new, "store": store, "range_change": doc["name"]})["name"]
        return {"line": name}
