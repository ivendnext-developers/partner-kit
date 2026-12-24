"""S92 — *Loyalty wallet card*: the two cards, and the calls to Google (standard library only).

    card_file(setup, number, logo, now)      an Apple pass: the signed ``.pkpass`` file the member's phone opens
    save_link(setup, number, site, origin, now)   Google's *Add to Google Wallet* address, the card inside it, signed
    Wallet(google, now).refuses(number)      whether Google turns the retailer's account away
    Wallet(google, now).stop(number)         marks a member's Google card inactive (it moves to *Expired passes*)

Both cards carry the name on the card, the logo and the number, and nothing else about the member. The Apple file never
changes after it is made (the app runs no update service, so no phone's address leaves the site). In Google's link the
class (the card's design) and the object (this member's card) are both written out, so Google makes them when the member
saves; the class's id follows the name and the logo, so a changed name or logo is a new class for the cards made after.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import http.client
import io
import json
import struct
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib

import signing

APPLE_TYPE = "application/vnd.apple.pkpass"
SAVE = "https://pay.google.com/gp/v/save/"
API, TOKEN = "https://walletobjects.googleapis.com", "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/wallet_object.issuer"
LINK_MAX = 1800              # Google: a longer save link may be cut by a browser
LOGO_MAX = 500 * 1024        # the card file holds it, and a function behind a load balancer answers 1 MB at most
PNG = b"\x89PNG\r\n\x1a\n"
INK, PAPER = "rgb(29, 36, 51)", "rgb(255, 255, 255)"


def _json(d) -> bytes:
    return json.dumps(d, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


# ---- Apple ---------------------------------------------------------------------------------------------------------

def icon(size: int) -> bytes:
    """A plain card on a dark square, ``size`` pixels a side: the icon every pass must hold."""
    dark, light = b"\x1d\x24\x33", b"\xff\xff\xff"
    x0, x1, y0, y1, band = size * 5 // 29, size * 24 // 29, size * 8 // 29, size * 21 // 29, size * 12 // 29
    rows = b"".join(b"\x00" + b"".join(light if x0 <= x < x1 and y0 <= y < y1 and not band <= y < band + max(1, size // 12)
                                       else dark for x in range(size)) for y in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return PNG + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")


def pass_words(setup, number: str) -> dict:
    """``pass.json``: the format's own constants, the retailer's identifiers and name, and the number."""
    return {"formatVersion": 1, "passTypeIdentifier": setup.apple.pass_type_id, "teamIdentifier": setup.apple.team_id,
            "organizationName": setup.name, "description": setup.name, "logoText": setup.name, "serialNumber": number,
            "foregroundColor": INK, "labelColor": INK, "backgroundColor": PAPER, "storeCard": {},
            "barcodes": [{"format": "PKBarcodeFormatQR", "message": number, "messageEncoding": "iso-8859-1", "altText": number}]}


def card_file(setup, number: str, logo: bytes, now: float) -> bytes:
    files = {"pass.json": _json(pass_words(setup, number)), "icon.png": icon(29), "icon@2x.png": icon(58), "icon@3x.png": icon(87)}
    if logo:
        files["logo.png"] = logo
    files["manifest.json"] = _json({name: hashlib.sha1(data).hexdigest() for name, data in files.items()})  # noqa: S324 — Apple's format
    files["signature"] = signing.detached(setup.apple.key, setup.apple.chain, files["manifest.json"],
                                          datetime.datetime.fromtimestamp(now, datetime.timezone.utc))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


# ---- Google --------------------------------------------------------------------------------------------------------

def jwt(google, claims: dict) -> str:
    def b64(b: bytes) -> str:
        return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
    head = b64(_json({"alg": "RS256", "typ": "JWT"})) + "." + b64(_json(claims))
    return head + "." + b64(signing.sign(google.key, head.encode()))


def card_words(setup, number: str, site_url: str) -> dict:
    """The class (this retailer's design) and the object (this member's card)."""
    logo = site_url.rstrip("/") + urllib.parse.quote(urllib.parse.unquote(setup.logo))
    design = hashlib.sha256(f"{setup.name}|{logo}".encode()).hexdigest()[:12]
    cls = f"{setup.google.issuer}.wlc_{design}"
    return {"loyaltyClasses": [{"id": cls, "issuerName": setup.name, "programName": setup.name, "reviewStatus": "UNDER_REVIEW",
                                "programLogo": {"sourceUri": {"uri": logo}}}],
            "loyaltyObjects": [{"id": f"{setup.google.issuer}.{number}", "classId": cls, "state": "ACTIVE", "accountId": number,
                                "barcode": {"type": "QR_CODE", "value": number, "alternateText": number}}]}


def save_link(setup, number: str, site_url: str, origin: str, now: float) -> str:
    return SAVE + jwt(setup.google, {"iss": setup.google.email, "aud": "google", "typ": "savetowallet", "iat": int(now),
                                     "origins": [origin], "payload": card_words(setup, number, site_url)})


def _silent(code: int) -> bool:
    return code == 0 or code >= 500 or code == 429


class Wallet:
    """Google's side for one retailer, for one call or one pass: its token is asked for once and kept no longer."""

    def __init__(self, google, now: float, timeout: float = 5.0, api: str = API, token: str = TOKEN):
        self.google, self.now, self.timeout, self.api, self.token_url, self._token = google, now, timeout, api, token, None

    def _call(self, method: str, url: str, body: bytes | None, headers: dict) -> tuple[int, bytes]:
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, r.read(256 * 1024)
        except urllib.error.HTTPError as e:
            e.close()
            return e.code, b""
        except (OSError, ValueError, http.client.HTTPException):    # OSError holds URLError, a timeout, TLS
            return 0, b""

    def _ask(self, method: str, number: str, body: bytes | None) -> int:
        """Google's status for one card, asked with the service account's token: 401 when it gives no token, 0 for no answer."""
        if self._token is None:
            claims = {"iss": self.google.email, "scope": SCOPE, "aud": TOKEN, "iat": int(self.now), "exp": int(self.now) + 3600}
            form = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                           "assertion": jwt(self.google, claims)}).encode()
            code, out = self._call("POST", self.token_url, form, {"Content-Type": "application/x-www-form-urlencoded"})
            if _silent(code):
                return 0
            try:
                self._token = str(json.loads(out)["access_token"]) if code == 200 else ""
            except (ValueError, KeyError, TypeError):
                self._token = ""
        if not self._token:
            return 401
        path = urllib.parse.quote(f"{self.google.issuer}.{number}", safe="")
        return self._call(method, f"{self.api}/walletobjects/v1/loyaltyObject/{path}", body,
                          {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"})[0]

    def refuses(self, unused: str) -> bool:
        """Whether Google turns this account away, asked by reading a card that was never made: a key withdrawn, or a service
        account with no access to the issuer. No answer is no refusal."""
        return self._ask("GET", unused, None) in (401, 403)

    def stop(self, number: str) -> str:
        """``"stopped"``: the card is inactive, or was never saved. ``"silent"``: Google did not answer, worth asking again.
        ``"refused"``: Google does not take this account."""
        code = self._ask("PATCH", number, _json({"state": "INACTIVE"}))
        return "silent" if _silent(code) else "stopped" if code in (200, 404) else "refused"
