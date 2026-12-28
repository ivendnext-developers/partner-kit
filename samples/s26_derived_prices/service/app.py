#!/usr/bin/env python3
"""S26 hosted — derived price lists for many retailers, as a function with a pass a minute (standard library only).

    GET  /health                                       200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect    the app template's handshake (shops.py): each retailer's site
                                                       connects itself at install and hands over the app's user's key
    a schedule ``pass`` (every minute): for each connected retailer, one pass of ``sync.Service.work``, the same as
    ``sync.py run`` makes for one: the rules read again, the retailer's event feed on Item Price followed first, then the
    items saved since the last pass, then any new or changed rule worked out over its whole source list, and each rule's
    *What the service says* written when its words change. A retailer gets at most SHARE seconds of one pass for the long
    work (a whole list, a large import of items); the next pass goes on where it stopped.

Settings: IVN_LIBRARY_APP (the App library's id, ivendnext_dpl), with IVN_SHOPS_TABLE (CitiXsys hosting) or
IVN_SHOPS_FILE; DPL_PREFIX (IVENDNEXT DPL for the App library's app); PP_STATE, a folder it may write (each retailer's
handled events and how far each backfill got; lost on a restart, after which the backfill reads every list again and
writes only what differs). Each copy of the function has its own such folder, so what they must agree on, the numbers each
rule was last worked with, is kept in the shops table (``Marks``).

One retailer, on your own server: ``sync.py run`` (the README's *Run it*). The handshake and the function's entry are the
app template's (``tools/app_template/service``) and the feed worker's shape S3's (``samples/s3_price_audit/outside/
worker.py``): a defect there is a defect here, reported on the Partner Programme's board.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
sys.path.append(os.path.join(KIT, "tools", "feed_client"))
import feed_client as F  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import sync as S  # noqa: E402


AT_ONCE = 16      # retailers a pass serves side by side: one whose site is down or slow holds up no other's turn
SHARE = 240       # seconds of one pass that one retailer's long work may take: the next pass goes on where it stopped
SPARE = 120       # a page of work begun just before that share ends


class NoUser(Exception):
    """The retailer's site has not handed over its app user's key yet."""


def api_of(record: dict) -> F.Api:
    """The retailer's record API, with the key of the app's own user its site handed over."""
    users = sorted(k for k in record.get("secrets") or {} if k.startswith("user:"))
    if not users or ":" not in record["secrets"][users[0]]:
        raise NoUser("no_user")
    key, secret = record["secrets"][users[0]].split(":", 1)
    return F.Api(record["url"], key, secret)


class Marks:
    """Each rule's last worked numbers for one retailer (``sync.Marks``), in the shops table: every copy of the function reads the same."""

    def __init__(self, store, site: str):
        self.store, self.name = store, f"rules|{site}"          # a name with a "|" is never a site's

    def get(self) -> dict:
        return self.store.get(self.name) or {}

    def put(self, marks: dict):
        self.store.put(self.name, marks)

    def forget(self):
        self.store.delete(self.name)


