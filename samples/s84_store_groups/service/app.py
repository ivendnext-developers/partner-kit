#!/usr/bin/env python3
"""S84 — *Store groups*: the service that keeps the store list of every promotion and coupon equal to its store groups
(standard library only).

    a schedule ``feed`` (every minute): the app's event feed; each promotion or coupon it names, and each one that names a
                                        store group it names, is brought in step;
    a schedule ``compare`` (every 15 minutes): the same for every promotion and coupon that names a store group, event or no
                                        event; then each store group says which it could not bring in step, and why.
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

Which rows a record must have is ``store_groups.py``'s. What this file must keep:

  * READ WHOLE, OR CHANGE NOTHING. Every list read asks for all rows and names an order; a column that is not there, a record
    with no store row and a group with no store each fail the read (``sg.Unread``).
  * THE PLAN IS MADE FROM READS TAKEN JUST BEFORE THE SAVE, in this order (``Service.mend``): the record's ``modified``, dates,
    groups and row ids; its groups' stores; its rows whole, whose ids must be exactly those; the save, with that ``modified``.
    So a save someone makes in between refuses the service's, and a pass that holds an older list of a group cannot write over
    one that holds a newer.
  * THE SAVE SENDS THE STORE ROWS AND NOTHING ELSE, each row with every column it was read with.
  * A REFUSAL IS AN ANSWER OF 200 (``Tenant.save``).

It asks for no promotion's items or discount and no coupon's code. Its log holds record types, counts and an error's kind,
never a name or a word of the retailer's. It keeps nothing between passes: the site holds it all.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL        https://erp.your-retailer.com
    IVN_SHOP_KEY        the app's own integration user's key (its rights: the README)
MANY RETAILERS: IVN_LIBRARY_APP with a store (IVN_SHOPS_TABLE or IVN_SHOPS_FILE): each retailer connects itself.
GRP_PREFIX names the record types (``PP GRP``, the default; the App library's copy: ``IVENDNEXT GRP``).

Run:
    python3 service/app.py --feed service/.env.local     # one pass over the event feed, for a schedule of your own
    python3 service/app.py --compare service/.env.local  # one compare
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
On CitiXsys hosting it runs as a FUNCTION with two schedules (app.json; ``lambda_handler`` below).

The door (``Tenant``) is S77's (``samples/s77_bought_together/service/app.py``): a defect here is a defect there. Report it on
the Partner Programme's board.
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import store_groups as sg  # noqa: E402

READ_S = 60.0                        # one call in a pass, where nobody waits
AT_ONCE = 16                         # retailers a pass serves side by side: one whose site is down or slow holds up no other's turn
WORKERS = 4                          # a retailer's records brought in step at once
BATCH, NAMES_BYTES = 50, 2000        # names in one read's filter, and their length in its address: a site refuses a
                                     # request line over 4,094 bytes, and one letter of a non-Latin name takes 8
EVENTS, PAGES = 500, 40              # events a page (the feed's most), and pages one pass reads
SPARE_S = 90                         # no record is begun this close to the end of a pass: a record takes four calls
FEED, COMPARE = "feed", "compare"
DONE, LATER = "done", "later"        # how a record was left, beside the words of a refusal
BUSY = ("TimestampMismatchError", "QueryDeadlockError", "QueryTimeoutError", "DocumentLockedError", "DoesNotExistError")


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code, self.kind, self.words = code, kind, words    # the HTTP status, the error's type, the words for a person


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _words(body) -> str:
    """The last of an answer's messages to a person, without its markup."""
    words = ""
    try:
        said = json.loads(json.loads(body.get("_server_messages") or "[]")[-1])
        words = said.get("message", "") if isinstance(said, dict) else str(said)
    except (ValueError, IndexError, TypeError, AttributeError):
        pass
    return " ".join(re.sub(r"<[^>]*>", " ", words).split())[:300]


