"""S92's stand-ins, each a real web server on this machine, so every test reads the service's own requests:

    Shop      a retailer's iVendNext: the record API and ``bulk_update`` over customers, the settings record, the scan
              control, the retail settings, the scale labels, the notifications and the Consent app's two record types. A
              save runs what the site runs: ``modified`` checked, a refusal's text quoting the member's address, the
              member's mail made inside the save when the link changes.
    Google    the token, the read and the *patch* of a card.
    KEYS      a throw-away key, certificate and issuer made with the ``openssl`` command for this run: no Apple or Google
              account, certificate or key is in this kit.
"""

from __future__ import annotations

import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service")]
import app  # noqa: E402
import wallets  # noqa: E402
import wlc  # noqa: E402

SECRET = "the-install's-secret"
PAGE = "https://cards.example"
NUM, LINK = "pp_wlc_number", "pp_wlc_link"
PURPOSE, CONSENT = "IVENDNEXT CNS Purpose", "IVENDNEXT CNS Consent"
NOTE = {"name": "Your card", "modified": "2026-12-20 09:00:00.000000", "enabled": 1, "event": "Value Change", "channel": "Email", "condition": f'doc.get("{LINK}")',
        "condition_type": "Python", "recipients.receiver_by_document_field": "custom_email"}
LOGO = wallets.icon(40)


def manifest() -> dict:
    with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def _keys() -> dict:
    d = tempfile.mkdtemp()

    def run(*a):
        subprocess.run(["openssl", *a], cwd=d, check=True, capture_output=True)
    out = {}
    try:
        for who, team, pass_id in (("a", "TEAMAAAAAA", "pass.example.a"), ("b", "TEAMBBBBBB", "pass.example.b")):
            run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{who}ca.key", "-out", f"{who}ca.pem", "-days", "3650",
                "-subj", f"/CN=Stand-in for Apple {who}")
            run("req", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{who}.key", "-out", f"{who}.csr", "-subj",
                f"/UID={pass_id}/CN=Pass Type ID {pass_id}/OU={team}")
            run("x509", "-req", "-in", f"{who}.csr", "-CA", f"{who}ca.pem", "-CAkey", f"{who}ca.key", "-CAcreateserial", "-days", "365",
                "-out", f"{who}.pem")
        run("rsa", "-in", "a.key", "-aes128", "-passout", "pass:abcd", "-out", "locked.key")
        for name in os.listdir(d):
            if name.endswith((".key", ".pem")):
                with open(os.path.join(d, name), encoding="ascii") as f:
                    out[name] = f.read()
    finally:
        shutil.rmtree(d)
    return out


KEYS = _keys()


def details(who: str = "a", google: bool = True) -> dict:
    d = {"card_name": f"Club {who.upper()}", "logo": "/files/club logo.png", "apple_pass_type_id": f"pass.example.{who}",
         "apple_team_id": f"TEAM{who.upper() * 6}", "apple_certificate": KEYS[f"{who}.pem"] + KEYS[f"{who}ca.pem"], "apple_key": KEYS[f"{who}.key"]}
    if google:
        d.update(google_issuer_id="3388000000000000001",
                 google_key=json.dumps({"type": "service_account", "client_email": f"cards@{who}.example", "private_key": KEYS[f"{who}.key"]}))
    return d


