"""S22 — the shop, as your service sees it: the record API with the one integration user's key (standard library only).

Token auth, JSON, no redirect followed (a key never travels to another host), the server's own sentence on a refusal,
never its traceback (the shape of tools/feed_client ``Api``).

``Duplicate`` is the shop refusing a second record with the same name (HTTP 409): every ledger and member row is NAMED
by its unique key, so the shop itself refuses a second row for the same event, and the service treats that refusal as
"already done". Your own note of handled events is only a cache in front of it.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request


# Names this service on every call it makes to the shop's record API: some network edges refuse the default signature
# of a programming language's HTTP library (the starter note's first rule, recipes/wallet.md). Put your own app's name
# here. The event feed's calls go through tools/feed_client, which names itself the same way.
USER_AGENT = "s22-customer-loyalty/1"


class ShopError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"{status} {message}")
        self.status, self.message = status, message


class Duplicate(ShopError):
    """409: a record with this name exists already."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _server_message(raw: bytes) -> str:
    try:
        d = json.loads(raw or b"{}")
    except ValueError:
        return raw[:200].decode(errors="replace")
    for k in ("_server_messages", "message", "exception", "exc_type"):
        if d.get(k):
            v = d[k]
            if k == "_server_messages":
                try:
                    v = "; ".join(json.loads(m).get("message", m) for m in json.loads(v))
                except (ValueError, AttributeError):
                    pass
            elif k == "exception" and ":" not in str(v):
                continue                    # a bare module path is no sentence
            return str(v).replace("<br>", " ").replace("<strong>", "").replace("</strong>", "")[:300]
    return ""


def _target(path: str) -> str:
    """The record type (or method) a call was about, from the request itself: never a record's name."""
    parts = urllib.parse.unquote(path.split("?", 1)[0]).strip("/").split("/")
    return parts[2] if len(parts) >= 3 and parts[:1] == ["api"] else path


class Shop:
    def __init__(self, base: str, key: str, secret: str, timeout: float = 20):
        self.base, self.timeout = base.rstrip("/"), timeout
        self._auth = f"token {key}:{secret}"
        self._opener = urllib.request.build_opener(_NoRedirect)

    def _call(self, method: str, path: str, params: dict | None = None, body: dict | None = None):
        url = self.base + path + ("?" + urllib.parse.urlencode(params) if params else "")
        data = None if body is None else json.dumps(body, default=str).encode()
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": self._auth, "Accept": "application/json", "Content-Type": "application/json",
            "User-Agent": USER_AGENT})
        try:
            with self._opener.open(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            msg = _server_message(e.read())
            if e.code in (401, 403, 404):    # the log names what was refused, e.g. "403 on Customer: …"
                named = e.code == 404 and len(path.split("?", 1)[0].strip("/").split("/")) > 3    # it names the record
                msg = f"on {_target(path)}" + (f": {msg}" if msg and not named else "")
            raise (Duplicate if e.code == 409 else ShopError)(e.code, msg) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise ShopError(0, f"unreachable: {e}") from None

    @staticmethod
    def _q(dt: str, name: str | None = None) -> str:
        p = "/api/resource/" + urllib.parse.quote(dt)
        return p if name is None else f"{p}/{urllib.parse.quote(name, safe='')}"

    def get(self, dt: str, name: str) -> dict | None:
        try:
            return self._call("GET", self._q(dt, name)).get("data")
        except ShopError as e:
            if e.status == 404:
                return None
            raise

    def list(self, dt: str, filters=None, fields=("name",), order_by: str = "creation asc", limit: int = 0) -> list[dict]:
        return self._call("GET", self._q(dt), {
            "filters": json.dumps(filters or []), "fields": json.dumps(list(fields)), "order_by": order_by,
            "limit_page_length": limit}).get("data", [])

    def row(self, dt: str, name: str, fields) -> dict | None:
        """A record of the retailer's, by the fields named and nothing else of it (``get`` receives it whole)."""
        return next(iter(self.list(dt, [["name", "=", name]], fields, limit=1)), None)

    def insert(self, doc: dict) -> str:
        """Create; returns the name. ``Duplicate`` when the name is taken (the unique key)."""
        return self._call("POST", self._q(doc["doctype"]), body=doc)["data"]["name"]

    def update(self, dt: str, name: str, fields: dict) -> dict:
        return self._call("PUT", self._q(dt, name), body=fields).get("data", {})

    def save(self, dt: str, name: str, fields: dict):
        """Save a record of the retailer's and receive nothing of it (``update`` is answered with the whole record). From
        samples/s77_bought_together ``Tenant.save``: the shop answers 200 to a refusal and names it in ``failed_docs``. 403: the
        role may not; 417: the shop refused the record and said why; 500: anything else, such as another save holding it."""
        out = self._call("POST", "/api/method/ivendnext_mpos.api.v1.bulk_update",
                         body={"docs": json.dumps([{**fields, "doctype": dt, "docname": name}])})
        failed = (out.get("message") or {}).get("failed_docs")
        if not isinstance(failed, list):
            raise ShopError(0, f"on {dt}: an answer that says nothing of the save")
        if failed:
            kind = (re.findall(r"^(?:\w+\.)*(\w+Error)\b", str(failed[0].get("exc") or ""), re.M) or [""])[-1]
            busy = kind in ("QueryDeadlockError", "QueryTimeoutError", "TimestampMismatchError")
            said = out.get("_server_messages")
            raise ShopError(403 if kind == "PermissionError" else 417 if said and not busy else 500, f"on {dt}: {kind or 'refused'}")

    def delete(self, dt: str, name: str):
        self._call("DELETE", self._q(dt, name))

    def method(self, dotted: str, body: dict | None = None):
        return self._call("POST", f"/api/method/{dotted}", body=body or {}).get("message")
