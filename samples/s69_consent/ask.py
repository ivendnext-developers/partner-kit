"""Ask before you send (S69): may we contact this customer for this purpose on this channel?

Nothing runs inside the retailer's site. A sender asks by reading two record types over the record API with its own
user's key (a user holding the retailer's Consent reader role is enough):

  1. the purpose (PP CNS Purpose): one marked *Needs no consent* answers yes for every customer;
  2. the customer's consent for that purpose and channel (PP CNS Consent), newest first: Given answers yes,
     Withdrawn answers no, and no record answers no.

A whole campaign reads its audience in one list read, a page at a time (`audience`), where each customer's newest
consent decides, as it does for one customer. A read that fails is not an answer: the sender does not send. Standard
library only, so a partner copies this file as it is. On a site that installed the App library's copy, the record types
are `IVENDNEXT CNS Consent` and `IVENDNEXT CNS Purpose`: set `CNS_PREFIX="IVENDNEXT CNS"`.

    python3 ask.py <site> <customer> <purpose> <channel>     # key and secret in IVN_KEY / IVN_SECRET
                                                             # prints yes or no with the reason; exit 0 only on yes
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request

PREFIX = os.environ.get("CNS_PREFIX", "PP CNS")  # a renamed copy carries its own prefix
PAGE = 500


class ReadFailed(Exception):
    """The site refused or did not answer a read: no answer, so the sender does not send."""


def _read(site: str, auth: str, record_type: str, filters: list, fields: list, order_by: str | None = None,
          start: int = 0, length: int = 1) -> list[dict]:
    query = {"filters": json.dumps(filters), "fields": json.dumps(fields), "limit_start": start,
             "limit_page_length": length}
    if order_by:
        query["order_by"] = order_by
    url = f"{site.rstrip('/')}/api/resource/{urllib.parse.quote(record_type)}?{urllib.parse.urlencode(query)}"
    req = urllib.request.Request(url, headers={"Authorization": f"token {auth}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)["data"]
    except Exception as e:  # noqa: BLE001 — any failure is no answer
        raise ReadFailed(f"{record_type}: {e}") from e


def answer(purpose: dict | None, consents: list[dict]) -> tuple[bool, str]:
    """The answer and its reason from what the two reads returned (``consents`` newest first)."""
    if purpose is None:
        return False, "no such purpose"
    if str(purpose.get("needs_no_consent")) == "1":
        return True, "needs no consent"
    if not consents:
        return False, "no record"
    if consents[0].get("status") == "Given":
        return True, "given"
    return False, "withdrawn"


def _purpose(site: str, auth: str, purpose: str) -> dict | None:
    rows = _read(site, auth, f"{PREFIX} Purpose", [["name", "=", purpose]], ["name", "needs_no_consent"])
    return rows[0] if rows else None


def may_we_contact(site: str, auth: str, customer: str, purpose: str, channel: str) -> tuple[bool, str]:
    """(yes or no, the reason): ``given``, ``needs no consent``, ``withdrawn``, ``no record`` or ``no such purpose``."""
    p = _purpose(site, auth, purpose)
    if p is None or str(p.get("needs_no_consent")) == "1":
        return answer(p, [])
    rows = _read(site, auth, f"{PREFIX} Consent",
                 [["customer", "=", customer], ["purpose", "=", purpose], ["channel", "=", channel]],
                 ["name", "status"], order_by="modified desc")
    return answer(p, rows)


def audience(site: str, auth: str, purpose: str, channel: str) -> tuple[bool, list[str]]:
    """(everyone, customers): ``everyone`` is True when the purpose needs no consent; otherwise ``customers`` lists each
    customer whose newest consent for the purpose and channel is Given (a customer holding two records, as a merge of
    two customers leaves, is decided by the newer), read a page at a time. A purpose the site does not list raises
    ``LookupError``: a campaign never goes out to nobody, or to everyone, by a misspelt purpose."""
    p = _purpose(site, auth, purpose)
    if p is None:
        raise LookupError(f"no such purpose: {purpose}")
    if str(p.get("needs_no_consent")) == "1":
        return True, []
    newest: dict[str, str] = {}
    start = 0
    while True:
        rows = _read(site, auth, f"{PREFIX} Consent", [["purpose", "=", purpose], ["channel", "=", channel]],
                     ["customer", "status"], order_by="customer asc, modified desc", start=start, length=PAGE)
        for r in rows:
            newest.setdefault(r["customer"], r["status"])     # the first row of each customer is its newest
        if len(rows) < PAGE:
            return False, sorted(c for c, status in newest.items() if status == "Given")
        start += PAGE


if __name__ == "__main__":
    site, customer, purpose, channel = sys.argv[1:5]
    auth = f"{os.environ['IVN_KEY']}:{os.environ['IVN_SECRET']}"
    ok, why = may_we_contact(site, auth, customer, purpose, channel)
    print(("yes" if ok else "no") + f" ({why})")
    sys.exit(0 if ok else 1)                                  # `ask.py … && send` sends only on yes
