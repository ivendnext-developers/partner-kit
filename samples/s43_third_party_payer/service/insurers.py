"""S43 — the insurer's side of a sale: one small contract, and the two kinds of *Insurer link* that answer it (standard library only).

    ask(question, seconds)       does the insurer approve these lines   -> Approved | Refused | Waiting | None
    cancel(sale, ask, …)         that question's approval is not used    -> True once it is closed
    returned(sale, ask, …)       goods of an approved sale came back     -> True once it is noted

None, or False, is *no clear answer* (slow, down, or not in the contract): never a refusal and never a guess. The till then has no
cover, and the timed pass tells again later. AN INSURER'S SERVICE KEEPS FOUR PROMISES (``tests/test_promises.py`` checks them at an address):

  1. The same ``sale`` with the same ``ask`` never makes a second approval: it is noted before the insurer is asked, and answered as the
     first time (one that was *waiting* may be decided since). A sale is one site's own: note ``site`` with it.
  2. A higher ``ask`` for a sale replaces the lower: the approval given for that is closed, or changed into the new one.
  3. A ``cancel`` closes its ``ask`` and every lower one, never a higher one; an ``ask`` it closed, or an older one that comes late,
     is answered *refused*, never approved.
  4. A repeated ``cancel`` or ``return`` answers as the first did, and counts once.

``Service._call`` and ``outside`` are S96's (``samples/s96_bill_payments/service/billers.py``), copied: a defect there is a defect here.
To talk to one insurer from inside the app, add a class with these three methods and name it in ``of``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import time
import urllib.parse
from typing import NamedTuple

import copay as C
from words import say

PRACTICE, SERVICE = "Practice insurer", "Service"       # the record's *Kind*, as the manifest has it
ANSWER_MAX = 262144
APPROVAL_MAX, SENTENCE_MAX, REQUEST_MAX = 40, 100, 140


class Line(NamedTuple):
    share: int                                  # what the insurer pays of the line, in minor units
    qty: float | None                           # the units it approved, in the line's own unit; None: all that were asked
    sentence: str | None                        # why it pays less


class Approved(NamedTuple):
    approval: str
    lines: dict                                 # {line_id: Line}, every line asked


class Refused(NamedTuple):
    sentence: str


class Waiting(NamedTuple):
    request: str                                # the insurer's own number for the request, sent back with the next ask


NO_WORDS = "it gave no reason"


def words(text) -> str:
    """The insurer's sentence as the till takes it, with no full stop: ours is put after it."""
    return (C.plain(text) or "")[:SENTENCE_MAX].rstrip(". ")


class Practice:
    """An insurer to try the app with: it is asked nothing, and nobody pays. It keeps nothing: the member number's last two digits decide.

        00 refuses · 01 pays for part · 02 takes 20 seconds to decide · 03 does not answer · any other approves what was asked
    """

    def __init__(self, now=time.time):
        self.now = now

    def ask(self, q, seconds):
        end, asked = str(q["member"]["number"] or "")[-2:], {l["line"]: l["payer_share_minor"] for l in q["lines"]}
        if end == "00":
            return Refused(say("the cover of this member has ended"))
        if end == "03":
            return None
        if end == "02" and not (str(q["request"] or "").isdigit() and self.now() - int(q["request"]) >= 20):
            return Waiting(q["request"] or str(int(self.now())))
        got = {line: Line(share, None, None) for line, share in asked.items()}
        if end == "01":
            last = list(got)[-1]
            got[last] = Line(0, None, say("it needs a letter from the doctor")) if len(got) > 1 else Line(asked[last] // 2, None, say("half of it is approved"))
        return Approved(f"PRACTICE-{hashlib.sha256(q['sale'].encode()).hexdigest()[:8].upper()}-{q['ask']}", got)

    def cancel(self, **sent):
        return True

    returned = cancel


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


def _whole(n) -> bool:
    return isinstance(n, int) and not isinstance(n, bool) and n >= 0


class Service:
    """The partner's service at the address on the link: one signed POST a call, signed as every call of the kit's."""

    def __init__(self, link: dict, site: str, anywhere: bool = False, now=time.time):
        self.address, self.key = str(link.get("address") or "").strip().rstrip("/"), str(link.get("service_key") or "").strip()
        self.common = {"v": 1, "insurer": link.get("insurer_code") or "", "site": site}
        self.ok, self.now = bool(self.key) and (anywhere or outside(self.address)), now

    def _call(self, call: str, seconds: float, **sent) -> dict | None:
        if not self.ok:
            return None
        raw, stamp = json.dumps({**self.common, "call": call, **sent}).encode(), str(int(self.now()))
        sign = base64.b64encode(hmac.new(self.key.encode(), stamp.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        at, until = urllib.parse.urlsplit(f"{self.address}/{call}"), time.monotonic() + seconds
        line = (http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection)(at.netloc, timeout=seconds)
        try:
            line.connect()
            line.sock.settimeout(max(until - time.monotonic(), 0.05))       # the connection's time comes out of the answer's
            line.request("POST", at.path + (f"?{at.query}" if at.query else ""), raw, {
                "Content-Type": "application/json", "Accept": "application/json", "X-iVendNext-Timestamp": stamp, "X-iVendNext-Signature": sign})
            r = line.getresponse()
            got = json.loads(r.read(ANSWER_MAX)) if r.status == 200 else None
        except (OSError, ValueError, http.client.HTTPException):
            got = None
        finally:
            line.close()
        return got if isinstance(got, dict) else None

    def ask(self, q, seconds):
        return read(self._call("ask", seconds, **q), q["lines"])

    def cancel(self, seconds=10, **sent):
        return (self._call("cancel", seconds, **sent) or {}).get("state") == "cancelled"

    def returned(self, seconds=10, **sent):
        return (self._call("return", seconds, **sent) or {}).get("state") == "noted"


def read(got: dict | None, lines: list) -> Approved | Refused | Waiting | None:
    """The service's answer to ``ask``, or None unless all of it is in the contract: one line wrong, and none of it is used."""
    state = (got or {}).get("state")
    if state == "refused":
        return Refused(words(got.get("sentence")) or say(NO_WORDS))
    if state == "waiting":
        request = got.get("request")
        return Waiting(request) if isinstance(request, str) and request == C.plain(request) else None
    approval, said, out = (got or {}).get("approval"), (got or {}).get("lines"), {}
    if state != "approved" or not isinstance(approval, str) or approval != C.plain(approval) or len(approval) > APPROVAL_MAX or ";" in approval \
            or not isinstance(said, list) or len(said) != len(lines):
        return None
    asked = {l["line"]: l for l in lines}
    for s in said:
        l = asked.pop(s.get("line"), None) if isinstance(s, dict) and isinstance(s.get("line"), str) else None
        qty = s.get("qty") if l else None
        if not l or not _whole(s.get("share_minor")) or s["share_minor"] > l["amount_minor"] or \
                qty is not None and (isinstance(qty, bool) or not isinstance(qty, (int, float)) or not 0 <= qty <= l["qty"]):
            return None
        out[l["line"]] = Line(s["share_minor"], qty, words(s.get("sentence")) or None)
    return Approved(approval, out)


def of(link: dict, site: str, anywhere: bool = False, now=time.time):
    """The insurer's side of one *Insurer link*."""
    return Practice(now) if link.get("kind") == PRACTICE else Service(link, site, anywhere, now)