class Tenant:
    """The service's only door into iVendNext, as the app's own integration user."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _open(self, method: str, url: str, what: str, body: bytes | None) -> dict:
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                kind = json.loads(e.read(64 * 1024) or b"{}").get("exc_type")
            except (OSError, ValueError, http.client.HTTPException, AttributeError):
                kind = ""
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code,
                              kind if isinstance(kind, str) and kind.isidentifier() else "") from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None

    def _data(self, method: str, path: str, kind, body: dict | None = None, query: dict | None = None):
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        what = path.split("/")[0]
        out = self._open(method, url, what, json.dumps(body).encode() if body is not None else None)
        data = out.get("data") if isinstance(out, dict) else None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        """One of the app's own records. A record of the retailer's is never opened by name: it would arrive whole."""
        return self._data("GET", f"{doctype}/{name}", dict)

    def rows(self, doctype: str, fields: list, filters: list, order_by: str, **more) -> list:
        """Every row (a list read gives 20 unless it is asked for all). ``parent``: the record type whose rows ``doctype``
        holds; its rights are the ones asked for."""
        return self._data("GET", doctype, list, query={"fields": fields, "filters": filters, "order_by": order_by,
                                                       "limit_page_length": 0, **more})

    def update(self, doctype: str, name: str, body: dict) -> dict:
        """Save one of the app's own records (a PUT is answered with the whole record)."""
        return self._data("PUT", f"{doctype}/{name}", dict, body)

    def call(self, method: str, body: dict) -> dict:
        out = self._open("POST", f"{self.base}/api/method/ivendnext_mpos.api.{method}", method, json.dumps(body).encode())
        if not isinstance(out, dict) or not isinstance(out.get("message"), dict):
            raise TenantError(f"POST {method} -> an answer with no data")
        return out

    def save(self, doctype: str, name: str, body: dict) -> None:
        """Save a record of the retailer's and receive nothing of it. The site answers 200 to a refusal too: 417 here, with
        the site's words for a person when it gave any, or 500 when another save was in the way, which the next pass tries
        again. The error's kind is the last one its code trace names; the trace is read for that and never kept."""
        out = self.call("v1.bulk_update", {"docs": json.dumps([{**body, "doctype": doctype, "docname": name}])})
        failed = out["message"].get("failed_docs")
        if not isinstance(failed, list):
            raise TenantError(f"SAVE {doctype} -> an answer with no data")
        if failed:
            kinds = re.findall(r"^(?:\w+\.)*(\w+Error)\b", str((failed[0] or {}).get("exc") or ""), re.M)
            kind = kinds[-1] if kinds else ""
            busy = kind in BUSY
            raise TenantError(f"SAVE {doctype} -> refused", 500 if busy else 417, kind, "" if busy else _words(out))


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def log(said: dict) -> None:
    print(json.dumps(said) + "\n", end="", flush=True)     # one write: a pass's threads share the log


def batches(names) -> list:
    """``names`` in lists short enough for one read's address."""
    out, room = [], 0
    for n in sorted(n for n in set(names) if n):
        size = len(urllib.parse.quote_plus(json.dumps(n))) + 4          # and the comma before it
        if not out or len(out[-1]) == BATCH or size > room:
            out.append([])
            room = NAMES_BYTES
        out[-1].append(n)
        room -= size
    return out