class _Web:
    """A web server on a free port, whose ``answer(method, path, query, headers, raw)`` gives (status, type, bytes)."""

    def __init__(self):
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def _do(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                path, _, query = self.path.partition("?")
                with outer.lock:
                    code, kind, body = outer.answer(self.command, urllib.parse.unquote(path), dict(urllib.parse.parse_qsl(query)), self.headers, raw)
                self.send_response(302 if outer.moved else code)
                if outer.moved:
                    self.send_header("Location", outer.moved + self.path)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            do_GET = do_POST = do_PATCH = do_PUT = _do

            def log_message(self, *a):
                pass
        self.lock, self.moved = threading.RLock(), ""
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Google(_Web):
    def __init__(self):
        super().__init__()
        self.stopped, self.down, self.withdrawn, self.no_access, self.saved = [], False, False, False, set()

    def answer(self, method, path, query, headers, raw):
        if self.down:
            return 503, "application/json", b"{}"
        if path == "/token":
            return (400, "application/json", b"{}") if self.withdrawn else (200, "application/json", b'{"access_token": "t-1"}')
        if self.no_access:
            return 403, "application/json", b"{}"
        if method == "GET":
            return 404, "application/json", b"{}"
        number = path.rpartition(".")[2]
        if method != "PATCH" or headers.get("Authorization") != "Bearer t-1" or json.loads(raw) != {"state": "INACTIVE"}:
            return 400, "application/json", b"{}"
        self.stopped.append(number)
        return (200 if number in self.saved else 404), "application/json", b"{}"


class Shop(_Web):
    def __init__(self, **settings):
        super().__init__()
        self.tick = 0
        self.customers, self.calls, self.mails, self.saves = {}, [], [], []
        self.settings = {"name": "PP WLC Settings", "send_cards": 1, "first_opened": "2026-12-20", "with_card": 0, "waiting": 0, "no_email": 0, "not_saved": 0,
                         **details(), **settings}
        self.told = []                                  # each What to fix the app's own notification mailed
        self.retail = {"allow_customer_scanning": 1}
        self.control = {"name": wlc.CONTROL, "modified": self.stamp(), "search_sequence": [
            {"name": "r1", "idx": 1, "search_criteria": "Item", "search_field": "item_code", "enable": 1, "enable_scan": 1},
            {"name": "r2", "idx": 2, "search_criteria": "Customer", "search_field": "tax_id", "enable": 0, "enable_scan": 1}]}
        self.masks = [{"name": "Deli label", "start_sentinel": "27"}]
        self.notes = [dict(NOTE)]
        self.purposes, self.consents = [], []
        self.no_consent_right = False
        self.broken_condition = False                   # a notification's condition breaks: the site refuses the save
        self.broken_message = False                     # the card e-mail's message breaks: the site saves, mails nobody
        self.refuse: dict = {}                          # customer: the error its save is refused with, before the write
        self.after: dict = {}                           # customer: the error its save breaks with, after the write
        self.before_save = None                         # called with the customer's name, once, before a save
        self.may_write = True

    # ---- what the tests set up and read --------------------------------------------------------------------------

    def stamp(self) -> str:
        self.tick += 1
        return f"2026-12-24 10:{self.tick // 60:02d}:{self.tick % 60:02d}.000000"

    def customer(self, name: str, **kw) -> dict:
        self.customers[name] = {"name": name, "customer_name": f"Person {name}", "modified": self.stamp(), "disabled": 0,
                                "custom_loyalty_member": 1, "custom_email": f"{name.lower()}@mail.example", "custom_phone_no": "+27 82 555 0101",
                                "custom_available_points": "750", NUM: "", LINK: "", **kw}
        return self.customers[name]

    def number(self, name: str) -> str:
        return self.customers[name][NUM]

    def link(self, name: str) -> dict:
        return dict(urllib.parse.parse_qsl(self.customers[name][LINK].partition("#")[2]))

    def attach(self, code: str) -> list:
        """Whom a scan of the code puts on a sale, as the till looks it up: enabled customers, only while the row is on."""
        rows = [r for r in self.control["search_sequence"] if r["search_field"] == NUM and r.get("enable_scan")]
        return [n for n, c in self.customers.items() if rows and code and c[NUM] == code and not c["disabled"]]

    # ---- the record API ------------------------------------------------------------------------------------------

    def answer(self, method, path, query, headers, raw):
        def out(code, body):
            return code, "application/json", json.dumps(body).encode()
        self.calls.append((method, path, query, raw.decode("utf-8", "replace")))
        if path == "/files/club logo.png":
            return 200, "image/png", LOGO
        if path.startswith(("/files/", "/private/")):
            return 403, "text/html", b"no"
        if headers.get("Authorization") != "token k:s":
            return out(401, {"exc_type": "AuthenticationError"})
        if path == "/api/method/ivendnext_mpos.api.v1.bulk_update":
            return out(200, {"message": {"failed_docs": [f for f in (self.save(d) for d in json.loads(json.loads(raw)["docs"])) if f]},
                             "_server_messages": json.dumps(["a@mail.example is not a valid Email Address"])})
        parts = path.split("/")
        doctype, name = parts[3], parts[4] if len(parts) > 4 else None
        if name:
            doc = {wlc.CONTROL: self.control, "Retail Setting": self.retail, "PP WLC Settings": self.settings}.get(name)
            return out(200, {"data": doc}) if doc is not None else out(404, {"exc_type": "DoesNotExistError"})
        if doctype in (PURPOSE, CONSENT) and self.no_consent_right:
            return out(403, {"exc_type": "PermissionError"})
        table = {"Customer": list(self.customers.values()), "Barcode Mask": self.masks, "Notification": self.notes,
                 PURPOSE: self.purposes, CONSENT: self.consents}.get(doctype)
        if table is None:
            return out(403, {"exc_type": "PermissionError"})
        flt = json.loads(query.get("filters") or "[]")
        rows = [r for r in table if doctype == "Notification" or all(self.fits(r, f) for f in flt)]
        fields = json.loads(query["fields"])
        if fields == ["count(name) as customer_count"]:
            return out(200, {"data": [{"customer_count": len(rows)}]})
        if query.get("order_by") == "modified desc":
            rows = sorted(rows, key=lambda r: r.get("modified") or "", reverse=True)
        limit = int(query.get("limit_page_length") or 0)
        return out(200, {"data": [{f.rpartition(".")[2]: r.get(f) for f in fields} for r in rows[:limit or None]]})

    @staticmethod
    def fits(r, f) -> bool:
        field, op, want = f
        have = r.get(field)
        if op == "is":
            return bool(have) == (want == "set")
        if op == "in":
            return have in want
        return str(have) < str(want) if op == "<" else str(have) <= str(want) if op == "<=" else str(have) == str(want)

    def save(self, doc: dict) -> dict | None:
        self.saves.append(dict(doc))
        kind, name = doc["doctype"], doc["docname"]
        fields = {k: v for k, v in doc.items() if k not in ("doctype", "docname", "modified")}

        def failed(error, where="in save"):
            return {"doc": doc, "exc": f"Traceback (most recent call last):\n  File \"a.py\", line 1, {where}\n"
                                       f"framework.exceptions.{error}: {self.customers.get(name, {}).get('custom_email')} is not valid\n"}
        if kind == "PP WLC Settings":
            self.settings.update(fields)
            if self.settings.get("fix_is_new") and self.settings.get("what_to_fix"):       # the manifest's notification
                self.told.append(self.settings["what_to_fix"])
            return None
        target = self.control if kind == "Input Control" else self.customers[name]
        if self.before_save:
            hook, self.before_save = self.before_save, None
            hook(name)
        if not self.may_write:
            return failed("PermissionError")
        if doc.get("modified") and doc["modified"] != target["modified"]:
            return failed("TimestampMismatchError")
        if name in self.refuse:
            return failed(self.refuse[name])
        changed = LINK in fields and fields[LINK] != target.get(LINK)
        target.update(fields, modified=self.stamp())
        if name in self.after:
            return failed(self.after[name], "in on_update")
        if kind == "Customer" and changed:
            for n in self.notes:
                if n["enabled"] and (target[LINK] or not n["condition"]):
                    if self.broken_condition:
                        return failed("ValidationError", "in evaluate_alert")
                    if not self.broken_message:
                        self.mails.append((target["custom_email"], target[LINK]))
        return None


def service(shop: Shop, now: float, google: Google | None = None, **conf) -> app.Service:
    conf = {"IVN_SHOP_URL": shop.url, "IVN_SHOP_KEY": "k:s", "IVN_SEND_SECRET": SECRET, "WLC_PAGE_URL": PAGE, **conf}
    if google:
        conf.update(WLC_GOOGLE_API=google.url, WLC_GOOGLE_TOKEN=google.url + "/token")
    return app.Service(conf, now=lambda: now)


def said_nothing_of(text: str, shop: Shop) -> list:
    """The personal values of the shop's customers a text holds."""
    values = {v for c in shop.customers.values() for k, v in c.items() if k in ("customer_name", "custom_email", "custom_phone_no") and v}
    return sorted(v for v in values if v in text) + re.findall(r"[\w.]+@mail\.example", text)
