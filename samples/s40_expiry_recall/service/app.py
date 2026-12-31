"""S40 — *Expiry and recall*: the partner's service behind three Desk buttons and three document checks (standard library only).

    POST /press/block      Block these batches, on a Recall Notice (``desk_action/1``)  → 200 {"message", "refresh"}
    POST /press/quarantine Move to quarantine, on a Recall Notice (``desk_action/1``)   → 200 {"message", "refresh"}
    POST /press/worklist   Refresh, on an Expiry Worklist (``desk_action/1``)            → 200 {"message", "refresh"}
    POST /press/dispose    Prepare the disposal, on a Recall Notice, and Make stock entry, on a Disposal Record whose
                           visit is recorded (``desk_action/1``)          → 200 {"message", "open_record" | "refresh"}
    POST /check/receipt    a Purchase Receipt's submit (``doccheck/1``)                  → 200 {"verdict", …}
    POST /check/disposal   a Stock Entry's submit (``doccheck/1``)                       → 200 {"verdict", …}
    POST /check/count      a Stock Reconciliation's submit (``doccheck/1``)              → 200 {"verdict", …}
    GET  /health           200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"): it only answers presses and
checks, and keeps nothing between calls. Each door is signed with its own subscription's secret.

**Block these batches** reads, with the app's own integration user's key, the settings, the notice's lots and the lot
ledger (the bundles that moved them), then sets ``disabled`` on each lot that has an expiry date, and never saves a lot
with none (the shop would write a guessed date into it). It writes onto the notice what it did to each lot, the stock
found per store and, at consumer depth, the customers supplied, fills the clocks from the settings where the notice has
none, and makes or updates one Store Progress record per store holding stock. A repeated press finds the lots blocked
and writes the same tables again. **Refresh** rewrites a worklist's two tables, keeping the action chosen on each lot.
**Move to quarantine** moves each selling store's stock of the notice's lots into its quarantine store, one stock transfer
per company, unblocking the lots only around its own transfers. **Prepare the disposal** makes one disposal record per
quarantine store holding the notice's lots, filled from the ledger, and opens it; **Make stock entry**, once the
regulator's visit is recorded on it, issues its lines from its store, unblocking the lots only around that one post.
The three checks read items, lots and bundles and answer; they write nothing. When the site has handed over no key, refuses it
(401 or 403: a key withdrawn, a user switched off, a right taken away) or shows the app's user an item's name alone, nothing can
be judged: a check answers 403, never a refusal of its own, so the retailer's *When the service is down* decides.

ONE SHOP (an env file):
    PP_BASE, PP_KEY, PP_SECRET (the integration user) and the seven subscriptions' secrets handed back at install:
    PP_SECRET_BLOCK, PP_SECRET_QUARANTINE, PP_SECRET_WORKLIST, PP_SECRET_DISPOSE, PP_SECRET_RECEIPT, PP_SECRET_DISPOSAL,
    PP_SECRET_COUNT
    (pp_rcl:sub:block, …);
    PP_PORT (8151)
MANY SHOPS: IVN_LIBRARY_APP (ivendnext_rcl), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
RCL_PREFIX (default PP RCL; IVENDNEXT RCL for the library's app) · PORT (default 8080)

    python3 service/app.py service/.env.local
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import json
import os
import re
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
import recall  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402
import words  # noqa: E402
from words import say  # noqa: E402

ROUTES = {"/press/block": "block", "/press/quarantine": "quarantine", "/press/worklist": "worklist",
          "/press/dispose": "dispose", "/check/receipt": "receipt",
          "/check/disposal": "disposal", "/check/count": "count"}                 # route -> the manifest's extension_subscriptions[].key
STALE = "TimestampMismatchError"     # the shop's refusal of a write whose ``modified`` is not the row's own
BUSY = ("QueryDeadlockError", "QueryTimeoutError")      # another save held the record: the site's words are then an earlier warning's
KIND_CODES = {"PermissionError": 403, "DoesNotExistError": 404}
ENTRY = "`tabSerial and Batch Entry`"   # a bundle's lot rows, read beside the bundle (the record API's child columns)
APP_NAME = "Expiry and recall"
PRESSES = ("block", "quarantine", "worklist", "dispose")
CHUNK_BYTES = 2400            # a long "in" list is cut by its bytes in the address: a customer's site refuses a request line
#                               over 4,094 bytes
READERS = 4                   # a long list's reads at once, so a wide recall's press stays inside its 10 seconds
POST_S = 7                    # a transfer submitted as it is made, inside the press's 10 seconds
NOT_SET_UP = ("Expiry and recall is not set up yet: no key from this shop has reached it. Ask your manager to check that the "
              "app's user has its key and, if the site could not reach the app, or a key was lost or changed, to press Connect again on the app.")
REFUSED = "Expiry and recall may not read or change what it needs. Ask your manager to check the app's user and its role."
NO_LOTS = "Add the lots the regulator names (1 to 100) to the notice, save it, then press again."
CONNECT_AGAIN = " Then press Connect again on the app."


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code, self.kind = code, kind


class KeyRefused(TenantError):
    """No key of the app's reached the service yet, the site answered 401 or 403 to it, or shows it less than the app's rights would:
    nothing was judged, so a check answers 403, and *Test connection* says to press *Connect again*."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _kind(e: urllib.error.HTTPError) -> str:
    try:
        kind = json.loads(e.read(64 * 1024) or b"{}").get("exc_type")
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return ""
    return kind if isinstance(kind, str) and kind.isidentifier() else ""