class Service:
    def __init__(self, conf: dict, store=None, keys=None, apis=api_of):
        self.app = oneshop.value(conf, oneshop.MANY)
        if not self.app:
            raise SystemExit("IVN_LIBRARY_APP is not set: for one retailer, run sync.py run (the README's Run it)")
        prefix = (conf.get("DPL_PREFIX") or "").strip()
        if not prefix:      # the library's record type is not the sample's: every read of the rules would 404
            raise SystemExit("IVN_LIBRARY_APP is set but DPL_PREFIX is not (IVENDNEXT DPL for the App library's app)")
        S.use_prefix(prefix)
        self.store, self.keys, self.apis = store or shops.open_store(conf), keys, apis
        self.state = conf.get("PP_STATE") or os.path.join(HERE, "state")
        try:                                # a folder it cannot write serves no retailer
            os.makedirs(self.state, exist_ok=True)
            with open(os.path.join(self.state, ".write-probe"), "w") as f:
                f.write("ok")
        except OSError as e:
            raise SystemExit(f"PP_STATE {self.state} is not writable ({type(e).__name__}): set it to the scratch folder")

    def folder(self, site: str) -> str:
        path = os.path.join(self.state, hashlib.sha256(site.encode()).hexdigest()[:16])
        os.makedirs(path, exist_ok=True)
        return path

    def one(self, site: str, record: dict) -> dict:
        """One retailer's pass: its rules, its feed, the items saved since, then any backfill its rules need."""
        api = self.apis(record)
        seen = F.Store(os.path.join(self.folder(site), "dpl.sqlite"))
        return S.Service(S.Shop(api), seen.db, seconds=SHARE, marks=Marks(self.store, site)).work(F.DoorFeed(api), seen)

    def pass_all(self, seconds: float = 900) -> dict:
        """Every connected retailer this call claims (two copies never work one at once), side by side, each claim freed at its end."""
        claimed, out, last = function.Claimed(self.store, seconds), {}, time.monotonic() + seconds - min(SHARE + SPARE, seconds / 2)

        def turn(site):
            try:
                if time.monotonic() > last:         # no time for one more: the next call's
                    return
                record = claimed.get(site)
                out[site] = self.one(site, record) if record else {"state": "not_connected"}
            except NoUser:
                out[site] = {"state": "no_user"}
            except Exception as e:      # noqa: BLE001 — one retailer's trouble, the table's included, never stops another's pass
                out[site] = {"error": F.explain(e)[:200]}         # never a value of the retailer's
            finally:
                claimed.release(site)
        sites = claimed.sites()
        random.shuffle(sites)               # with more than AT_ONCE of them, no retailer always comes last
        with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            list(pool.map(turn, sites))
        print(json.dumps({"pass": {s: _short(v) for s, v in out.items()}}), flush=True)
        return out


def _short(v: dict) -> dict:
    """A pass's log line for one retailer: counts, never a price or a name."""
    if "backfill" not in v:
        return v
    b, f = v["backfill"], v.get("feed") or {}
    return {"refused": v["refused"], "written": b["written"], "held": len(b["held"]), "ended": len(b["ended"]),
            "not_written": len(b["refused"]), "more": bool(b.get("more")),
            "handled": f.get("handled", 0), "backlog": f.get("backlog", 0), "said": v.get("said", 0)}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
    """One request, for the web server and the function alike."""
    path = path.split("?", 1)[0]
    if method == "POST" and path in (shops.CONNECT, shops.DISCONNECT):
        code, answer = shops.handle(svc.store, svc.app, path, headers, raw, svc.keys)
        if code == 200 and path == shops.DISCONNECT:
            try:
                Marks(svc.store, answer["disconnected"]).forget()
            except Exception:           # noqa: BLE001 — the retailer has left: old marks do no harm
                pass
        return code, answer
    if method == "GET" and path == "/health":
        return 200, {"ok": 1}
    return 404, {"error": "not found"}


def scheduled(svc: Service, name: str, seconds: float = 900) -> dict:
    return svc.pass_all(seconds)


lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle, scheduled)


def main():
    conf = dict(os.environ)
    svc = Service(conf)
    if sys.argv[1:] == ["--pass"]:          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _send(self, code: int, body: dict):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            self._send(*handle(svc, "POST", self.path, self.headers, self.rfile.read(n)))

        def do_GET(self):
            self._send(*handle(svc, "GET", self.path, self.headers, b""))

        def log_message(self, fmt, *args):     # the request line only: no header, no body, no key
            sys.stderr.write("s26 %s\n" % (fmt % args))

    srv = ThreadingHTTPServer(("0.0.0.0", int(conf.get("PORT") or 8080)), Handler)
    print(json.dumps({"listening": srv.server_address[1], "at": time.strftime("%H:%M:%S")}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
