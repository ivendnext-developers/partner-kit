"""S96 — the biller's side: one small contract, and the two kinds of connection that answer it (standard library only).

    lookup(account, currency, digits)   what the cashier typed   -> Account, or NotFound with a sentence
    pay(payment)                        our reference, the account, the amount  -> Paid | Refused | None
    cancel(payment)                     our reference            -> CANCELLED | REVERSED | Kept | None

None is *no clear answer* (it said *in hand*, it was slow, it was down): never a refusal. The service asks again later, under the
same reference. A BILLER'S SERVICE KEEPS FOUR PROMISES (``tests/test_promises.py`` checks them at an address):

  1. The same reference never pays twice: it is noted before the biller is asked, and a second ``pay`` is answered as the first.
     A reference is one site's own: a service for several retailers notes ``site`` with it.
  2. *Refused* is final: never paid, and never will be under this reference. A passing fault is *in hand*.
  3. A ``cancel`` wins over any later ``pay`` of a reference not yet paid; while a ``pay`` is in hand it answers *in hand*.
  4. A repeated ``cancel`` answers as the first did.

To talk to one country's aggregator yourself, add a class with these three methods and name it in ``of``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import sys
import time
import urllib.parse
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bills  # noqa: E402

CANCELLED, REVERSED = "cancelled", "reversed"
ANSWER_MAX = 65536


class Account(NamedTuple):
    account: str                                    # as the biller writes it
    name: str                                       # masked by the biller: shown, never kept
    owed: int                                       # minor units; 0 when the biller does not say
    least: int
    most: int


class NotFound(NamedTuple):
    sentence: str


class Paid(NamedTuple):
    reference: str
    lines: list


class Refused(NamedTuple):
    sentence: str


class Kept(NamedTuple):
    reference: str


NO_WORDS = "it gave no reason"


class Simulator:
    """A biller to try the app with: nothing is paid. It keeps nothing: the account's last two digits decide what it does.

        00 is not found · 01 refuses the payment · 02 works on it for two minutes · 03 keeps a payment you cancel · any other pays, and gives back
    """

    def __init__(self, now=time.time):
        self.now = now

    def lookup(self, account, currency, digits, seconds):
        if not account.isdigit() or account.endswith("00"):
            return NotFound(f"No account {bills.cut(account, 30)}. Check the number.")
        owed = (int(account[-5:]) % 40000 + 1500) * 10 ** digits // 100
        return Account(account, f"T*** C{account[-2:]}", owed, 5 * 10 ** digits, owed)

    def pay(self, payment, seconds):
        end = payment["account"][-2:]
        if end == "01":
            return Refused("this account is closed")
        if end == "02" and self.now() - payment["asked_at"] < 120:
            return None
        return Paid("SIM-" + payment["name"].upper(), [])

    def cancel(self, payment, seconds):
        if not payment.get("biller_reference"):
            return CANCELLED
        return Kept(payment["biller_reference"]) if payment["account"].endswith("03") else REVERSED


def outside(address: str) -> bool:
    """An https address of a host out on the internet: never one inside our hosting."""
    at = urllib.parse.urlsplit(address)
    host = (at.hostname or "").lower()
    if at.scheme != "https" or at.username:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return "." in host and not host.endswith((".internal", ".local", ".localhost"))


class Service:
    """The partner's service at an address the retailer typed: one signed POST a call, signed as every call of the kit's."""

    def __init__(self, connection: dict, site: str, lang: str = "en", anywhere: bool = False, now=time.time):
        self.address, self.key = str(connection.get("address") or "").rstrip("/"), str(connection.get("service_key") or "")
        self.common = {"v": 1, "biller": connection.get("biller_code") or "", "site": site, "lang": lang}
        self.ok, self.now = bool(self.key) and (anywhere or outside(self.address)), now

    def _call(self, call: str, seconds: float, **sent) -> dict | None:
        if not self.ok:
            return None
        raw, stamp = json.dumps({**self.common, "call": call, **sent}).encode(), str(int(self.now()))
        sign = base64.b64encode(hmac.new(self.key.encode(), stamp.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        at = urllib.parse.urlsplit(f"{self.address}/{call}")
        line = (http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection)(at.netloc, timeout=seconds)
        try:
            line.request("POST", at.path + (f"?{at.query}" if at.query else ""), raw, {
                "Content-Type": "application/json", "Accept": "application/json", "X-iVendNext-Timestamp": stamp, "X-iVendNext-Signature": sign})
            r = line.getresponse()
            got = json.loads(r.read(ANSWER_MAX)) if r.status == 200 else None
        except (OSError, ValueError, http.client.HTTPException):
            got = None
        finally:
            line.close()
        return got if isinstance(got, dict) else None

    def lookup(self, account, currency, digits, seconds):
        got = self._call("lookup", seconds, account=account, currency=currency, currency_exponent=digits)
        if not got or not isinstance(got.get("found"), bool):
            return None
        if not got["found"]:
            return NotFound(bills.plain(got.get("sentence"), bills.SENTENCE_MAX) or "The biller does not know this account. Check the number.")
        amounts = [got.get(k) or 0 for k in ("owed_minor", "least_minor", "most_minor")]
        theirs = bills.plain(got.get("account"), 60)
        if not theirs or any(not isinstance(a, int) or isinstance(a, bool) or a < 0 for a in amounts):
            return None
        return Account(theirs, bills.plain(got.get("name"), 40), *amounts)

    def pay(self, payment, seconds):
        d = payment["digits"]
        got = self._call("pay", seconds, reference=payment["name"], account=payment["account"], amount_minor=bills.minor(payment["amount"], d), currency=payment["currency"], currency_exponent=d) or {}
        if got.get("state") == "paid" and bills.plain(got.get("reference"), 60):
            more = got.get("lines") if isinstance(got.get("lines"), list) else []
            return Paid(bills.plain(got["reference"], 60), [x for x in (bills.plain(m) for m in more) if x][:bills.MORE_LINES])
        if got.get("state") == "refused":
            return Refused(bills.plain(got.get("sentence"), bills.SENTENCE_MAX).rstrip(". ") or NO_WORDS)
        return None

    def cancel(self, payment, seconds):
        got = self._call("cancel", seconds, reference=payment["name"]) or {}
        if got.get("state") in (CANCELLED, REVERSED):
            return got["state"]
        return Kept(bills.plain(got.get("reference"), 60)) if got.get("state") == "refused" else None


def of(connection: dict | None, site: str, lang: str = "en", anywhere: bool = False):
    """The biller's side of one *Biller connection*; None when it has none."""
    kind = (connection or {}).get("kind")
    return Simulator() if kind == bills.SIMULATOR else Service(connection, site, lang, anywhere) if kind == bills.SERVICE else None
