#!/usr/bin/env python3
"""The price-change applier, hosted: a function with a pass a minute for many retailers (standard library only).

    GET  /health                                       200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect    the app template's handshake (shops.py): each retailer's site
                                                       connects itself at install or update and hands over the key of
                                                       the app's own user
    a schedule ``pass`` (every minute), for each connected retailer: its event feed on the price change requests
    followed (``applier.Applier.handle`` for each request an event names), then the tills counted for each price set in
    the last 30 days (``applier.Applier.rollout``).

Settings: IVN_LIBRARY_APP (ivendnext_apr or ivendnext_aps), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE;
APR_PREFIX (IVENDNEXT APR or IVENDNEXT APS); APR_STORES (1 for the store app); PP_STATE, a folder it may write (each
retailer's handled events). One retailer, on your own server: IVN_SHOP_URL and IVN_SHOP_KEY (``<api key>:<api secret>``
of the app's user) in place of IVN_LIBRARY_APP, then ``app.py --pass`` from a scheduler.

The handshake and the function's entry are the app template's (``tools/app_template/service``), the feed the kit's
``tools/feed_client``, the pass S26's (``samples/s26_derived_prices/service/app.py``): a defect there is a defect here,
reported on the Partner Programme's board.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
sys.path.append(os.path.join(KIT, "tools", "feed_client"))
import applier as A  # noqa: E402
import feed_client as F  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402

AT_ONCE = 16      # retailers a pass serves side by side: one whose site is down or slow holds up no other's turn
PAGE = 20         # events read and marked done together: a pass stopped by its time limit keeps the pages it finished


class NoUser(Exception):
    """The retailer's site has not handed over its app user's key yet."""


class Door:
    """The service's only door into iVendNext: the record API, as the app's own user."""

    def __init__(self, api: F.Api):
        self.api = api

    @staticmethod
    def _path(doctype: str, name: str | None = None) -> str:
        p = "/api/resource/" + urllib.parse.quote(doctype)
        return p if name is None else f"{p}/{urllib.parse.quote(name, safe='')}"

    def doc(self, doctype: str, name: str) -> dict | None:
        try:
            return self.api.call("GET", self._path(doctype, name)).get("data")
        except F.FeedError as e:
            if str(e).startswith("404"):
                return None
            raise

    def rows(self, doctype: str, fields: list, filters: list, order: str | None = None, limit: int = 0) -> list[dict]:
        return self.api.call("GET", self._path(doctype), {"fields": json.dumps(fields), "filters": json.dumps(filters),
                                                          "limit_page_length": limit, **({"order_by": order} if order else {})
                                                          }).get("data") or []

    def item_tax(self, item: str, rate, company: str, warehouse: str | None, category: str | None) -> dict:
        """The tax accounts and percents iVendNext picks for this item at this store and price ({} when the item and its
        groups name none): the retailer's own line pricer, asked with no price list, so it reads and writes no price."""
        args = {"doctype": "Sales Invoice", "item_code": item, "company": company, "base_net_rate": float(rate),
                "conversion_rate": 1, **({"set_warehouse": warehouse} if warehouse else {}),
                **({"tax_category": category} if category else {})}
        got = self.api.call("GET", "/api/method/ivendnext_mpos.api.v1.get_item_details", {"args": json.dumps(args)})
        return json.loads((got.get("message") or {}).get("item_tax_rate") or "{}")

    def insert(self, doctype: str, body: dict) -> dict:
        return self.api.call("POST", self._path(doctype), body=dict(body, doctype=doctype))["data"]

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self.api.call("PUT", self._path(doctype, name), body=body)["data"]

    def me(self) -> str:
        return self.api.call("POST", "/api/method/ivendnext_mpos.api.v1.get_logged_user").get("message") or ""


def api_of(record: dict) -> F.Api:
    users = sorted(k for k in record.get("secrets") or {} if k.startswith("user:"))
    if not users or ":" not in record["secrets"][users[0]]:
        raise NoUser("no_user")
    key, secret = record["secrets"][users[0]].split(":", 1)
    return F.Api(record["url"], key, secret)