class Tenant:
    """The service's only door into iVendNext: the record API and the v1 wrapper, as the integration user."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = 4):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _open(self, method: str, url: str, body, label: str, timeout: float | None = None) -> dict:
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise (KeyRefused if e.code in (401, 403) else TenantError)(f"{method} {label} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:
            raise TenantError(f"{method} {label} -> {type(e).__name__}") from None

    def _call(self, method: str, path: str, body: dict | None = None, query: dict | None = None,
              timeout: float | None = None):
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        out = self._open(method, url, body, path.split("/")[0], timeout)
        return out.get("data") if isinstance(out, dict) else None

    def doc(self, doctype: str, name: str) -> dict:
        d = self._call("GET", f"{doctype}/{name}")
        if not isinstance(d, dict):
            raise TenantError(f"GET {doctype} -> an answer with no data")
        return d

    def rows(self, doctype: str, fields: list, filters: list, most: int = 0) -> list:
        d = self._call("GET", doctype, query={"fields": fields, "filters": filters, "limit_page_length": most})
        if not isinstance(d, list):
            raise TenantError(f"GET {doctype} -> an answer with no data")
        return [r for r in d if isinstance(r, dict)]

    def create(self, doctype: str, body: dict, timeout: float | None = None) -> dict:
        """``timeout``: a stock transfer is submitted as it is made, so it may take longer than a read. ⚠ iVendNext answers with
        the whole record, a stock entry's costs with it; it has no v1 call yet that makes a record and answers its name alone."""
        return self._call("POST", doctype, body, timeout=timeout) or {}

    def save(self, doctype: str, name: str, body: dict) -> None:
        """Save a record and receive nothing of it (a ``PUT`` is answered with the whole record: a lot's supplier, a notice's
        customers). The site answers 200 to a refusal too: ``failed_docs`` then holds what this call sent and why. The codes
        are the ones a ``PUT`` would have had: 403, 404, 417 when the site said why to a person, else 500."""
        out = self._open("POST", f"{self.base}/api/method/ivendnext_mpos.api.v1.bulk_update",
                         {"docs": json.dumps([{**body, "doctype": doctype, "docname": name}])}, doctype)
        failed = (out.get("message") or {}).get("failed_docs") if isinstance(out, dict) else None
        if not isinstance(failed, list):
            raise TenantError(f"SAVE {doctype} -> an answer with no data")
        if failed:
            kinds = re.findall(r"^(?:\w+\.)*(\w+Error)\b", str(failed[0].get("exc") or ""), re.M)
            kind = kinds[-1] if kinds else ""
            said = out.get("_server_messages") not in (None, "", "[]") and kind not in BUSY
            raise TenantError(f"SAVE {doctype} -> refused", KIND_CODES.get(kind, 417 if said else 500), kind)

    def method(self, name: str, args: dict):
        """A v1 wrapper of the shop (``/api/method/ivendnext_mpos.api.v1.<name>``)."""
        out = self._open("POST", f"{self.base}/api/method/ivendnext_mpos.api.v1.{name}", args, name)
        return out.get("message") if isinstance(out, dict) else None


def tenant_of(url: str, key: str) -> Tenant:
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def _warning(body: str) -> dict:
    return recall.message(say(APP_NAME), body, "warning", refresh=False)


def _chunks(names, size: int = CHUNK_BYTES) -> list[list]:
    """``names`` cut into lists that each take at most ``size`` bytes in an address."""
    out, cur, n = [], [], 0
    for v in names:
        w = len(urllib.parse.quote(json.dumps(v))) + 4          # the comma and the space after it
        if cur and n + w > size:
            out.append(cur)
            cur, n = [], 0
        cur.append(v)
        n += w
    return out + [cur] if cur else out