class Pass:
    """One pass over one retailer's records."""

    def __init__(self, door, today: datetime.date, more=lambda: True):
        self.door, self.today, self.more = door, today, more    # ``more()``: is there time to begin another record
        self.stores: dict = {}                                  # each group's stores, as this pass first read them
        self.left: dict = {}                                    # (record type, name) -> DONE, LATER or the refusal's words
        self.groups: dict = {}                                  # (record type, name) -> the groups it names
        self.saved = 0

    # ── the reads ──

    def find(self, dt: str, extra: list) -> list:
        """The records of ``dt`` that name a store group and have not ended: named fields, all their groups and their store
        rows. Their names first, then BATCH records at a time by name alone: a read that joins the groups gives a record that
        names two of them twice, its second copy with empty tables; and the site's work on the tables grows with the square
        of the records in one read."""
        names = [r["name"] for r in self.door.rows(
            dt, ["name"], [[sg.CHOICE, "store_group", "is", "set"], *extra], f"`tab{dt}`.`name` asc",
            or_filters=[[dt, "has_valid_date", "=", 0], [dt, "end_date", ">", sg.last_day(self.today)]])]
        fields = ["name", "modified", "has_valid_date", "end_date", {sg.GROUPS: ["store_group"]},
                  {sg.TABLE: ["name", "idx", "source_type", "source", sg.MARK]}]
        return [r for b in batches(names)
                for r in sg.must(self.door.rows(dt, fields, [["name", "in", b]], "name asc"),
                                 ("name", "modified", "has_valid_date", "end_date", sg.GROUPS, sg.TABLE), dt)]

    def group(self, name: str) -> set:
        """A store group's stores, from the group's own record."""
        rows = sg.must(self.door.doc(sg.GROUP, name).get("stores") or [], ("store",), "store group")
        return {r["store"] for r in rows if r["store"]}

    def known(self, name: str) -> set:
        if name not in self.stores:
            self.stores[name] = self.group(name)
        return self.stores[name]

    # ── one record ──

    def right(self, rec: dict) -> bool:
        """Is a record that ``find`` read in step already? Most are, and need no other read."""
        rows = sg.must(rec.get(sg.TABLE) or [], ("source_type", "source", sg.MARK), "store rows")
        return sg.plan(rows, set().union(*(self.known(g) for g in sg.names(rec)))) is None

    def mend(self, dt: str, name: str) -> None:
        """Bring one record in step, from reads taken now, in this order: see the top of this file."""
        got = self.door.rows(dt, ["name", "modified", "has_valid_date", "end_date", {sg.GROUPS: ["store_group"]},
                                  {sg.TABLE: ["name"]}], [["name", "=", name]], "name asc")
        if not got:
            return                                                          # deleted meanwhile
        rec = sg.must(got, ("name", "modified", "has_valid_date", "end_date", sg.GROUPS, sg.TABLE), dt)[0]
        if not rec[sg.GROUPS] or sg.ended(rec, self.today):
            return
        stores = set().union(*(self.group(g) for g in sorted(sg.names(rec))))
        rows = sg.must(self.door.rows(sg.ROW[dt], ["*"], [["parent", "=", name], ["parenttype", "=", dt],
                                                            ["parentfield", "=", sg.TABLE]], "idx asc", parent=dt),
                        ("name", "idx", "source_type", "source", sg.MARK), "store rows")
        if sorted(r["name"] for r in rows) != sorted(r["name"] for r in rec[sg.TABLE]):
            raise sg.Unread("store rows: not the record's own")
        want = sg.plan(rows, stores)
        if want is not None:
            self.door.save(dt, name, {"modified": rec["modified"], sg.TABLE: want})
            self.saved += 1

    def settle(self, dt: str, rec: dict) -> None:
        key = (dt, rec["name"])
        self.left[key] = LATER
        try:
            self.groups[key] = sg.names(rec) if rec[sg.GROUPS] else set()       # none: taken off since its name was read
            if not self.more():
                return
            if rec[sg.GROUPS] and not self.right(rec):
                self.mend(dt, rec["name"])
            self.left[key] = DONE
        except TenantError as e:
            refused = e.code == 417 and str(e).startswith("SAVE")
            self.left[key] = (e.words or sg.NO_REASON) if refused else LATER
            log({"record": dt, "refused" if refused else "later": e.kind or str(e)})
        except sg.Unread as e:
            self.left[key] = LATER
            log({"record": dt, "later": str(e)})

    def work(self, found: list) -> None:
        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
            list(pool.map(lambda f: self.settle(*f), found))

    # ── the two passes ──

    def feed(self) -> dict:
        """The events waiting: each record they name brought in step. An event is marked done once its records are in step,
        need nothing, or were refused (the compare shows that). One left by a save in the way, by a read that failed or by
        the end of the pass waits for the next pass."""
        events, page = [], None
        for _ in range(PAGES):
            got = self.door.call("feed.events", {"limit": EVENTS, **({"page": page} if page else {})})["message"]
            events += got.get("events") or []
            page = got.get("page")
            if not page or not got.get("events"):
                break
        named = {dt: {e["doc_name"] for e in events if e.get("doc_type") == dt} for dt in (*sg.RECORDS, sg.GROUP)}
        found = {}
        for dt in sg.RECORDS:
            for field, wanted in (([dt, "name"], named[dt]), ([sg.CHOICE, "store_group"], named[sg.GROUP])):
                for b in batches(wanted):
                    found.update({(dt, r["name"]): r for r in self.find(dt, [[*field, "in", b]])})
        self.work([(dt, r) for (dt, _), r in found.items()])
        waits = {k for k, how in self.left.items() if how == LATER}
        held = {g for k in waits for g in self.groups.get(k, named[sg.GROUP])}
        done = [e["id"] for e in events if (e.get("doc_type"), e.get("doc_name")) not in waits
                and not (e.get("doc_type") == sg.GROUP and e.get("doc_name") in held)]
        for i in range(0, len(done), EVENTS):
            self.door.call("feed.done", {"ids": done[i:i + EVENTS]})
        return {"events": len(events), "done": len(done), **self.sums()}

    def compare(self) -> dict:
        """Every record that names a store group; then what each group could not update."""
        self.work([(dt, r) for dt in sg.RECORDS for r in self.find(dt, [])])
        return {**self.sums(), "notes": self.tell()}

    def tell(self) -> int:
        """*Could not update* on every store group, from this compare's own results. A group with a record this pass did not
        get to keeps what it says."""
        lines, open_ = {}, set()
        for (dt, name), how in self.left.items():
            of = self.groups.get((dt, name))
            if of is None:                                      # its groups were not read: it may name any
                return 0
            for g in of:
                if how == LATER:
                    open_.add(g)
                elif how != DONE:
                    lines.setdefault(g, []).append((dt, name, how))
        told = 0
        for g in self.door.rows(sg.GROUP, ["name", "modified", "could_not_update"], [], "name asc"):
            says = sg.note(lines.get(g["name"], []))
            if g["name"] in open_ or "could_not_update" not in g or (g["could_not_update"] or "").strip() == says:
                continue
            try:
                self.door.update(sg.GROUP, g["name"], {"could_not_update": says, "modified": g["modified"]})
                told += 1
            except TenantError as e:                            # someone is saving the group: the next compare
                log({"record": "store group", "later": e.kind or str(e)})
        return told

    def sums(self) -> dict:
        how = list(self.left.values())
        return {"records": len(how), "saved": self.saved, "later": how.count(LATER),
                "refused": len(how) - how.count(LATER) - how.count(DONE)}


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("GRP_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but GRP_PREFIX is not (IVENDNEXT GRP for the App library's app)")
        sg.use_prefix(prefix or "PP GRP")
        self.tenants, self.now, self.clock = tenants, now, clock
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.site = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower()
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    def door(self, site, store=None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.tenant if site == self.site else None
        record = (store or self.store).get(site)
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None

    def run(self, job: str, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer, side by side. Each is claimed, so two copies never do one job for one
        at once; the feed and the compare may meet on one, and ``mend``'s order of reads keeps them right."""
        out, end = {}, self.clock() + seconds
        claimed = function.Claimed(self.store, seconds, kind=job) if self.app else None

        def turn(site):
            try:
                door = self.door(site, claimed)
                if door is None:
                    out[site] = {"state": "not_set_up"}
                    return
                today = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date()
                until = end - min(SPARE_S, (end - self.clock()) / 2)
                p = Pass(door, today, lambda: self.clock() < until)
                out[site] = p.feed() if job == FEED else p.compare()
            except (TenantError, sg.Unread) as e:
                out[site] = {"error": str(e)}
            except Exception as e:      # noqa: BLE001 — one retailer's trouble never stops another's pass
                out[site] = {"error": type(e).__name__}
            finally:
                if claimed:
                    claimed.release(site)
        with concurrent.futures.ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            list(pool.map(turn, claimed.sites() if claimed else [self.site]))
        log({job: out})
        return out

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """Every call. The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET" and path == "/health":
            return 200, {"ok": 1}
        if method == "POST" and self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        return 404, {"error": "not found"}


def scheduled(svc: Service, name: str, seconds: float = 900) -> dict:
    return svc.run(COMPARE if name == COMPARE else FEED, seconds)


lambda_handler = function.entry(lambda: Service(dict(os.environ)), lambda svc, *call: svc.handle(*call), scheduled)


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if method == "POST" else b""
            code, answer = svc.handle(method, self.path, self.headers, raw)
            body = json.dumps(answer).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._answer("GET")

        def do_POST(self):
            self._answer("POST")

        def log_message(self, fmt, *args):     # the server's own access line carries the path; keep it off
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def env_file(path: str) -> dict:
    with open(path) as f:
        return dict(line.rstrip("\n").split("=", 1) for line in f if "=" in line and not line.startswith("#"))


def main():
    args = sys.argv[1:]
    job = args.pop(0)[2:] if args and args[0] in (f"--{FEED}", f"--{COMPARE}") else ""
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_SHOP_URL and IVN_SHOP_KEY (one retailer), or IVN_LIBRARY_APP with a store (many retailers)")
    svc = Service(conf)
    if job:                                           # one pass, as the hosting's schedule runs it
        svc.run(job)
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": sg.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