class Service:
    def __init__(self, conf: dict, store=None, keys=None, apis=api_of, clock=_dt.datetime.utcnow):
        prefix = (conf.get("APR_PREFIX") or "").strip()
        if not prefix:
            raise SystemExit("set APR_PREFIX: IVENDNEXT APR for Price approvals, IVENDNEXT APS (with APR_STORES=1) "
                             "for Store price requests")
        self.shape = A.Shape(prefix, (conf.get("APR_STORES") or "").strip() == "1")
        self.app, self.keys, self.apis, self.clock = oneshop.value(conf, oneshop.MANY), keys, apis, clock
        if self.app:
            self.store = store or shops.open_store(conf)
        else:
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY"])
            key, _, secret = one["IVN_SHOP_KEY"].partition(":")
            self.one_api = F.Api(one["IVN_SHOP_URL"], key, secret)
        self.state = conf.get("PP_STATE") or os.path.join(HERE, "state")
        try:
            os.makedirs(self.state, exist_ok=True)
            with open(os.path.join(self.state, ".write-probe"), "w") as f:
                f.write("ok")
        except OSError as e:
            raise SystemExit(f"PP_STATE {self.state} is not writable ({type(e).__name__}): set it to the scratch folder")

    def one(self, site: str, api: F.Api) -> dict:
        """One retailer's pass: each request its feed names, then the tills of the prices set lately."""
        door = Door(api)
        app = A.Applier(door, self.shape, door.me())
        seen = F.Store(os.path.join(self.state, hashlib.sha256(site.encode()).hexdigest()[:16] + ".sqlite"))
        done: dict[str, int] = {}

        def handler(ev, _db):
            if ev.get("doc_type") != self.shape.request:
                return
            what = app.handle(ev["doc_name"])
            done[what] = done.get(what, 0) + 1

        feed = F.poll(F.DoorFeed(api), seen, handler, limit=PAGE)
        since = str((self.clock() - _dt.timedelta(days=A.ROLLOUT_DAYS + 1)).date())   # a day's margin for the site's zone
        return {"requests": done, "feed_backlog": feed.get("backlog", 0), "rollout": app.rollout(since)}

    def pass_all(self, seconds: float = 900) -> dict:
        """One pass over every connected retailer, side by side. Each is claimed, so two copies never work one at once."""
        out = {}
        if not self.app:
            site = urllib.parse.urlsplit(self.one_api.base if hasattr(self.one_api, "base") else "").netloc or "one"
            out[site] = self._guard(lambda: self.one(site, self.one_api))
        else:
            claimed = function.Claimed(self.store, seconds)

            def turn(site):
                try:
                    record = claimed.get(site)
                    out[site] = self._guard(lambda: self.one(site, self.apis(record))) if record else {"state": "not_connected"}
                except Exception as e:      # noqa: BLE001 — one retailer's trouble, the table's included, never stops another's pass
                    out[site] = {"error": type(e).__name__}
                finally:
                    claimed.release(site)
            with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
                list(pool.map(turn, claimed.sites()))
        print(json.dumps({"pass": out}), flush=True)
        return out

    @staticmethod
    def _guard(work) -> dict:
        try:
            return work()
        except NoUser:
            return {"state": "no_user"}
        except (F.FeedError, RuntimeError, OSError, KeyError, ValueError, TypeError) as e:
            return {"error": f"{type(e).__name__}: {str(e)[:200]}"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
    path = path.split("?", 1)[0]
    if method == "POST" and svc.app and path in (shops.CONNECT, shops.DISCONNECT):
        return shops.handle(svc.store, svc.app, path, headers, raw, svc.keys)
    if method == "GET" and path == "/health":
        return 200, {"ok": 1}
    return 404, {"error": "not found"}


def scheduled(svc: Service, name: str, seconds: float = 900) -> dict:
    return svc.pass_all(seconds)


lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle, scheduled)


if __name__ == "__main__":
    if sys.argv[1:] != ["--pass"]:
        raise SystemExit("usage: app.py --pass   (one pass; the hosting's schedule runs it every minute)")
    Service(dict(os.environ)).pass_all()
