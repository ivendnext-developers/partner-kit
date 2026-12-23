"""A stand-in for one retailer's iVendNext, behind the service's own door (``app.Tenant``): only the call to the network is
replaced, so every address, filter and body the service sends is read here as the site reads it. What it copies from the site,
each measured on our test bench (the sample's README, *What the kit has proven*):

  * a list read gives 20 rows unless it is asked for more, leaves out a column it does not know, and refuses an address over
    4,094 bytes;
  * a read that joins the groups and is not grouped by name gives a record once a group, its rows on the first copy only;
  * a save deletes a row it is not sent, clears a column it is not sent, refuses a stale ``modified``, and answers 200 to a refusal;
  * a save by the app's own user leaves no event for it.
A record of the retailer's opened by name, or saved with a PUT, fails the test: it would arrive whole."""

import copy
import json
import threading
import urllib.error
import urllib.parse

import app

sg = app.sg
LINE = 4094
OWN = ("name", "creation", "modified", "owner", "modified_by", "idx")


def store_row(store, mark=None, kind="Warehouse", **more):
    return {"source_type": kind, "source": store, "mark": mark, "note": None, **more}


class Site(app.Tenant):
    def __init__(self):
        super().__init__("https://shop.example", "k", "s")
        self.lock = threading.RLock()
        self.recs = {sg.PROMOTION: {}, sg.COUPON: {}, sg.GROUP: {}}
        self.n, self.events, self.asked, self.saves, self.answers = 0, [], [], [], []
        self.refuse, self.lost, self.broken = {}, set(), {}     # name -> (kind, words) · columns the key may not read · calls that fail
        self.before = lambda what, name: None                   # someone else at work, just before a call is answered

    # ── what people do ──

    def stamp(self):
        self.n += 1
        return f"2026-12-24 10:{self.n // 60 % 60:02d}:{self.n % 60:02d}.{self.n:06d}"

    def row(self, r):
        return {"name": f"row{self.stamp()[-6:]}", "creation": "2026-12-01", "owner": "ann@shop.example", **r}

    def event(self, dt, name):
        self.events.append({"id": f"e{self.stamp()[-6:]}", "event": "x.on_update", "doc_type": dt, "doc_name": name})

    def put(self, dt, name, stores, groups=(), **more):
        """A person makes or saves a promotion or a coupon; a store is a name, or a row of ``store_row``."""
        rows = [self.row(dict(s) if isinstance(s, dict) else store_row(s)) for s in stores]
        for r in rows:
            r[sg.MARK] = r.pop("mark", r.get(sg.MARK))
        self.recs[dt][name] = {"name": name, "has_valid_date": 0, "end_date": None, "items": "SECRET ITEM", "coupon_code": "SECRET CODE",
                               **more, sg.GROUPS: [{"store_group": g} for g in groups], sg.TABLE: rows, "modified": self.stamp()}
        self.event(dt, name)

    def group(self, name, stores):
        was = self.recs[sg.GROUP].get(name, {})
        self.recs[sg.GROUP][name] = {"name": name, "could_not_update": was.get("could_not_update"),
                                     "stores": [{"store": s} for s in stores], "modified": self.stamp()}
        self.event(sg.GROUP, name)

    def touch(self, dt, name, **change):
        self.recs[dt][name].update(change, modified=self.stamp())
        self.event(dt, name)

    # ── what they see ──

    def stores(self, name, dt=None):
        return [(r["source"], r[sg.MARK]) for r in self.recs[dt or sg.PROMOTION][name][sg.TABLE]]

    def says(self, group):
        return self.recs[sg.GROUP][group]["could_not_update"] or ""

    # ── the site's answers ──

    def _open(self, method, url, what, body):
        with self.lock:
            line = len(f"{method} {url.split('example', 1)[1]} HTTP/1.1")
            assert line <= LINE, f"a request line of {line} bytes"
            path, _, query = url.split("example", 1)[1].partition("?")
            path = urllib.parse.unquote(path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
            body = json.loads(body) if body else {}
            self.asked.append((method, path, q))
            for part, (code, kind) in self.broken.items():
                if part in path:
                    raise app.TenantError(f"{method} {what} -> HTTP {code}", code, kind)
            out = json.loads(json.dumps(self.answer(method, path, q, body)))
            self.answers.append(out)
            return out

    def answer(self, method, path, q, body):
        if path.startswith("/api/method/ivendnext_mpos.api."):
            return getattr(self, "m_" + path.rsplit(".", 1)[1])(body)
        dt, _, name = path[len("/api/resource/"):].partition("/")
        if name:
            assert dt == sg.GROUP, f"{method} on a record of the retailer's by its name"
            self.before("group", name)
            rec = self.recs[dt].get(name)
            if rec is None:
                raise app.TenantError(f"{method} {dt} -> HTTP 404", 404, "DoesNotExistError")
            if method == "PUT":
                if body.pop("modified") != rec["modified"]:
                    raise app.TenantError(f"PUT {dt} -> HTTP 417", 417, "TimestampMismatchError")
                rec.update(body, modified=self.stamp())
            return {"data": {k: v for k, v in rec.items() if v not in (None, "")}}
        assert method == "GET"
        return {"data": self.listed(dt, q)}

    def listed(self, dt, q):
        fields, filters = json.loads(q["fields"]), json.loads(q["filters"])
        assert q.get("order_by")
        limit = int(q.get("limit_page_length", 20)) or 10 ** 9
        if dt in sg.ROW.values():
            assert q["parent"] in self.recs
            where = {f: v for f, _, v in filters}
            assert where["parenttype"] == q["parent"] and where["parentfield"] == sg.TABLE
            self.before("rows", where["parent"])
            rows = [{**dict.fromkeys(("creation", "modified", "owner", "modified_by")), "idx": i, "parent": where["parent"], **r}
                    for i, r in enumerate(self.recs[q["parent"]].get(where["parent"], {}).get(sg.TABLE, []), 1)]
            assert fields == ["*"]
            return [{k: v for k, v in r.items() if k not in self.lost} for r in rows][:limit]
        out = []
        self.before("list", next((v for f in filters for v in [f[-1]] if f[-3] == "name" and f[-2] == "="), ""))
        for rec in sorted(self.recs[dt].values(), key=lambda r: r["name"]):
            groups = [g["store_group"] for g in rec.get(sg.GROUPS, [])]
            hit = [g for g in groups if all(self.holds(f, rec, g) for f in filters)] if any(f[0] == sg.CHOICE for f in filters) else \
                [None] * all(self.holds(f, rec, None) for f in filters)
            ors = json.loads(q.get("or_filters", "[]"))
            if ors and not any(self.holds(f, rec, None) for f in ors):
                continue
            for i, _ in enumerate(hit[:1] if q.get("group_by") else hit):
                row = {}
                for f in fields:
                    if isinstance(f, dict):
                        (table, cols), = f.items()
                        row[table] = [{c: r.get(c, n if c == "idx" else None) for c in cols if c not in self.lost}
                                      for n, r in enumerate(rec[table], 1)] if i == 0 else []
                    elif f in rec and f not in self.lost:
                        row[f] = rec[f]
                out.append(row)
        return out[:limit]

    @staticmethod
    def holds(f, rec, group):
        dt, field, op, val = f if len(f) == 4 else ("", *f)
        have = group if dt == sg.CHOICE else rec.get(field)
        return {"is": lambda: bool(have), "=": lambda: have == val, "in": lambda: have in val,
                ">": lambda: have is not None and str(have) > val}[op]()

    def m_bulk_update(self, body):
        failed, said = [], []
        for d in json.loads(body["docs"]):
            dt, name, sent = d["doctype"], d["docname"], {k: v for k, v in d.items() if k not in ("doctype", "docname")}
            assert dt in sg.RECORDS and set(sent) == {"modified", sg.TABLE}, sorted(sent)
            self.before("save", name)
            rec = self.recs[dt][name]
            kind, words = self.refuse.get(name, ("", ""))
            if sent["modified"] != rec["modified"]:
                kind, words = "TimestampMismatchError", "Refresh the document"
            if kind:
                failed.append({"doc": d, "exc": f"Traceback (most recent call last):\n  File \"x.py\", line 1\nframework.exceptions.{kind}: {words}\n"})
                said += [json.dumps({"message": "an earlier warning"})] + ([json.dumps({"message": words})] if words else [])
                if not words:
                    said = []
                continue
            known = {r["name"]: r for r in rec[sg.TABLE]}
            columns = {c for r in known.values() for c in r}
            rows = []
            for r in sent[sg.TABLE]:
                assert not r.get("name") or r["name"] in known, "a row of another record"
                rows.append({**dict.fromkeys(columns), **{k: v for k, v in r.items() if k not in ("idx", "parent")},
                             **({} if r.get("name") else self.row({}))})
            assert [r["idx"] for r in sent[sg.TABLE]] == list(range(1, len(rows) + 1))
            assert rows, "at least one store"
            rec.update({sg.TABLE: rows, "modified": self.stamp()})
            self.saves.append(name)
        return {"message": {"failed_docs": failed}, **({"_server_messages": json.dumps(said)} if said else {})}

    def m_events(self, body):
        at = int(body.get("page") or 0)
        part = self.events[at:at + body["limit"]]
        more = at + body["limit"] < len(self.events)
        return {"message": {"events": copy.deepcopy(part), "page": str(at + body["limit"]) if more else None, "backlog": len(self.events)}}

    def m_done(self, body):
        assert 1 <= len(body["ids"]) <= 500
        self.events = [e for e in self.events if e["id"] not in body["ids"]]
        return {"message": {"done": len(body["ids"])}}