def _in(door, doctype: str, fields: list, names, filters: list = (), on: list = ("name",)) -> list:
    """``rows`` whose ``on`` (a field, or a table and its field) is one of a long list of names, ``READERS`` reads at once."""
    def read(part):
        return door.rows(doctype, fields, [[*on, "in", part], *filters])
    parts = _chunks(sorted({n for n in names if n}))
    if len(parts) < 2:
        return read(parts[0]) if parts else []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(READERS, len(parts))) as pool:
        return [r for got in pool.map(read, parts) for r in got]


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=None):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("RCL_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's names are not the sample's: every read would miss
            raise SystemExit("IVN_LIBRARY_APP is set but RCL_PREFIX is not (IVENDNEXT RCL for the App library's app)")
        recall.use_prefix(prefix or "PP RCL")
        self.tenants, self.now = tenants, now
        if self.app:
            self.store = store or shops.open_store(conf)
        else:
            self.secrets = {k: oneshop.value(conf, f"PP_SECRET_{k.upper()}") for k in ROUTES.values()}
            self.tenant = tenant
        self._lock = threading.Lock()

    # ── who is calling ──
    def caller(self, headers, sub: str) -> tuple[list[str], object | None]:
        """(the secrets this door's call may be signed with, the shop's door: None until it handed over a user's key)."""
        if not self.app:
            return [s for s in [self.secrets.get(sub)] if s], self.tenant
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{sub}")]
        users = sorted(k for k in (record or {}).get("secrets") or {}
                       if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None
        return secrets, door

    def notice(self, door, name: str) -> dict:
        """The notice's own fields, without its tables: the customers already traced stay on the site. Every field by the
        wildcard, never by name: a site on an earlier version may lack one."""
        got = door.rows(recall.t("Recall Notice"), ["*"], [["name", "=", name]])
        if not got:
            raise TenantError("GET Recall Notice -> not there", 404)
        return got[0]

    def settings(self, door) -> dict | None:
        try:
            return door.doc(recall.t("Settings"), "Default")
        except TenantError as e:
            if e.code == 404:
                return None
            raise

    def bundle_lots(self, door, bundles: list) -> dict:
        """bundle → {lot: quantity} for the named bundles (any state: a check runs before the document is final)."""
        out = {}
        for r in _in(door, "Serial and Batch Bundle", ["name", f"{ENTRY}.batch_no", f"{ENTRY}.qty"],
                     [b for b in bundles if isinstance(b, str)]):
            if isinstance(r.get("batch_no"), str) and isinstance(r.get("qty"), (int, float)):
                lots = out.setdefault(r["name"], {})
                lots[r["batch_no"]] = lots.get(r["batch_no"], 0.0) + abs(r["qty"])
        return out

    def batches(self, door, names, fields: list) -> dict:
        return {r["name"]: r for r in _in(door, "Batch", ["name", *fields], names) if r.get("name")}

    # ── Block these batches ──
    def block(self, door, fields: dict, notice_name: str) -> dict:
        settings = self.settings(door) or {}    # a recall works before anyone has made the settings record
        lots = recall.lots_of(fields)
        hours = settings.get("hours_from_utc")
        stamp = recall.stamp(recall.now_at(hours, self.now))
        got = self.batches(door, lots, ["item", "expiry_date", "disabled", "modified"])
        # the ledger first: the shop's own lot read returns nothing once a lot is disabled
        entries = self.ledger(door, lots)
        items = self.items(door, {b.get("item") for b in got.values()})
        outcomes, rows = {}, []
        for lot in lots:
            b = got.get(lot)
            outcome = recall.block_outcome(b, items.get((b or {}).get("item")))
            if outcome == "block":
                try:
                    door.save("Batch", lot, {"disabled": 1, "modified": b.get("modified")})
                except TenantError as e:
                    if e.kind == STALE:
                        outcome = "changed"
                    elif e.code in (403, 409, 417):
                        outcome = "refused"
                    else:
                        raise
            outcomes[outcome] = outcomes.get(outcome, 0) + 1
            rows.append({"batch": lot, "item": (b or {}).get("item") or "", "outcome": say(recall.OUTCOME_WORDS[outcome])})
        start, done, depth0 = recall.clocks(fields.get("recall_class"), fields.get("received_on"), settings)
        notice = self.notice(door, notice_name)
        clock = recall.follow_clock(notice, (start, done, depth0 or "Consumer"),
                                    [recall.clocks(c, fields.get("received_on"), settings) for c in recall.CLASSES])
        depth = clock.get("depth") or notice.get("depth") or "Consumer"
        stock = recall.stock_by_store(entries, lots)
        people = []
        if depth == "Consumer":
            docs = {}
            for vt in recall.SALES:
                names = {r.get("voucher_no") for r in entries if r.get("voucher_type") == vt}
                docs.update({(vt, r["name"]): r for r in _in(door, vt, ["name", "customer", "customer_name", "posting_date"],
                                                             names)})
            people = recall.customers(entries, docs, lots)
        body = {"lots": rows, "stock": [{"store": s, "batch": b, "qty": q} for (s, b), q in sorted(stock.items())],
                "modified": notice.get("modified"), **clock}
        if depth == "Consumer":         # a press at another depth never wipes a trace already made (it may be filed)
            body.update(customers=people, traced_on=stamp)
        if outcomes.get("block") or outcomes.get("already"):
            body["status"] = "Blocked" if notice.get("status") in (None, "", "Open") else notice["status"]
            if not notice.get("blocked_on"):
                body["blocked_on"] = stamp
        door.save(recall.t("Recall Notice"), notice_name, body)
        self.progress(door, notice_name, {k: q for k, q in stock.items() if k[0] not in recall.quarantines(settings)})
        sold = [p for p in people if p["qty"] > 0]
        return recall.block_answer(outcomes, len({s for s, _ in stock}), len({p["customer"] or p["document"] for p in sold}),
                                   depth, sales=len({(p["document_type"], p["document"]) for p in sold}))

    def progress(self, door, notice: str, stock: dict, moved: dict | None = None, today: str | None = None,
                 settle: bool = False, waits: set = frozenset()):
        """One Store Progress record per selling store holding a recalled lot (a quarantine store is where the stock goes,
        not a store to work); a store's found quantity follows the ledger, and what the store wrote (its status, who,
        what it quarantined) is never touched, except by *Move to quarantine* (``moved``: store → quantity it moved):
        that adds to the quantity quarantined and, when the store holds none, marks it done (``settle``: also a store
        that holds none now and had stock quarantined, once its till day closed), but never a store in ``waits``: a customer
        gave a pack back there on a day still open, so there is one more to move after its close."""
        moved = moved or {}
        per = {}
        for (store, _), q in stock.items():
            per[store] = per.get(store, 0.0) + q
        dt = recall.t("Recall Store Progress")
        have = {r["store"]: r for r in door.rows(dt, ["name", "store", "qty_found", "qty_quarantined", "status",
                                                      "modified"],
                                                 [["notice", "=", notice]]) if r.get("store")}
        for store in sorted(set(per) | set(have)):
            q = round(per.get(store, 0.0), 6)
            r = have.get(store)
            if r is None:
                try:
                    door.create(dt, {"notice": notice, "store": store, "qty_found": q, "status": "To do"})
                except TenantError as e:
                    if e.code != 409:       # a second press made it meanwhile
                        raise
            elif store in moved or (settle and store not in waits and q <= 1e-9 and (r.get("qty_quarantined") or 0) > 0
                                    and r.get("status") != "Done"):
                body = {"qty_found": q, "qty_quarantined": round((r.get("qty_quarantined") or 0) + moved.get(store, 0), 6),
                        "modified": r.get("modified")}
                if q <= 1e-9 and store not in waits:
                    body.update(status="Done", done_on=today)
                try:
                    door.save(dt, r["name"], body)
                except TenantError as e:
                    if e.kind != STALE:
                        raise
            elif r.get("qty_found") != q:
                try:
                    door.save(dt, r["name"], {"qty_found": q, "modified": r.get("modified")})
                except TenantError as e:
                    if e.kind != STALE:     # the store saved it meanwhile; the next press sets the count
                        raise

    # ── a recalled lot's own stock entry: the shop refuses any stock move of a blocked (disabled) lot ──
    def lift(self, door, got: dict, lots, lifted: list):
        """Unblock each blocked lot of ``lots`` (``got``: lot → ``disabled``, ``modified``) for the app's own stock entry
        only; each goes into ``lifted`` before its write, as a write that times out may still have been applied."""
        for lot in sorted(set(lots)):
            b = got.get(lot) or {}
            if b.get("disabled"):
                lifted.append(lot)
                door.save("Batch", lot, {"disabled": 0, "modified": b.get("modified")})

    def reblock(self, door, lifted: list) -> list:
        """Block again every lot ``lift`` unblocked, whatever happened meanwhile; the lots it could not (said first)."""
        unblocked = []
        for lot in lifted:
            try:
                now = self.batches(door, [lot], ["modified"]).get(lot) or {}
                door.save("Batch", lot, {"disabled": 1, "modified": now.get("modified")})
            except TenantError:
                unblocked.append(lot)
        return unblocked

    # ── Move to quarantine ──
    def ledger(self, door, lots: list) -> list:
        """The submitted, uncancelled bundle rows that name the lots, each marked with what it says of the packs
        (``recall.read_as``). A pick list's are not read: its packs are in the store until the delivery."""
        rows = _in(door, "Serial and Batch Bundle",
                   ["name", "voucher_type", "voucher_no", "warehouse", f"{ENTRY}.batch_no", f"{ENTRY}.qty"], lots,
                   [["docstatus", "=", 1], ["is_cancelled", "=", 0], ["voucher_type", "!=", "Pick List"]],
                   on=["Serial and Batch Entry", "batch_no"])
        tills, bills = ({r.get("voucher_no") for r in rows if r.get("voucher_type") == vt} for vt in ("POS Invoice", "Sales Invoice"))
        return recall.read_as(
            rows, {r["name"]: r for r in _in(door, "POS Invoice", ["name", "transaction_mode", "consolidated_invoice"], tills)},
            {r["name"] for r in _in(door, "Sales Invoice", ["name"], bills, [["update_stock", "=", 0]])})

    def quarantine(self, door, fields: dict, notice_name: str) -> dict:
        """Each selling store's stock of the notice's lots, moved into its quarantine store, by one stock transfer per
        company (one post, so the lots are unblocked for one short call, inside Desk's ten seconds). The shop refuses any stock move of a blocked (disabled) lot, so the press unblocks the lots it moves for
        its own transfers only and blocks them again at once, whatever happened; a lot it cannot block again is said
        first. The notice's stock and each store's progress follow the ledger afterwards."""
        settings = self.settings(door) or {}
        q_stores = recall.quarantines(settings)
        if not q_stores:
            return _warning(say("List your quarantine stores in Expiry and recall settings, then press again."))
        lots = recall.lots_of(fields)
        move = recall.movable(self.ledger(door, lots), lots, q_stores)
        stores = sorted({s for s, _ in move})
        houses = {r["name"]: r for r in _in(door, "Warehouse", ["name", "company", "parent_warehouse"], [*stores, *q_stores])}
        dt = recall.t("Recall Store Progress")
        chosen = {r["store"]: r.get("quarantine_store") for r in door.rows(dt, ["store", "quarantine_store"],
                                                                         [["notice", "=", notice_name]])}
        got = self.batches(door, sorted({b for _, b in move}), ["item", "disabled", "modified"])
        uom = {r["name"]: r.get("stock_uom") for r in _in(door, "Item", ["name", "stock_uom"], {b.get("item") for b in got.values()})}
        plan, left = {}, []
        for store in stores:
            dest = recall.quarantine_for(store, chosen.get(store), houses, q_stores)
            if dest is None:
                named = chosen.get(store)
                left.append((store, say("list {store} as a quarantine store in the settings", store=named) if named else
                             say("name a quarantine store on Recall store progress")))
                continue
            plan[store] = dest
        lifted, moved, unblocked, err = [], [], [], None
        try:
            self.lift(door, got, {b for s, b in move if s in plan}, lifted)
            company_of = {s: (houses.get(s) or {}).get("company") or "" for s in plan}
            for company in sorted(set(company_of.values())):      # one transfer per company: one post
                mine = [s for s in sorted(plan) if company_of[s] == company]
                rows = [{"item_code": got[b]["item"], "qty": q, "uom": uom.get(got[b]["item"]),
                         "stock_uom": uom.get(got[b]["item"]), "conversion_factor": 1, "s_warehouse": s,
                         "t_warehouse": plan[s], "batch_no": b, "use_serial_batch_fields": 1}
                        for (s, b), q in sorted(move.items()) if s in mine and (got.get(b) or {}).get("item")]
                try:
                    se = door.create("Stock Entry", {
                        "stock_entry_type": "Material Transfer", "purpose": "Material Transfer",
                        "company": company or None, "items": rows,
                        "remarks": recall.fit(say("Recall {notice}: moved to quarantine by Expiry and recall.",
                                                  notice=fields.get("notice_ref") or notice_name), 140),
                        "docstatus": 1}, timeout=POST_S)
                except TenantError as e:
                    if e.code in (401, 403):
                        raise
                    left += [(s, say("the transfer was refused or not answered; press Move to quarantine again"))
                             for s in mine]
                    continue
                for s in mine:
                    moved.append((s, plan[s], round(sum(r["qty"] for r in rows if r["s_warehouse"] == s), 6),
                                  se.get("name") or ""))
        except TenantError as e:                # said after the lots are blocked again, below
            err = e
        finally:
            unblocked = self.reblock(door, lifted)      # blocked again whatever happened above
        if err is not None:
            if unblocked:                       # the one thing the officer must hear: never lost behind the error
                return recall.quarantine_answer([], [], unblocked)
            raise err
        entries = self.ledger(door, lots)
        stock = recall.stock_by_store(entries, lots)
        back, kept = ({s: q for s, q in recall.by_store(m).items() if s not in q_stores}
                      for m in (recall.brought_back(entries, lots), recall.held(entries, lots)))
        notice = self.notice(door, notice_name)
        door.save(recall.t("Recall Notice"), notice_name, {
            "stock": [{"store": s, "batch": b, "qty": q} for (s, b), q in sorted(stock.items())],
            "modified": notice.get("modified")})
        self.progress(door, notice_name, {k: q for k, q in stock.items() if k[0] not in q_stores},
                      moved={s: q for s, _, q, _ in moved},
                      today=recall.today_at(settings.get("hours_from_utc"), self.now).isoformat(), settle=True, waits=set(back))
        named = {s for s, _ in left}
        for s in named:
            kept.pop(s, None)
        open_day = {}
        for s, q in recall.by_store(stock).items():
            rest = round(q - kept.get(s, 0.0), 6)
            if s not in q_stores and s not in named and rest > 1e-9:     # left behind: a till sale whose day is still open
                open_day[s] = rest
        return recall.quarantine_answer(moved, left, unblocked, open_day, back, kept)

    # ── Prepare the disposal (on a recall notice) ──
    def prepare(self, door, fields: dict, notice_name: str) -> dict:
        """One disposal record per quarantine store holding the notice's lots (its store, *Recalled*, a line per lot with
        its item and count from the ledger), the first opened for the officer. A store that already has one for this
        notice whose stock entry is not yet made gets no second."""
        settings = self.settings(door) or {}
        q_stores = recall.quarantines(settings)
        if not q_stores:
            return _warning(say("List your quarantine stores in Expiry and recall settings, then press again."))
        lots = recall.lots_of(fields)
        ledger = self.ledger(door, lots)
        stock = recall.stock_by_store(ledger, lots)
        held = {k: q for k, q in stock.items() if k[0] in q_stores}
        if stock and not held:
            return _warning(say("None of these lots is in a quarantine store yet: press Move to quarantine first."))
        dt, key = recall.t("Disposal Record"), recall.f("disposal_record")
        have = door.rows(dt, ["name", "store"], [["notice", "=", notice_name]])
        entries = _in(door, "Stock Entry", ["name", key], [r["name"] for r in have], [["docstatus", "=", 1]], [key])
        if not held:
            return recall.nothing_left([r["name"] for r in entries], recall.by_store(recall.brought_back(ledger, lots)))
        per_store = recall.disposal_lines(held, self.batches(door, sorted({b for _, b in held}), ["item"]))
        made = {r.get(key) for r in entries}
        waiting = {}            # store → (record, the count its lines list of the notice's lots)
        for r in sorted(have, key=lambda r: r["name"]):
            if r["name"] in made or not r.get("store") or r["store"] in waiting:
                continue
            doc = door.doc(dt, r["name"])
            mine = [x for x in doc.get("lines") or [] if isinstance(x, dict)
                    and x.get("batch") in lots]            # a record naming none of the lots (hand-made) is not this one
            if mine:
                waiting[r["store"]] = (r["name"], sum(x.get("qty") or 0 for x in mine), recall.stage(doc))
        out = []
        for store, rows in sorted(per_store.items()):
            holds = sum(x["qty"] for x in rows)
            if store in waiting:
                out.append((waiting[store][0], store, rows, False, waiting[store][1], holds, waiting[store][2]))
                continue
            rec = door.create(dt, {"store": store, "notice": notice_name, "reason": "Recalled", "lines": rows})
            out.append((rec.get("name") or "", store, rows, True, holds, holds, ""))
        return recall.prepare_answer(out, dt)

    # ── Make stock entry (on a disposal record whose visit is recorded) ──
    def issue(self, door, name: str) -> dict:
        """The record's lines issued from its store by one submitted Material Issue naming the record, so the disposal
        check finds its visit; the lines' blocked lots are unblocked only around that one post and blocked again
        whatever happens. A record whose issue is made already is said, never issued twice."""
        key = recall.f("disposal_record")
        done = door.rows("Stock Entry", ["name"], [[key, "=", name], ["docstatus", "=", 1]])
        if done:
            return recall.message(say("Make stock entry"), say("Already taken off the stock by {entry}.", entry=done[0]["name"]), "info")
        rec = door.doc(recall.t("Disposal Record"), name)
        items = self.items(door, {x.get("item") for x in rec.get("lines") or [] if isinstance(x, dict)}, "stock_uom", "has_batch_no")
        lines, problems = recall.issue_lines(rec, {c for c, r in items.items() if r.get("has_batch_no")})
        store = rec.get("store") or ""
        lots = sorted({x["batch"] for x in lines if x["batch"]})
        if lots and not problems:           # what each lot holds in the store: never more taken than it holds
            problems = recall.over_held(lines, store, recall.stock_by_store(self.ledger(door, lots), lots))
        if problems:
            return _warning(say("{record} cannot be issued: {why}.", record=name, why="; ".join(problems)) + " " + say(recall.WAY_OUT))
        got = self.batches(door, lots, ["item", "disabled", "modified"]) if lots else {}
        uom = {c: r.get("stock_uom") for c, r in items.items()}
        house = door.rows("Warehouse", ["name", "company"], [["name", "=", store]])
        rows = [dict({"item_code": x["item"], "qty": x["qty"], "uom": uom.get(x["item"]), "stock_uom": uom.get(x["item"]),
                      "conversion_factor": 1, "s_warehouse": store},
                     **({"batch_no": x["batch"], "use_serial_batch_fields": 1} if x["batch"] else {})) for x in lines]
        lifted, entry, err = [], None, None
        try:
            self.lift(door, got, lots, lifted)
            entry = door.create("Stock Entry", {
                "stock_entry_type": "Material Issue", "purpose": "Material Issue",
                "company": (house[0] if house else {}).get("company") or None, key: name, "items": rows,
                "remarks": recall.fit(say("Disposal {record}: issued by Expiry and recall.", record=name), 140), "docstatus": 1},
                timeout=POST_S)
        except TenantError as e:                # said after the lots are blocked again, below
            err = e
        finally:
            unblocked = self.reblock(door, lifted)
        if err is not None and not unblocked and (err.code in (401, 403) or err.kind == STALE):
            raise err                           # not allowed, or a lot changed meanwhile: said by call()
        return recall.issue_answer(store, (entry or {}).get("name"), lines, unblocked, refused=err is not None,
                                   timed_out=err is not None and err.code is None)

    # ── Refresh (the worklist) ──
    def refresh(self, door, fields: dict, name: str) -> dict:
        settings = self.settings(door) or {}
        window = recall.whole(fields.get("window_days")) or recall.whole(settings.get("near_expiry_days")) or 90
        store = fields.get("store") if isinstance(fields.get("store"), str) and fields["store"] else None
        today = recall.today_at(settings.get("hours_from_utc"), self.now)
        cutoff = (today + datetime.timedelta(days=window)).isoformat()
        args = {"for_stock_levels": 1, **({"warehouse": store} if store else {})}
        stock = self.door_stock(door, args)
        cols = ["name", "item", "item_name", "expiry_date", "disabled", "batch_qty"]
        near = door.rows("Batch", cols, [["expiry_date", "<=", cutoff], ["disabled", "=", 0], ["batch_qty", ">", 0]])
        gaps = door.rows("Batch", cols, [["expiry_date", "is", "not set"]])
        batches = {r["name"]: r for r in near + gaps if r.get("name")}
        items = self.items(door, {r.get("item") for r in gaps})
        doc = door.doc(recall.t("Expiry Worklist"), name)
        kept = {(r.get("batch"), r.get("store") or ""): r.get("action") for r in doc.get("near") or []
                if isinstance(r, dict) and r.get("action") in recall.ACTIONS[1:]}
        shown = {s.get("batch_no") for s in stock if (batches.get(s.get("batch_no")) or {}).get("expiry_date")}
        # each lot's own selling price: engine data, whoever marked it down; never a price made for one customer or supplier
        prices = _in(door, "Item Price", ["batch_no", "price_list", "price_list_rate", "currency", "uom", "packing_unit",
                                          "valid_from", "valid_upto"],
                     shown, [["selling", "=", 1], *recall.GENERAL], ["batch_no"])
        home, currency = self.home_list(door) if prices else (None, None)
        unit = {r["name"]: r.get("stock_uom") for r in _in(door, "Item", ["name", "stock_uom"],
                                                         {batches[r["batch_no"]].get("item") for r in prices})}
        rows, missing = recall.worklist([s for s in stock if s.get("batch_no") in batches], batches, items, store,
                                        window, today, kept, recall.lot_prices(
                                            prices, today, home, currency, {b: unit.get(r.get("item")) for b, r in batches.items()}))
        lot_dt = recall.t("Recall Lot")     # a lot a recall names stays blocked: the pharmacist enters its date, never enables it
        recalled = {r.get("batch") for r in _in(door, recall.t("Recall Notice"), [f"`tab{lot_dt}`.batch"],
                                                {m["batch"] for m in missing}, on=[lot_dt, "batch"])}
        for m in missing:
            m["recalled"] = 1 if m["batch"] in recalled else 0
        door.save(recall.t("Expiry Worklist"), name, {
            "near": rows, "no_expiry": missing, "window_days": window,
            "refreshed_on": recall.stamp(recall.now_at(settings.get("hours_from_utc"), self.now)),
            "modified": doc.get("modified")})
        where = say(" in {store}", store=store) if store else ""
        # one line over the refreshed rows (KITAPPSOWED3, the walk of 14 Dec: Refresh said nothing)
        return recall.message(say(APP_NAME), recall.refreshed_words(rows, where), "success", refresh=True)

    def home_list(self, door) -> tuple:
        """(the shop's default selling price list, its currency), from Selling Settings; (None, None) when it names none
        or the app may not read it (the worklist then shows each lot's lowest price)."""
        try:
            home = door.doc("Selling Settings", "Selling Settings").get("selling_price_list") or None
            return (home, door.doc("Price List", home).get("currency") or None) if home else (None, None)
        except TenantError as e:
            if e.code in (403, 404):
                return None, None
            raise

    def door_stock(self, door, args: dict) -> list:
        out = door.method("get_batch_qty", args)
        return [r for r in out if isinstance(r, dict)] if isinstance(out, list) else []

    # ── the two checks ──
    def check_receipt(self, door, ctx: dict) -> dict:
        settings = self.settings(door)
        if settings is None:                    # no settings record: the customer has turned nothing on
            return {"verdict": "allow"}
        erp = recall.is_erp(ctx.get("user"), settings)
        today = recall.today_at(settings.get("hours_from_utc"), self.now)
        fields = ctx["fields"]
        lines = [x for x in fields.get("items") or [] if isinstance(x, dict)]
        items = self.items_for_receipt(door, lines)
        bl = self.bundle_lots(door, [x.get("serial_and_batch_bundle") for x in lines])
        names = {x.get("batch_no") for x in lines} | {lot for v in bl.values() for lot in v}
        got = self.batches(door, names, ["expiry_date"])
        return recall.receipt_answer(recall.judge_receipt(fields, items, got, bl, settings, today), erp)

    def _witness_reads(self, door, settings: dict, lines: list):
        """The lots of the lines (bundles and lots) and, under the schedule rule, each item's schedules: its own, its template's, and
        the item group they come from."""
        bl = self.bundle_lots(door, [x.get(k) for x in lines for k in ("serial_and_batch_bundle",
                                                                        "current_serial_and_batch_bundle")])
        names = {x.get("batch_no") for x in lines} | {lot for v in bl.values() for lot in v}
        got = self.batches(door, names, ["expiry_date", "disabled"])
        docs = {}
        if (settings.get("witness_rule") or recall.NO_WITNESS) == recall.WITNESS[0]:
            codes = {x.get("item_code") for x in lines if x.get("item_code")}
            field, listed = recall.schedule_field(settings), recall.lines(settings.get("witness_schedules"))
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:       # beside the items: a far shop pays no wait for it
                under = pool.submit(self.listed_groups, door, recall.group_field(field), listed, codes)
                docs = self.schedules(door, field, codes)
                if docs:
                    for code, group in under.result().items():
                        docs[code][recall.GROUP] = group
            if not docs:                        # no such field, or *Read* on Item taken away: the second is no answer
                self.items(door, codes)
        return bl, got, docs

    def schedules(self, door, field: str, codes: set) -> dict:
        """item → its schedule field and its template's, and nothing else of either record (their costs, suppliers and customers'
        codes stay on the site); nothing where items have no such field, the app's role may not read that one field, or it is a table
        that names no schedule: each is refused in words, never let through. iVendNext leaves a table, and a field the role may not
        read, out of a list read, so a table's rows are asked for by their own columns. It refuses (417, or 404 below a plain field) a
        column that is not there: a table may have no ``effective_from``.

        1.3.12: a class is often given once, to the medicine (the template), and a strength with a limit of its own keeps it."""
        if not codes or not field.isidentifier():       # "a_table.its_column" would bring another field's values
            return {}
        template = {}

        def read(columns, codes):
            """item → its field; None where the site left the field out, as it leaves out a table."""
            rows = _in(door, "Item", ["name", "variant_of", *columns], codes)
            if not codes <= {r["name"] for r in rows}:
                raise KeyRefused("GET Item -> not every item may be read", 403)
            template.update({r["name"]: r["variant_of"] for r in rows if r.get("variant_of")})
            if columns == [field]:
                return {r["name"]: {field: r.get(field)} for r in rows} if any(field in r for r in rows) else None
            if not all("schedule" in r for r in rows):
                return {}
            docs = {}
            for r in rows:                              # one row a schedule; an item with none comes once, blank
                docs.setdefault(r["name"], {field: []})[field].append({k: r.get(k) for k in ("schedule", "effective_from")})
            return docs

        for columns in ([field], [f"{field}.schedule", f"{field}.effective_from"], [f"{field}.schedule"]):
            try:
                docs = read(columns, codes)
            except TenantError as e:
                if e.code not in (404, 417):
                    raise
                if columns == [field]:
                    return {}
                continue
            if docs is None:
                continue
            of = {code: t for code, t in template.items() if code in docs}
            over = {**docs, **(read(columns, set(of.values()) - set(docs)) or {})} if of else {}
            for code, t in of.items():
                docs[code] = {**docs[code], recall.TEMPLATE: over.get(t)}
            return docs
        return {}

    def listed_groups(self, door, field: str, listed: list, codes: set) -> dict:
        """1.3.12: item → an item group with a listed schedule (none listed: any) that holds it, or that stands above its own group.
        Names alone are read: the site lists the groups to every app, and lets it ask by a field that the answer does not show."""
        if not field:
            return {}
        try:
            groups = [r["name"] for r in (_in(door, "Item Group", ["name"], listed, on=[field]) if listed else
                                          door.rows("Item Group", ["name"], [[field, "is", "set"]]))]
        except TenantError as e:
            if e.code != 417:           # 417: the groups have no such field; a right taken away is a 403, and judges nothing
                raise
            return {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=READERS) as pool:
            under = pool.map(lambda g: _in(door, "Item", ["name"], codes, [["item_group", "descendants of (inclusive)", g]]), groups)
            return {r["name"]: g for g, rows in zip(groups, under) for r in rows}

    def record_reads(self, door, rec_name: str, entry) -> tuple:
        """(the disposal record, or None when it is not there; what earlier submitted entries drew on it, for one visit covers its
        lines once; whether the rule that locks it holds)."""
        record, used = None, {}
        try:
            record = door.doc(recall.t("Disposal Record"), rec_name)
        except TenantError as e:
            if e.code != 404:
                raise
        ent = "`tabStock Entry Detail`"
        earlier = door.rows("Stock Entry", ["name", f"{ent}.item_code", f"{ent}.batch_no", f"{ent}.transfer_qty",
                                            f"{ent}.serial_and_batch_bundle"],
                            [[recall.f("disposal_record"), "=", rec_name], ["docstatus", "=", 1],
                             ["name", "!=", entry or ""]])
        ebl = self.bundle_lots(door, [r.get("serial_and_batch_bundle") for r in earlier])
        for r in earlier:
            line = dict(r, transfer_qty=(r.get("transfer_qty") or 0) * 1000)       # a read is in units
            for lot, q in (recall.lots_on(line, ebl) or {"": recall.stock_qty_of(line)}).items():
                used[(r.get("item_code"), lot)] = used.get((r.get("item_code"), lot), 0.0) + q
        rule = door.rows("Retail Save Rule", ["name", "enabled", "mode", "states", "locked_fields", "bypass_roles"],
                         [["rule_name", "=", f"{recall.PREFIX} {recall.LOCK_RULE}"]])
        locked = any(recall.lock_holds(r) for r in rule)
        return record, used, locked

    def check_disposal(self, door, ctx: dict) -> dict:
        fields = ctx["fields"]
        lines = [x for x in fields.get("items") or [] if isinstance(x, dict)]
        settings = self.settings(door)
        if settings is None:
            return {"verdict": "allow"}
        erp = recall.is_erp(ctx.get("user"), settings)
        if not erp and not any(x.get("s_warehouse") for x in lines):
            return {"verdict": "allow"}                  # nothing leaves a store: a receipt or opening stock on the Desk
        today = recall.today_at(settings.get("hours_from_utc"), self.now)
        rec_name = fields.get(recall.f("disposal_record"))
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:       # the items beside the record: a far shop pays one wait, not two
            reads = pool.submit(self._witness_reads, door, settings, lines)
            record, used, locked = self.record_reads(door, rec_name, fields.get("name")) if rec_name else (None, {}, True)
            bl, got, docs = reads.result()
        problems = recall.judge_disposal(fields, docs, got, bl, record, settings, today, used, locked)
        if not erp:
            return recall.disposal_answer(problems)
        # the ERP connector's own entry (SAP's receipts and disposals arrive as stock entries, in the background): its
        # incoming lots are judged as a goods receipt and everything is flagged on the entry, never refused
        incoming = [x for x in lines if x.get("t_warehouse") and not x.get("s_warehouse")]
        if incoming:
            items = self.items_for_receipt(door, incoming)
            got2 = self.batches(door, {x.get("batch_no") for x in incoming} | {lot for v in bl.values() for lot in v},
                                ["expiry_date"])
            problems = recall.judge_receipt({"posting_date": fields.get("posting_date"), "items": incoming}, items, got2,
                                            bl, dict(settings, supplier_note_required=0), today) + problems
        return recall.erp_stock_answer(problems)

    def items(self, door, codes, *columns) -> dict:
        """item → its row. A site lets every app list its items' names: with *Read* on Item taken away the rows come back with the
        name alone, and an item then looks like one with no expiry date. That is a right lost, never an answer."""
        rows = _in(door, "Item", ["name", "has_expiry_date", *columns], codes)
        if not all("has_expiry_date" in r for r in rows):
            raise KeyRefused("GET Item -> names alone", 403)
        return {r["name"]: r for r in rows}

    def items_for_receipt(self, door, lines: list) -> dict:
        codes = {x["item_code"] for x in lines if x.get("item_code")}
        items = self.items(door, codes, recall.f("min_shelf_days"), recall.f("shelf_life_exempt"))
        if not codes <= set(items):
            raise KeyRefused("GET Item -> not every item may be read", 403)
        return items

    def check_count(self, door, ctx: dict) -> dict:
        settings = self.settings(door)
        if settings is None:
            return {"verdict": "allow"}
        lines = [x for x in ctx["fields"].get("items") or [] if isinstance(x, dict)]
        bl, got, docs = self._witness_reads(door, settings, lines)
        today = recall.today_at(settings.get("hours_from_utc"), self.now)
        return recall.disposal_answer(recall.judge_count(ctx["fields"], docs, got, bl, settings, today))

    # ── one call ──
    def readable(self, door, sub: str):
        """Raises unless a press or a check of ``sub`` could be worked now: the record types it reads, asked for a record that is not there;
        of the items any one, for its name comes back without the right too."""
        if door is None:
            raise KeyRefused("the shop has not handed over its integration user's key")
        notice, progress, record, sales = recall.t("Recall Notice"), recall.t("Recall Store Progress"), recall.t("Disposal Record"), ("POS Invoice", "Sales Invoice")
        kinds = {"block": (notice, progress, *sales), "quarantine": (notice, progress, "Warehouse", *sales), "dispose": (notice, record, "Stock Entry", "Warehouse", *sales),
                 "worklist": (notice, recall.t("Expiry Worklist"), "Item Price"), "disposal": (record, "Stock Entry", "Retail Save Rule", "Item Group"), "count": ("Item Group",)}.get(sub, ())
        with concurrent.futures.ThreadPoolExecutor(max_workers=READERS) as pool:
            item = pool.submit(door.rows, "Item", ["name", "has_expiry_date"], [], 1)
            list(pool.map(lambda kind: door.rows(kind, ["name"], [["name", "=", "-"]]),
                          (recall.t("Settings"), "Batch", "Serial and Batch Bundle", *kinds)))
        if not all("has_expiry_date" in r for r in item.result()):
            raise KeyRefused("GET Item -> names alone", 403)

    def call(self, sub: str, headers, raw: bytes) -> tuple[int, dict]:
        try:
            secrets, door = self.caller(headers, sub)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(recall.verify(ts, sig, raw, s, self.now) for s in secrets):
            return 401, {"error": "the signature does not match"}
        if testcall.is_test(headers):               # checked as a real call; nothing is done, only whether it could be
            return testcall.answer(sub, lambda: self.readable(door, sub), KeyRefused)
        try:
            body = json.loads(raw)
            words.listen(body)
            if sub in ("block", "quarantine"):
                name, fields, _ = recall.press_of(body, recall.t("Recall Notice"))
                try:
                    recall.lots_of(fields)
                except ValueError:
                    return 200, _warning(say(NO_LOTS))
            elif sub == "worklist":
                name, fields, _ = recall.press_of(body, recall.t("Expiry Worklist"))
            elif sub == "dispose":              # two buttons, one service: the record type says which
                kind = recall.record_type_of(body)
                name, fields, _ = recall.press_of(body, kind if kind == recall.t("Disposal Record")
                                                  else recall.t("Recall Notice"))
                if kind != recall.t("Disposal Record"):
                    try:
                        recall.lots_of(fields)
                    except ValueError:
                        return 200, _warning(say(NO_LOTS))
            else:
                ctx = recall.check_of(body, {"receipt": "Purchase Receipt", "disposal": "Stock Entry",
                                             "count": "Stock Reconciliation"}[sub])
        except ValueError as e:
            return 400, {"error": str(e)}
        if door is None:
            if sub in PRESSES:
                return 200, _warning(say(NOT_SET_UP))
            return 403, {"error": testcall.NOT_CONNECTED}       # the check's declared down answer applies
        try:
            if sub == "block":
                with self._lock:
                    return 200, self.block(door, fields, name)
            if sub == "quarantine":
                with self._lock:
                    return 200, self.quarantine(door, fields, name)
            if sub == "worklist":
                return 200, self.refresh(door, fields, name)
            if sub == "dispose":
                with self._lock:
                    if kind == recall.t("Disposal Record"):
                        return 200, self.issue(door, name)
                    return 200, self.prepare(door, fields, name)
            if sub == "receipt":
                return 200, self.check_receipt(door, ctx)
            if sub == "count":
                return 200, self.check_count(door, ctx)
            return 200, self.check_disposal(door, ctx)
        except TenantError as e:
            if sub in PRESSES and e.code in (401, 403):
                return 200, _warning(say(REFUSED) + (say(CONNECT_AGAIN) if self.app else ""))
            if sub in PRESSES and e.kind == STALE:
                return 200, _warning(say("The record was changed while the app worked. Reload it and press again."))
            if e.code in (401, 403):            # nothing was judged: any answer but a 2xx is "down" to the site, and its own setting decides
                return 403, {"error": testcall.NOT_CONNECTED}
            # Desk says "did not answer in time. Check the record before you try again": true, a repeat is safe;
            # a check's declared down answer applies
            return 502, {"error": str(e)}

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        if method == "GET":
            return (200, {"ok": 1}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        if path in ROUTES:
            return self.call(ROUTES[path], headers, raw)
        return 404, {"error": "not found"}


def _log(log, rid: str, path: str, code: int, t0: float):
    """One line per call: never the body, a customer, a secret or a signature."""
    log.write(json.dumps({"request": rid, "route": path[:40], "status": code, "ms": int((time.monotonic() - t0) * 1000)}) + "\n")
    log.flush()


def make_handler(svc: Service, log=sys.stderr):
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
            t0, rid, code = time.monotonic(), (self.headers.get("X-iVendNext-Request-Id") or "-")[:40], 500
            try:
                n = int(self.headers.get("Content-Length") or 0)
                code, out = svc.handle("POST", self.path, self.headers, self.rfile.read(n))
                return self._send(code, out)
            finally:
                _log(log, rid, self.path, code, t0)

        def do_GET(self):
            self._send(*svc.handle("GET", self.path, self.headers, b""))

        def log_message(self, fmt, *args):
            pass

    return Handler


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
    t0 = time.monotonic()
    code, out = svc.handle(method, path, headers, raw)
    _log(sys.stdout, (headers.get("X-iVendNext-Request-Id") or "-")[:40], path, code, t0)
    return code, out


lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle)


def env(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    conf = dict(os.environ, **(env(sys.argv[1]) if len(sys.argv) > 1 else {}))
    if oneshop.many(conf):
        svc = Service(conf)
    elif all(oneshop.value(conf, k) for k in ("PP_BASE", "PP_KEY", "PP_SECRET")):
        svc = Service(conf, Tenant(conf["PP_BASE"], conf["PP_KEY"], conf["PP_SECRET"]))
    else:
        raise SystemExit("set PP_BASE, PP_KEY, PP_SECRET and the seven PP_SECRET_* (one shop), or IVN_LIBRARY_APP with a "
                         "store (many shops)")
    srv = ThreadingHTTPServer(("0.0.0.0", int(conf.get("PP_PORT") or conf.get("PORT") or 8151)), make_handler(svc))
    print(f"s40 expiry and recall on :{srv.server_port} ({'many shops, ' + svc.app if svc.app else 'one shop'}, "
          f"prefix {recall.PREFIX})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
