"""S94 — the week: the view *By week* of the page *Open to buy*, and the *Trading weeks* the pass keeps. A part of the service (``app.Service``), in a file of its own; ``week.py`` holds the sums
and the words.

    POST /rng/api/otb_week     one company's categories and stores in one week, or the last four; and one category week by week over a season, with where it ends at this rate
    POST /rng/api/otb_where    the stores of one category, or the categories of one store, in the same weeks; of the two together, the styles and sizes: worked out then and never kept
    in the pass                ``keep_weeks``: the *Trading weeks* of the categories of the first two levels, and of those with a budget; once a day

**Sales are read as *Sales vs last year* reads them** (S93, ``samples/s93_sales_vs_last_year``): the tills' sales but for orders and quotations, and the invoices no till's day close made and that are
no opening balance; before tax, returns taken off. The site adds them up; no sale, customer or cashier is read. Two years of them by day, with the stock ledger, are one reading a day (``making.py``).
Which stores sold them is read when the page asks, for at most four weeks and the same four a year before: 1.2 million till lines answer a week in 0.6 s (measured).
"""

from __future__ import annotations

import datetime
import json
import time

import grid
import otb
import rng
import week
from page import refuse
from retailer import Late, Site, TenantError, batches, by_names, child, together

TILL, TILL_LINE, INVOICE, INVOICE_LINE = "POS Invoice", "POS Invoice Item", "Sales Invoice", "Sales Invoice Item"
NOT_SOLD = ["Order", "Delivery", "Quotation"]      # what an order sold is on its Sales Invoice
PIECES = 13                          # two years of the tills' sales in this many reads, three at once: eight weeks each, so that one ends in its time on a large chain
LATE_DAYS = 90                       # an order older than that is one nobody closed
FOUR = 4                             # the weeks looked at together, at most
SEASON = (-13, 12)                   # what the page opens on: thirteen weeks behind and thirteen ahead, this one the first of them
ROW = ["name", "item_group", "week", "pair_key", "sales", "last_year", "units", "units_last_year", "cost", "margin", "planned_sales", "stock_at_end", "stock_units", "last_day", "arrived", "arrived_units", "still_to_come", "last_whole_week", "stock_turn", "turn_weeks", "year_cost", "average_stock", "part_of"]
WORDS = ("name", "item_group", "week", "pair_key", "last_day", "part_of")


