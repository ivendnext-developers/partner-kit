"""S95 — from an approved plan to the tills and the stores: what the service's pass does once somebody has said yes.

    approved   the plan is frozen as it was approved (``offers.freeze``) and set up at the tills. One that was changed after it was checked, or that
               something stands in the way of by now, is not: the plan says so, and the tills keep the copy they have.
    level      the plan's promotions are read and compared with the copy; one that differs is written again from it, one the copy does not
               name is unticked, and each store whose prices changed gets a notice
    over       a plan that was stopped, or whose last day has passed: every promotion of it is unticked and its results are written

Everything here reads the frozen copy, never the tables a person edits. It writes on the app's own records and on promotions whose id starts
with a plan's number (``MDP-00012-S1-1``), and on nothing else. Each piece may be done again from the start: what is right already is left alone.
"""

from __future__ import annotations

import json

import mdp
import offers
from retailer import OFFER, Site, TenantError, together

NO_STEP = ("WorkflowPermissionError", "WorkflowTransitionError")      # the site's own workflow does not let the app take this step
NEWS = 20                                      # lines of prices that changed; the rest are counted


def by_whom(user) -> str:
    return mdp.text(user) or "somebody"


class Tills:
    """What ``app.Service`` does past the yes."""

    @staticmethod
    def of_copy(copy: dict) -> mdp.Plan:
        """The copy as a plan again, for the sums: each line at the percentages it was approved with."""
        def line(item, off):
            return {"item": item, "starts_at": next((str(n) for n, p in enumerate(off, 1) if p), "1"), **{f"own_{n}": f"{p:g}" for n, p in enumerate(off, 1) if p}}
        return mdp.Plan({"plan_title": copy["title"], "last_day": copy["last"], "stores": [{"store": s} for s in copy["stores"]], "steps": [{"from_date": s["first"] or s["date"], "percent": s["percent"]} for s in copy["steps"]],
                         "lines": [line(i, off) for i, off in copy["lines"].items()], "sold_from": copy["on"]})

    def copied(self, site: Site, copy: dict, end: float, every: bool = False) -> tuple[mdp.Work, dict, dict]:
        plan = self.of_copy(copy)
        facts, money, _bare, _know = self.facts(site, plan, end, every)
        work = mdp.Work(plan, facts, money, site.today)
        return work, facts, work.run()

    # ---- the yes ----

    def approved(self, door, site: Site, name: str, end: float) -> None:
        doc = door.doc(mdp.PLAN, name)
        if doc.get("stage") != mdp.ASKS:
            return                                           # stopped, or taken back, while the plans before it were set up
        was = offers.read(doc) if mdp.num(doc.get("on_tills")) else {}
        plan, by = mdp.Plan(doc), by_whom(doc.get("modified_by"))
        if offers.typed(doc) != doc.get("checked_as"):
            way = ["The plan was changed after it was checked, so what was approved is not what was checked."]
        else:
            facts, money, bare, _know = self.facts(site, plan, end)
            work = mdp.Work(plan, facts, money, site.today)
            got = work.run()
            way = self.way(door, site, doc, plan, work, bare, was)
        if way:
            door.update(mdp.PLAN, name, {"stage": mdp.HELD, "checked": 0, "in_the_way": mdp.first_of(way), "modified": doc["modified"], "tills_words": (
                "Approved, but this change is not on the tills: they keep the plan approved before." if was else "Approved, but not on the tills.") + " Change the plan and send it again."})
            return
        copy = offers.freeze(plan, work, got, was, site.today, by)
        steps = doc.get("steps") or []
        for row, s in zip(steps, copy["steps"]):
            row["at_tills"] = self.step_words(s, copy)
        door.update(mdp.PLAN, name, {
            "as_approved": json.dumps(copy, ensure_ascii=False), "on_tills": 1, "stage": mdp.LIVE, "checked": 0, "behind": 1, "in_the_way": "", "changes": "", "approved_by": by, "approved_on": site.now.strftime("%Y-%m-%d %H:%M:%S"),
            "steps": steps, "tills_words": f"The tills follow this plan as {by} approved it on {mdp.said(site.today, True)}."[:140], "modified": doc["modified"]})
        self.level(door, site, name, end)

    @staticmethod
    def step_words(s: dict, copy: dict) -> str:
        """What the tills have of one step, for its row."""
        run = {x["n"]: (a, b) for x, a, b in offers.runs(copy)}.get(s["n"])
        if not run:
            return "Not run: the plan was approved after its dates."
        late = "" if s["first"] == s["date"] else f", planned for {mdp.said(mdp.day(s['date']))}"
        return f"{mdp.pct(s['percent'])} from {mdp.said(run[0])} to {mdp.said(run[1])}{late}"

    # ---- the compare ----

    def level(self, door, site: Site, name: str, end: float) -> str:
        """The plan's promotions as its copy says, and each store told. What it did, or ''."""
        doc = door.doc(mdp.PLAN, name)
        copy = offers.read(doc)
        work, facts, got = self.copied(site, copy, end)
        codes = {c for its in facts["sizes"].values() for c in its}
        units = site.units(codes, facts["items"])
        had = site.own(name)
        want = offers.wanted(name, copy, {i: {c: units[c] for c in cs} for i, cs in facts["sizes"].items()}, had, site.today)
        todo, failed = offers.in_order(had, want, site.today), ""
        for k, pid in enumerate(todo):
            try:
                if pid in had:
                    door.update(OFFER, pid, offers.body(want[pid]) if pid in want else offers.untick(had[pid]))
                else:
                    door.insert(OFFER, offers.body(want[pid]))
            except TenantError as e:                         # the ones after it wait: the order is what keeps every day on an approved step
                steps = sorted({str(offers.step_of(p, name)) for p in todo[k:]})
                failed = f"Not every step is on the tills as approved: {'step' if len(steps) == 1 else 'steps'} {mdp.names(steps, 4)}. {e.words or 'iVendNext did not take it.'} It is tried again every 15 minutes."
                break
        eve = copy.get("eve") or {}
        late = {(i, s) for i in facts["sizes"] for s in copy["stores"] if s not in (eve.get(i) or {})}
        if late and (first := offers.begun(copy, site.today)):          # what each store held before the first sale of the plan's first day; one that joined later is counted back to it
            sold = site.rung("", codes, first, site.today)[1]
            for i, s in late:
                eve.setdefault(i, {})[s] = sum(facts["hand"].get((c, s), 0.0) + sold.get((c, s), 0.0) for c in facts["sizes"][i])
            copy["eve"] = eve
        told, lines = "", None
        if not failed:
            told = self.tell(door, site, doc, copy, work, facts, codes, got, {**had, **want})
            lines = self.since(site, doc, copy, facts, codes, got)
        news = {"behind": 2 if failed else 0, "at_tills": failed, "price_news": told if not failed else doc.get("price_news") or "", "as_approved": json.dumps(copy, ensure_ascii=False),
                "offers_seen": json.dumps({} if failed else self.seen(door).get(name) or {}, sort_keys=True), "in_touch": site.in_touch(copy["stores"], str(doc.get("approved_on") or ""))}
        if lines is not None:
            news["lines"] = lines
        if any((doc.get(k) or "") != (v or "") for k, v in news.items() if k != "lines") or lines is not None:
            door.update(mdp.PLAN, name, {**news, "modified": doc["modified"]})
        return failed or (f"{mdp.many(len(todo), 'promotion')} written" if todo else "")

    @staticmethod
    def seen(door) -> dict:
        """{plan: {promotion: when it was last saved}}: one read tells whether anything changed since the last compare."""
        out: dict = {}
        for r in door.rows(OFFER, ["name", "modified"], [["name", "like", "MDP-%"]]):
            plan, _, _part = r["name"].rpartition("-S")
            out.setdefault(plan, {})[r["name"]] = str(r["modified"])
        return out

    @staticmethod
    def since(site: Site, doc: dict, copy: dict, facts: dict, codes, got: dict) -> list | None:
        """The plan's lines with what came in and what was re-priced since the yes, or None where no line's words changed."""
        came, now, moved = site.came(codes, set(copy["stores"]), str(doc.get("approved_on") or "")), {ln["item"]: row for ln, row in got["lines"]}, False
        live = [s["n"] for s, _a, b in offers.runs(copy) if b >= site.today]
        for ln in doc.get("lines") or []:
            i, words = ln.get("item"), []
            if i in copy["lines"]:
                its = [came[c] for c in facts["sizes"].get(i) or [] if c in came]
                if its:
                    words.append(f"{mdp.units(sum(sum(x.values()) for x in its))} came in at {mdp.many(len(set().union(*its)), 'store')} since approval.")
                words += priced(copy["prices"].get(i) or [], now.get(i) or {}, live)
            text = "\n".join(words)
            moved, ln["since_approval"] = moved or text != (ln.get("since_approval") or ""), text
        return doc.get("lines") if moved else None

    # ---- the stores ----

    def tell(self, door, site: Site, doc: dict, copy: dict, work: mdp.Work, facts: dict, codes, got: dict, live: dict) -> str:
        """A notice for each store that has something new to be told, and the ticket prices that changed since the yes, for the plan."""
        name = doc["name"]
        runs = [s["n"] for s, _a, b in offers.runs(copy) if b >= site.today]
        beside = self.beside(site, name, copy, facts, codes, live)
        refused = {n: [ln["item"] for ln, row in got["lines"] if row[f"below_{n}"]] for n in runs} if site.no_loss else {}
        last: dict = {}
        for r in door.rows(mdp.NOTICE, ["name", "store", "marks", "headline"], [["plan", "=", name], ["status", "=", mdp.CURRENT]], order_by="creation asc"):
            last.setdefault(r["store"], []).append(r)
        on = max((s["n"] for s, a, _b in offers.runs(copy) if a <= site.today), default=0)
        begun = f"Step {on} has started: put its price signs up today." if on else ""       # a store's first notice of a plan that is running already
        mail = {s: mdp.text(w.get("email_id")) for s, w in site.warehouses.items()}
        made = []
        for store in copy["stores"]:
            if store not in work.stores:
                continue                                     # closed, or without a price list, since the yes: the plan says so
            had = last.get(store) or []
            body = offers.notice(copy, store, work, facts["hand"], beside, refused, site.today)
            for r in had[:-1]:                               # one that a cut-off pass left beside its follower
                door.update(mdp.NOTICE, r["name"], {"status": mdp.REPLACED})
            what = offers.news(had[-1]["marks"], body["marks"], site.today) if had else ""
            if not had or what:
                made.append((had, {**body, "plan": name, "plan_title": copy["title"], "store": store, "store_email": mail.get(store) or "", "status": mdp.CURRENT, "made_on": site.now.strftime("%Y-%m-%d %H:%M:%S"),
                                   "headline": f"{'Changed' if what else 'Markdowns'}: {copy['title']}"[:140], "whats_new": f"{what} This notice takes the place of the one before." if what else begun, "currency": work.money.currency or None}))
        off = f"This store was taken off the plan on {mdp.said(site.today, True)}. Everything on it is back at the ticket price as soon as each till is in touch: take the price signs down today."
        away = f"Off the plan: {copy['title']}"[:140]
        made += [(had, self.ending(site, doc, copy, store, mail.get(store) or "", away, off)) for store, had in last.items() if store not in copy["stores"] and had[-1]["headline"] != away]       # told once
        self.send(door, made)
        now, out = {ln["item"]: row for ln, row in got["lines"]}, []
        for i in copy["lines"]:
            out += [f"{work.called(i)}: {w[0].lower()}{w[1:]}" for w in priced(copy["prices"].get(i) or [], now.get(i) or {}, runs)]
        return mdp.first_of(out, NEWS)

    @staticmethod
    def ending(site: Site, doc: dict, copy: dict, store: str, mail: str, headline: str, words: str) -> dict:
        return {"plan": doc["name"], "plan_title": copy["title"], "store": store, "store_email": mail, "status": mdp.CURRENT, "made_on": site.now.strftime("%Y-%m-%d %H:%M:%S"), "headline": headline[:140], "whats_new": words, "marks": "{}", "lines": []}

    @staticmethod
    def send(door, made: list) -> None:
        """Each new notice, then the one it takes the place of: a pass that stops between the two makes no second one."""
        def one(had, body):
            door.insert(mdp.NOTICE, body)
            for r in had:
                door.update(mdp.NOTICE, r["name"], {"status": mdp.REPLACED})
        together([lambda had=had, body=body: one(had, body) for had, body in made])

    @staticmethod
    def beside(site: Site, name: str, copy: dict, facts: dict, codes, live: dict) -> list:
        places = {s["n"]: next((w["sequence_number"] for p, w in sorted(live.items()) if offers.step_of(p, name) == s["n"]), offers.FIRST + round((100 - s["percent"]) * offers.SPAN)) for s in copy["steps"]}
        return offers.beside(copy, places, site.others(name, codes, copy["stores"]), codes, {c: facts["items"][c].get("item_group") for c in codes}, site.today)

    # ---- the end ----

    def over(self, door, site: Site, name: str, end: float, ended: bool) -> None:
        """A plan that was stopped, or whose last day has passed: off the tills first, then what it sold."""
        doc = door.doc(mdp.PLAN, name)
        copy = offers.read(doc) if mdp.num(doc.get("on_tills")) else {}
        stamp = site.now.strftime("%Y-%m-%d %H:%M:%S")
        shut = {"over": 1, "on_tills": 0, "behind": 0, "asked": 0, "progress": "", "checked": 0, "in_the_way": "", "changes": "", "at_tills": "", "offers_seen": "", "own_step": "", "stage": mdp.ENDED_AS if ended else mdp.STOPPED_AS}
        if not copy:
            door.update(mdp.PLAN, name, {**shut, "tills_words": "Stopped before it reached the tills.", "modified": doc["modified"]})
            return
        had = site.own(name)
        for pid in sorted(p for p, w in had.items() if w["active"]):
            door.update(OFFER, pid, offers.untick(had[pid]))
        day_ = mdp.said(site.today, True)
        first = offers.begun(copy, site.today)
        if not ended:                                        # before anything that may take long or fail: their signs are wrong from now on
            when = f"The plan was stopped on {day_}. " + ("Everything on it is back at the ticket price as soon as each till is in touch, usually within five minutes: take the price signs down today." if first else "None of its prices started: put up no signs.")
            last: dict = {}
            for r in door.rows(mdp.NOTICE, ["name", "store", "headline"], [["plan", "=", name], ["status", "=", mdp.CURRENT]], order_by="creation asc"):
                last.setdefault(r["store"], []).append(r)
            stopped = f"Stopped: {copy['title']}"[:140]
            self.send(door, [(rs, self.ending(site, doc, copy, s, mdp.text((site.warehouses.get(s) or {}).get("email_id")), stopped, when)) for s, rs in last.items() if rs[-1]["headline"] != stopped])
        work, facts, _got = self.copied(site, offers.whole(copy), end, every=True)
        codes = {c for its in facts["sizes"].values() for c in its}
        upto = min(mdp.day(copy["last"]), site.today)
        sales, rung = site.rung(name, codes, first, upto) if first else ([], {})
        got = offers.results(copy, name, sales, rung, facts["hand"], work, upto)
        steps, lines = doc.get("steps") or [], doc.get("lines") or []
        for n, row in enumerate(steps, start=1):
            x = got["steps"].get(n) or {"units": 0, "sales": 0, "discount": 0}
            row.update(units_sold=x["units"], sales=round(x["sales"], 2), discount_given=round(x["discount"], 2))
        for ln in lines:
            if x := got["lines"].get(ln.get("item")):
                ln.update(result=x["result"], sold_on_steps=x["sold_on_steps"], left_units=x["left_units"], left_cost=round(x["left_cost"], 2))
        saved = door.update(mdp.PLAN, name, {
            "steps": steps, "lines": lines, "results": got["words"], "left_units": got["left"], "left_cost": round(got["cost"], 2), "worked_out_at": stamp, "own_step": "End" if ended else "",
            "tills_words": f"{'Ended on ' + mdp.said(mdp.day(copy['last']), True) if ended else 'Stopped on ' + day_}: its promotions are switched off.", **({} if ended else shut), "modified": doc["modified"]})
        if ended:
            self.step(door, name, saved, mdp.ENDED, shut)

    @staticmethod
    def step(door, name: str, saved: dict, state: str, more: dict) -> bool:
        """The app's own step of the workflow. Where the retailer's workflow does not let the app take it, everything but the step is saved."""
        try:
            door.update(mdp.PLAN, name, {**more, "own_step": "", "workflow_state": state, "modified": saved["modified"]})
            return True
        except TenantError as e:
            if e.kind not in NO_STEP:
                raise
            door.update(mdp.PLAN, name, {**more, "own_step": ""})
            return False


def priced(was: list, now: dict, live: list) -> list:
    """What to say of a ticket price that changed since the yes: [ticket, till price at step 1, 2 …] then and now. A step that is over is no news."""
    if not was or not now:
        return []
    moved = [n for n in live if n < len(was) and was[n] != (now.get(f"price_{n}") or "")]
    if not moved:
        return []
    head = f"Price changed since approval: was {was[0] or 'none'}, now {now.get('ticket_price') or 'none'}." if was[0] != now.get("ticket_price") else "A price dated later was changed since approval."
    return [head + "".join(f" At step {n} the till charges {now.get(f'price_{n}') or 'no price'}, not {was[n] or 'no price'}." for n in moved)]