class TradingWeeks:
    """``Service`` gives ``sales_of``, ``otb_kept``, ``budget_rows`` and ``now``."""

    # ---- what is read ----------------------------------------------------------------------------------------------------------

    @staticmethod
    def weeks_from(site: Site) -> datetime.date:
        """The first day of the ledger that the weeks need."""
        return week.first_of(site.today, site.week_starts) - datetime.timedelta(days=7 * week.HEAD)

    @staticmethod
    def sales_of_kind(kind: str, company: str) -> tuple[str, list]:
        """(the record of its lines, which of its papers are sales)."""
        mine = [["docstatus", "=", 1], ["company", "=", company]]
        return (TILL_LINE, [*mine, ["transaction_mode", "not in", NOT_SOLD]]) if kind == TILL else (INVOICE_LINE, [*mine, ["is_consolidated", "=", 0], ["is_opening", "!=", "Yes"]])

    @staticmethod
    def sales_rows(door, kind: str, company: str, first: datetime.date, last: datetime.date, by: dict, more=(), only=()) -> list:
        """The lines sold between two days, added up by the site. ``by`` {what a column is called: the field}."""
        line, sold = TradingWeeks.sales_of_kind(kind, company)
        return door.rows(kind, [*(f"{f} as {k}" for k, f in by.items()), f"sum({child(line, 'base_net_amount')}) as net", f"sum({child(line, 'stock_qty')}) as units"],
                         [*sold, ["posting_date", "between", [first.isoformat(), last.isoformat()]], *only, *([line, *m] for m in more)], group_by=", ".join(by))

    def sold_by_day(self, door, site: Site, company: str) -> list:
        """Two years of sales by item group and day, and a week more: whether the first of them has a year before it."""
        start = week.first_of(site.today, site.week_starts) - datetime.timedelta(days=7 * (week.BACK + week.YEAR + 1))
        step = ((site.today - start).days // PIECES) + 1
        spans = [(start + datetime.timedelta(days=step * i), min(site.today, start + datetime.timedelta(days=step * (i + 1) - 1))) for i in range(PIECES)]
        by = lambda line: {"category": child(line, "item_group"), "day": "posting_date"}      # noqa: E731
        return [r for rows in together([*(lambda s=s: self.sales_rows(door, TILL, company, *s, by(TILL_LINE)) for s in spans), lambda: self.sales_rows(door, INVOICE, company, start, site.today, by(INVOICE_LINE))], 3) for r in rows]

    @staticmethod
    def weeks_kept(site: Site, shelf: list, sold: list, came: list, moved: list, clock: str) -> str:
        """The day's reading by the week, packed. ``moved`` the ledger's rows by day and kind of paper."""
        from making import SOLD
        start, goods, began = week.first_of(site.today, site.week_starts), {}, ""
        at = lambda r: (datetime.date.fromisoformat(str(r["day"])[:10]) - start).days // 7      # noqa: E731
        for r in sold:
            if r.get("category") and (rng.num(r["net"]) or rng.num(r["units"])):
                week.put(goods, r["category"], at(r), week.NET, rng.num(r["net"]))
                week.put(goods, r["category"], at(r), week.UNITS, rng.num(r["units"]))
                then = datetime.timedelta(days=7 * week.YEAR)      # a year on: is the day still in the month its week begins in?
                if otb.month_of(datetime.date.fromisoformat(str(r["day"])[:10]) + then) == otb.month_of(start + datetime.timedelta(days=7 * at(r)) + then):
                    week.put(goods, r["category"], at(r), week.NET_HEAD, rng.num(r["net"]))
                began = min(began or str(r["day"])[:10], str(r["day"])[:10])
        for r in moved:
            if not r.get("category"):
                continue
            week.put(goods, r["category"], at(r), week.MOVED, rng.num(r["amount"]))
            week.put(goods, r["category"], at(r), week.MOVED_UNITS, rng.num(r["units"]))
            if r["kind"] in SOLD:
                week.put(goods, r["category"], at(r), week.COST, -rng.num(r["amount"]))
        for r in came:
            if r.get("category"):
                week.put(goods, r["category"], at(r), week.CAME, rng.num(r["amount"]))
                week.put(goods, r["category"], at(r), week.CAME_UNITS, rng.num(r["units"]))
        held: dict = {}
        for r in shelf:
            if r.get("category"):
                held[r["category"]] = [a + rng.num(b) for a, b in zip(held.get(r["category"]) or [0.0, 0.0], (r["amount"], r["units"]))]
        return grid.pack({"start": start.isoformat(), "goods": {g: {k: [round(x, 2) for x in v] for k, v in ks.items()} for g, ks in goods.items()}, "shelf": held, "began": began, "read_at": clock})

    def weeks_of(self, door, site: Site, company: str, fresh: bool = False) -> tuple[week.Kept, dict]:
        """(the day's reading by the week, its record); made now where there is none for today, or the week starts on another day since."""
        key = rng.key_of("sales at cost", company)
        read = lambda: next(iter(door.rows(rng.READING, ["name", "read_at", "size_figures", "written_on"], [["pair_key", "=", key]])), None) or {}      # noqa: E731
        row = {} if fresh else read()
        kept = week.Kept(**grid.unpack(row["size_figures"])) if row.get("size_figures") and str(row.get("read_at") or "")[:10] == site.today.isoformat() else None
        if not kept or kept.start != week.first_of(site.today, site.week_starts).isoformat():
            self.sales_of(door, site, company, True)
            row = read()
            if not row.get("size_figures"):
                raise TenantError("the tills' sales were not read")
            kept = week.Kept(**grid.unpack(row["size_figures"]))
        return kept, row

    def trading_of(self, door, site: Site, company: str, tree: otb.Tree, kept: week.Kept, rows: list, fresh: bool = False) -> week.Trading:
        since = min(otb.month_of(site.today), otb.month_of(kept.start))
        basis = self.otb_kept(door, site, company, since, fresh=fresh)
        return week.Trading(otb.Open(tree, basis, self.budgets_of(rows), site.today), kept, {k: t.sales for k, t in self.typed_of(rows).items() if t.sales is not None})

    def where_read(self, door, site: Site, company: str, t: week.Trading, weeks: list) -> week.Where:
        """Which stores sold in these weeks and the same weeks a year before, by item group; and what each holds now. Kept in this process for ten minutes, so that the next press answers at once."""
        k = (getattr(door, "base", ""), company, t.start, tuple(weeks), t.read_at)
        at, got = self.looked.get(k, (0.0, None))
        if not got or time.monotonic() - at > 600:
            tills, stock, *sold = together([
                lambda: {p["name"]: p.get("warehouse") or "" for p in door.rows("POS Profile", ["name", "warehouse"], [["company", "=", company]])},
                lambda: door.rows("Bin", ["item_code.item_group as category", "warehouse as store", "sum(stock_value) as amount", "sum(actual_qty) as units"], [["warehouse.company", "=", company]], group_by="category, store"),
                *(lambda x=x: (x, self.sales_rows(door, x[0], company, t.first(x[2] - week.YEAR * x[1]), t.last(x[2] - week.YEAR * x[1]), self.by_store_of(x[0]))) for x in ((kind, y, w) for w in weeks for y in (0, 1) for kind in (TILL, INVOICE)))], 6)
            cells, shelf = {}, {}
            for (kind, y, w), rows in sold:
                for r in rows:
                    if not r.get("category") or not (rng.num(r["net"]) or rng.num(r["units"])):
                        continue
                    store = tills.get(r.get("till"), "") if kind == TILL else r.get("store") or r.get("against") or r.get("place") or ""      # an invoice's own store, that of the one it gives back, its line's
                    c = cells.setdefault((r["category"], store, y, w), [0.0, 0.0])
                    c[0] += rng.num(r["net"])
                    c[1] += rng.num(r["units"])
            for r in stock:
                shelf[r["category"], r["store"]] = [a + rng.num(b) for a, b in zip(shelf.get((r["category"], r["store"])) or [0.0, 0.0], (r["amount"], r["units"]))]
            got = (cells, shelf)
            self.looked = {x: v for x, v in self.looked.items() if time.monotonic() - v[0] <= 600} | {k: (time.monotonic(), got)}
        return week.Where(t, weeks, *got)

    @staticmethod
    def by_store_of(kind: str) -> dict:
        line = TradingWeeks.sales_of_kind(kind, "")[0]
        return {"category": child(line, "item_group"), **({"till": "pos_profile"} if kind == TILL else {"store": "set_warehouse", "against": "return_against.set_warehouse", "place": child(line, "warehouse")})}

    # ---- the page's calls -----------------------------------------------------------------------------------------------------------

    @staticmethod
    def span_of(body: dict) -> list:
        """The weeks looked at: one that is over, or the last four."""
        w = body.get("span")
        k = int(rng.num(w)) if w not in (None, "", "4") else 0
        return [k] if -week.BACK <= k < 0 else list(range(-FOUR, 0)) if w == "4" else [-1]

    def week_basis(self, door, seen, body: dict, fresh: bool) -> tuple:
        company = self.otb_firm(door, seen, body)
        rows, (kept, _row) = together([lambda: self.budget_rows(door, company=company), lambda: self.weeks_of(door, seen.site, company, bool(body.get("fresh")))])
        t = self.trading_of(door, seen.site, company, otb.Tree(list(seen.groups.values())), kept, rows, fresh)
        return company, t, self.where_read(door, seen.site, company, t, self.span_of(body))

    def page_otb_week(self, door, seen, body: dict) -> dict:
        """A category's cell is [sales, units, last year's sales and units, the same stores this year against last in per cent, cost, planned at cost, stock at the end at cost and in units, what arrived at
        cost and in units], and where its plan is that of categories under it, what those have planned and what they cost; a store's [sales, units, last year's two, itself against last year, what the plan asks of it, what it sold of that, stock now at cost and in units, the weeks compared]."""
        start, picked = week.first_of(seen.site.today, seen.site.week_starts), [rng.day(body.get(k)) for k in ("from_day", "to_day")]
        a, b = (int(rng.num(body.get(k))) if body.get(k) not in (None, "") else d for k, d in zip(("from_week", "to_week"), SEASON))
        if all(picked) and (picked[1] - start).days // 7 >= -FOUR:      # the season she picked last, until it is a month over
            a, b = ((d - start).days // 7 for d in picked)
        a = min(max(a, -week.BACK), week.AHEAD)
        b = min(max(a, b), week.AHEAD)
        _company, t, w = self.week_basis(door, seen, body, not body.get("again"))
        ks, end = w.weeks, w.weeks[-1]
        has, mine, planned = all(t.has_last(k) for k in ks), w.departments(), [g for g in t.tree.order if t.plan_of(g, ks) is not None]
        out = []
        for g in t.tree.order:
            f = mine.get(g) or [0.0] * 6
            came = [sum(t.arrived(g, k)[i] for k in ks) for i in (0, 1)]
            cell = [*f[:2], *(f[2:4] if has else (None, None)), week.change(f[4], f[5]), t.sum(g, ks, week.COST), t.plan_of(g, ks), t.stock(g, end), t.stock(g, end, True), *came]
            if cell[6] is None and (tops := t.tree.tops(h for h in planned if g in t.tree.above[h])):      # planned one level down: what those have planned, beside what the same ones cost
                cell += [sum(t.plan_of(h, ks) for h in tops), sum(t.sum(h, ks, week.COST) for h in tops)]
            out.append([g, t.tree.depth(g), _cents(cell) if any(round(v or 0, 2) for v in cell) else 0])
        total = next((r[2] for r in out if not r[1] and r[2]), 0)
        category = rng.text(body.get("category"))
        if category not in seen.groups:
            category = max((r for r in out if r[2] and r[1] == 1), key=lambda r: r[2][0], default=[""])[0]
        return {"weeks": [[k, t.first(k).isoformat(), t.last(k).isoformat()] for k in range(-week.BACK, week.AHEAD + 1)], "season": [a, b], "span": [ks[0], end], "rows": out, "total": total, "stores": self.store_rows(w, None),
                "category": category, "sheet": self.sheet(t, category, a, b) if category else [], "said": week.rate_said(t.at_rate(category, a, b), category) if category else [],
                "since": "" if t.has_last(-week.BACK) else self.since_said(t), "plans": int(bool(planned)), "some_plan": int(bool(t.plans)), "read_at": t.open.basis.read_at, "sales_at": t.read_at}

    @staticmethod
    def since_said(t: week.Trading) -> str:
        if not t.began:
            return "No sales are kept in iVendNext yet."
        k = next(k for k in range(-week.BACK, 10 * week.YEAR) if t.has_last(k))
        return f"Sales are kept in iVendNext since {week.said(t.began)}, so last year answers from the week of {week.said(t.first(k))}."

    @staticmethod
    def sheet(t: week.Trading, g: str, a: int, b: int) -> list:
        """One category week by week: [week, sales, units, last year's two, cost, planned at cost, stock at its end at cost and in units, arrived at cost and in units, still to come at cost and in units]; what
        a week that is not there yet cannot have is empty."""
        out = []
        for k in range(a, b + 1):
            gone = [t.of(g, k, week.NET), t.of(g, k, week.UNITS)] if k <= 0 else [None, None]
            stock = [t.stock(g, k), t.stock(g, k, True)] if k <= 0 else [None, None]
            out.append([k, *_cents([*gone, t.last_year(g, k), t.last_year(g, k, week.UNITS), t.of(g, k, week.COST) if k <= 0 else None, t.planned(g, k), *stock, *(t.arrived(g, k) if k <= 0 else (None, None)), *(t.to_come(g, k) if k >= 0 else (None, None))])])
        return out

    @staticmethod
    def store_rows(w: week.Where, category: str | None) -> list:
        """[[a store, its cell]], the one furthest behind what the plan asks of it first; without a plan, the one that lost most on last year."""
        up, out, asked = w.t.tree.above, [], w.asked(category)
        held = w.stock_by(lambda g, s: (s,) if not category or category in up.get(g, ()) else ())
        for s, f in w.by_store(category).items():
            out.append([s, [*_cents([*f[:4], week.change(f[4], f[5]), *(asked.get(s) or (None, None)), *(held.get(s) or (0.0, 0.0))]), len(f[6])]])
        return sorted(out, key=_behind)

    def page_otb_where(self, door, seen, body: dict) -> dict:
        """``category``: its stores; ``store``: its categories, each beside what the plan asks of it; both: the styles of the one at the other."""
        _company, _t, w = self.week_basis(door, seen, body, False)
        category, store = rng.text(body.get("category")), body.get("store")
        if category in seen.groups and isinstance(store, str) and store:
            if store not in seen.site.stores:
                refuse("This store was not found. Press Back, and pick it again.")
            rows, under = self.styles_at(door, seen.site, _company, w, seen.under(category), store), set(seen.under(category))
            late = {k: v for k, v in (w.t.open.basis.due_on or {}).items() if k[0] in under and rng.day(k[1]) < seen.site.today and rng.day(k[1]) >= seen.site.today - datetime.timedelta(days=LATE_DAYS)}      # for the whole chain: an order names no store
            return {"styles": rows, "said": week.behind_said([(r[1], r[2][0], r[2][2]) for r in rows], category, store) if rows and all(w.t.has_last(k) for k in w.weeks) else "",      # in a first year there is nothing to be less than, and the page says so
                    "late": f"{rng.n(sum(v[1] for v in late.values()))} units of {category} are late from your suppliers, for the whole chain, since {rng.said(first := min(k[1] for k in late))}" + (": press Late on Open to buy to see which." if w.t.open.counts_late(otb.month_of(first)) or otb.month_of(first) == w.t.open.now else ".") if late else ""}
        if category in seen.groups:
            return {"stores": self.store_rows(w, category), "pace": w.pace(category)}
        if not isinstance(store, str) or store not in w.stores:
            refuse("Press a category or a store.")
        rows, tree, asked = [], w.t.tree, w.asked_in(store)
        held = w.stock_by(lambda g, s: tree.above.get(g, ()) if s == store else ())
        for g, f in w.departments(store).items():
            rows.append([g, tree.depth(g), [*_cents([*f[:4], week.change(f[4], f[5]), *(asked.get(g) or (None, None)), *(held.get(g) or (0.0, 0.0))]), len(f[6])]])
        return {"rows": sorted(rows, key=lambda r: tree.place[r[0]])}

    def styles_at(self, door, site: Site, company: str, w: week.Where, groups: list, store: str) -> list:
        """The styles of some item groups at one store in the weeks looked at, the one that lost most on last year first: [style, its name, [sales, units, last year's two, in stock now], the sizes there are
        none left of, [[a size, the same five figures]], what to know]. A size nobody sold or holds there is left out."""
        t, ks, parts = w.t, w.weeks, batches(groups)
        spans, tills = [(t.first(ks[0] - week.YEAR * y), t.last(ks[-1] - week.YEAR * y)) for y in (0, 1)], [p["name"] for p in door.rows("POS Profile", ["name"], [["warehouse", "=", store], ["company", "=", company]])]
        own = {k: f for k, f in self.by_store_of(INVOICE).items() if k != "category"}
        reads = [(y, lambda y=y, b=b, p=p: self.sales_rows(door, TILL, company, *spans[y], {"item": child(TILL_LINE, "item_code")}, [["item_group", "in", b]], [["pos_profile", "in", p]])) for y in (0, 1) for b in parts for p in batches(tills)]
        reads += [(y, lambda y=y, b=b: [r for r in self.sales_rows(door, INVOICE, company, *spans[y], {"item": child(INVOICE_LINE, "item_code"), **own}, [["item_group", "in", b]]) if (r.get("store") or r.get("against") or r.get("place")) == store]) for y in (0, 1) for b in parts]
        reads += [(2, lambda b=b: door.rows("Bin", ["item_code as item", "sum(actual_qty) as units"], [["warehouse", "=", store], ["item_code.item_group", "in", b]], group_by="item")) for b in parts]
        cells: dict = {}
        for (y, _read), rows in zip(reads, together([r for _y, r in reads], 4)):
            for r in rows:
                c = cells.setdefault(r["item"], [0.0] * 5)
                if y < 2:
                    c[2 * y] += rng.num(r["net"])
                    c[2 * y + 1] += rng.num(r["units"])
                else:
                    c[4] += rng.num(r["units"])
        items, by = site.items(cells), {}
        site.ranks(items)
        here = {((items.row.get(i) or {}).get("variant_of") or i, items.color_of(i)) for i, c in cells.items() if any(c[:4]) or c[4] > 0}
        cells = {i: c for i, c in cells.items() if ((items.row.get(i) or {}).get("variant_of") or i, items.color_of(i)) in here}      # a color, or a style, that is long gone from the store has nothing to say of these weeks
        for i in sorted(cells, key=lambda i: (items.color_of(i).casefold(), items.place(i), i)):
            by.setdefault((items.row.get(i) or {}).get("variant_of") or i, []).append(i)
        names, book = {r["name"]: r.get("item_name") for r in by_names(lambda b: door.rows("Item", ["name", "item_name"], [["name", "in", b]]), by)}, site.book(by)
        ranged = {s for s, ii in by.items() if any(book.first_day(store, s, site.today, c) for c in {items.color_of(i) for i in ii})}
        out = []
        for s, ii in by.items():
            gone, sized = [i for i in ii if cells[i][4] <= 0], [i for i in ii if i != s]
            out.append([s, names.get(s) or s, _cents([sum(cells[i][k] for i in ii) for k in range(5)]), "" if not gone else "All of it" if len(gone) == len(ii) else rng.named((items.size_words(i) for i in gone), 12),
                        [[items.size_words(i), _cents(cells[i])] for i in sized], "Not in its range now" if ranged and s not in ranged else ""])
        return sorted(out, key=lambda r: (r[2][0] - r[2][2], r[1]))

    # ---- the pass ----------------------------------------------------------------------------------------------------------------

    def keep_weeks(self, door, site: Site, end: float) -> int:
        """The *Trading weeks* of each company that has stores, once a day: what changed since is written, a new week is made and one a year old goes. One cut off goes on with the next pass."""
        done, tree = 0, None
        for company in sorted({w["company"] for w in site.stores.values() if rng.num(w.get("custom_is_retail_store")) and w.get("company")}):
            key, today = rng.key_of("sales at cost", company), site.today.isoformat()
            read = next(iter(door.rows(rng.READING, ["written_on", "read_at", "size_figures"], [["pair_key", "=", key]])), {})
            if str(read.get("read_at") or "")[:10] == today and (str(read.get("written_on") or "")[:10] == today or not read.get("size_figures") and read["read_at"][:13] == self.otb_clock(site)[:13]):
                continue                                     # written; or the tills did not answer this hour, and are asked again in the next
            from making import TIME_FOR_SALES
            if end - time.monotonic() < TIME_FOR_SALES:
                raise Late
            try:
                kept, row = self.weeks_of(door, site, company)
            except TenantError as e:                         # the other companies' weeks do not wait for it
                print(json.dumps({"weeks_not_read": e.code or 0}), flush=True)
                continue
            tree, rows = tree or otb.Tree(door.rows("Item Group", ["name", "lft", "rgt"], [])), self.budget_rows(door, company=company)
            t = self.trading_of(door, site, company, tree, kept, rows, True)
            done += self.write_weeks(door, company, t, {g for g in tree.order if 0 < tree.depth(g) <= 2} | {r["item_group"] for r in rows if r["item_group"] in tree.above}, end)
            door.update(rng.READING, row["name"], {"written_on": today})
        return done

    @staticmethod
    def write_weeks(door, company: str, t: week.Trading, categories: set, end: float) -> int:
        have, new, old = {r["pair_key"]: r for r in door.rows(rng.WEEK, ROW, [["company", "=", company]])}, [], []
        for g in (g for g in t.tree.order if g in categories):
            turn = t.turn(g) or {}
            for k in range(-week.BACK, week.AHEAD + 1):
                body, key = TradingWeeks.beside(t, g, k, turn if k == -1 else {}), rng.key_of("week", company, g, t.first(k).isoformat())
                was = have.pop(key, None)
                if not any(v for f, v in body.items() if f not in (*WORDS, "last_whole_week") and (k <= 0 or f in ("planned_sales", "still_to_come"))):      # last year alone is no news of a week ahead
                    if was:
                        have[key] = was
                elif not was:
                    new.append({"doctype": rng.WEEK, "company": company, "item_group": g, "week": t.first(k).isoformat(), "pair_key": key, "read_at": t.read_at, **body})
                elif any(str(was.get(f) or "")[:10] != v[:10] if f in WORDS else round(rng.num(was.get(f)), 2) != v for f, v in body.items()):
                    old.append({"name": was["name"], "read_at": t.read_at, **body})
        for i in range(0, max(len(new), len(old)), 200):
            if time.monotonic() > end:
                raise Late
            if new[i:i + 200]:
                door.insert_many(new[i:i + 200])
            if old[i:i + 200] and (lost := door.update_many(rng.WEEK, old[i:i + 200])):
                raise TenantError(f"{len(lost)} trading weeks could not be saved", 417)
        for r in have.values():                              # a year old, of a category that lost its budget, or from before the week started on another day
            if time.monotonic() > end:
                raise Late
            door.delete(rng.WEEK, r["name"])
        return len(new) + len(old) + len(have)

    @staticmethod
    def beside(t: week.Trading, g: str, k: int, turn: dict) -> dict:
        """What a trading week's record holds; an empty number where a week that is not there yet has none."""
        sold = [t.of(g, k, f) if k <= 0 else 0 for f in (week.NET, week.UNITS, week.COST)]
        out = {"sales": sold[0], "units": sold[1], "cost": sold[2], "margin": week.margin(sold[0], sold[2]), "last_year": t.last_year(g, k), "units_last_year": t.last_year(g, k, week.UNITS), "planned_sales": t.planned(g, k),
               "stock_at_end": t.stock(g, k) if k <= 0 else 0, "stock_units": t.stock(g, k, True) if k <= 0 else 0, "arrived": t.arrived(g, k)[0] if k <= 0 else 0, "arrived_units": t.arrived(g, k)[1] if k <= 0 else 0, "still_to_come": t.to_come(g, k)[0] if k >= 0 else 0,
               "last_whole_week": int(k == -1), "stock_turn": turn.get("turn") and round(turn["turn"], 2), "turn_weeks": turn.get("over"), "year_cost": turn.get("cost"), "average_stock": turn.get("average")}
        return {**{f: round(v or 0, 2) + 0 for f, v in out.items()}, "last_day": t.last(k).isoformat(), "part_of": "".join(t.tree.above[g][1:-1][:1])}      # a list of both told nobody which are the departments


def _behind(row: list):
    """A store far behind what the plan asks of it stands first, then by what it lost on last year; a store with nothing to compare stands last."""
    c = row[1]
    return (0, c[6] - c[5], row[0]) if c[5] is not None else (1, c[0] - c[2], row[0]) if c[4] is not None else (2, -c[0], row[0])


def _cents(values: list) -> list:
    return [None if v is None else round(v, 2) + 0 for v in values]
